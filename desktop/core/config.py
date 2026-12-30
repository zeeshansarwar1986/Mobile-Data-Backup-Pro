"""Application configuration and path management for Mobile Data Backup Pro."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path


def get_app_data_dir() -> Path:
    """Return platform-appropriate persistent application data directory."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    path = base / "MobileDataBackupPro"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _bundle_root() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parents[2]


def resolve_adb_path() -> str:
    """Locate ADB Platform Tools executable (bundled, PATH, or standard Android SDK location)."""
    import shutil

    exe_name = "adb.exe" if sys.platform == "win32" else "adb"
    bundled = _bundle_root() / "platform-tools" / exe_name
    if bundled.exists():
        return str(bundled)
    on_path = shutil.which(exe_name)
    if on_path:
        return on_path
    if sys.platform == "win32":
        local_sdk = (
            Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
            / "Android"
            / "Sdk"
            / "platform-tools"
            / "adb.exe"
        )
        if local_sdk.exists():
            return str(local_sdk)
    return exe_name


def get_default_backup_root() -> Path:
    """Return default Documents/MobileDataBackupPro backup directory."""
    docs = Path.home() / "Documents" / "MobileDataBackupPro"
    return docs


@dataclass
class AppConfig:
    app_name: str = "Mobile Data Backup Pro"
    app_version: str = "1.0.2"
    companion_package: str = "com.mobiledatabackup.pro"
    companion_port: int = 29876
    adb_path: str = field(default_factory=resolve_adb_path)
    vault_root: Path = field(default_factory=get_default_backup_root)
    reports_root: Path = field(default_factory=lambda: get_default_backup_root() / "Reports")
    db_path: Path = field(default_factory=lambda: get_app_data_dir() / "mdb_pro.sqlite3")
    companion_apk_path: Path = field(
        default_factory=lambda: _bundle_root()
        / "android_companion"
        / "app"
        / "build"
        / "outputs"
        / "apk"
        / "debug"
        / "app-debug.apk"
    )

    def ensure_dirs(self) -> None:
        self.vault_root.mkdir(parents=True, exist_ok=True)
        self.reports_root.mkdir(parents=True, exist_ok=True)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
