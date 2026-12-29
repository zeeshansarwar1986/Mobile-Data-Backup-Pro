"""Tests for BackupManager & RestoreManager using mocked ADB + live local Companion socket."""

import json
import socket
import threading
from pathlib import Path

from desktop.core.backup_manager import BackupManager
from desktop.core.config import AppConfig
from desktop.core.models import ConsentRecord, DataCategory, DeviceInfo
from desktop.core.restore_manager import RestoreManager
from desktop.core.storage import VaultStorage


class FakeAdb:
    def __init__(self, remote_files: dict[str, bytes]) -> None:
        self.remote_files = remote_files
        self.pushed: list[tuple[str, bytes]] = []
        self.forwarded = False

    def is_available(self) -> bool:
        return True

    def forward_port(self, serial: str, local_port: int, remote_port: int) -> None:
        self.forwarded = True

    def remove_forward(self, serial: str, local_port: int) -> None:
        self.forwarded = False

    def list_remote_files(self, serial: str, remote_dirs: list[str], max_files: int = 5000) -> list[str]:
        return [p for p in self.remote_files if any(p.startswith(d) for d in remote_dirs)]

    def pull_file(self, serial: str, remote_path: str, local_path: Path) -> None:
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(self.remote_files[remote_path])

    def push_file(self, serial: str, local_path: Path, remote_path: str) -> None:
        self.pushed.append((remote_path, local_path.read_bytes()))

    def remote_file_exists(self, serial: str, remote_path: str) -> bool:
        return False

    def remote_file_sha256(self, serial: str, remote_path: str) -> str:
        return ""

    def list_third_party_packages(self, serial: str) -> list[tuple[str, str]]:
        return [("/data/app/com.example.app/base.apk", "com.example.app")]

    def get_system_settings_dump(self, serial: str) -> dict[str, dict[str, str]]:
        return {"system": {"screen_brightness": "120"}, "global": {}, "secure": {}}


def _start_mock_companion_server() -> tuple[socket.socket, int, threading.Event]:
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
                act = req["action"]
                if act == "PING":
                    resp = {"ok": True, "version": "1.0.0"}
                elif act == "EXTRACT_CONTACTS":
                    resp = {"ok": True, "count": 1, "data": [{"display_name": "Bob", "phones": ["12345"]}]}
                elif act == "EXTRACT_DEVICE_INFO":
                    resp = {"ok": True, "data": {"model": "MockPhone"}}
                elif act == "RESTORE_CONTACTS":
                    resp = {"ok": True, "restored": len(req["payload"]["items"])}
                else:
                    resp = {"ok": True, "data": []}
                conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))

    t = threading.Thread(target=loop, daemon=True)
    t.start()
    return srv, port, stop_evt


def test_end_to_end_backup_and_restore(tmp_path: Path) -> None:
    srv, port, stop_evt = _start_mock_companion_server()
    try:
        cfg = AppConfig(
            companion_port=port,
            vault_root=tmp_path / "vaults",
            reports_root=tmp_path / "reports",
            db_path=tmp_path / "mdb.sqlite3",
        )
        storage = VaultStorage(cfg)
        fake_adb = FakeAdb({"/sdcard/DCIM/Camera/IMG_001.jpg": b"JPEGDATA12345"})
        manager = BackupManager(cfg, storage, adb=fake_adb)  # type: ignore[arg-type]

        device = DeviceInfo(
            serial="MOCKDEV01",
            model="MockPhone",
            manufacturer="TestOEM",
            android_version="14",
            sdk_int=34,
            adb_state="device",
            companion_installed=True,
        )
        cats = [
            DataCategory.DEVICE_INFO.value,
            DataCategory.CONTACTS.value,
            DataCategory.MEDIA_PHOTOS_VIDEOS.value,
            DataCategory.SYSTEM_SETTINGS.value,
        ]
        consent = ConsentRecord(
            consent_id="CONSENT_E2E",
            device_serial=device.serial,
            operator_name="tester",
            categories=cats,
            encrypted_storage=True,
            companion_confirmed=True,
        )

        manifest, verification = manager.run_backup(
            device=device,
            consent=consent,
            categories=cats,
            password="E2EPassword!",
            auto_verify=True,
        )
        assert manifest.status == "completed"
        assert verification is not None and verification.passed is True

        # Restore back to device
        restore = RestoreManager(cfg, storage, adb=fake_adb)  # type: ignore[arg-type]
        res = restore.restore_to_device(manifest.backup_id, device, password="E2EPassword!")
        assert res.passed is True
        assert res.restored_items >= 2
        assert any(p == "/sdcard/DCIM/Camera/IMG_001.jpg" for p, _ in fake_adb.pushed)
    finally:
        stop_evt.set()
        srv.close()
