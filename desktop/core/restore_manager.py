"""Restore engine for decrypting, verifying, and selectively restoring backups."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Callable

from .adb_engine import AdbEngine, AdbError
from .companion_client import CompanionClient, CompanionError
from .config import AppConfig
from .models import DataCategory, DeviceInfo, RestoreResult, utc_now_iso
from .storage import VaultStorage


ProgressCallback = Callable[[int, str], None]


def classify_restore_mode(category: str) -> str:
    """Clearly distinguish direct file restore vs permission/user-interaction workflows."""
    if category in (
        DataCategory.MEDIA_PHOTOS_VIDEOS.value,
        DataCategory.DOCUMENTS_DOWNLOADS.value,
        DataCategory.AUDIO_MUSIC.value,
        DataCategory.WHATSAPP_MEDIA.value,
    ):
        return "Direct File Restore (Preserves Folder Structure)"
    if category in (DataCategory.CONTACTS.value, DataCategory.CALENDAR.value):
        return "Android API / Permission Required (Companion)"
    if category == DataCategory.APP_APKS.value:
        return "User-Authorized APK Install"
    if category in (DataCategory.SMS_MESSAGES.value, DataCategory.CALL_LOGS.value):
        return "Archive Export (OS Restricts Direct Write)"
    return "Metadata / Read-Only"


class RestoreManager:
    """Restores verified backup snapshots to an authorized Android device or local folder."""

    def __init__(
        self,
        config: AppConfig,
        storage: VaultStorage,
        adb: AdbEngine | None = None,
    ) -> None:
        self.config = config
        self.storage = storage
        self.adb = adb or AdbEngine(config.adb_path)

    def export_decrypted(
        self,
        backup_id: str,
        output_dir: Path,
        password: str | None = None,
        categories: list[str] | None = None,
        selected_paths: list[str] | None = None,
        overwrite: bool = False,
        progress_cb: ProgressCallback | None = None,
    ) -> RestoreResult:
        """Decrypt and export selected backup categories/files to a local directory."""
        manifest = self.storage.load_manifest(backup_id)
        key = self.storage.unlock_key(manifest, password)
        selected_set = set(selected_paths) if selected_paths is not None else None
        items = [
            i
            for i in manifest.items
            if i.status == "ok"
            and (categories is None or i.category in categories)
            and (selected_set is None or i.relative_path in selected_set)
        ]

        result = RestoreResult(
            backup_id=backup_id,
            device_serial="local_export",
            total_items=len(items),
        )
        output_dir.mkdir(parents=True, exist_ok=True)

        for idx, item in enumerate(items, start=1):
            if progress_cb:
                progress_cb(int((idx / max(len(items), 1)) * 100), f"Exporting {item.relative_path}...")
            dst = output_dir / item.relative_path
            if dst.exists() and not overwrite:
                result.skipped_items += 1
                result.warnings.append(f"Skipped existing file (overwrite=False): {dst}")
                continue
            try:
                sha = self.storage.extract_item_to_path(manifest, item, dst, key)
                if sha != item.sha256:
                    result.failed_items.append(
                        {"item": item.relative_path, "error": "SHA-256 mismatch during export"}
                    )
                else:
                    result.restored_items += 1
            except Exception as exc:
                result.failed_items.append({"item": item.relative_path, "error": str(exc)})

        result.completed_at = utc_now_iso()
        result.passed = len(result.failed_items) == 0
        return result

    def restore_to_device(
        self,
        backup_id: str,
        device: DeviceInfo,
        password: str | None = None,
        categories: list[str] | None = None,
        selected_paths: list[str] | None = None,
        overwrite: bool = False,
        verify_restored: bool = True,
        progress_cb: ProgressCallback | None = None,
    ) -> RestoreResult:
        if device.adb_state != "device":
            raise AdbError(
                f"Device {device.serial} is not authorized in ADB state 'device' (current: {device.adb_state})."
            )

        manifest = self.storage.load_manifest(backup_id)
        key = self.storage.unlock_key(manifest, password)
        selected_set = set(selected_paths) if selected_paths is not None else None
        items = [
            i
            for i in manifest.items
            if i.status == "ok"
            and i.category != DataCategory.DEVICE_INFO.value
            and (categories is None or i.category in categories)
            and (selected_set is None or i.relative_path in selected_set)
        ]

        result = RestoreResult(
            backup_id=backup_id,
            device_serial=device.serial,
            total_items=len(items),
        )

        staging_dir = Path(tempfile.mkdtemp(prefix="mdbp_restore_"))
        forwarded = False
        companion: CompanionClient | None = None

        if device.companion_installed:
            try:
                self.adb.forward_port(
                    device.serial, self.config.companion_port, self.config.companion_port
                )
                forwarded = True
                client = CompanionClient(port=self.config.companion_port)
                client.ping()
                companion = client
            except (AdbError, CompanionError) as exc:
                result.warnings.append(f"Companion bridge unavailable: {exc}")

        try:
            total = max(len(items), 1)
            for idx, item in enumerate(items, start=1):
                if progress_cb:
                    progress_cb(int((idx / total) * 100), f"Restoring {item.relative_path}...")
                local_tmp = staging_dir / item.relative_path
                try:
                    sha = self.storage.extract_item_to_path(manifest, item, local_tmp, key)
                    if sha != item.sha256:
                        result.failed_items.append(
                            {"item": item.relative_path, "error": "SHA-256 verification failed"}
                        )
                        continue

                    if item.category == DataCategory.CONTACTS.value:
                        if companion is None:
                            result.skipped_items += 1
                            result.warnings.append("Contacts restore requires Companion App.")
                            continue
                        contacts = json.loads(local_tmp.read_text(encoding="utf-8"))
                        companion.restore_contacts(contacts)
                        result.restored_items += 1

                    elif item.category == DataCategory.CALENDAR.value:
                        if companion is None:
                            result.skipped_items += 1
                            result.warnings.append("Calendar restore requires Companion App.")
                            continue
                        events = json.loads(local_tmp.read_text(encoding="utf-8"))
                        companion.restore_calendar(events)
                        result.restored_items += 1

                    elif item.category in (
                        DataCategory.SMS_MESSAGES.value,
                        DataCategory.CALL_LOGS.value,
                    ):
                        remote_target = f"/sdcard/Download/MobileDataBackupPro_Restore/{local_tmp.name}"
                        if not overwrite and self.adb.remote_file_exists(device.serial, remote_target):
                            result.skipped_items += 1
                            result.warnings.append(f"Skipped existing archive on device: {remote_target}")
                            continue
                        self.adb.push_file(device.serial, local_tmp, remote_target)
                        result.restored_items += 1
                        result.warnings.append(
                            f"{item.category} archived to {remote_target} (Android OS restricts direct third-party write)."
                        )

                    elif item.category in (
                        DataCategory.MEDIA_PHOTOS_VIDEOS.value,
                        DataCategory.DOCUMENTS_DOWNLOADS.value,
                        DataCategory.AUDIO_MUSIC.value,
                        DataCategory.WHATSAPP_MEDIA.value,
                    ):
                        if "sdcard/" in item.relative_path:
                            sub = item.relative_path.split("sdcard/", 1)[1]
                            remote_path = "/sdcard/" + sub
                        else:
                            parts = item.relative_path.split("/", 1)
                            sub = parts[1] if len(parts) > 1 else item.relative_path
                            remote_path = "/sdcard/" + sub

                        if not overwrite and self.adb.remote_file_exists(device.serial, remote_path):
                            result.skipped_items += 1
                            result.warnings.append(
                                f"Skipped existing file without overwrite confirmation: {remote_path}"
                            )
                            continue

                        self.adb.push_file(device.serial, local_tmp, remote_path)
                        if verify_restored:
                            remote_sha = self.adb.remote_file_sha256(device.serial, remote_path)
                            if remote_sha and remote_sha != item.sha256:
                                result.failed_items.append(
                                    {"item": item.relative_path, "error": "Post-restore remote SHA-256 mismatch"}
                                )
                                continue
                        result.restored_items += 1

                    elif item.category == DataCategory.APP_APKS.value:
                        self.adb.install_apk(device.serial, local_tmp)
                        result.restored_items += 1

                    else:
                        result.skipped_items += 1

                except Exception as exc:
                    result.failed_items.append({"item": item.relative_path, "error": str(exc)})

            result.completed_at = utc_now_iso()
            result.passed = len(result.failed_items) == 0
            return result
        finally:
            shutil.rmtree(staging_dir, ignore_errors=True)
            if forwarded:
                self.adb.remove_forward(device.serial, self.config.companion_port)
