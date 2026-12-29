"""Restore and cryptographic verification view with QThread background workers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QThread, Signal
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
    QProgressBar,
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


class RestoreTaskWorker(QThread):
    progress = Signal(int, str)
    finished_ok = Signal(str, object)
    failed = Signal(str)

    def __init__(self, task_name: str, fn: Callable[[], Any]) -> None:
        super().__init__()
        self.task_name = task_name
        self.fn = fn

    def run(self) -> None:
        try:
            res = self.fn()
            self.finished_ok.emit(self.task_name, res)
        except Exception as exc:
            self.failed.emit(str(exc))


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
        self.worker: RestoreTaskWorker | None = None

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
        self.archive_export_btn = QPushButton("Export Archive (.mdbp)")
        self.archive_export_btn.setObjectName("SecondaryBtn")
        self.archive_import_btn = QPushButton("Import Archive")
        self.archive_import_btn.setObjectName("SecondaryBtn")
        self.restore_btn = QPushButton("Restore to Device")
        self.delete_btn = QPushButton("Delete Vault")
        self.delete_btn.setObjectName("DangerBtn")
        btn_row.addWidget(self.verify_btn)
        btn_row.addWidget(self.export_btn)
        btn_row.addWidget(self.archive_export_btn)
        btn_row.addWidget(self.archive_import_btn)
        btn_row.addWidget(self.restore_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.delete_btn)
        cl.addLayout(btn_row)
        layout.addWidget(ctrl_card)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(150)
        layout.addWidget(self.log_box)

        self.verify_btn.clicked.connect(self._on_verify)
        self.export_btn.clicked.connect(self._on_export)
        self.archive_export_btn.clicked.connect(self._on_export_archive)
        self.archive_import_btn.clicked.connect(self._on_import_archive)
        self.restore_btn.clicked.connect(self._on_restore)
        self.delete_btn.clicked.connect(self._on_delete)

    def _set_busy(self, busy: bool) -> None:
        for btn in (
            self.verify_btn,
            self.export_btn,
            self.archive_export_btn,
            self.archive_import_btn,
            self.restore_btn,
            self.delete_btn,
        ):
            btn.setEnabled(not busy)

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

    def _launch_worker(self, task_name: str, fn: Callable[[], Any]) -> None:
        self._set_busy(True)
        self.progress_bar.setValue(0)
        self.worker = RestoreTaskWorker(task_name, fn)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_task_finished)
        self.worker.failed.connect(self._on_task_failed)
        self.worker.start()

    def _on_progress(self, pct: int, msg: str) -> None:
        self.progress_bar.setValue(pct)
        self.log_box.appendPlainText(f"[{pct}%] {msg}")

    def _on_task_finished(self, task_name: str, res: Any) -> None:
        self._set_busy(False)
        self.progress_bar.setValue(100)
        if task_name == "verify":
            self.log_box.appendPlainText(f"[VERIFY] {res.summary}")
            if res.passed:
                QMessageBox.information(self, "Verification Passed", res.summary)
            else:
                QMessageBox.warning(self, "Verification Failed", res.summary)
        elif task_name == "export":
            msg = f"Exported {res.restored_items}/{res.total_items} items."
            self.log_box.appendPlainText(f"[EXPORT] {msg}")
            QMessageBox.information(self, "Export Complete", msg)
        elif task_name == "archive_export":
            msg = f"Portable encrypted archive saved to:\n{res}"
            self.log_box.appendPlainText(f"[ARCHIVE] {msg}")
            QMessageBox.information(self, "Archive Exported", msg)
        elif task_name == "restore":
            msg = (
                f"Restored {res.restored_items}/{res.total_items} items "
                f"(Skipped: {res.skipped_items}, Failed: {len(res.failed_items)})."
            )
            self.log_box.appendPlainText(f"[RESTORE] {msg}")
            for w in res.warnings:
                self.log_box.appendPlainText(f"[WARN] {w}")
            QMessageBox.information(self, "Restore Complete", msg)

    def _on_task_failed(self, err: str) -> None:
        self._set_busy(False)
        self.log_box.appendPlainText(f"[ERROR] {err}")
        QMessageBox.critical(self, "Operation Failed", err)

    def _on_verify(self) -> None:
        sel = self._selected_backup()
        if not sel:
            return
        backup_id, encrypted = sel
        pw = self._prompt_password(encrypted)
        if encrypted and pw == "":
            return

        def run():
            return self.verifier.verify_backup(
                backup_id,
                password=pw,
                progress_cb=lambda idx, total, path: self.worker.progress.emit(
                    int((idx / max(total, 1)) * 100), f"Verifying {path}..."
                )
                if self.worker
                else None,
            )

        self._launch_worker("verify", run)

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

        def run():
            return self.restore_manager.export_decrypted(
                backup_id,
                Path(folder),
                password=pw,
                progress_cb=lambda pct, msg: self.worker.progress.emit(pct, msg)
                if self.worker
                else None,
            )

        self._launch_worker("export", run)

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

        def run():
            return self.restore_manager.restore_to_device(
                backup_id,
                device,
                password=pw,
                progress_cb=lambda pct, msg: self.worker.progress.emit(pct, msg)
                if self.worker
                else None,
            )

        self._launch_worker("restore", run)

    def _on_export_archive(self) -> None:
        sel = self._selected_backup()
        if not sel:
            return
        backup_id, encrypted = sel
        pw = self._prompt_password(encrypted)
        if encrypted and pw == "":
            return
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Export Portable Encrypted Archive", f"{backup_id}.mdbp", "MDBP Archive (*.mdbp)"
        )
        if not out_path:
            return
        self._launch_worker(
            "archive_export",
            lambda: self.storage.export_archive(backup_id, Path(out_path), password=pw),
        )

    def _on_import_archive(self) -> None:
        src_path, _ = QFileDialog.getOpenFileName(
            self, "Import Portable Backup Archive", "", "MDBP Archive (*.mdbp *.zip)"
        )
        if not src_path:
            return
        pw, ok = QInputDialog.getText(
            self,
            "Archive Password",
            "Enter password (leave blank if unencrypted):",
            QLineEdit.EchoMode.Password,
        )
        if not ok:
            return
        try:
            bid = self.storage.import_archive(Path(src_path), password=pw or None)
            self.log_box.appendPlainText(f"[IMPORT] Imported archive vault: {bid}")
            self.refresh()
            self.vaults_changed.emit()
            QMessageBox.information(self, "Import Complete", f"Imported vault:\n{bid}")
        except Exception as exc:
            QMessageBox.critical(self, "Import Failed", str(exc))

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
