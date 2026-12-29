"""Tests for OEM manufacturer profiles, permission failure handling, and optional live USB device."""

import json
import socket
import subprocess
import threading
from pathlib import Path
from unittest.mock import patch
import pytest

from desktop.core.adb_engine import AdbEngine
from desktop.core.backup_manager import BackupManager
from desktop.core.config import AppConfig
from desktop.core.models import ConsentRecord, DataCategory, DeviceInfo
from desktop.core.storage import VaultStorage


@pytest.mark.parametrize(
    "serial,manufacturer,model,release,sdk",
    [
        ("R5CT12345SAM", "samsung", "SM-S928B", "14", "34"),
        ("3A011FDJG00PIX", "Google", "Pixel 8 Pro", "15", "35"),
        ("8899AABBXIA", "Xiaomi", "23127PN0CG", "14", "34"),
        ("ONEPLUS9PRO77", "OnePlus", "LE2123", "13", "33"),
    ],
)
def test_oem_manufacturer_device_detection(
    serial: str, manufacturer: str, model: str, release: str, sdk: str
) -> None:
    engine = AdbEngine(adb_path="adb")

    def fake_run(cmd, capture_output, text, encoding, errors, timeout):
        args = cmd[1:]
        if args == ["devices", "-l"]:
            return subprocess.CompletedProcess(
                cmd, 0, f"List of devices attached\n{serial} device model:{model.replace(' ', '_')}\n", ""
            )
        if args == ["-s", serial, "get-state"]:
            return subprocess.CompletedProcess(cmd, 0, "device\n", "")
        if args == ["-s", serial, "shell", "getprop", "ro.product.manufacturer"]:
            return subprocess.CompletedProcess(cmd, 0, f"{manufacturer}\n", "")
        if args == ["-s", serial, "shell", "getprop", "ro.product.model"]:
            return subprocess.CompletedProcess(cmd, 0, f"{model}\n", "")
        if args == ["-s", serial, "shell", "getprop", "ro.build.version.release"]:
            return subprocess.CompletedProcess(cmd, 0, f"{release}\n", "")
        if args == ["-s", serial, "shell", "getprop", "ro.build.version.sdk"]:
            return subprocess.CompletedProcess(cmd, 0, f"{sdk}\n", "")
        if args == ["-s", serial, "shell", "dumpsys", "battery"]:
            return subprocess.CompletedProcess(cmd, 0, "level: 92\n", "")
        if args == ["-s", serial, "shell", "df", "-k", "/sdcard"]:
            return subprocess.CompletedProcess(cmd, 0, "/dev/fuse 10000 2000 8000 20% /sdcard\n", "")
        return subprocess.CompletedProcess(cmd, 1, "", "")

    with patch.object(engine, "is_available", return_value=True), patch(
        "subprocess.run", side_effect=fake_run
    ):
        devs = engine.list_devices()
        assert len(devs) == 1
        assert devs[0].manufacturer == manufacturer
        assert devs[0].model == model
        assert devs[0].android_version == release
        assert devs[0].sdk_int == int(sdk)
        assert devs[0].supported is True


def test_companion_permission_failure_graceful_handling(tmp_path: Path) -> None:
    """When Companion denies READ_SMS / READ_CONTACTS, backup records warning without crashing."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(5)
    port = srv.getsockname()[1]
    stop_evt = threading.Event()

    def loop() -> None:
        srv.settimeout(0.2)
        while not stop_evt.is_set():
            try:
                conn, _ = srv.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with conn:
                line = conn.recv(65536).decode("utf-8").splitlines()[0]
                req = json.loads(line)
                if req["action"] == "PING":
                    resp = {"ok": True}
                else:
                    resp = {
                        "ok": False,
                        "error": "SecurityException: READ_SMS permission not granted on device.",
                    }
                conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))

    threading.Thread(target=loop, daemon=True).start()
    try:
        cfg = AppConfig(
            companion_port=port,
            vault_root=tmp_path / "vaults",
            reports_root=tmp_path / "reports",
            db_path=tmp_path / "mdb.sqlite3",
        )
        storage = VaultStorage(cfg)

        class DummyAdb:
            def forward_port(self, s, l, r):
                pass

            def remove_forward(self, s, l):
                pass

        mgr = BackupManager(cfg, storage, adb=DummyAdb())  # type: ignore[arg-type]
        dev = DeviceInfo(serial="PERM_DEV", adb_state="device", companion_installed=True)
        cats = [DataCategory.SMS_MESSAGES.value, DataCategory.CONTACTS.value]
        consent = ConsentRecord(
            consent_id="CON_PERM",
            device_serial=dev.serial,
            operator_name="qa",
            categories=cats,
            encrypted_storage=False,
            companion_confirmed=True,
        )
        manifest, _ = mgr.run_backup(dev, consent, cats, auto_verify=True)
        assert manifest.status == "completed_with_warnings"
        assert any("READ_SMS permission not granted" in w for w in manifest.warnings)
    finally:
        stop_evt.set()
        srv.close()


def test_live_usb_android_device_if_connected() -> None:
    """Hardware-in-the-loop test: runs when a real Android device is attached over USB."""
    engine = AdbEngine()
    if not engine.is_available():
        pytest.skip("ADB not available in this environment")
    devices = engine.list_devices()
    if not devices:
        pytest.skip("No physical Android device connected via USB")
    for dev in devices:
        assert dev.serial
        assert dev.adb_state in ("device", "unauthorized", "offline")
