"""First-run setup wizard for Mobile Data Backup Pro."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWizard,
    QWizardPage,
)

from desktop.core.adb_engine import AdbEngine
from desktop.core.config import AppConfig
from desktop.core.database import DatabaseManager


class FirstRunWizard(QWizard):
    """Guides new users through backup folder, ADB Platform Tools, and encryption defaults."""

    def __init__(self, config: AppConfig, db: DatabaseManager, parent=None) -> None:
        super().__init__(parent)
        self.config = config
        self.db = db
        self.setWindowTitle("Welcome to Mobile Data Backup Pro — First-Run Setup")
        self.setMinimumSize(620, 420)

        # Page 1: Welcome
        p1 = QWizardPage()
        p1.setTitle("Welcome to Mobile Data Backup Pro")
        p1.setSubTitle("Secure, authorized USB backup and restore for Android devices.")
        l1 = QVBoxLayout(p1)
        l1.addWidget(
            QLabel(
                "This quick setup wizard will help you:\n\n"
                "  1. Choose your default encrypted backup vault folder\n"
                "  2. Verify ADB Platform Tools availability\n"
                "  3. Configure default AES-256-GCM security preferences\n\n"
                "All data stays 100% local on your computer."
            )
        )
        self.addPage(p1)

        # Page 2: Destination & ADB
        p2 = QWizardPage()
        p2.setTitle("Storage & ADB Platform Tools")
        p2.setSubTitle("Confirm your backup directory and USB bridge tools.")
        l2 = QVBoxLayout(p2)
        l2.addWidget(QLabel("Backup Destination Folder:"))
        row = QHBoxLayout()
        self.dir_edit = QLineEdit(str(self.config.vault_root))
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse)
        row.addWidget(self.dir_edit, 1)
        row.addWidget(browse)
        l2.addLayout(row)

        adb_ok = AdbEngine(self.config.adb_path).is_available()
        adb_msg = (
            f"ADB Platform Tools: READY ({self.config.adb_path})"
            if adb_ok
            else "ADB Platform Tools: Not detected on PATH (MTP mode still available; install Platform Tools or set path in Settings)."
        )
        l2.addSpacing(12)
        l2.addWidget(QLabel(adb_msg))
        self.addPage(p2)

        # Page 3: Security Defaults
        p3 = QWizardPage()
        p3.setTitle("Security & Privacy Preferences")
        p3.setSubTitle("Configure default encryption and deduplication.")
        l3 = QVBoxLayout(p3)
        self.enc_check = QCheckBox("Enable AES-256-GCM encryption by default (Recommended)")
        self.enc_check.setChecked(True)
        self.dedup_check = QCheckBox("Enable SHA-256 duplicate detection by default")
        self.dedup_check.setChecked(True)
        l3.addWidget(self.enc_check)
        l3.addWidget(self.dedup_check)
        self.addPage(p3)

        self.accepted.connect(self._save_wizard)

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Backup Folder", self.dir_edit.text())
        if d:
            self.dir_edit.setText(d)

    def _save_wizard(self) -> None:
        self.config.vault_root = Path(self.dir_edit.text().strip())
        self.config.ensure_dirs()
        self.db.set_setting("vault_root", str(self.config.vault_root))
        self.db.set_setting("default_encrypted", "1" if self.enc_check.isChecked() else "0")
        self.db.set_setting("default_dedup", "1" if self.dedup_check.isChecked() else "0")
        self.db.set_setting("first_run_completed", "1")
