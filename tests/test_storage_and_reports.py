"""Tests for VaultStorage, BackupVerifier, and ReportGenerator."""

from pathlib import Path
import pytest

from desktop.core.config import AppConfig
from desktop.core.crypto import CryptoError
from desktop.core.models import ConsentRecord, DataCategory, DeviceInfo
from desktop.core.report_generator import ReportGenerator
from desktop.core.restore_manager import RestoreManager
from desktop.core.storage import VaultStorage
from desktop.core.verifier import BackupVerifier


def _make_config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        vault_root=tmp_path / "vaults",
        reports_root=tmp_path / "reports",
        db_path=tmp_path / "mdb.sqlite3",
    )


def test_encrypted_vault_verify_export_and_reports(tmp_path: Path) -> None:
    cfg = _make_config(tmp_path)
    storage = VaultStorage(cfg)
    verifier = BackupVerifier(storage)
    restore = RestoreManager(cfg, storage)
    reports = ReportGenerator()

    device = DeviceInfo(
        serial="PIXEL8PRO123",
        model="Pixel 8 Pro",
        manufacturer="Google",
        android_version="15",
        sdk_int=35,
        adb_state="device",
    )
    consent = ConsentRecord(
        consent_id="CONSENT_TEST01",
        device_serial=device.serial,
        operator_name="qa_engineer",
        categories=[DataCategory.DEVICE_INFO.value, DataCategory.CONTACTS.value],
        encrypted_storage=True,
        companion_confirmed=True,
    )

    manifest, key = storage.create_backup_session(
        backup_id="MDBP_TEST_001",
        device=device,
        consent=consent,
        categories=consent.categories,
        password="StrongPassword!99",
    )
    storage.store_bytes_item(
        manifest=manifest,
        relative_path="companion/contacts.json",
        category=DataCategory.CONTACTS.value,
        source_channel="companion",
        data=b'[{"display_name": "Alice", "phones": ["+15550100"]}]',
        key=key,
    )
    storage.finalize_manifest(manifest)

    # Verify with correct password
    res = verifier.verify_backup("MDBP_TEST_001", password="StrongPassword!99")
    assert res.passed is True
    assert res.verified_items == 1
    assert res.manifest_integrity_ok is True

    # Verify with wrong password fails
    with pytest.raises(CryptoError):
        verifier.verify_backup("MDBP_TEST_001", password="WrongPassword")

    # Export decrypted
    export_dir = tmp_path / "exported"
    exp_res = restore.export_decrypted("MDBP_TEST_001", export_dir, password="StrongPassword!99")
    assert exp_res.passed is True
    assert (export_dir / "companion" / "contacts.json").exists()

    # Generate HTML, PDF, CSV, and JSON reports
    loaded = storage.load_manifest("MDBP_TEST_001")
    html_p = reports.export_html(tmp_path / "r.html", loaded, res)
    pdf_p = reports.export_pdf(tmp_path / "r.pdf", loaded, res)
    csv_p = reports.export_csv(tmp_path / "r.csv", loaded, res)
    json_p = reports.export_json(tmp_path / "r.json", loaded, res)
    assert html_p.stat().st_size > 500
    assert pdf_p.stat().st_size > 500
    assert csv_p.stat().st_size > 150
    assert json_p.stat().st_size > 200
    import json

    parsed = json.loads(json_p.read_text(encoding="utf-8"))
    for section in (
        "backup_summary",
        "device_information",
        "category_wise_file_report",
        "failed_files_report",
        "storage_usage_report",
        "restore_history",
        "security_audit_report",
    ):
        assert section in parsed
