"""Core data models for Mobile Data Backup Pro."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ConnectionMode(str, Enum):
    ADB = "adb"
    MTP = "mtp"
    COMPANION = "companion"
    UNKNOWN = "unknown"


class DataCategory(str, Enum):
    DEVICE_INFO = "device_info"
    CONTACTS = "contacts"
    CALL_LOGS = "call_logs"
    SMS_MESSAGES = "sms_messages"
    CALENDAR = "calendar"
    MEDIA_PHOTOS_VIDEOS = "media_photos_videos"
    DOCUMENTS_DOWNLOADS = "documents_downloads"
    AUDIO_MUSIC = "audio_music"
    WHATSAPP_MEDIA = "whatsapp_media"
    INSTALLED_APPS = "installed_apps"
    APP_APKS = "app_apks"
    SYSTEM_SETTINGS = "system_settings"


CATEGORY_LABELS: dict[DataCategory, str] = {
    DataCategory.DEVICE_INFO: "Device & System Metadata",
    DataCategory.CONTACTS: "Contacts (Companion API)",
    DataCategory.CALL_LOGS: "Call Logs (Companion API)",
    DataCategory.SMS_MESSAGES: "SMS / Text Messages (Companion API)",
    DataCategory.CALENDAR: "Calendar Events (Companion API)",
    DataCategory.MEDIA_PHOTOS_VIDEOS: "Photos & Videos (DCIM / Pictures / Movies)",
    DataCategory.DOCUMENTS_DOWNLOADS: "Documents & Downloads (ADB / MTP)",
    DataCategory.AUDIO_MUSIC: "Audio & Music (Music / Podcasts / Recordings)",
    DataCategory.WHATSAPP_MEDIA: "WhatsApp Media (Images / Video / Voice Notes)",
    DataCategory.INSTALLED_APPS: "Installed Applications Inventory",
    DataCategory.APP_APKS: "User Application APKs",
    DataCategory.SYSTEM_SETTINGS: "Authorized System & Global Settings",
}


@dataclass
class DeviceInfo:
    serial: str
    model: str = "Unknown Device"
    manufacturer: str = "Unknown"
    android_version: str = "Unknown"
    sdk_int: int = 0
    adb_state: str = "disconnected"  # device, unauthorized, offline, disconnected
    mtp_available: bool = False
    mtp_device_id: str = ""
    companion_installed: bool = False
    companion_connected: bool = False
    companion_version: str = ""
    battery_level: int = -1
    storage_free_bytes: int = 0
    storage_total_bytes: int = 0
    supported: bool = True
    last_seen: str = field(default_factory=utc_now_iso)

    @property
    def masked_serial(self) -> str:
        """Return a privacy-preserving masked serial for UI display."""
        s = self.serial or ""
        if len(s) <= 6:
            return "*" * len(s)
        return f"{s[:3]}{'*' * (len(s) - 6)}{s[-3:]}"

    @property
    def usb_debugging_enabled(self) -> bool:
        return self.adb_state in ("device", "unauthorized", "offline")

    @property
    def authorization_status(self) -> str:
        if self.adb_state == "device":
            return "Authorized"
        if self.adb_state == "unauthorized":
            return "Unauthorized (Accept RSA prompt on phone)"
        if self.adb_state == "offline":
            return "Offline (Reconnect USB cable)"
        if self.adb_state == "mtp_only":
            return "USB Debugging Disabled (MTP Only)"
        return "Disconnected"

    @property
    def connection_status(self) -> str:
        if self.adb_state == "device" and self.mtp_available:
            return "Connected (ADB + MTP)"
        if self.adb_state == "device":
            return "Connected (ADB)"
        if self.mtp_available:
            return "Connected (MTP Only)"
        if self.adb_state in ("unauthorized", "offline"):
            return f"USB Attached ({self.adb_state})"
        return "Disconnected"

    @property
    def display_name(self) -> str:
        if self.manufacturer != "Unknown" and self.model != "Unknown Device":
            return f"{self.manufacturer} {self.model}"
        return self.model or self.masked_serial

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ConsentRecord:
    consent_id: str
    device_serial: str
    operator_name: str
    categories: list[str]
    encrypted_storage: bool
    companion_confirmed: bool
    timestamp: str = field(default_factory=utc_now_iso)
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BackupItem:
    relative_path: str
    category: str
    source_channel: str  # adb, mtp, companion
    original_size: int
    stored_size: int
    sha256: str
    encrypted: bool
    nonce_b64: str = ""
    salt_b64: str = ""
    status: str = "ok"  # ok, skipped, error
    error_message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BackupManifest:
    backup_id: str
    device: dict[str, Any]
    consent: dict[str, Any]
    created_at: str
    completed_at: str = ""
    encrypted: bool = True
    kdf_algorithm: str = "PBKDF2-HMAC-SHA256"
    kdf_iterations: int = 310_000
    cipher: str = "AES-256-GCM"
    salt_b64: str = ""
    key_check_token_b64: str = ""
    categories: list[str] = field(default_factory=list)
    items: list[BackupItem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    total_original_bytes: int = 0
    total_stored_bytes: int = 0
    status: str = "in_progress"  # in_progress, completed, completed_with_warnings, failed
    manifest_sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


@dataclass
class VerificationResult:
    backup_id: str
    verified_at: str = field(default_factory=utc_now_iso)
    passed: bool = False
    total_items: int = 0
    verified_items: int = 0
    missing_items: list[str] = field(default_factory=list)
    corrupted_items: list[str] = field(default_factory=list)
    decryption_checked: bool = False
    manifest_integrity_ok: bool = False
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RestoreResult:
    backup_id: str
    device_serial: str
    started_at: str = field(default_factory=utc_now_iso)
    completed_at: str = ""
    total_items: int = 0
    restored_items: int = 0
    skipped_items: int = 0
    failed_items: list[dict[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    passed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
