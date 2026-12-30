"""Secure Backup Vault storage and SQLite metadata index."""

from __future__ import annotations

import base64
import json
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from .config import AppConfig
from .crypto import (
    CryptoError,
    DEFAULT_KDF_ITERATIONS,
    create_key_check_token,
    decrypt_file,
    derive_key,
    encrypt_file,
    generate_salt,
    sha256_bytes,
    sha256_file,
    verify_key_check_token,
)
from .database import DatabaseManager
from .models import BackupItem, BackupManifest, ConsentRecord, DeviceInfo, utc_now_iso


class VaultStorage:
    """Manages backup vaults on disk and their SQLite catalog."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.config.ensure_dirs()
        self.db = DatabaseManager(config.db_path)

    def _connect(self):
        return self.db.transaction()

    def upsert_device(self, device: DeviceInfo) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO devices (serial, model, manufacturer, android_version, sdk_int, last_seen, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(serial) DO UPDATE SET
                    model = excluded.model,
                    manufacturer = excluded.manufacturer,
                    android_version = excluded.android_version,
                    sdk_int = excluded.sdk_int,
                    last_seen = excluded.last_seen,
                    metadata_json = excluded.metadata_json
                """,
                (
                    device.serial,
                    device.model,
                    device.manufacturer,
                    device.android_version,
                    device.sdk_int,
                    device.last_seen,
                    json.dumps(device.to_dict()),
                ),
            )

    def list_known_devices(self) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute("SELECT * FROM devices ORDER BY last_seen DESC").fetchall()
            return [dict(r) for r in rows]

    def _device_folder_name(self, device_serial: str) -> str:
        """Return stable Device_001, Device_002, ... folder name for a device serial."""
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT setting_value FROM user_settings WHERE setting_key = ?",
                (f"device_folder:{device_serial}",),
            ).fetchone()
            if row:
                return row["setting_value"]
            existing = conn.execute(
                "SELECT COUNT(*) AS cnt FROM user_settings WHERE setting_key LIKE 'device_folder:%'"
            ).fetchone()
            num = (int(existing["cnt"]) if existing else 0) + 1
            folder = f"Device_{num:03d}"
            conn.execute(
                "INSERT INTO user_settings (setting_key, setting_value, updated_at) VALUES (?, ?, ?)",
                (f"device_folder:{device_serial}", folder, utc_now_iso()),
            )
            return folder

    @staticmethod
    def _structured_category_dir(category: str, relative_path: str) -> str:
        ext = Path(relative_path).suffix.lower()
        if category == "media_photos_videos":
            if ext in (".mp4", ".mkv", ".mov", ".avi", ".webm", ".3gp"):
                return "Videos"
            return "Photos"
        mapping = {
            "documents_downloads": "Documents",
            "audio_music": "Audio",
            "contacts": "Contacts",
            "sms_messages": "SMS",
            "call_logs": "CallHistory",
            "installed_apps": "Applications",
            "app_apks": "Applications",
            "whatsapp_media": "Photos",
            "device_info": "Manifests",
            "system_settings": "Manifests",
        }
        return mapping.get(category, "Documents")

    def get_vault_dir(self, backup_id: str) -> Path:
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT vault_path FROM backup_sessions WHERE backup_id = ?", (backup_id,)
            ).fetchone()
            if row and row["vault_path"]:
                return Path(row["vault_path"])
        return self.config.vault_root / backup_id

    def create_backup_session(
        self,
        backup_id: str,
        device: DeviceInfo,
        consent: ConsentRecord,
        categories: list[str],
        password: str | None = None,
    ) -> tuple[BackupManifest, bytes | None]:
        dev_folder = self._device_folder_name(device.serial)
        vault_dir = self.config.vault_root / "Devices" / dev_folder / backup_id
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
            "payload",
        ):
            (vault_dir / sub).mkdir(parents=True, exist_ok=True)

        encrypted = bool(password)
        salt_b64 = ""
        key_check_token = ""
        key: bytes | None = None

        if encrypted:
            salt = generate_salt(32)
            key = derive_key(password, salt, DEFAULT_KDF_ITERATIONS)
            salt_b64 = base64.b64encode(salt).decode("ascii")
            key_check_token = create_key_check_token(key)

        manifest = BackupManifest(
            backup_id=backup_id,
            device=device.to_dict(),
            consent=consent.to_dict(),
            created_at=utc_now_iso(),
            encrypted=encrypted,
            kdf_iterations=DEFAULT_KDF_ITERATIONS,
            salt_b64=salt_b64,
            key_check_token_b64=key_check_token,
            categories=categories,
            status="in_progress",
        )

        self.upsert_device(device)
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO consent_logs (
                    consent_id, backup_id, device_serial, operator_name,
                    categories_json, encrypted_storage, companion_confirmed, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    consent.consent_id,
                    backup_id,
                    consent.device_serial,
                    consent.operator_name,
                    json.dumps(consent.categories),
                    1 if consent.encrypted_storage else 0,
                    1 if consent.companion_confirmed else 0,
                    consent.timestamp,
                ),
            )
            conn.execute(
                """
                INSERT INTO backup_sessions (
                    backup_id, device_serial, device_name, created_at, encrypted, status, vault_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    backup_id,
                    device.serial,
                    device.display_name,
                    manifest.created_at,
                    1 if encrypted else 0,
                    "in_progress",
                    str(vault_dir),
                ),
            )
            if encrypted:
                conn.execute(
                    """
                    INSERT INTO encryption_keys_metadata (
                        key_id, backup_id, kdf_algorithm, kdf_iterations, cipher,
                        salt_b64, key_check_token_b64, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"KEY_{backup_id}",
                        backup_id,
                        manifest.kdf_algorithm,
                        manifest.kdf_iterations,
                        manifest.cipher,
                        salt_b64,
                        key_check_token,
                        manifest.created_at,
                    ),
                )
        self.db.log_audit(
            "BACKUP_STARTED",
            backup_id=backup_id,
            device_serial=device.serial,
            operator_name=consent.operator_name,
            details={"categories": categories, "encrypted": encrypted},
        )

        return manifest, key

    def store_bytes_item(
        self,
        manifest: BackupManifest,
        relative_path: str,
        category: str,
        source_channel: str,
        data: bytes,
        key: bytes | None,
    ) -> BackupItem:
        vault_dir = self.get_vault_dir(manifest.backup_id)
        temp_file = vault_dir / "payload" / f".tmp_{Path(relative_path).name}"
        temp_file.parent.mkdir(parents=True, exist_ok=True)
        temp_file.write_bytes(data)
        try:
            item = self.store_file_item(
                manifest=manifest,
                src_path=temp_file,
                relative_path=relative_path,
                category=category,
                source_channel=source_channel,
                key=key,
            )
        finally:
            if temp_file.exists():
                temp_file.unlink()
        return item

    def store_file_item(
        self,
        manifest: BackupManifest,
        src_path: Path,
        relative_path: str,
        category: str,
        source_channel: str,
        key: bytes | None,
    ) -> BackupItem:
        vault_dir = self.get_vault_dir(manifest.backup_id)
        clean_rel = relative_path.lstrip("/\\").replace("\\", "/")
        original_size = src_path.stat().st_size

        if manifest.encrypted:
            if key is None:
                raise CryptoError("Encryption key is required for encrypted vault.")
            dst = vault_dir / "payload" / f"{clean_rel}.enc"
            aad = clean_rel.encode("utf-8")
            plain_sha, stored_size, nonce_b64 = encrypt_file(src_path, dst, key, aad=aad)
            item = BackupItem(
                relative_path=clean_rel,
                category=category,
                source_channel=source_channel,
                original_size=original_size,
                stored_size=stored_size,
                sha256=plain_sha,
                encrypted=True,
                nonce_b64=nonce_b64,
                salt_b64=manifest.salt_b64,
                status="ok",
            )
        else:
            cat_dir = self._structured_category_dir(category, clean_rel)
            dst = vault_dir / cat_dir / clean_rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dst)
            plain_sha = sha256_file(dst)
            stored_size = dst.stat().st_size
            item = BackupItem(
                relative_path=clean_rel,
                category=category,
                source_channel=source_channel,
                original_size=original_size,
                stored_size=stored_size,
                sha256=plain_sha,
                encrypted=False,
                status="ok",
            )

        manifest.items.append(item)
        manifest.total_original_bytes += original_size
        manifest.total_stored_bytes += item.stored_size
        return item

    def finalize_manifest(self, manifest: BackupManifest) -> Path:
        manifest.completed_at = utc_now_iso()
        if manifest.status == "in_progress":
            manifest.status = (
                "completed_with_warnings" if manifest.warnings else "completed"
            )

        vault_dir = self.get_vault_dir(manifest.backup_id)
        manifest_dict = manifest.to_dict()
        manifest_dict["manifest_sha256"] = ""
        canonical = json.dumps(manifest_dict, sort_keys=True, indent=2).encode("utf-8")
        manifest.manifest_sha256 = sha256_bytes(canonical)
        manifest_dict["manifest_sha256"] = manifest.manifest_sha256

        manifest_path = vault_dir / "manifest.json"
        manifests_copy = vault_dir / "Manifests" / f"{manifest.backup_id}_manifest.json"
        manifests_copy.parent.mkdir(parents=True, exist_ok=True)
        manifest_json_str = json.dumps(manifest_dict, indent=2)
        manifest_path.write_text(manifest_json_str, encoding="utf-8")
        manifests_copy.write_text(manifest_json_str, encoding="utf-8")

        device_id = str(manifest.device.get("serial", "unknown"))
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE backup_sessions SET
                    completed_at = ?,
                    status = ?,
                    total_items = ?,
                    total_original_bytes = ?,
                    total_stored_bytes = ?,
                    manifest_sha256 = ?
                WHERE backup_id = ?
                """,
                (
                    manifest.completed_at,
                    manifest.status,
                    len(manifest.items),
                    manifest.total_original_bytes,
                    manifest.total_stored_bytes,
                    manifest.manifest_sha256,
                    manifest.backup_id,
                ),
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO backup_manifests (backup_id, manifest_json, manifest_sha256, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (manifest.backup_id, manifest_json_str, manifest.manifest_sha256, manifest.completed_at),
            )
            for item in manifest.items:
                dst_path = str(
                    vault_dir / "payload" / (f"{item.relative_path}.enc" if item.encrypted else item.relative_path)
                )
                conn.execute(
                    """
                    INSERT INTO backup_items (
                        backup_id, device_id, backup_timestamp, category, file_name,
                        original_path, destination_path, file_size, sha256_hash,
                        backup_status, encryption_status, error_message
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        manifest.backup_id,
                        device_id,
                        manifest.completed_at,
                        item.category,
                        Path(item.relative_path).name,
                        item.relative_path,
                        dst_path,
                        item.original_size,
                        item.sha256,
                        item.status,
                        "AES-256-GCM" if item.encrypted else "Unencrypted",
                        item.error_message,
                    ),
                )
        return manifest_path

    def load_manifest(self, backup_id: str) -> BackupManifest:
        manifest_path = self.get_vault_dir(backup_id) / "manifest.json"
        if not manifest_path.exists():
            raise FileNotFoundError(f"Manifest not found for backup {backup_id}")
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        items = [BackupItem(**i) for i in raw.get("items", [])]
        raw["items"] = items
        return BackupManifest(**raw)

    def unlock_key(self, manifest: BackupManifest, password: str | None) -> bytes | None:
        if not manifest.encrypted:
            return None
        if not password:
            raise CryptoError("Password is required to unlock this encrypted backup.")
        salt = base64.b64decode(manifest.salt_b64.encode("ascii"))
        key = derive_key(password, salt, manifest.kdf_iterations)
        if not verify_key_check_token(key, manifest.key_check_token_b64):
            raise CryptoError("Incorrect backup password.")
        return key

    def extract_item_to_path(
        self,
        manifest: BackupManifest,
        item: BackupItem,
        dst_path: Path,
        key: bytes | None,
    ) -> str:
        vault_dir = self.get_vault_dir(manifest.backup_id)
        if item.encrypted:
            if key is None:
                raise CryptoError("Encryption key required to decrypt item.")
            src = vault_dir / "payload" / f"{item.relative_path}.enc"
            aad = item.relative_path.encode("utf-8")
            return decrypt_file(src, dst_path, key, item.nonce_b64, aad=aad)
        else:
            cat_dir = self._structured_category_dir(item.category, item.relative_path)
            structured = vault_dir / cat_dir / item.relative_path
            direct = vault_dir / item.relative_path
            src = (
                structured
                if structured.exists()
                else (direct if direct.exists() else (vault_dir / "payload" / item.relative_path))
            )
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst_path)
            return sha256_file(dst_path)

    def list_backups(self) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT * FROM backup_sessions ORDER BY created_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def record_verification(
        self,
        backup_id: str,
        passed: bool,
        verified_items: int,
        total_items: int,
        summary: str,
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO verification_logs (backup_id, verified_at, passed, verified_items, total_items, summary)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (backup_id, utc_now_iso(), 1 if passed else 0, verified_items, total_items, summary),
            )
        self.db.log_audit(
            "BACKUP_VERIFIED",
            backup_id=backup_id,
            details={"passed": passed, "verified_items": verified_items, "total_items": total_items},
        )

    def delete_backup(self, backup_id: str) -> None:
        vault_dir = self.get_vault_dir(backup_id)
        if vault_dir.exists():
            shutil.rmtree(vault_dir)
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM backup_sessions WHERE backup_id = ?", (backup_id,))
            conn.execute("DELETE FROM verification_logs WHERE backup_id = ?", (backup_id,))

    def get_audit_logs(self) -> dict[str, list[dict[str, Any]]]:
        with self._connect() as conn:
            consents = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM consent_logs ORDER BY timestamp DESC"
                ).fetchall()
            ]
            verifications = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM verification_logs ORDER BY verified_at DESC"
                ).fetchall()
            ]
        return {"consent_logs": consents, "verification_logs": verifications}

    def export_archive(
        self,
        backup_id: str,
        dst_archive: Path,
        password: str | None = None,
    ) -> Path:
        """Package a backup vault into a single portable `.mdbp` archive (AES-256-GCM encrypted if password given)."""
        manifest = self.load_manifest(backup_id)
        vault_dir = self.get_vault_dir(backup_id)
        dst_archive.parent.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory(prefix="mdbp_arch_") as tmp:
            zip_path = Path(tmp) / f"{backup_id}.zip"
            with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for p in vault_dir.rglob("*"):
                    if p.is_file():
                        zf.write(p, arcname=f"{backup_id}/{p.relative_to(vault_dir).as_posix()}")

            if manifest.encrypted or password:
                pw = password
                if not pw:
                    raise CryptoError("Password required to export an encrypted archive.")
                salt = generate_salt(32)
                key = derive_key(pw, salt, DEFAULT_KDF_ITERATIONS)
                enc_payload = Path(tmp) / "archive.enc"
                plain_sha, _, nonce_b64 = encrypt_file(zip_path, enc_payload, key, aad=b"mdbp_archive")
                header = {
                    "format": "MDBP_ARCHIVE_V1",
                    "backup_id": backup_id,
                    "encrypted": True,
                    "salt_b64": base64.b64encode(salt).decode("ascii"),
                    "nonce_b64": nonce_b64,
                    "kdf_iterations": DEFAULT_KDF_ITERATIONS,
                    "archive_sha256": plain_sha,
                }
                header_bytes = (json.dumps(header) + "\n").encode("utf-8")
                with dst_archive.open("wb") as fout:
                    fout.write(header_bytes)
                    shutil.copyfileobj(enc_payload.open("rb"), fout)
            else:
                shutil.copy2(zip_path, dst_archive)

        return dst_archive

    def import_archive(self, src_archive: Path, password: str | None = None) -> str:
        """Import a portable `.mdbp` encrypted (or plain zip) archive into the vault catalog."""
        if not src_archive.exists():
            raise FileNotFoundError(f"Archive not found: {src_archive}")

        with tempfile.TemporaryDirectory(prefix="mdbp_imp_") as tmp:
            zip_path = Path(tmp) / "restored.zip"
            with src_archive.open("rb") as fin:
                first_line = fin.readline()
                is_mdbp = first_line.startswith(b"{") and b"MDBP_ARCHIVE_V1" in first_line
                if is_mdbp:
                    header = json.loads(first_line.decode("utf-8"))
                    if not password:
                        raise CryptoError("Password required to decrypt this .mdbp archive.")
                    salt = base64.b64decode(header["salt_b64"].encode("ascii"))
                    key = derive_key(password, salt, header.get("kdf_iterations", DEFAULT_KDF_ITERATIONS))
                    enc_tmp = Path(tmp) / "payload.enc"
                    with enc_tmp.open("wb") as fenc:
                        shutil.copyfileobj(fin, fenc)
                    sha = decrypt_file(
                        enc_tmp, zip_path, key, header["nonce_b64"], aad=b"mdbp_archive"
                    )
                    if sha != header["archive_sha256"]:
                        raise CryptoError("Archive SHA-256 verification failed.")
                else:
                    shutil.copy2(src_archive, zip_path)

            with zipfile.ZipFile(zip_path, "r") as zf:
                names = zf.namelist()
                if not names:
                    raise ValueError("Empty backup archive.")
                backup_id = names[0].split("/")[0]
                zf.extractall(self.config.vault_root)

        manifest = self.load_manifest(backup_id)
        dev = manifest.device
        dev_serial = dev.get("serial", "unknown")
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO devices (serial, model, manufacturer, android_version, sdk_int, last_seen, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dev_serial,
                    dev.get("model", "Imported Device"),
                    dev.get("manufacturer", "Unknown"),
                    dev.get("android_version", "Unknown"),
                    int(dev.get("sdk_int", 0)),
                    manifest.created_at,
                    json.dumps(dev),
                ),
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO backup_sessions (
                    backup_id, device_serial, device_name, created_at, completed_at,
                    encrypted, status, total_items, total_original_bytes, total_stored_bytes,
                    vault_path, manifest_sha256
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    manifest.backup_id,
                    dev_serial,
                    dev.get("model", "Imported Device"),
                    manifest.created_at,
                    manifest.completed_at,
                    1 if manifest.encrypted else 0,
                    manifest.status,
                    len(manifest.items),
                    manifest.total_original_bytes,
                    manifest.total_stored_bytes,
                    str(self.get_vault_dir(backup_id)),
                    manifest.manifest_sha256,
                ),
            )
        return backup_id

