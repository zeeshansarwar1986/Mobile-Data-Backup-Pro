"""Tests for Section 9 Installer & Lifecycle: DB init, launch, upgrade, uninstall, and backup preservation."""

from pathlib import Path

from desktop.core.config import AppConfig
from desktop.core.database import DatabaseManager
from desktop.core.models import ConsentRecord, DataCategory, DeviceInfo
from desktop.core.storage import VaultStorage


def test_iss_script_enforces_safe_upgrade_and_uninstall() -> None:
    iss_path = Path(__file__).resolve().parents[1] / "installer" / "setup.iss"
    content = iss_path.read_text(encoding="utf-8")
    assert "MinVersion=10.0" in content
    assert "x64compatible" in content
    assert "UsePreviousAppDir=yes" in content
    assert "MobileDataBackupPro_Setup" in content
    assert "CurUninstallStepChanged" in content
    assert "MB_DEFBUTTON2" in content


def test_database_init_and_backup_preservation_across_upgrade(tmp_path: Path) -> None:
    app_data = tmp_path / "LocalAppData" / "MobileDataBackupPro"
    docs_dir = tmp_path / "Documents" / "MobileDataBackupPro"
    cfg = AppConfig(
        vault_root=docs_dir,
        reports_root=docs_dir / "Reports",
        db_path=app_data / "mdb_pro.sqlite3",
    )
    storage = VaultStorage(cfg)
    assert cfg.db_path.exists()

    device = DeviceInfo(serial="LIFE_DEV_01", model="Galaxy S24", adb_state="device")
    consent = ConsentRecord(
        consent_id="CON_LIFE_01",
        device_serial=device.serial,
        operator_name="tester",
        categories=[DataCategory.DEVICE_INFO.value],
        encrypted_storage=False,
        companion_confirmed=False,
    )
    m, _ = storage.create_backup_session(
        backup_id="MDBP_LIFE_01",
        device=device,
        consent=consent,
        categories=consent.categories,
    )
    storage.store_bytes_item(m, "metadata/info.json", DataCategory.DEVICE_INFO.value, "adb", b"{}", None)
    storage.finalize_manifest(m)

    # Simulate application upgrade re-initializing DatabaseManager & VaultStorage
    db_upgraded = DatabaseManager(cfg.db_path)
    assert "backup_sessions" in db_upgraded.list_tables()
    storage_upgraded = VaultStorage(cfg)
    backups = storage_upgraded.list_backups()
    assert len(backups) == 1
    assert backups[0]["backup_id"] == "MDBP_LIFE_01"
    assert (storage_upgraded.get_vault_dir("MDBP_LIFE_01") / "manifest.json").exists()
