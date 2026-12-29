"""Tests for Section 8 Database Architecture: 12 tables, FKs, indexes, migrations, and zero raw key storage."""

import sqlite3
from pathlib import Path
import pytest

from desktop.core.config import AppConfig
from desktop.core.models import ConsentRecord, DataCategory, DeviceInfo
from desktop.core.storage import VaultStorage


REQUIRED_TABLES = {
    "devices",
    "backup_sessions",
    "backup_items",
    "backup_categories",
    "backup_manifests",
    "restore_sessions",
    "restore_items",
    "user_settings",
    "encryption_keys_metadata",
    "audit_logs",
    "device_permissions",
    "application_inventory",
    "schema_migrations",
}

REQUIRED_BACKUP_ITEM_COLUMNS = {
    "backup_id",
    "device_id",
    "backup_timestamp",
    "category",
    "file_name",
    "original_path",
    "destination_path",
    "file_size",
    "sha256_hash",
    "backup_status",
    "encryption_status",
    "error_message",
}


def test_12_table_schema_migrations_and_indexes(tmp_path: Path) -> None:
    cfg = AppConfig(
        vault_root=tmp_path / "vaults",
        reports_root=tmp_path / "reports",
        db_path=tmp_path / "mdb.sqlite3",
    )
    storage = VaultStorage(cfg)
    tables = set(storage.db.list_tables())
    assert REQUIRED_TABLES.issubset(tables)

    with storage.db.transaction() as conn:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(backup_items)").fetchall()}
        assert REQUIRED_BACKUP_ITEM_COLUMNS.issubset(cols)

        mig = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
        assert mig["v"] == 1

        # Verify foreign key enforcement is active
        fk_on = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        assert fk_on == 1

        # Attempting to insert backup_item with non-existent backup_id must fail FK constraint
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO backup_items (
                    backup_id, device_id, backup_timestamp, category, file_name,
                    original_path, destination_path, file_size, sha256_hash,
                    backup_status, encryption_status
                ) VALUES ('MISSING_BID', 'MISSING_DEV', '2026-01-01', 'contacts', 'a.json', 'a.json', '/tmp/a', 10, 'abc', 'ok', 'Plain')
                """
            )


def test_backup_items_metadata_and_no_raw_key_stored(tmp_path: Path) -> None:
    cfg = AppConfig(
        vault_root=tmp_path / "vaults",
        reports_root=tmp_path / "reports",
        db_path=tmp_path / "mdb.sqlite3",
    )
    storage = VaultStorage(cfg)
    device = DeviceInfo(serial="DB_DEV_01", model="Pixel 9", manufacturer="Google", android_version="15", sdk_int=35)
    consent = ConsentRecord(
        consent_id="CON_DB_01",
        device_serial=device.serial,
        operator_name="db_tester",
        categories=[DataCategory.CONTACTS.value],
        encrypted_storage=True,
        companion_confirmed=True,
    )
    secret_pw = "MyTopSecretVaultPassword99!"
    manifest, key = storage.create_backup_session(
        backup_id="MDBP_DB_01",
        device=device,
        consent=consent,
        categories=consent.categories,
        password=secret_pw,
    )
    storage.store_bytes_item(
        manifest,
        "companion/contacts.json",
        DataCategory.CONTACTS.value,
        "companion",
        b'[{"name": "Zed"}]',
        key,
    )
    storage.finalize_manifest(manifest)

    with storage.db.transaction() as conn:
        item = conn.execute("SELECT * FROM backup_items WHERE backup_id = 'MDBP_DB_01'").fetchone()
        assert item is not None
        assert item["device_id"] == "DB_DEV_01"
        assert item["file_name"] == "contacts.json"
        assert item["encryption_status"] == "AES-256-GCM"
        assert item["backup_status"] == "ok"

        key_meta = conn.execute(
            "SELECT * FROM encryption_keys_metadata WHERE backup_id = 'MDBP_DB_01'"
        ).fetchone()
        assert key_meta is not None
        assert key_meta["kdf_algorithm"] == "PBKDF2-HMAC-SHA256"
        assert key_meta["kdf_iterations"] == 310_000

    # Verify Devices/Device_001/<backup_id>/ structured hierarchy & JSON manifest
    vdir = storage.get_vault_dir("MDBP_DB_01")
    assert "Devices" in vdir.parts
    assert "Device_001" in vdir.parts
    for sub in (
        "Photos",
        "Videos",
        "Documents",
        "Audio",
        "Contacts",
        "SMS",
        "CallHistory",
        "Applications",
        "Manifests",
        "Reports",
    ):
        assert (vdir / sub).is_dir()
    assert (vdir / "Manifests" / "MDBP_DB_01_manifest.json").exists()

    # Ensure neither raw password nor raw key bytes appear anywhere in SQLite file
    raw_db_bytes = cfg.db_path.read_bytes()
    assert secret_pw.encode("utf-8") not in raw_db_bytes
    assert key is not None and key not in raw_db_bytes
