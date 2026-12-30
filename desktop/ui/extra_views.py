"""Additional dedicated views: Device Information, Security Center, Settings, and Help & Support."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from desktop.core.config import AppConfig
from desktop.core.models import DeviceInfo
from desktop.core.storage import VaultStorage
from desktop.ui.theme import apply_card_shadow


class DeviceInfoView(QWidget):
    """Detailed hardware, OS, battery, storage, and Companion diagnostics for connected devices."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.devices: list[DeviceInfo] = []

        layout = QVBoxLayout(self)
        layout.setSpacing(14)

        title = QLabel("Device Information")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        sel_row = QHBoxLayout()
        sel_row.addWidget(QLabel("Select Connected Device:"))
        self.combo = QComboBox()
        self.combo.currentIndexChanged.connect(self._render_selected)
        sel_row.addWidget(self.combo, 1)
        layout.addLayout(sel_row)

        card = QFrame()
        card.setObjectName("Card")
        apply_card_shadow(card)
        cl = QVBoxLayout(card)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Property", "Value"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        cl.addWidget(self.table)
        layout.addWidget(card, 1)

    def set_devices(self, devices: list[DeviceInfo]) -> None:
        self.devices = devices
        self.combo.clear()
        for d in devices:
            self.combo.addItem(f"{d.display_name} [{d.serial}]", d)
        self._render_selected()

    def _render_selected(self) -> None:
        self.table.setRowCount(0)
        idx = self.combo.currentIndex()
        if idx < 0 or not self.devices:
            self._add_row("Status", "No USB Android device detected. Connect via USB and enable USB Debugging or MTP.")
            return
        d = self.devices[idx]
        total_gb = f"{d.storage_total_bytes / (1024**3):.2f} GB" if d.storage_total_bytes else "N/A"
        free_gb = f"{d.storage_free_bytes / (1024**3):.2f} GB" if d.storage_free_bytes else "N/A"
        rows = [
            ("Display Name", d.display_name),
            ("Serial Number (Masked)", d.masked_serial),
            ("Manufacturer", d.manufacturer),
            ("Model", d.model),
            ("Android Version", f"{d.android_version} (API / SDK {d.sdk_int})"),
            ("Device Supported", "Yes" if d.supported else "No (Requires Android 6.0+ / SDK 23+)"),
            ("Connection Status", d.connection_status),
            ("Authorization Status", d.authorization_status),
            ("USB Debugging", "Enabled" if d.usb_debugging_enabled else "Disabled"),
            ("MTP / WPD Available", "Yes" if d.mtp_available else "No"),
            ("Companion App Installed", "Yes" if d.companion_installed else "No"),
            ("Battery Level", f"{d.battery_level}%" if d.battery_level >= 0 else "N/A"),
            ("Internal Storage Total", total_gb),
            ("Internal Storage Free", free_gb),
            ("Last Seen (UTC)", d.last_seen),
        ]
        for k, v in rows:
            self._add_row(k, v)

    def _add_row(self, key: str, val: str) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(key))
        self.table.setItem(r, 1, QTableWidgetItem(val))


class SecurityCenterView(QWidget):
    """Displays encryption status indicators, key management posture, and SQLite audit trail."""

    def __init__(self, storage: VaultStorage, parent=None) -> None:
        super().__init__(parent)
        self.storage = storage

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("Security Center & Audit Trail")
        title.setObjectName("PageTitle")
        header.addWidget(title)
        header.addStretch()
        refresh_btn = QPushButton("Refresh Security Status")
        refresh_btn.setObjectName("SecondaryBtn")
        refresh_btn.clicked.connect(self.refresh)
        header.addWidget(refresh_btn)
        layout.addLayout(header)

        # Encryption Status Indicator + Posture Card
        posture = QFrame()
        posture.setObjectName("Card")
        apply_card_shadow(posture)
        pl = QVBoxLayout(posture)
        self.enc_indicator_lbl = QLabel("Encryption Status: Checking vaults...")
        self.enc_indicator_lbl.setObjectName("SectionTitle")
        pl.addWidget(self.enc_indicator_lbl)
        pl.addWidget(
            QLabel(
                "• Cipher & KDF: AES-256-GCM (4 MiB chunked) + PBKDF2-HMAC-SHA256 (310,000 iterations)\n"
                "• Integrity & Keys: SHA-256 manifest signing; raw passwords & AES keys are never stored in SQLite\n"
                "• Privacy Guarantee: 100% offline local operation — zero silent collection or external transmission"
            )
        )
        layout.addWidget(posture)

        consent_lbl = QLabel("Device Authorization & Consent Records")
        consent_lbl.setObjectName("SectionTitle")
        layout.addWidget(consent_lbl)
        self.consent_table = QTableWidget(0, 5)
        self.consent_table.setHorizontalHeaderLabels(
            ["Consent ID", "Device Serial", "Operator", "Encrypted", "Timestamp"]
        )
        self.consent_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.consent_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.consent_table, 1)

        ver_lbl = QLabel("Verification & Security Audit Trail")
        ver_lbl.setObjectName("SectionTitle")
        layout.addWidget(ver_lbl)
        self.ver_table = QTableWidget(0, 5)
        self.ver_table.setHorizontalHeaderLabels(
            ["Backup ID", "Verified At", "Passed", "Items", "Summary"]
        )
        self.ver_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.ver_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.ver_table, 1)

    def refresh(self) -> None:
        backups = self.storage.list_backups()
        enc_cnt = sum(1 for b in backups if b.get("encrypted"))
        total_cnt = len(backups)
        if total_cnt == 0:
            self.enc_indicator_lbl.setText("Encryption Status Indicator: Ready (No backup vaults yet)")
        elif enc_cnt == total_cnt:
            self.enc_indicator_lbl.setText(
                f"Encryption Status Indicator: PROTECTED ({enc_cnt}/{total_cnt} vaults AES-256-GCM encrypted)"
            )
        else:
            self.enc_indicator_lbl.setText(
                f"Encryption Status Indicator: MIXED ({enc_cnt}/{total_cnt} vaults encrypted)"
            )

        logs = self.storage.get_audit_logs()
        self.consent_table.setRowCount(0)
        for r, row in enumerate(logs["consent_logs"]):
            self.consent_table.insertRow(r)
            self.consent_table.setItem(r, 0, QTableWidgetItem(row["consent_id"]))
            self.consent_table.setItem(r, 1, QTableWidgetItem(row["device_serial"]))
            self.consent_table.setItem(r, 2, QTableWidgetItem(row["operator_name"]))
            self.consent_table.setItem(r, 3, QTableWidgetItem("Yes" if row["encrypted_storage"] else "No"))
            self.consent_table.setItem(r, 4, QTableWidgetItem(row["timestamp"][:19].replace("T", " ")))

        self.ver_table.setRowCount(0)
        for r, row in enumerate(logs["verification_logs"]):
            self.ver_table.insertRow(r)
            self.ver_table.setItem(r, 0, QTableWidgetItem(row["backup_id"]))
            self.ver_table.setItem(r, 1, QTableWidgetItem(row["verified_at"][:19].replace("T", " ")))
            self.ver_table.setItem(r, 2, QTableWidgetItem("PASSED" if row["passed"] else "FAILED"))
            self.ver_table.setItem(r, 3, QTableWidgetItem(f"{row['verified_items']}/{row['total_items']}"))
            self.ver_table.setItem(r, 4, QTableWidgetItem(row["summary"] or ""))


class SettingsView(QWidget):
    """Comprehensive application settings persisted in SQLite user_settings."""

    settings_saved = Signal()

    def __init__(self, config: AppConfig, toggle_theme_cb, parent=None) -> None:
        super().__init__(parent)
        self.config = config
        self.toggle_theme_cb = toggle_theme_cb

        from desktop.core.database import DatabaseManager

        self.db = DatabaseManager(self.config.db_path)

        outer = QVBoxLayout(self)
        outer.setSpacing(12)

        title = QLabel("Settings")
        title.setObjectName("PageTitle")
        outer.addWidget(title)

        from PySide6.QtWidgets import QCheckBox, QScrollArea

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setSpacing(12)

        # 1. Language & Theme
        ui_card = QFrame()
        ui_card.setObjectName("Card")
        apply_card_shadow(ui_card)
        ul = QVBoxLayout(ui_card)
        ul_t = QLabel("Appearance & Language")
        ul_t.setObjectName("SectionTitle")
        ul.addWidget(ul_t)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Language:"))
        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["English", "Urdu (اردو)", "Arabic (العربية)", "Spanish"])
        saved_lang = self.db.get_setting("language", "English")
        idx = self.lang_combo.findText(saved_lang)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        row1.addWidget(self.lang_combo)
        row1.addSpacing(20)
        row1.addWidget(QLabel("Theme:"))
        theme_btn = QPushButton("Toggle Dark / Light Theme")
        theme_btn.setObjectName("SecondaryBtn")
        theme_btn.clicked.connect(self.toggle_theme_cb)
        row1.addWidget(theme_btn)
        row1.addStretch()
        ul.addLayout(row1)
        layout.addWidget(ui_card)

        # 2. Backup Destination & ADB
        path_card = QFrame()
        path_card.setObjectName("Card")
        apply_card_shadow(path_card)
        pl = QVBoxLayout(path_card)
        pl_t = QLabel("Backup Destination & Platform Tools")
        pl_t.setObjectName("SectionTitle")
        pl.addWidget(pl_t)

        pl.addWidget(QLabel("Backup Destination Directory:"))
        v_row = QHBoxLayout()
        self.vault_edit = QLineEdit(self.db.get_setting("vault_root", str(self.config.vault_root)))
        v_browse = QPushButton("Browse...")
        v_browse.setObjectName("SecondaryBtn")
        v_browse.clicked.connect(lambda: self._browse_dir(self.vault_edit))
        v_row.addWidget(self.vault_edit, 1)
        v_row.addWidget(v_browse)
        pl.addLayout(v_row)

        pl.addWidget(QLabel("Reports Export Directory:"))
        r_row = QHBoxLayout()
        self.reports_edit = QLineEdit(self.db.get_setting("reports_root", str(self.config.reports_root)))
        r_browse = QPushButton("Browse...")
        r_browse.setObjectName("SecondaryBtn")
        r_browse.clicked.connect(lambda: self._browse_dir(self.reports_edit))
        r_row.addWidget(self.reports_edit, 1)
        r_row.addWidget(r_browse)
        pl.addLayout(r_row)

        pl.addWidget(QLabel("ADB Executable Path:"))
        self.adb_edit = QLineEdit(self.config.adb_path)
        pl.addWidget(self.adb_edit)

        port_row = QHBoxLayout()
        port_row.addWidget(QLabel("Android Companion TCP Port:"))
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1024, 65535)
        self.port_spin.setValue(self.config.companion_port)
        port_row.addWidget(self.port_spin)
        port_row.addStretch()
        pl.addLayout(port_row)
        layout.addWidget(path_card)

        # 3. Encryption, Automation, Filters, Deduplication & Notifications
        eng_card = QFrame()
        eng_card.setObjectName("Card")
        apply_card_shadow(eng_card)
        el = QVBoxLayout(eng_card)
        el_t = QLabel("Encryption, Automation, Filters & Notifications")
        el_t.setObjectName("SectionTitle")
        el.addWidget(el_t)

        self.default_enc_check = QCheckBox("Enable AES-256-GCM Encryption by default (PBKDF2 310,000 iterations)")
        self.default_enc_check.setChecked(self.db.get_setting("default_encrypted", "1") == "1")
        self.dedup_default_check = QCheckBox("Enable SHA-256 Duplicate Detection by default")
        self.dedup_default_check.setChecked(self.db.get_setting("default_dedup", "1") == "1")
        self.auto_connect_check = QCheckBox("Automatic backup after authorized USB connection")
        self.auto_connect_check.setChecked(self.db.get_setting("auto_backup_connect", "0") == "1")
        self.notify_check = QCheckBox("Show desktop notification on backup completion / error")
        self.notify_check.setChecked(self.db.get_setting("notifications_enabled", "1") == "1")

        el.addWidget(self.default_enc_check)
        el.addWidget(self.dedup_default_check)
        el.addWidget(self.auto_connect_check)
        el.addWidget(self.notify_check)

        el.addWidget(QLabel("Excluded File Extensions / Filters (comma-separated):"))
        self.filter_edit = QLineEdit(self.db.get_setting("file_filters_exclude", ".tmp, .cache, .nomedia"))
        el.addWidget(self.filter_edit)
        layout.addWidget(eng_card)

        # 4. Database Backup, Log Management & Updates
        maint_card = QFrame()
        maint_card.setObjectName("Card")
        apply_card_shadow(maint_card)
        ml = QVBoxLayout(maint_card)
        ml_t = QLabel("Database Backup, Log Management & Application Updates")
        ml_t.setObjectName("SectionTitle")
        ml.addWidget(ml_t)

        m_row = QHBoxLayout()
        self.db_backup_btn = QPushButton("Backup SQLite Database...")
        self.db_backup_btn.setObjectName("SecondaryBtn")
        self.db_backup_btn.clicked.connect(self._backup_database)

        self.clear_logs_btn = QPushButton("Prune Old Audit Logs (>90d)")
        self.clear_logs_btn.setObjectName("SecondaryBtn")
        self.clear_logs_btn.clicked.connect(self._prune_logs)

        self.update_btn = QPushButton("Check Application Updates")
        self.update_btn.setObjectName("SecondaryBtn")
        self.update_btn.clicked.connect(self._check_updates)

        m_row.addWidget(self.db_backup_btn)
        m_row.addWidget(self.clear_logs_btn)
        m_row.addWidget(self.update_btn)
        m_row.addStretch()
        ml.addLayout(m_row)
        layout.addWidget(maint_card)

        save_btn = QPushButton("Save All Settings")
        save_btn.clicked.connect(self._save)
        layout.addWidget(save_btn)
        layout.addStretch()

        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

    def _browse_dir(self, target: QLineEdit) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Directory", target.text())
        if d:
            target.setText(d)

    def _backup_database(self) -> None:
        import sqlite3

        out_path, _ = QFileDialog.getSaveFileName(
            self, "Backup SQLite Database", "mdb_pro_backup.sqlite3", "SQLite Database (*.sqlite3 *.db)"
        )
        if not out_path:
            return
        try:
            with sqlite3.connect(self.config.db_path) as src, sqlite3.connect(out_path) as dst:
                src.backup(dst)
            QMessageBox.information(self, "Database Backed Up", f"SQLite database backed up to:\n{out_path}")
        except Exception as exc:
            QMessageBox.critical(self, "Database Backup Failed", str(exc))

    def _prune_logs(self) -> None:
        from datetime import datetime, timedelta, timezone

        cutoff = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
        with self.db.transaction() as conn:
            cur = conn.execute("DELETE FROM audit_logs WHERE timestamp < ?", (cutoff,))
            deleted = cur.rowcount
        QMessageBox.information(self, "Log Management", f"Pruned {deleted} audit log(s) older than 90 days.")

    def _check_updates(self) -> None:
        from desktop.core.updater import UpdateChecker, is_newer_version

        checker = UpdateChecker()
        try:
            release = checker.fetch_latest_release()
        except Exception as exc:
            QMessageBox.information(
                self,
                "Application Updates",
                f"Current Version: v{self.config.app_version}\n"
                f"Could not reach GitHub Releases ({exc}).\n\n"
                "All existing backups and database records remain safe and untouched.",
            )
            return

        if not is_newer_version(release.version, self.config.app_version):
            QMessageBox.information(
                self,
                "Up to Date",
                f"Current Version: v{self.config.app_version}\n"
                f"Latest Released Version: {release.tag_name}\n\n"
                "You are running the latest version of Mobile Data Backup Pro.",
            )
            return

        ans = QMessageBox.question(
            self,
            "Update Available",
            f"Current Version: v{self.config.app_version}\n"
            f"Available Update: {release.tag_name} ({release.name})\n\n"
            "Do you want to download and SHA-256 verify the Windows installer?\n"
            "(Existing backups and SQLite database records will be preserved.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        target_dir = Path.home() / "Downloads"
        try:
            exe_path, sha = checker.download_and_verify(release, target_dir)
            QMessageBox.information(
                self,
                "Update Verified & Ready",
                f"Installer downloaded and SHA-256 verified:\n{exe_path}\n\n"
                f"SHA-256: {sha}\n\n"
                "Close Mobile Data Backup Pro and run the installer to upgrade safely.",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Update Download Failed", str(exc))

    def _save(self) -> None:
        self.config.vault_root = Path(self.vault_edit.text().strip())
        self.config.reports_root = Path(self.reports_edit.text().strip())
        self.config.adb_path = self.adb_edit.text().strip() or "adb"
        self.config.companion_port = self.port_spin.value()
        self.config.ensure_dirs()

        self.db.set_setting("language", self.lang_combo.currentText())
        self.db.set_setting("vault_root", str(self.config.vault_root))
        self.db.set_setting("reports_root", str(self.config.reports_root))
        self.db.set_setting("default_encrypted", "1" if self.default_enc_check.isChecked() else "0")
        self.db.set_setting("default_dedup", "1" if self.dedup_default_check.isChecked() else "0")
        self.db.set_setting("auto_backup_connect", "1" if self.auto_connect_check.isChecked() else "0")
        self.db.set_setting("notifications_enabled", "1" if self.notify_check.isChecked() else "0")
        self.db.set_setting("file_filters_exclude", self.filter_edit.text().strip())
        self.db.log_audit("SETTINGS_UPDATED", details={"language": self.lang_combo.currentText()})
        self.settings_saved.emit()
        QMessageBox.information(self, "Settings Saved", "All settings saved to SQLite.")


class HelpView(QWidget):
    """Built-in documentation, USB Debugging guide, and troubleshooting."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel("Help & Support")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        browser = QTextBrowser()
        browser.setHtml(
            """
            <h2>Mobile Data Backup Pro — User &amp; Technical Guide</h2>
            <h3>1. Connecting Your Android Smartphone via USB</h3>
            <ol>
              <li>On your Android device, open <b>Settings &rarr; About Phone</b> and tap <b>Build Number</b> 7 times to enable Developer Options.</li>
              <li>Open <b>Settings &rarr; Developer Options</b> and enable <b>USB Debugging</b>.</li>
              <li>Connect the USB data cable to your Windows PC and tap <b>Allow USB Debugging</b> on the phone prompt.</li>
              <li>For media-only access without ADB, set USB mode to <b>File Transfer (MTP)</b>.</li>
            </ol>
            <h3>2. Android Companion Application</h3>
            <p>Go to <b>Devices &amp; Companion</b> and click <b>Install &amp; Launch Companion APK</b>.
            On the phone, grant Contacts, Call Log, SMS, Calendar, or Storage Access Framework (SAF) folder permissions and toggle <b>Authorize USB Backup &amp; Restore</b>.</p>
            <h3>3. Security &amp; Verification</h3>
            <p>All encrypted vaults use <b>AES-256-GCM</b> with <b>PBKDF2-HMAC-SHA256</b> (310,000 iterations) and SHA-256 manifest signing.
            Use <b>Restore Center &rarr; Verify Integrity</b> or <b>Export Archive (.mdbp)</b> for portable cold storage.</p>
            """
        )
        layout.addWidget(browser, 1)
