"""Tests for Section 7 Restore Center: selective file restore, overwrite protection, and post-restore verification."""

from pathlib import Path

from desktop.core.config import AppConfig
from desktop.core.crypto import sha256_bytes
from desktop.core.models import ConsentRecord, DataCategory, DeviceInfo
from desktop.core.restore_manager import RestoreManager, classify_restore_mode
from desktop.core.storage import VaultStorage


class MockRestoreAdb:
    def __init__(self, existing_files: dict[str, bytes] | None = None) -> None:
        self.existing = dict(existing_files or {})

    def forward_port(self, serial: str, local_port: int, remote_port: int) -> None:
        pass

    def remove_forward(self, serial: str, local_port: int) -> None:
        pass

    def remote_file_exists(self, serial: str, remote_path: str) -> bool:
        return remote_path in self.existing

    def push_file(self, serial: str, local_path: Path, remote_path: str) -> None:
        self.existing[remote_path] = local_path.read_bytes()

    def remote_file_sha256(self, serial: str, remote_path: str) -> str:
        data = self.existing.get(remote_path)
        return sha256_bytes(data) if data is not None else ""


def test_restore_center_selective_overwrite_protection_and_verify(tmp_path: Path) -> None:
    cfg = AppConfig(
        vault_root=tmp_path / "vaults",
        reports_root=tmp_path / "reports",
        db_path=tmp_path / "mdb.sqlite3",
    )
    storage = VaultStorage(cfg)
    device = DeviceInfo(serial="REST_DEV_1", model="Pixel", adb_state="device")
    consent = ConsentRecord(
        consent_id="CON_REST_1",
        device_serial=device.serial,
        operator_name="qa",
        categories=[DataCategory.MEDIA_PHOTOS_VIDEOS.value, DataCategory.CONTACTS.value],
        encrypted_storage=False,
        companion_confirmed=False,
    )
    m, _ = storage.create_backup_session(
        backup_id="MDBP_REST_01",
        device=device,
        consent=consent,
        categories=consent.categories,
        password=None,
    )
    storage.store_bytes_item(
        m,
        "files/sdcard/DCIM/keep.jpg",
        DataCategory.MEDIA_PHOTOS_VIDEOS.value,
        "adb",
        b"NEW_IMAGE_BYTES",
        None,
    )
    storage.store_bytes_item(
        m,
        "files/sdcard/DCIM/skip.jpg",
        DataCategory.MEDIA_PHOTOS_VIDEOS.value,
        "adb",
        b"OTHER_BYTES",
        None,
    )
    storage.finalize_manifest(m)

    # Check restore mode classification
    assert "Direct File Restore" in classify_restore_mode(DataCategory.MEDIA_PHOTOS_VIDEOS.value)
    assert "Permission Required" in classify_restore_mode(DataCategory.CONTACTS.value)
    assert "Archive Export" in classify_restore_mode(DataCategory.SMS_MESSAGES.value)

    # Device already has /sdcard/DCIM/keep.jpg
    mock_adb = MockRestoreAdb(existing_files={"/sdcard/DCIM/keep.jpg": b"ORIGINAL_USER_FILE"})
    rm = RestoreManager(cfg, storage, adb=mock_adb)  # type: ignore[arg-type]

    # 1. Without overwrite=True, existing file must NOT be overwritten
    res_no_overwrite = rm.restore_to_device(
        "MDBP_REST_01",
        device,
        selected_paths=["files/sdcard/DCIM/keep.jpg"],
        overwrite=False,
        verify_restored=True,
    )
    assert res_no_overwrite.skipped_items == 1
    assert mock_adb.existing["/sdcard/DCIM/keep.jpg"] == b"ORIGINAL_USER_FILE"

    # 2. With overwrite=True, selected file is restored and SHA-256 verified
    res_overwrite = rm.restore_to_device(
        "MDBP_REST_01",
        device,
        selected_paths=["files/sdcard/DCIM/keep.jpg"],
        overwrite=True,
        verify_restored=True,
    )
    assert res_overwrite.passed is True
    assert res_overwrite.restored_items == 1
    assert mock_adb.existing["/sdcard/DCIM/keep.jpg"] == b"NEW_IMAGE_BYTES"
    assert "/sdcard/DCIM/skip.jpg" not in mock_adb.existing
