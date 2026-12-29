"""Detailed backup, restore, and security audit reports view."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from desktop.core.report_generator import ReportGenerator
from desktop.core.storage import VaultStorage


class ReportsView(QWidget):
    def __init__(self, storage: VaultStorage, parent=None) -> None:
        super().__init__(parent)
        self.storage = storage
        self.generator = ReportGenerator()

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel("Backup, Storage & Security Audit Reports")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("Select Backup Vault:"))
        self.vault_combo = QComboBox()
        top_row.addWidget(self.vault_combo, 1)

        self.preview_btn = QPushButton("Load Preview")
        self.export_pdf_btn = QPushButton("Export PDF")
        self.export_csv_btn = QPushButton("Export CSV")
        self.export_json_btn = QPushButton("Export JSON")
        self.export_html_btn = QPushButton("Export HTML")
        for b in (self.export_csv_btn, self.export_json_btn, self.export_html_btn):
            b.setObjectName("SecondaryBtn")

        top_row.addWidget(self.preview_btn)
        top_row.addWidget(self.export_pdf_btn)
        top_row.addWidget(self.export_csv_btn)
        top_row.addWidget(self.export_json_btn)
        top_row.addWidget(self.export_html_btn)
        layout.addLayout(top_row)

        self.browser = QTextBrowser()
        layout.addWidget(self.browser, 1)

        self.preview_btn.clicked.connect(self._load_preview)
        self.export_pdf_btn.clicked.connect(lambda: self._export("pdf"))
        self.export_csv_btn.clicked.connect(lambda: self._export("csv"))
        self.export_json_btn.clicked.connect(lambda: self._export("json"))
        self.export_html_btn.clicked.connect(lambda: self._export("html"))

    def refresh(self) -> None:
        backups = self.storage.list_backups()
        self.vault_combo.clear()
        for b in backups:
            self.vault_combo.addItem(
                f"{b['backup_id']} — {b.get('device_name', b['device_serial'])} ({b['status']})",
                b["backup_id"],
            )
        if backups:
            self._load_preview()

    def _current_backup_id(self) -> str | None:
        idx = self.vault_combo.currentIndex()
        if idx < 0:
            return None
        return self.vault_combo.currentData()

    def _load_preview(self) -> None:
        bid = self._current_backup_id()
        if not bid:
            self.browser.setPlainText("No backup vaults found.")
            return
        try:
            manifest = self.storage.load_manifest(bid)
            audit_logs = self.storage.get_audit_logs()
            with tempfile.TemporaryDirectory() as tmp:
                html_path = Path(tmp) / "preview.html"
                self.generator.export_html(html_path, manifest, audit_logs=audit_logs)
                self.browser.setHtml(html_path.read_text(encoding="utf-8"))
        except Exception as exc:
            self.browser.setPlainText(f"Could not load report preview: {exc}")

    def _export(self, fmt: str) -> None:
        bid = self._current_backup_id()
        if not bid:
            QMessageBox.information(self, "No Vault", "Select a backup vault first.")
            return
        ext_map = {
            "pdf": "PDF Files (*.pdf)",
            "csv": "CSV Files (*.csv)",
            "json": "JSON Files (*.json)",
            "html": "HTML Files (*.html)",
        }
        out_path, _ = QFileDialog.getSaveFileName(
            self, f"Export {fmt.upper()} Report", f"{bid}_report.{fmt}", ext_map[fmt]
        )
        if not out_path:
            return
        try:
            manifest = self.storage.load_manifest(bid)
            audit_logs = self.storage.get_audit_logs()
            p = Path(out_path)
            if fmt == "pdf":
                self.generator.export_pdf(p, manifest, audit_logs=audit_logs)
            elif fmt == "csv":
                self.generator.export_csv(p, manifest, audit_logs=audit_logs)
            elif fmt == "json":
                self.generator.export_json(p, manifest, audit_logs=audit_logs)
            else:
                self.generator.export_html(p, manifest, audit_logs=audit_logs)
            QMessageBox.information(self, "Report Exported", f"Saved report to:\n{p}")
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))
