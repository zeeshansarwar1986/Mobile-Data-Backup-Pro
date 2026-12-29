"""Backup execution view with category selection, encryption, consent, and live progress."""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from desktop.core.backup_manager import BackupManager
from desktop.core.models import (
    CATEGORY_LABELS,
    BackupManifest,
    ConsentRecord,
    DataCategory,
    DeviceInfo,
    VerificationResult,
)
from desktop.ui.consent_dialog import ConsentDialog


class BackupWorker(QThread):
    progress = Signal(int, str)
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
    ) -> None:
        super().__init__()
        self.manager = manager
        self.device = device
        self.consent = consent
        self.categories = categories
        self.password = password
        self.auto_verify = auto_verify
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            manifest, verification = self.manager.run_backup(
                device=self.device,
                consent=self.consent,
                categories=self.categories,
                password=self.password,
                auto_verify=self.auto_verify,
                progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
                cancel_check=lambda: self._cancelled,
            )
            self.finished_ok.emit(manifest, verification)
        except Exception as exc:
            self.failed.emit(str(exc))


class BackupView(QWidget):
    backup_completed = Signal()

    def __init__(self, manager: BackupManager, parent=None) -> None:
        super().__init__(parent)
        self.manager = manager
        self.devices: list[DeviceInfo] = []
        self.worker: BackupWorker | None = None

        layout = QVBoxLayout(self)
        layout.setSpacing(14)

        self.page_title = QLabel("Create Authorized Backup")
        self.page_title.setObjectName("PageTitle")
        layout.addWidget(self.page_title)

        # Device selector card
        dev_card = QFrame()
        dev_card.setObjectName("Card")
        dev_l = QHBoxLayout(dev_card)
        dev_l.addWidget(QLabel("Target Device:"))
        self.device_combo = QComboBox()
        dev_l.addWidget(self.device_combo, 1)
        layout.addWidget(dev_card)

        # Categories + Encryption split
        mid_row = QHBoxLayout()
        mid_row.setSpacing(12)

        cat_card = QFrame()
        cat_card.setObjectName("Card")
        cat_l = QVBoxLayout(cat_card)
        cat_title = QLabel("Data Categories")
        cat_title.setObjectName("SectionTitle")
        cat_l.addWidget(cat_title)
        self.cat_checks: dict[str, QCheckBox] = {}
        for cat in DataCategory:
            cb = QCheckBox(CATEGORY_LABELS[cat])
            cb.setChecked(cat in (
                DataCategory.DEVICE_INFO,
                DataCategory.CONTACTS,
                DataCategory.MEDIA_PHOTOS_VIDEOS,
                DataCategory.DOCUMENTS_DOWNLOADS,
                DataCategory.INSTALLED_APPS,
            ))
            self.cat_checks[cat.value] = cb
            cat_l.addWidget(cb)
        cat_l.addStretch()
        mid_row.addWidget(cat_card, 1)

        sec_card = QFrame()
        sec_card.setObjectName("Card")
        sec_l = QVBoxLayout(sec_card)
        sec_title = QLabel("Vault Security & Verification")
        sec_title.setObjectName("SectionTitle")
        sec_l.addWidget(sec_title)

        self.encrypt_check = QCheckBox("Encrypt Backup Vault (AES-256-GCM)")
        self.encrypt_check.setChecked(True)
        sec_l.addWidget(self.encrypt_check)

        sec_l.addWidget(QLabel("Vault Password:"))
        self.pass_input = QLineEdit()
        self.pass_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.pass_input.setPlaceholderText("Enter strong encryption password...")
        sec_l.addWidget(self.pass_input)

        sec_l.addWidget(QLabel("Confirm Password:"))
        self.pass_confirm = QLineEdit()
        self.pass_confirm.setEchoMode(QLineEdit.EchoMode.Password)
        self.pass_confirm.setPlaceholderText("Re-enter password...")
        sec_l.addWidget(self.pass_confirm)

        self.auto_verify_check = QCheckBox("Run SHA-256 & AES-GCM verification after backup")
        self.auto_verify_check.setChecked(True)
        sec_l.addWidget(self.auto_verify_check)
        sec_l.addStretch()

        self.encrypt_check.toggled.connect(self._toggle_pw_fields)
        mid_row.addWidget(sec_card, 1)
        layout.addLayout(mid_row)

        # Action bar + progress
        act_row = QHBoxLayout()
        self.start_btn = QPushButton("Authorize & Start Backup")
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("DangerBtn")
        self.cancel_btn.setEnabled(False)
        act_row.addWidget(self.start_btn)
        act_row.addWidget(self.cancel_btn)
        act_row.addStretch()
        layout.addLayout(act_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setPlaceholderText("Backup execution log will appear here...")
        layout.addWidget(self.log_box, 1)

        self.start_btn.clicked.connect(self._on_start)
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
                f"{d.display_name} [{d.serial}] (ADB: {d.adb_state})", d
            )

    def _on_start(self) -> None:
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
                QMessageBox.warning(self, "Weak Password", "Enter a password of at least 6 characters.")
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
        self.start_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)

        self.worker = BackupWorker(
            manager=self.manager,
            device=device,
            consent=consent,
            categories=selected,
            password=password,
            auto_verify=self.auto_verify_check.isChecked(),
        )
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_finished)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_cancel(self) -> None:
        if self.worker:
            self.worker.cancel()
            self.log_box.appendPlainText("[!] Cancellation requested...")

    def _on_progress(self, pct: int, msg: str) -> None:
        self.progress_bar.setValue(pct)
        self.log_box.appendPlainText(f"[{pct}%] {msg}")

    def _on_finished(self, manifest: BackupManifest, verification: VerificationResult | None) -> None:
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.log_box.appendPlainText(
            f"\n=== Backup Complete: {manifest.backup_id} ({manifest.status}) ==="
        )
        self.log_box.appendPlainText(f"Items backed up: {len(manifest.items)}")
        for w in manifest.warnings:
            self.log_box.appendPlainText(f"[WARN] {w}")
        if verification:
            self.log_box.appendPlainText(f"[VERIFY] {verification.summary}")
        self.backup_completed.emit()

    def _on_failed(self, err: str) -> None:
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.log_box.appendPlainText(f"[ERROR] {err}")
        QMessageBox.critical(self, "Backup Failed", err)
