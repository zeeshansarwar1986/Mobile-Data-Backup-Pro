"""Restore and cryptographic verification view."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from desktop.core.models import DeviceInfo
from desktop.core.restore_manager import RestoreManager
from desktop.core.storage import VaultStorage
from desktop.core.verifier import BackupVerifier


class RestoreView(QWidget):
    vaults_changed = Signal()

    def __init__(
        self,
        storage: VaultStorage,
        verifier: BackupVerifier,
        restore_manager: RestoreManager,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.storage = storage
        self.verifier = verifier
        self.restore_manager = restore_manager
        self.devices: list[DeviceInfo] = []

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel("Verify & Restore Backups")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        # Vaults table
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Backup ID", "Device", "Created", "Items", "Encrypted", "Status"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)

        # Controls card
        ctrl_card = QFrame()
        ctrl_card.setObjectName("Card")
        cl = QVBoxLayout(ctrl_card)

        dev_row = QHBoxLayout()
        dev_row.addWidget(QLabel("Target Device for Restore:"))
        self.device_combo = QComboBox()
        dev_row.addWidget(self.device_combo, 1)
        cl.addLayout(dev_row)

        btn_row = QHBoxLayout()
        self.verify_btn = QPushButton("Verify Integrity")
        self.export_btn = QPushButton("Decrypt & Export to Folder")
        self.export_btn.setObjectName("SecondaryBtn")
        self.restore_btn = QPushButton("Restore to Device")
        self.delete_btn = QPushButton("Delete Vault")
        self.delete_btn.setObjectName("DangerBtn")
        btn_row.addWidget(self.verify_btn)
        btn_row.addWidget(self.export_btn)
        btn_row.addWidget(self.restore_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.delete_btn)
        cl.addLayout(btn_row)
        layout.addWidget(ctrl_card)

        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(160)
        layout.addWidget(self.log_box)

        self.verify_btn.clicked.connect(self._on_verify)
        self.export_btn.clicked.connect(self._on_export)
        self.restore_btn.clicked.connect(self._on_restore)
        self.delete_btn.clicked.connect(self._on_delete)

    def set_devices(self, devices: list[DeviceInfo]) -> None:
        self.devices = devices
        self.device_combo.clear()
        for d in devices:
            self.device_combo.addItem(f"{d.display_name} [{d.serial}]", d)

    def refresh(self) -> None:
        backups = self.storage.list_backups()
        self.table.setRowCount(0)
        for row_idx, b in enumerate(backups):
            self.table.insertRow(row_idx)
            self.table.setItem(row_idx, 0, QTableWidgetItem(b["backup_id"]))
            self.table.setItem(row_idx, 1, QTableWidgetItem(b.get("device_name") or b["device_serial"]))
            self.table.setItem(row_idx, 2, QTableWidgetItem(b["created_at"][:19].replace("T", " ")))
            self.table.setItem(row_idx, 3, QTableWidgetItem(str(b.get("total_items", 0))))
            self.table.setItem(row_idx, 4, QTableWidgetItem("Yes" if b["encrypted"] else "No"))
            self.table.setItem(row_idx, 5, QTableWidgetItem(b["status"]))

    def _selected_backup(self) -> tuple[str, bool] | None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select Vault", "Select a backup vault from the table first.")
            return None
        backup_id = self.table.item(row, 0).text()
        encrypted = self.table.item(row, 4).text() == "Yes"
        return backup_id, encrypted

    def _prompt_password(self, encrypted: bool) -> str | None:
        if not encrypted:
            return None
        pw, ok = QInputDialog.getText(
            self, "Vault Password", "Enter password to unlock encrypted vault:", QLineEdit.EchoMode.Password
        )
        return pw if ok else ""

    def _on_verify(self) -> None:
        sel = self._selected_backup()
        if not sel:
            return
        backup_id, encrypted = sel
        pw = self._prompt_password(encrypted)
        if encrypted and pw == "":
            return
        try:
            res = self.verifier.verify_backup(backup_id, password=pw)
            self.log_box.appendPlainText(f"[VERIFY {backup_id}] {res.summary}")
            if res.passed:
                QMessageBox.information(self, "Verification Passed", res.summary)
            else:
                QMessageBox.warning(self, "Verification Failed", res.summary)
        except Exception as exc:
            QMessageBox.critical(self, "Verification Error", str(exc))

    def _on_export(self) -> None:
        sel = self._selected_backup()
        if not sel:
            return
        backup_id, encrypted = sel
        pw = self._prompt_password(encrypted)
        if encrypted and pw == "":
            return
        folder = QFileDialog.getExistingDirectory(self, "Select Export Destination Folder")
        if not folder:
            return
        try:
            res = self.restore_manager.export_decrypted(backup_id, Path(folder), password=pw)
            msg = f"Exported {res.restored_items}/{res.total_items} items to {folder}."
            self.log_box.appendPlainText(msg)
            QMessageBox.information(self, "Export Complete", msg)
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", str(exc))

    def _on_restore(self) -> None:
        sel = self._selected_backup()
        if not sel:
            return
        idx = self.device_combo.currentIndex()
        if idx < 0 or not self.devices:
            QMessageBox.warning(self, "No Device", "Connect an authorized Android device first.")
            return
        backup_id, encrypted = sel
        pw = self._prompt_password(encrypted)
        if encrypted and pw == "":
            return
        device = self.devices[idx]
        try:
            res = self.restore_manager.restore_to_device(backup_id, device, password=pw)
            msg = f"Restored {res.restored_items}/{res.total_items} items (Skipped: {res.skipped_items}, Failed: {len(res.failed_items)})."
            self.log_box.appendPlainText(msg)
            for w in res.warnings:
                self.log_box.appendPlainText(f"[WARN] {w}")
            QMessageBox.information(self, "Restore Complete", msg)
        except Exception as exc:
            QMessageBox.critical(self, "Restore Error", str(exc))

    def _on_delete(self) -> None:
        sel = self._selected_backup()
        if not sel:
            return
        backup_id, _ = sel
        ans = QMessageBox.question(
            self, "Confirm Delete", f"Permanently delete vault '{backup_id}'?"
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.storage.delete_backup(backup_id)
            self.refresh()
            self.vaults_changed.emit()
