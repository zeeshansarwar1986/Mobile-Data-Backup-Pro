"""Backup orchestration engine combining ADB, MTP, and Android Companion channels.

Supports Full, Selective, and Incremental backups, duplicate SHA-256 detection,
pause/resume/cancel, automatic retries on failed transfers, and real-time
size, transfer speed, and ETA telemetry.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .adb_engine import AdbEngine, AdbError
from .companion_client import CompanionClient, CompanionError
from .config import AppConfig
from .crypto import sha256_file
from .models import (
    BackupManifest,
    ConsentRecord,
    DataCategory,
    DeviceInfo,
    VerificationResult,
)
from .mtp_engine import MtpEngine
from .storage import VaultStorage
from .verifier import BackupVerifier


@dataclass
class BackupProgress:
    percent: int
    message: str
    current_file: str = ""
    file_index: int = 0
    total_files: int = 0
    bytes_done: int = 0
    total_bytes: int = 0
    speed_bps: float = 0.0
    eta_seconds: float = 0.0
    duplicates_skipped: int = 0
    incremental_skipped: int = 0
    failed_files: list[str] = field(default_factory=list)


ProgressCallback = Callable[[BackupProgress], None]


class BackupManager:
    """Orchestrates authorized Android backups with encryption and verification."""

    def __init__(
        self,
        config: AppConfig,
        storage: VaultStorage,
        adb: AdbEngine | None = None,
        mtp: MtpEngine | None = None,
    ) -> None:
        self.config = config
        self.storage = storage
        self.adb = adb or AdbEngine(config.adb_path)
        self.mtp = mtp or MtpEngine()
        self.verifier = BackupVerifier(storage)

    def _load_previous_index(self, device_serial: str) -> dict[str, tuple[int, str]]:
        """Return {relative_path: (original_size, sha256)} from the latest completed backup for this device."""
        for row in self.storage.list_backups():
            if row.get("device_serial") == device_serial and row.get("status") in (
                "completed",
                "completed_with_warnings",
            ):
                try:
                    prev = self.storage.load_manifest(row["backup_id"])
                    return {
                        i.relative_path: (i.original_size, i.sha256)
                        for i in prev.items
                        if i.status == "ok"
                    }
                except Exception:
                    continue
        return {}

    def run_backup(
        self,
        device: DeviceInfo,
        consent: ConsentRecord,
        categories: list[str],
        password: str | None = None,
        auto_verify: bool = True,
        incremental: bool = False,
        deduplicate: bool = True,
        max_retries: int = 2,
        progress_cb: ProgressCallback | None = None,
        cancel_check: Callable[[], bool] | None = None,
        pause_wait: Callable[[], None] | None = None,
    ) -> tuple[BackupManifest, VerificationResult | None]:
        start_time = time.monotonic()
        state = {
            "bytes_done": 0,
            "total_bytes": 0,
            "file_index": 0,
            "total_files": 0,
            "duplicates_skipped": 0,
            "incremental_skipped": 0,
            "failed_files": [],
            "seen_hashes": set(),
            "prev_index": self._load_previous_index(device.serial) if incremental else {},
        }

        def emit(pct: int, msg: str, current_file: str = "") -> None:
            if not progress_cb:
                return
            elapsed = max(time.monotonic() - start_time, 0.001)
            speed = state["bytes_done"] / elapsed
            remaining_bytes = max(state["total_bytes"] - state["bytes_done"], 0)
            eta = (remaining_bytes / speed) if speed > 0 and state["total_bytes"] > 0 else 0.0
            progress_cb(
                BackupProgress(
                    percent=min(max(pct, 0), 100),
                    message=msg,
                    current_file=current_file,
                    file_index=state["file_index"],
                    total_files=state["total_files"],
                    bytes_done=state["bytes_done"],
                    total_bytes=state["total_bytes"],
                    speed_bps=speed,
                    eta_seconds=eta,
                    duplicates_skipped=state["duplicates_skipped"],
                    incremental_skipped=state["incremental_skipped"],
                    failed_files=list(state["failed_files"]),
                )
            )

        if not consent.categories:
            raise ValueError("Consent must authorize at least one data category.")

        if device.adb_state == "unauthorized":
            from .errors import UsbPermissionDeniedError

            raise UsbPermissionDeniedError(
                "Device is unauthorized. Unlock your phone and tap 'Allow USB Debugging' on the RSA prompt."
            )
        if device.adb_state in ("offline", "disconnected"):
            from .errors import DeviceDisconnectedError

            raise DeviceDisconnectedError(
                "Device is offline or disconnected. Reconnect the USB data cable and rescan."
            )
        if not device.supported or (0 < device.sdk_int < 23):
            from .errors import UnsupportedAndroidVersionError

            raise UnsupportedAndroidVersionError(
                f"Android SDK {device.sdk_int} is unsupported. Mobile Data Backup Pro requires Android 6.0 (API 23) or higher."
            )

        free_bytes = shutil.disk_usage(self.config.vault_root).free
        if free_bytes < 50 * 1024 * 1024:
            from .errors import InsufficientDiskSpaceError

            raise InsufficientDiskSpaceError(
                f"Only {free_bytes // (1024 * 1024)} MB free in {self.config.vault_root}. At least 50 MB is required."
            )

        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        short_id = uuid.uuid4().hex[:6]
        safe_serial = "".join(c if c.isalnum() else "_" for c in device.serial)[:16]
        backup_id = f"MDBP_{ts}_{safe_serial}_{short_id}"

        emit(5, f"Initializing vault {backup_id}...")
        manifest, key = self.storage.create_backup_session(
            backup_id=backup_id,
            device=device,
            consent=consent,
            categories=categories,
            password=password,
        )

        self.storage.store_bytes_item(
            manifest=manifest,
            relative_path="audit/consent_record.json",
            category=DataCategory.DEVICE_INFO.value,
            source_channel="desktop_audit",
            data=json.dumps(consent.to_dict(), indent=2).encode("utf-8"),
            key=key,
        )

        total_cats = max(len(categories), 1)
        companion_client: CompanionClient | None = None
        forwarded = False

        companion_cats = {
            DataCategory.CONTACTS.value,
            DataCategory.CALL_LOGS.value,
            DataCategory.SMS_MESSAGES.value,
            DataCategory.CALENDAR.value,
        }
        if device.adb_state == "device" and device.companion_installed and (
            set(categories) & companion_cats
            or DataCategory.INSTALLED_APPS.value in categories
            or DataCategory.DEVICE_INFO.value in categories
        ):
            try:
                self.adb.forward_port(
                    device.serial, self.config.companion_port, self.config.companion_port
                )
                forwarded = True
                client = CompanionClient(port=self.config.companion_port)
                client.ping()
                companion_client = client
            except (AdbError, CompanionError) as exc:
                manifest.warnings.append(
                    f"Companion App bridge unavailable ({exc}). Using ADB/MTP fallback where possible."
                )

        staging_root = self.config.vault_root / ".staging"
        staging_root.mkdir(parents=True, exist_ok=True)
        staging_dir = Path(tempfile.mkdtemp(prefix=f"{backup_id}_", dir=str(staging_root)))
        try:
            for idx, cat in enumerate(categories):
                if pause_wait:
                    pause_wait()
                if cancel_check and cancel_check():
                    manifest.status = "failed"
                    manifest.warnings.append("Backup cancelled by user.")
                    break

                base_pct = 10 + int((idx / total_cats) * 75)
                emit(base_pct, f"Backing up category: {cat}...")

                if cat == DataCategory.DEVICE_INFO.value:
                    self._backup_device_info(device, manifest, key, companion_client)

                elif cat in companion_cats:
                    self._backup_companion_category(cat, manifest, key, companion_client)

                elif cat == DataCategory.MEDIA_PHOTOS_VIDEOS.value:
                    self._backup_media_or_docs(
                        device=device,
                        manifest=manifest,
                        key=key,
                        category=cat,
                        remote_dirs=["/sdcard/DCIM", "/sdcard/Pictures", "/sdcard/Movies"],
                        mtp_folders=["DCIM", "Pictures", "Movies"],
                        staging_dir=staging_dir / "media",
                        state=state,
                        deduplicate=deduplicate,
                        max_retries=max_retries,
                        emit=emit,
                        base_pct=base_pct,
                        cancel_check=cancel_check,
                        pause_wait=pause_wait,
                    )

                elif cat == DataCategory.DOCUMENTS_DOWNLOADS.value:
                    self._backup_media_or_docs(
                        device=device,
                        manifest=manifest,
                        key=key,
                        category=cat,
                        remote_dirs=["/sdcard/Documents", "/sdcard/Download"],
                        mtp_folders=["Documents", "Download"],
                        staging_dir=staging_dir / "docs",
                        state=state,
                        deduplicate=deduplicate,
                        max_retries=max_retries,
                        emit=emit,
                        base_pct=base_pct,
                        cancel_check=cancel_check,
                        pause_wait=pause_wait,
                    )

                elif cat == DataCategory.AUDIO_MUSIC.value:
                    self._backup_media_or_docs(
                        device=device,
                        manifest=manifest,
                        key=key,
                        category=cat,
                        remote_dirs=["/sdcard/Music", "/sdcard/Podcasts", "/sdcard/Recordings", "/sdcard/Audio"],
                        mtp_folders=["Music", "Podcasts", "Recordings", "Audio"],
                        staging_dir=staging_dir / "audio",
                        state=state,
                        deduplicate=deduplicate,
                        max_retries=max_retries,
                        emit=emit,
                        base_pct=base_pct,
                        cancel_check=cancel_check,
                        pause_wait=pause_wait,
                    )

                elif cat == DataCategory.WHATSAPP_MEDIA.value:
                    self._backup_media_or_docs(
                        device=device,
                        manifest=manifest,
                        key=key,
                        category=cat,
                        remote_dirs=[
                            "/sdcard/Android/media/com.whatsapp/WhatsApp/Media",
                            "/sdcard/WhatsApp/Media",
                        ],
                        mtp_folders=["WhatsApp"],
                        staging_dir=staging_dir / "whatsapp",
                        state=state,
                        deduplicate=deduplicate,
                        max_retries=max_retries,
                        emit=emit,
                        base_pct=base_pct,
                        cancel_check=cancel_check,
                        pause_wait=pause_wait,
                    )

                elif cat == DataCategory.INSTALLED_APPS.value:
                    self._backup_installed_apps(device, manifest, key, companion_client)

                elif cat == DataCategory.APP_APKS.value:
                    self._backup_apks(device, manifest, key, staging_dir / "apks")

                elif cat == DataCategory.SYSTEM_SETTINGS.value:
                    self._backup_system_settings(device, manifest, key)

            if state["incremental_skipped"]:
                manifest.warnings.append(
                    f"Incremental backup skipped {state['incremental_skipped']} unchanged file(s)."
                )
            if state["duplicates_skipped"]:
                manifest.warnings.append(
                    f"Duplicate detection skipped {state['duplicates_skipped']} duplicate file(s)."
                )

            emit(88, "Finalizing and signing backup manifest...")
            self.storage.finalize_manifest(manifest)

            verification: VerificationResult | None = None
            if auto_verify and manifest.status != "failed":
                emit(92, "Running cryptographic & SHA-256 verification...")
                verification = self.verifier.verify_backup(
                    backup_id=manifest.backup_id,
                    password=password,
                )

            emit(100, f"Backup {manifest.backup_id} finished ({manifest.status}).")
            return manifest, verification
        finally:
            shutil.rmtree(staging_dir, ignore_errors=True)
            if forwarded and device.adb_state == "device":
                self.adb.remove_forward(device.serial, self.config.companion_port)

    def _backup_device_info(
        self,
        device: DeviceInfo,
        manifest: BackupManifest,
        key: bytes | None,
        companion: CompanionClient | None,
    ) -> None:
        payload = {"adb_device": device.to_dict()}
        if companion:
            try:
                payload["companion_device"] = companion.extract_category("device_info").get("data", {})
            except CompanionError as exc:
                manifest.warnings.append(f"Companion device_info warning: {exc}")
        self.storage.store_bytes_item(
            manifest=manifest,
            relative_path="metadata/device_info.json",
            category=DataCategory.DEVICE_INFO.value,
            source_channel="adb+companion" if companion else "adb",
            data=json.dumps(payload, indent=2).encode("utf-8"),
            key=key,
        )

    def _backup_companion_category(
        self,
        category: str,
        manifest: BackupManifest,
        key: bytes | None,
        companion: CompanionClient | None,
    ) -> None:
        if companion is None:
            manifest.warnings.append(
                f"Skipped '{category}': Android Companion App is not connected or not authorized."
            )
            return
        try:
            resp = companion.extract_category(category)
            data_bytes = json.dumps(resp.get("data", []), indent=2).encode("utf-8")
            self.storage.store_bytes_item(
                manifest=manifest,
                relative_path=f"companion/{category}.json",
                category=category,
                source_channel="companion",
                data=data_bytes,
                key=key,
            )
        except CompanionError as exc:
            manifest.warnings.append(f"Failed '{category}' via Companion: {exc}")

    def _store_with_dedup_and_incremental(
        self,
        manifest: BackupManifest,
        src_path: Path,
        relative_path: str,
        category: str,
        source_channel: str,
        key: bytes | None,
        state: dict,
        deduplicate: bool,
    ) -> None:
        size = src_path.stat().st_size
        file_sha = sha256_file(src_path)

        prev_entry = state["prev_index"].get(relative_path)
        if prev_entry and prev_entry == (size, file_sha):
            state["incremental_skipped"] += 1
            state["bytes_done"] += size
            return

        if deduplicate and file_sha in state["seen_hashes"]:
            state["duplicates_skipped"] += 1
            state["bytes_done"] += size
            return

        state["seen_hashes"].add(file_sha)
        self.storage.store_file_item(
            manifest=manifest,
            src_path=src_path,
            relative_path=relative_path,
            category=category,
            source_channel=source_channel,
            key=key,
        )
        state["bytes_done"] += size

    def _backup_media_or_docs(
        self,
        device: DeviceInfo,
        manifest: BackupManifest,
        key: bytes | None,
        category: str,
        remote_dirs: list[str],
        mtp_folders: list[str],
        staging_dir: Path,
        state: dict,
        deduplicate: bool,
        max_retries: int,
        emit: Callable[[int, str, str], None],
        base_pct: int,
        cancel_check: Callable[[], bool] | None,
        pause_wait: Callable[[], None] | None,
    ) -> None:
        if device.adb_state == "device":
            remote_files = self.adb.list_remote_files(device.serial, remote_dirs, max_files=50000)
            if not remote_files:
                manifest.warnings.append(f"No files found in {', '.join(remote_dirs)} via ADB.")
                return
            state["total_files"] += len(remote_files)
            for idx, rpath in enumerate(remote_files, start=1):
                if pause_wait:
                    pause_wait()
                if cancel_check and cancel_check():
                    break
                state["file_index"] += 1
                rel = rpath.lstrip("/")
                local_tmp = staging_dir / rel
                pulled = False
                last_err = ""
                for attempt in range(max_retries + 1):
                    try:
                        self.adb.pull_file(device.serial, rpath, local_tmp)
                        pulled = True
                        break
                    except AdbError as exc:
                        last_err = str(exc)
                        if attempt < max_retries:
                            time.sleep(0.2)
                if pulled and local_tmp.exists():
                    state["total_bytes"] += local_tmp.stat().st_size
                    self._store_with_dedup_and_incremental(
                        manifest=manifest,
                        src_path=local_tmp,
                        relative_path=f"files/{rel}",
                        category=category,
                        source_channel="adb",
                        key=key,
                        state=state,
                        deduplicate=deduplicate,
                    )
                    emit(
                        base_pct + int((idx / max(len(remote_files), 1)) * 10),
                        f"Backed up {Path(rpath).name}",
                        rpath,
                    )
                else:
                    state["failed_files"].append(rpath)
                    manifest.warnings.append(
                        f"ADB pull failed for {rpath} after {max_retries + 1} attempts: {last_err}"
                    )
            return

        if device.mtp_available:
            mtp_devs = self.mtp.list_devices()
            target = next((d for d in mtp_devs if d.device_id == device.mtp_device_id), None)
            if target is None and mtp_devs:
                target = mtp_devs[0]
            if target:
                copied = self.mtp.copy_folder_from_mtp(target, mtp_folders, staging_dir)
                if not copied:
                    manifest.warnings.append(
                        f"No files copied for '{category}' via MTP. Unlock phone screen, ensure USB File Transfer (MTP) is active, or enable USB Debugging (ADB)."
                    )
                    return
                state["total_files"] += len(copied)
                for fpath in copied:
                    if pause_wait:
                        pause_wait()
                    if cancel_check and cancel_check():
                        break
                    state["file_index"] += 1
                    rel = fpath.relative_to(staging_dir).as_posix()
                    state["total_bytes"] += fpath.stat().st_size
                    self._store_with_dedup_and_incremental(
                        manifest=manifest,
                        src_path=fpath,
                        relative_path=f"mtp/{rel}",
                        category=category,
                        source_channel="mtp",
                        key=key,
                        state=state,
                        deduplicate=deduplicate,
                    )
                return

        manifest.warnings.append(
            f"Skipped '{category}': neither ADB nor MTP storage is accessible."
        )

    def _backup_installed_apps(
        self,
        device: DeviceInfo,
        manifest: BackupManifest,
        key: bytes | None,
        companion: CompanionClient | None,
    ) -> None:
        apps: list[dict[str, str]] = []
        source = "adb"
        if companion:
            try:
                resp = companion.extract_category("installed_apps")
                apps = resp.get("data", [])
                source = "companion"
            except CompanionError:
                pass
        if not apps and device.adb_state == "device":
            pkgs = self.adb.list_third_party_packages(device.serial)
            apps = [{"package": pkg, "apk_path": apk} for apk, pkg in pkgs]

        self.storage.store_bytes_item(
            manifest=manifest,
            relative_path="apps/installed_apps.json",
            category=DataCategory.INSTALLED_APPS.value,
            source_channel=source,
            data=json.dumps(apps, indent=2).encode("utf-8"),
            key=key,
        )

    def _backup_apks(
        self,
        device: DeviceInfo,
        manifest: BackupManifest,
        key: bytes | None,
        staging_dir: Path,
    ) -> None:
        if device.adb_state != "device":
            manifest.warnings.append("Skipped 'app_apks': ADB connection required to pull APKs.")
            return
        pkgs = self.adb.list_third_party_packages(device.serial)
        for apk_remote, pkg in pkgs[:100]:
            local_apk = staging_dir / f"{pkg}.apk"
            try:
                self.adb.pull_file(device.serial, apk_remote, local_apk)
                self.storage.store_file_item(
                    manifest=manifest,
                    src_path=local_apk,
                    relative_path=f"apks/{pkg}.apk",
                    category=DataCategory.APP_APKS.value,
                    source_channel="adb",
                    key=key,
                )
            except AdbError as exc:
                manifest.warnings.append(f"Failed to pull APK for {pkg}: {exc}")

    def _backup_system_settings(
        self,
        device: DeviceInfo,
        manifest: BackupManifest,
        key: bytes | None,
    ) -> None:
        if device.adb_state != "device":
            manifest.warnings.append("Skipped 'system_settings': ADB connection required.")
            return
        settings_dump = self.adb.get_system_settings_dump(device.serial)
        self.storage.store_bytes_item(
            manifest=manifest,
            relative_path="settings/system_settings.json",
            category=DataCategory.SYSTEM_SETTINGS.value,
            source_channel="adb",
            data=json.dumps(settings_dump, indent=2).encode("utf-8"),
            key=key,
        )
