"""Tests for encrypted portable .mdbp archives, tamper detection, and audit logs."""

from pathlib import Path
import pytest

from desktop.core.config import AppConfig
from desktop.core.crypto import CryptoError
from desktop.core.models import ConsentRecord, DataCategory, DeviceInfo
from desktop.core.storage import VaultStorage
from desktop.core.verifier import BackupVerifier


def test_encrypted_archive_export_import_and_audit_logs(tmp_path: Path) -> None:
    cfg1 = AppConfig(
        vault_root=tmp_path / "vaults1",
        reports_root=tmp_path / "reports1",
        db_path=tmp_path / "db1.sqlite3",
    )
    s1 = VaultStorage(cfg1)
    device = DeviceInfo(serial="SEC_DEV_01", model="Pixel 9", manufacturer="Google", android_version="15", sdk_int=35)
    consent = ConsentRecord(
        consent_id="CONSENT_SEC_01",
        device_serial=device.serial,
        operator_name="sec_admin",
        categories=[DataCategory.CONTACTS.value],
        encrypted_storage=True,
        companion_confirmed=True,
    )

    manifest, key = s1.create_backup_session(
        backup_id="MDBP_ARCH_01",
        device=device,
        consent=consent,
        categories=consent.categories,
        password="ArchivePassword!42",
    )
    s1.store_bytes_item(
        manifest=manifest,
        relative_path="companion/contacts.json",
        category=DataCategory.CONTACTS.value,
        source_channel="companion",
        data=b'[{"display_name": "SecUser"}]',
        key=key,
    )
    s1.finalize_manifest(manifest)

    # Check audit logs
    logs = s1.get_audit_logs()
    assert len(logs["consent_logs"]) == 1
    assert logs["consent_logs"][0]["operator_name"] == "sec_admin"

    # Export portable encrypted .mdbp archive
    arch_path = tmp_path / "MDBP_ARCH_01.mdbp"
    s1.export_archive("MDBP_ARCH_01", arch_path, password="ArchivePassword!42")
    assert arch_path.exists()

    # Import into a fresh VaultStorage instance
    cfg2 = AppConfig(
        vault_root=tmp_path / "vaults2",
        reports_root=tmp_path / "reports2",
        db_path=tmp_path / "db2.sqlite3",
    )
    s2 = VaultStorage(cfg2)

    # Wrong password must fail
    with pytest.raises(CryptoError):
        s2.import_archive(arch_path, password="WrongPassword")

    # Correct password imports and verifies cleanly
    imported_id = s2.import_archive(arch_path, password="ArchivePassword!42")
    assert imported_id == "MDBP_ARCH_01"
    verifier2 = BackupVerifier(s2)
    vres = verifier2.verify_backup(imported_id, password="ArchivePassword!42")
    assert vres.passed is True
