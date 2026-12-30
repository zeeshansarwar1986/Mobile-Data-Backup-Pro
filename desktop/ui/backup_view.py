"""Backup execution view with incremental/dedup options, pause/resume/cancel, and live telemetry."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from desktop.core.backup_manager import BackupManager, BackupProgress
from desktop.core.models import (
    CATEGORY_LABELS,
    BackupManifest,
    ConsentRecord,
    DataCategory,
    DeviceInfo,
    VerificationResult,
)
from desktop.ui.consent_dialog import ConsentDialog
from desktop.ui.theme import apply_card_shadow


class BackupWorker(QThread):
    progress = Signal(object)  # BackupProgress
    finished_ok = Signal(object, object)
    failed = Signal(str)

    def __init__(
        self,
        manager: BackupManager,
        device: DeviceInfo,
        consent: ConsentRecord,
        categories: list[str],
        password: str | None,
        auto_verify: bool,
        incremental: bool,
        deduplicate: bool,
    ) -> None:
        super().__init__()
        self.manager = manager
        self.device = device
        self.consent = consent
        self.categories = categories
        self.password = password
        self.auto_verify = auto_verify
        self.incremental = incremental
        self.deduplicate = deduplicate
        self._cancelled = False
        self._pause_event = threading.Event()
        self._pause_event.set()  # Not paused initially

    def pause(self) -> None:
        self._pause_event.clear()

    def resume(self) -> None:
        self._pause_event.set()

    def cancel(self) -> None:
        self._cancelled = True
        self._pause_event.set()

    def _wait_if_paused(self) -> None:
        while not self._pause_event.is_set() and not self._cancelled:
            self._pause_event.wait(0.2)

    def run(self) -> None:
        try:
            manifest, verification = self.manager.run_backup(
                device=self.device,
                consent=self.consent,
                categories=self.categories,
                password=self.password,
                auto_verify=self.auto_verify,
                incremental=self.incremental,
                deduplicate=self.deduplicate,
                progress_cb=lambda prog: self.progress.emit(prog),
                cancel_check=lambda: self._cancelled,
                pause_wait=self._wait_if_paused,
            )
            self.finished_ok.emit(manifest, verification)
        except Exception as exc:
            self.failed.emit(str(exc))


class BackupView(QWidget):
    backup_completed = Signal(str)  # emits backup_id

    def __init__(self, manager: BackupManager, parent=None) -> None:
        super().__init__(parent)
        self.manager = manager
        self.devices: list[DeviceInfo] = []
        self.worker: BackupWorker | None = None
        self._is_paused = False

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        self.page_title = QLabel("Create Authorized Backup")
        self.page_title.setObjectName("PageTitle")
        layout.addWidget(self.page_title)

        # Device & Destination selector card
        dev_card = QFrame()
        dev_card.setObjectName("Card")
        apply_card_shadow(dev_card)
        dev_outer = QVBoxLayout(dev_card)
        dev_l = QHBoxLayout()
        dev_l.addWidget(QLabel("Target Device:"))
        self.device_combo = QComboBox()
        dev_l.addWidget(self.device_combo, 1)
        dev_outer.addLayout(dev_l)

        dest_l = QHBoxLayout()
        dest_l.addWidget(QLabel("Save Backup To:"))
        self.dest_edit = QLineEdit(str(self.manager.config.vault_root))
        self.dest_edit.setMinimumHeight(30)
        dest_browse = QPushButton("Browse Drive / Folder...")
        dest_browse.setObjectName("SecondaryBtn")
        dest_browse.clicked.connect(self._browse_dest)
        dest_l.addWidget(self.dest_edit, 1)
        dest_l.addWidget(dest_browse)
        dev_outer.addLayout(dest_l)
        layout.addWidget(dev_card)

        from PySide6.QtWidgets import QScrollArea

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll_body = QWidget()
        mid_row = QHBoxLayout(scroll_body)
        mid_row.setContentsMargins(0, 0, 0, 0)
        mid_row.setSpacing(12)

        cat_card = QFrame()
        cat_card.setObjectName("Card")
        apply_card_shadow(cat_card)
        cat_l = QVBoxLayout(cat_card)
        cat_title = QLabel("Data Categories")
        cat_title.setObjectName("SectionTitle")
        cat_l.addWidget(cat_title)
        self.cat_checks: dict[str, QCheckBox] = {}
        for cat in DataCategory:
            cb = QCheckBox(CATEGORY_LABELS[cat])
            cb.setChecked(
                cat
                in (
                    DataCategory.DEVICE_INFO,
                    DataCategory.CONTACTS,
                    DataCategory.MEDIA_PHOTOS_VIDEOS,
                    DataCategory.DOCUMENTS_DOWNLOADS,
                    DataCategory.INSTALLED_APPS,
                )
            )
            self.cat_checks[cat.value] = cb
            cat_l.addWidget(cb)
        cat_l.addStretch()
        mid_row.addWidget(cat_card, 1)

        sec_card = QFrame()
        sec_card.setObjectName("Card")
        apply_card_shadow(sec_card)
        sec_l = QVBoxLayout(sec_card)
        sec_title = QLabel("Engine, Encryption & Automation")
        sec_title.setObjectName("SectionTitle")
        sec_l.addWidget(sec_title)

        db = self.manager.storage.db
        self.incremental_check = QCheckBox("Incremental Backup (skip unchanged files)")
        self.incremental_check.setChecked(True)
        self.dedup_check = QCheckBox("Duplicate Detection (SHA-256 deduplication)")
        self.dedup_check.setChecked(db.get_setting("default_dedup", "1") == "1")
        self.auto_connect_check = QCheckBox("Auto-backup when authorized device connects")
        self.auto_connect_check.setChecked(db.get_setting("auto_backup_connect", "0") == "1")
        self.scheduled_check = QCheckBox("Enable Scheduled Backup (hours):")
        sched_row = QHBoxLayout()
        sched_row.addWidget(self.scheduled_check)
        self.sched_hours = QSpinBox()
        self.sched_hours.setRange(1, 168)
        self.sched_hours.setValue(24)
        sched_row.addWidget(self.sched_hours)
        sched_row.addStretch()

        sec_l.addWidget(self.incremental_check)
        sec_l.addWidget(self.dedup_check)
        sec_l.addWidget(self.auto_connect_check)
        sec_l.addLayout(sched_row)

        self.encrypt_check = QCheckBox(
            "Encrypt Backup Vault (AES-256-GCM) — uncheck for Direct Plain File Copy"
        )
        self.encrypt_check.setChecked(db.get_setting("default_encrypted", "1") == "1")
        sec_l.addWidget(self.encrypt_check)

        sec_l.addWidget(QLabel("Vault Password:"))
        self.pass_input = QLineEdit()
        self.pass_input.setMinimumHeight(30)
        self.pass_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.pass_input.setPlaceholderText("Enter strong encryption password...")
        sec_l.addWidget(self.pass_input)

        sec_l.addWidget(QLabel("Confirm Password:"))
        self.pass_confirm = QLineEdit()
        self.pass_confirm.setMinimumHeight(30)
        self.pass_confirm.setEchoMode(QLineEdit.EchoMode.Password)
        self.pass_confirm.setPlaceholderText("Re-enter password...")
        sec_l.addWidget(self.pass_confirm)

        self.auto_verify_check = QCheckBox("Verify SHA-256 & AES-GCM integrity after backup")
        self.auto_verify_check.setChecked(True)
        sec_l.addWidget(self.auto_verify_check)
        sec_l.addStretch()

        self.encrypt_check.toggled.connect(self._toggle_pw_fields)
        mid_row.addWidget(sec_card, 1)
        scroll.setWidget(scroll_body)
        layout.addWidget(scroll, 2)

        # Action bar
        act_row = QHBoxLayout()
        self.start_btn = QPushButton("Authorize & Start Backup")
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.setObjectName("SecondaryBtn")
        self.pause_btn.setEnabled(False)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("DangerBtn")
        self.cancel_btn.setEnabled(False)
        act_row.addWidget(self.start_btn)
        act_row.addWidget(self.pause_btn)
        act_row.addWidget(self.cancel_btn)
        act_row.addStretch()
        layout.addLayout(act_row)

        # Real-time Telemetry + Progress
        self.telemetry_lbl = QLabel("Ready • Speed: -- MB/s | ETA: -- | Files: 0/0")
        self.telemetry_lbl.setObjectName("MutedLabel")
        layout.addWidget(self.telemetry_lbl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setPlaceholderText("Backup execution log will appear here...")
        layout.addWidget(self.log_box, 1)

        self.start_btn.clicked.connect(self._on_start)
        self.pause_btn.clicked.connect(self._on_pause_resume)
        self.cancel_btn.clicked.connect(self._on_cancel)

    def apply_preset(self, title: str, categories: list[str] | None) -> None:
        self.page_title.setText(title)
        if categories is None:
            return
        cat_set = set(categories)
        for key, cb in self.cat_checks.items():
            cb.setChecked(key in cat_set)

    def _toggle_pw_fields(self, checked: bool) -> None:
        self.pass_input.setEnabled(checked)
        self.pass_confirm.setEnabled(checked)

    def set_devices(self, devices: list[DeviceInfo]) -> None:
        self.devices = devices
        self.device_combo.clear()
        for d in devices:
            self.device_combo.addItem(
                f"{d.display_name} [{d.masked_serial}] ({d.connection_status})", d
            )

    def _browse_dest(self) -> None:
        d = QFileDialog.getExistingDirectory(
            self, "Select Backup Destination Drive / Folder", self.dest_edit.text()
        )
        if d:
            self.dest_edit.setText(d)
            self._apply_destination_dir(d)

    def _apply_destination_dir(self, path_str: str) -> None:
        p = Path(path_str.strip())
        if str(p):
            self.manager.config.vault_root = p
            self.manager.config.reports_root = p / "Reports"
            self.manager.config.ensure_dirs()
            self.manager.storage.db.set_setting("vault_root", str(p))

    def sync_config(self) -> None:
        self.dest_edit.setText(str(self.manager.config.vault_root))

    def _on_start(self) -> None:
        if self.dest_edit.text().strip():
            self._apply_destination_dir(self.dest_edit.text())

        idx = self.device_combo.currentIndex()
        if idx < 0 or not self.devices:
            QMessageBox.warning(self, "No Device", "Connect an authorized Android device via USB first.")
            return
        device = self.devices[idx]
        selected = [k for k, cb in self.cat_checks.items() if cb.isChecked()]
        if not selected:
            QMessageBox.warning(self, "No Categories", "Select at least one data category to back up.")
            return

        encrypted = self.encrypt_check.isChecked()
        password: str | None = None
        if encrypted:
            pw1 = self.pass_input.text()
            pw2 = self.pass_confirm.text()
            if len(pw1) < 6:
                QMessageBox.warning(
                    self,
                    "Vault Password Required",
                    "Encrypt Backup Vault (AES-256-GCM) is enabled.\n\n"
                    "Enter a password of at least 6 characters in 'Vault Password' and 'Confirm Password',\n"
                    "or uncheck 'Encrypt Backup Vault' for an unencrypted backup.",
                )
                return
            if pw1 != pw2:
                QMessageBox.warning(self, "Mismatch", "Passwords do not match.")
                return
            password = pw1

        dlg = ConsentDialog(device=device, categories=selected, encrypted=encrypted, parent=self)
        if dlg.exec() != ConsentDialog.DialogCode.Accepted:
            return
        consent = dlg.build_consent_record()

        self.log_box.clear()
        self.progress_bar.setValue(0)
        self._is_paused = False
        self.pause_btn.setText("Pause")
        self.start_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)
        self.cancel_btn.setEnabled(True)

        self.worker = BackupWorker(
            manager=self.manager,
            device=device,
            consent=consent,
            categories=selected,
            password=password,
            auto_verify=self.auto_verify_check.isChecked(),
            incremental=self.incremental_check.isChecked(),
            deduplicate=self.dedup_check.isChecked(),
        )
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_finished)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_pause_resume(self) -> None:
        if not self.worker:
            return
        if not self._is_paused:
            self.worker.pause()
            self._is_paused = True
            self.pause_btn.setText("Resume")
            self.log_box.appendPlainText("[PAUSE] Backup paused by user.")
        else:
            self.worker.resume()
            self._is_paused = False
            self.pause_btn.setText("Pause")
            self.log_box.appendPlainText("[RESUME] Backup resumed.")

    def _on_cancel(self) -> None:
        if self.worker:
            self.worker.cancel()
            self.log_box.appendPlainText("[!] Cancellation requested...")

    def _on_progress(self, prog: BackupProgress) -> None:
        self.progress_bar.setValue(prog.percent)
        speed_mb = prog.speed_bps / (1024 * 1024)
        eta_str = f"{int(prog.eta_seconds)}s" if prog.eta_seconds > 0 else "--"
        self.telemetry_lbl.setText(
            f"Speed: {speed_mb:.2f} MB/s | ETA: {eta_str} | "
            f"Files: {prog.file_index}/{prog.total_files} | "
            f"Skipped (Inc/Dup): {prog.incremental_skipped}/{prog.duplicates_skipped}"
        )
        self.log_box.appendPlainText(f"[{prog.percent}%] {prog.message}")

    def _on_finished(self, manifest: BackupManifest, verification: VerificationResult | None) -> None:
        self.start_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self.log_box.appendPlainText(
            f"\n=== Backup Complete: {manifest.backup_id} ({manifest.status}) ==="
        )
        self.log_box.appendPlainText(f"Items backed up: {len(manifest.items)}")
        for w in manifest.warnings:
            self.log_box.appendPlainText(f"[WARN] {w}")
        if verification:
            self.log_box.appendPlainText(f"[VERIFY] {verification.summary}")
        self.backup_completed.emit(manifest.backup_id)

    def _on_failed(self, err: str) -> None:
        from desktop.core.errors import format_user_error

        self.start_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        title, msg = format_user_error(RuntimeError(err))
        self.log_box.appendPlainText(f"[ERROR] {title}: {msg}")
        QMessageBox.critical(self, title, msg)
