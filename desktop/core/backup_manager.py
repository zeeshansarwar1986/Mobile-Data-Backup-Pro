"""Backup orchestration engine combining ADB, MTP, and Android Companion channels."""

from __future__ import annotations

import json
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .adb_engine import AdbEngine, AdbError
from .companion_client import CompanionClient, CompanionError
from .config import AppConfig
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


ProgressCallback = Callable[[int, str], None]  # (percent_0_to_100, status_message)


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

    def run_backup(
        self,
        device: DeviceInfo,
        consent: ConsentRecord,
        categories: list[str],
        password: str | None = None,
        auto_verify: bool = True,
        progress_cb: ProgressCallback | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> tuple[BackupManifest, VerificationResult | None]:
        def emit(pct: int, msg: str) -> None:
            if progress_cb:
                progress_cb(pct, msg)

        if not consent.categories:
            raise ValueError("Consent must authorize at least one data category.")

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

        # Save consent record as an immutable artifact inside the vault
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

        # Set up Companion bridge if needed and ADB device is connected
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

        staging_dir = Path(tempfile.mkdtemp(prefix="mdbp_stage_"))
        try:
            for idx, cat in enumerate(categories):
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
                    )

                elif cat == DataCategory.INSTALLED_APPS.value:
                    self._backup_installed_apps(device, manifest, key, companion_client)

                elif cat == DataCategory.APP_APKS.value:
                    self._backup_apks(device, manifest, key, staging_dir / "apks")

                elif cat == DataCategory.SYSTEM_SETTINGS.value:
                    self._backup_system_settings(device, manifest, key)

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

    def _backup_media_or_docs(
        self,
        device: DeviceInfo,
        manifest: BackupManifest,
        key: bytes | None,
        category: str,
        remote_dirs: list[str],
        mtp_folders: list[str],
        staging_dir: Path,
    ) -> None:
        if device.adb_state == "device":
            remote_files = self.adb.list_remote_files(device.serial, remote_dirs, max_files=2000)
            if not remote_files:
                manifest.warnings.append(f"No files found in {', '.join(remote_dirs)} via ADB.")
            for rpath in remote_files:
                rel = rpath.lstrip("/")
                local_tmp = staging_dir / rel
                try:
                    self.adb.pull_file(device.serial, rpath, local_tmp)
                    self.storage.store_file_item(
                        manifest=manifest,
                        src_path=local_tmp,
                        relative_path=f"files/{rel}",
                        category=category,
                        source_channel="adb",
                        key=key,
                    )
                except AdbError as exc:
                    manifest.warnings.append(f"ADB pull failed for {rpath}: {exc}")
            return

        if device.mtp_available:
            mtp_devs = self.mtp.list_devices()
            target = next((d for d in mtp_devs if d.device_id == device.mtp_device_id), None)
            if target is None and mtp_devs:
                target = mtp_devs[0]
            if target:
                copied = self.mtp.copy_folder_from_mtp(target, mtp_folders, staging_dir)
                for fpath in copied:
                    rel = fpath.relative_to(staging_dir).as_posix()
                    self.storage.store_file_item(
                        manifest=manifest,
                        src_path=fpath,
                        relative_path=f"mtp/{rel}",
                        category=category,
                        source_channel="mtp",
                        key=key,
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
