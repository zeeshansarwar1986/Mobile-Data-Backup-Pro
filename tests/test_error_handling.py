"""Tests for Section 13 Error Handling: all 10 error conditions and user-friendly messages."""

import sqlite3
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import pytest

from desktop.core.backup_manager import BackupManager
from desktop.core.config import AppConfig
from desktop.core.errors import (
    DeviceDisconnectedError,
    InsufficientDiskSpaceError,
    UnsupportedAndroidVersionError,
    UsbPermissionDeniedError,
    format_user_error,
)
from desktop.core.models import ConsentRecord, DataCategory, DeviceInfo
from desktop.core.storage import VaultStorage


def test_format_user_error_all_scenarios() -> None:
    cases = [
        (RuntimeError("ADB executable not found"), "ADB Platform Tools Unavailable"),
        (RuntimeError("Device is unauthorized RSA"), "USB Debugging Permission Denied"),
        (RuntimeError("device offline or disconnected"), "Android Device Disconnected"),
        (RuntimeError("SecurityException: READ_CONTACTS permission denied"), "Storage Permission Denied"),
        (RuntimeError("No space left on disk"), "Insufficient Computer Disk Space"),
        (RuntimeError("Authentication tag mismatch: corrupted file"), "Corrupted or Tampered File Detected"),
        (RuntimeError("Incorrect backup password."), "Invalid Backup Password"),
        (sqlite3.OperationalError("database is locked"), "Local Database Error"),
        (RuntimeError("USB transfer interrupted or timed out"), "Backup Interrupted"),
    ]
    for exc, expected_title in cases:
        title, msg = format_user_error(exc)
        assert title == expected_title
        assert len(msg) > 20


def test_backup_manager_preflight_errors(tmp_path: Path) -> None:
    cfg = AppConfig(
        vault_root=tmp_path / "vaults",
        reports_root=tmp_path / "reports",
        db_path=tmp_path / "mdb.sqlite3",
    )
    cfg.ensure_dirs()
    storage = VaultStorage(cfg)
    mgr = BackupManager(cfg, storage)
    consent = ConsentRecord(
        consent_id="CON_ERR",
        device_serial="ERR_DEV",
        operator_name="qa",
        categories=[DataCategory.DEVICE_INFO.value],
        encrypted_storage=False,
        companion_confirmed=False,
    )

    with pytest.raises(UsbPermissionDeniedError):
        mgr.run_backup(DeviceInfo(serial="ERR_DEV", adb_state="unauthorized"), consent, consent.categories)

    with pytest.raises(DeviceDisconnectedError):
        mgr.run_backup(DeviceInfo(serial="ERR_DEV", adb_state="offline"), consent, consent.categories)

    with pytest.raises(UnsupportedAndroidVersionError):
        mgr.run_backup(
            DeviceInfo(serial="ERR_DEV", adb_state="device", sdk_int=21, supported=False),
            consent,
            consent.categories,
        )

    with patch("shutil.disk_usage", return_value=SimpleNamespace(free=1024 * 1024)):
        with pytest.raises(InsufficientDiskSpaceError):
            mgr.run_backup(
                DeviceInfo(serial="ERR_DEV", adb_state="device", sdk_int=34, supported=True),
                consent,
                consent.categories,
            )
