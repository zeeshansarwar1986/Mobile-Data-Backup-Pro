"""Tests for USB Device Connection Module (AdbEngine, states, get-state, masked serial, transfer errors)."""

import subprocess
from pathlib import Path
from unittest.mock import patch
import pytest

from desktop.core.adb_engine import AdbEngine, AdbError
from desktop.core.models import DeviceInfo


def test_device_info_masked_serial_and_statuses() -> None:
    d_auth = DeviceInfo(serial="R5CR12345XYZ", adb_state="device", mtp_available=True)
    assert d_auth.masked_serial == "R5C******XYZ"
    assert d_auth.authorization_status == "Authorized"
    assert d_auth.connection_status == "Connected (ADB + MTP)"
    assert d_auth.usb_debugging_enabled is True

    d_unauth = DeviceInfo(serial="12345678", adb_state="unauthorized")
    assert "Unauthorized" in d_unauth.authorization_status
    assert d_unauth.usb_debugging_enabled is True

    d_offline = DeviceInfo(serial="12345678", adb_state="offline")
    assert "Offline" in d_offline.authorization_status

    d_mtp = DeviceInfo(serial="MTP_DEV_01", adb_state="mtp_only", mtp_available=True)
    assert d_mtp.usb_debugging_enabled is False
    assert "MTP Only" in d_mtp.connection_status


def test_adb_engine_multiple_devices_and_states(tmp_path: Path) -> None:
    engine = AdbEngine(adb_path="adb")

    def fake_run(cmd, capture_output, text, encoding, errors, timeout):
        args = cmd[1:]
        if args == ["devices", "-l"]:
            out = (
                "List of devices attached\n"
                "SER111111111 device product:panther model:Pixel_7 transport_id:1\n"
                "SER222222222 unauthorized transport_id:2\n"
                "SER333333333 offline transport_id:3\n"
            )
            return subprocess.CompletedProcess(cmd, 0, out, "")
        if args == ["-s", "SER111111111", "get-state"]:
            return subprocess.CompletedProcess(cmd, 0, "device\n", "")
        if args == ["-s", "SER111111111", "shell", "getprop", "ro.product.manufacturer"]:
            return subprocess.CompletedProcess(cmd, 0, "Google\n", "")
        if args == ["-s", "SER111111111", "shell", "getprop", "ro.product.model"]:
            return subprocess.CompletedProcess(cmd, 0, "Pixel 7\n", "")
        if args == ["-s", "SER111111111", "shell", "getprop", "ro.build.version.release"]:
            return subprocess.CompletedProcess(cmd, 0, "14\n", "")
        if args == ["-s", "SER111111111", "shell", "getprop", "ro.build.version.sdk"]:
            return subprocess.CompletedProcess(cmd, 0, "34\n", "")
        if args == ["-s", "SER111111111", "shell", "dumpsys", "battery"]:
            return subprocess.CompletedProcess(cmd, 0, "  level: 87\n", "")
        if args == ["-s", "SER111111111", "shell", "df", "-k", "/sdcard"]:
            out = "Filesystem 1K-blocks Used Available Use% Mounted on\n/dev/fuse 100000 40000 60000 40% /storage/emulated\n"
            return subprocess.CompletedProcess(cmd, 0, out, "")
        if args == ["-s", "SER111111111", "shell", "pm", "path", "com.mobiledatabackup.pro"]:
            return subprocess.CompletedProcess(cmd, 0, "package:/data/app/base.apk\n", "")
        return subprocess.CompletedProcess(cmd, 1, "", "error")

    with patch.object(engine, "is_available", return_value=True), patch(
        "subprocess.run", side_effect=fake_run
    ):
        devices = engine.list_devices()
        assert len(devices) == 3
        assert devices[0].manufacturer == "Google"
        assert devices[0].model == "Pixel 7"
        assert devices[0].battery_level == 87
        assert devices[0].storage_free_bytes == 60000 * 1024
        assert devices[0].companion_installed is True
        assert devices[1].adb_state == "unauthorized"
        assert devices[2].adb_state == "offline"


def test_adb_pull_transfer_interruption_cleans_partial_file(tmp_path: Path) -> None:
    engine = AdbEngine(adb_path="adb")
    dst = tmp_path / "partial.jpg"
    dst.write_bytes(b"partial")

    with patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd=["adb"], timeout=120)):
        with pytest.raises(AdbError, match="interrupted or timed out"):
            engine.pull_file("SER111111111", "/sdcard/DCIM/a.jpg", dst)
        assert not dst.exists()
