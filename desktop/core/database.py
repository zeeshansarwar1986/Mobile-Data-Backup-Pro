"""Production SQLite database layer with versioned migrations, foreign keys, indexes, and transactions."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .models import CATEGORY_LABELS, DataCategory, utc_now_iso

LATEST_SCHEMA_VERSION = 1


class DatabaseManager:
    """Manages SQLite connections, migrations, foreign keys, and transactions."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.migrate()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def migrate(self) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL,
                    description TEXT NOT NULL
                );
                """
            )
            row = conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM schema_migrations").fetchone()
            current = int(row["v"]) if row else 0

            if current < 1:
                self._apply_v1(conn)
                conn.execute(
                    "INSERT INTO schema_migrations (version, applied_at, description) VALUES (?, ?, ?)",
                    (1, utc_now_iso(), "Initial 12-table schema with FKs and indexes"),
                )

    def _apply_v1(self, conn: sqlite3.Connection) -> None:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS devices (
                serial TEXT PRIMARY KEY,
                model TEXT,
                manufacturer TEXT,
                android_version TEXT,
                sdk_int INTEGER DEFAULT 0,
                last_seen TEXT,
                metadata_json TEXT
            );

            CREATE TABLE IF NOT EXISTS backup_categories (
                category_id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                channel TEXT NOT NULL,
                enabled_by_default INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS backup_sessions (
                backup_id TEXT PRIMARY KEY,
                device_serial TEXT NOT NULL,
                device_name TEXT,
                created_at TEXT NOT NULL,
                completed_at TEXT,
                encrypted INTEGER NOT NULL,
                status TEXT NOT NULL,
                total_items INTEGER DEFAULT 0,
                total_original_bytes INTEGER DEFAULT 0,
                total_stored_bytes INTEGER DEFAULT 0,
                vault_path TEXT NOT NULL,
                manifest_sha256 TEXT,
                FOREIGN KEY (device_serial) REFERENCES devices(serial) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS backup_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                backup_id TEXT NOT NULL,
                device_id TEXT NOT NULL,
                backup_timestamp TEXT NOT NULL,
                category TEXT NOT NULL,
                file_name TEXT NOT NULL,
                original_path TEXT NOT NULL,
                destination_path TEXT NOT NULL,
                file_size INTEGER NOT NULL DEFAULT 0,
                sha256_hash TEXT NOT NULL,
                backup_status TEXT NOT NULL,
                encryption_status TEXT NOT NULL,
                error_message TEXT DEFAULT '',
                FOREIGN KEY (backup_id) REFERENCES backup_sessions(backup_id) ON DELETE CASCADE,
                FOREIGN KEY (device_id) REFERENCES devices(serial) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS backup_manifests (
                backup_id TEXT PRIMARY KEY,
                manifest_json TEXT NOT NULL,
                manifest_sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (backup_id) REFERENCES backup_sessions(backup_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS encryption_keys_metadata (
                key_id TEXT PRIMARY KEY,
                backup_id TEXT NOT NULL,
                kdf_algorithm TEXT NOT NULL,
                kdf_iterations INTEGER NOT NULL,
                cipher TEXT NOT NULL,
                salt_b64 TEXT NOT NULL,
                key_check_token_b64 TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (backup_id) REFERENCES backup_sessions(backup_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS restore_sessions (
                restore_id TEXT PRIMARY KEY,
                backup_id TEXT NOT NULL,
                device_serial TEXT NOT NULL,
                started_at TEXT NOT NULL,
                completed_at TEXT,
                total_items INTEGER DEFAULT 0,
                restored_items INTEGER DEFAULT 0,
                skipped_items INTEGER DEFAULT 0,
                failed_items INTEGER DEFAULT 0,
                passed INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (backup_id) REFERENCES backup_sessions(backup_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS restore_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                restore_id TEXT NOT NULL,
                relative_path TEXT NOT NULL,
                destination_path TEXT,
                status TEXT NOT NULL,
                verified_sha256 TEXT DEFAULT '',
                error_message TEXT DEFAULT '',
                FOREIGN KEY (restore_id) REFERENCES restore_sessions(restore_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS user_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                backup_id TEXT,
                device_serial TEXT,
                operator_name TEXT,
                details_json TEXT,
                timestamp TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS device_permissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_serial TEXT NOT NULL,
                permission_name TEXT NOT NULL,
                granted INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                UNIQUE(device_serial, permission_name),
                FOREIGN KEY (device_serial) REFERENCES devices(serial) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS application_inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                backup_id TEXT NOT NULL,
                device_serial TEXT NOT NULL,
                package_name TEXT NOT NULL,
                app_label TEXT,
                version_name TEXT,
                version_code INTEGER DEFAULT 0,
                apk_size_bytes INTEGER DEFAULT 0,
                is_system INTEGER DEFAULT 0,
                FOREIGN KEY (backup_id) REFERENCES backup_sessions(backup_id) ON DELETE CASCADE,
                FOREIGN KEY (device_serial) REFERENCES devices(serial) ON DELETE CASCADE
            );

            -- Legacy/compat audit tables used by earlier views
            CREATE TABLE IF NOT EXISTS consent_logs (
                consent_id TEXT PRIMARY KEY,
                backup_id TEXT,
                device_serial TEXT NOT NULL,
                operator_name TEXT NOT NULL,
                categories_json TEXT NOT NULL,
                encrypted_storage INTEGER NOT NULL,
                companion_confirmed INTEGER NOT NULL,
                timestamp TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS verification_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                backup_id TEXT NOT NULL,
                verified_at TEXT NOT NULL,
                passed INTEGER NOT NULL,
                verified_items INTEGER NOT NULL,
                total_items INTEGER NOT NULL,
                summary TEXT
            );

            -- Indexes for fast lookups
            CREATE INDEX IF NOT EXISTS idx_backup_sessions_device ON backup_sessions(device_serial, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_backup_items_backup ON backup_items(backup_id);
            CREATE INDEX IF NOT EXISTS idx_backup_items_device ON backup_items(device_id);
            CREATE INDEX IF NOT EXISTS idx_backup_items_sha256 ON backup_items(sha256_hash);
            CREATE INDEX IF NOT EXISTS idx_restore_items_session ON restore_items(restore_id);
            CREATE INDEX IF NOT EXISTS idx_audit_logs_ts ON audit_logs(timestamp DESC);
            CREATE INDEX IF NOT EXISTS idx_app_inv_backup ON application_inventory(backup_id);
            """
        )

        # Seed backup_categories
        for cat in DataCategory:
            channel = "companion" if cat in (
                DataCategory.CONTACTS,
                DataCategory.CALL_LOGS,
                DataCategory.SMS_MESSAGES,
                DataCategory.CALENDAR,
            ) else "adb/mtp"
            conn.execute(
                """
                INSERT OR IGNORE INTO backup_categories (category_id, display_name, channel, enabled_by_default)
                VALUES (?, ?, ?, ?)
                """,
                (cat.value, CATEGORY_LABELS[cat], channel, 1),
            )

    def set_setting(self, key: str, value: str) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO user_settings (setting_key, setting_value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(setting_key) DO UPDATE SET
                    setting_value = excluded.setting_value,
                    updated_at = excluded.updated_at
                """,
                (key, value, utc_now_iso()),
            )

    def get_setting(self, key: str, default: str = "") -> str:
        with self.transaction() as conn:
            row = conn.execute(
                "SELECT setting_value FROM user_settings WHERE setting_key = ?", (key,)
            ).fetchone()
            return row["setting_value"] if row else default

    def log_audit(
        self,
        event_type: str,
        backup_id: str | None = None,
        device_serial: str | None = None,
        operator_name: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO audit_logs (event_type, backup_id, device_serial, operator_name, details_json, timestamp)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    event_type,
                    backup_id,
                    device_serial,
                    operator_name,
                    json.dumps(details or {}),
                    utc_now_iso(),
                ),
            )

    def list_tables(self) -> list[str]:
        with self.transaction() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()
            return [r["name"] for r in rows]
