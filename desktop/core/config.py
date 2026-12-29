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


@dataclass
class AppConfig:
    app_name: str = "Mobile Data Backup Pro"
    app_version: str = "1.0.0"
    companion_package: str = "com.mobiledatabackup.pro"
    companion_port: int = 29876
    adb_path: str = "adb"
    vault_root: Path = field(default_factory=lambda: get_app_data_dir() / "vaults")
    reports_root: Path = field(default_factory=lambda: get_app_data_dir() / "reports")
    db_path: Path = field(default_factory=lambda: get_app_data_dir() / "mdb_pro.sqlite3")
    companion_apk_path: Path = field(
        default_factory=lambda: Path(__file__).resolve().parents[2]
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
