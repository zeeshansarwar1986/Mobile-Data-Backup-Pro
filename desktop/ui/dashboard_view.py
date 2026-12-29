"""Dashboard overview widget with KPIs, disk space, device status, charts, and prominent actions."""

from __future__ import annotations

import shutil

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from desktop.core.models import DeviceInfo
from desktop.core.storage import VaultStorage
from desktop.ui.charts import DonutEncryptionChart, StorageBarChart
from desktop.ui.theme import apply_card_shadow


def _fmt_bytes(num: int) -> str:
    val = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0:
            return f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} PB"


class DashboardView(QWidget):
    action_connect = Signal()
    action_full_backup = Signal()
    action_selective_backup = Signal()
    action_restore = Signal()

    def __init__(self, storage: VaultStorage, parent=None) -> None:
        super().__init__(parent)
        self.storage = storage
        self.devices: list[DeviceInfo] = []

        layout = QVBoxLayout(self)
        layout.setSpacing(14)

        # Header + Prominent Actions
        header = QHBoxLayout()
        title = QLabel("Dashboard")
        title.setObjectName("PageTitle")
        header.addWidget(title)
        header.addStretch()

        self.btn_connect = QPushButton("Connect Android")
        self.btn_full = QPushButton("Start Full Backup")
        self.btn_selective = QPushButton("Selective Backup")
        self.btn_selective.setObjectName("SecondaryBtn")
        self.btn_restore = QPushButton("Restore Backup")
        self.btn_restore.setObjectName("SecondaryBtn")
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setObjectName("SecondaryBtn")

        for b in (
            self.btn_connect,
            self.btn_full,
            self.btn_selective,
            self.btn_restore,
            self.refresh_btn,
        ):
            header.addWidget(b)
        layout.addLayout(header)

        self.btn_connect.clicked.connect(self.action_connect.emit)
        self.btn_full.clicked.connect(self.action_full_backup.emit)
        self.btn_selective.clicked.connect(self.action_selective_backup.emit)
        self.btn_restore.clicked.connect(self.action_restore.emit)

        # Device Connection Status Banner
        status_card = QFrame()
        status_card.setObjectName("Card")
        apply_card_shadow(status_card)
        sc_l = QHBoxLayout(status_card)
        sc_l.setContentsMargins(14, 10, 14, 10)
        sc_title = QLabel("Device Connection Status:")
        sc_title.setObjectName("SectionTitle")
        self.device_status_lbl = QLabel("No Android device detected.")
        self.device_status_lbl.setObjectName("MutedLabel")
        sc_l.addWidget(sc_title)
        sc_l.addWidget(self.device_status_lbl, 1)
        layout.addWidget(status_card)

        # KPI Cards (Row 1 + Row 2 -> 6 KPIs)
        kpi_row1 = QHBoxLayout()
        kpi_row1.setSpacing(12)
        self.kpi_devices = self._make_kpi_card("Connected Devices", "0", "KpiValue")
        self.kpi_last_date = self._make_kpi_card("Last Backup Date", "Never", "KpiValue")
        self.kpi_storage = self._make_kpi_card("Total Backup Storage", "0 B", "KpiValue")
        for c in (self.kpi_devices[0], self.kpi_last_date[0], self.kpi_storage[0]):
            kpi_row1.addWidget(c)
        layout.addLayout(kpi_row1)

        kpi_row2 = QHBoxLayout()
        kpi_row2.setSpacing(12)
        self.kpi_files = self._make_kpi_card("Total Backed-Up Files", "0", "KpiSuccess")
        self.kpi_success_rate = self._make_kpi_card("Backup Success Rate", "100%", "KpiSuccess")
        self.kpi_disk_free = self._make_kpi_card("Available PC Disk Space", "N/A", "KpiWarning")
        for c in (self.kpi_files[0], self.kpi_success_rate[0], self.kpi_disk_free[0]):
            kpi_row2.addWidget(c)
        layout.addLayout(kpi_row2)

        # Storage Usage Charts Row
        charts_row = QHBoxLayout()
        charts_row.setSpacing(12)

        donut_card = QFrame()
        donut_card.setObjectName("Card")
        apply_card_shadow(donut_card)
        dc_l = QVBoxLayout(donut_card)
        dc_title = QLabel("Vault Encryption Coverage")
        dc_title.setObjectName("SectionTitle")
        dc_sub = QLabel("AES-256-GCM Encrypted vs Standard")
        dc_sub.setObjectName("MutedLabel")
        self.donut_chart = DonutEncryptionChart()
        dc_l.addWidget(dc_title)
        dc_l.addWidget(dc_sub)
        dc_l.addWidget(self.donut_chart, 1)
        charts_row.addWidget(donut_card, 1)

        bar_card = QFrame()
        bar_card.setObjectName("Card")
        apply_card_shadow(bar_card)
        bc_l = QVBoxLayout(bar_card)
        bc_title = QLabel("Storage Usage by Recent Backup")
        bc_title.setObjectName("SectionTitle")
        bc_sub = QLabel("Original data volume per recent snapshot")
        bc_sub.setObjectName("MutedLabel")
        self.bar_chart = StorageBarChart()
        bc_l.addWidget(bc_title)
        bc_l.addWidget(bc_sub)
        bc_l.addWidget(self.bar_chart, 1)
        charts_row.addWidget(bar_card, 2)

        layout.addLayout(charts_row)

        # Recent Backup Activities Table
        recent_card = QFrame()
        recent_card.setObjectName("Card")
        apply_card_shadow(recent_card)
        rc_layout = QVBoxLayout(recent_card)
        rc_title = QLabel("Recent Backup Activities")
        rc_title.setObjectName("SectionTitle")
        rc_layout.addWidget(rc_title)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Backup ID", "Device", "Created", "Files", "Storage", "Status"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        rc_layout.addWidget(self.table)
        layout.addWidget(recent_card, 1)

    def _make_kpi_card(self, label: str, value: str, val_obj_name: str) -> tuple[QFrame, QLabel]:
        card = QFrame()
        card.setObjectName("Card")
        apply_card_shadow(card)
        v = QVBoxLayout(card)
        lbl = QLabel(label)
        lbl.setObjectName("MutedLabel")
        val = QLabel(value)
        val.setObjectName(val_obj_name)
        v.addWidget(lbl)
        v.addWidget(val)
        return card, val

    def refresh(self, devices: list[DeviceInfo] | None = None) -> None:
        if devices is not None:
            self.devices = devices

        # Device connection status summary
        if self.devices:
            parts = [
                f"{d.display_name} ({d.serial} • ADB: {d.adb_state}, Companion: {'Yes' if d.companion_installed else 'No'})"
                for d in self.devices
            ]
            self.device_status_lbl.setText(" | ".join(parts))
        else:
            self.device_status_lbl.setText(
                "No USB Android device connected. Click 'Connect Android' to scan."
            )

        backups = self.storage.list_backups()
        encrypted_count = sum(1 for b in backups if b.get("encrypted"))
        plain_count = len(backups) - encrypted_count
        total_items = sum(int(b.get("total_items") or 0) for b in backups)
        total_stored = sum(int(b.get("total_stored_bytes") or 0) for b in backups)

        last_date = backups[0]["created_at"][:19].replace("T", " ") if backups else "Never"
        if backups:
            ok_count = sum(
                1 for b in backups if b.get("status") in ("completed", "completed_with_warnings")
            )
            success_rate = f"{int((ok_count / len(backups)) * 100)}%"
        else:
            success_rate = "N/A"

        try:
            disk_free = _fmt_bytes(shutil.disk_usage(self.storage.config.vault_root).free)
        except Exception:
            disk_free = "N/A"

        self.kpi_devices[1].setText(str(len(self.devices)))
        self.kpi_last_date[1].setText(last_date)
        self.kpi_storage[1].setText(_fmt_bytes(total_stored))
        self.kpi_files[1].setText(str(total_items))
        self.kpi_success_rate[1].setText(success_rate)
        self.kpi_disk_free[1].setText(disk_free)

        self.donut_chart.set_counts(encrypted_count, plain_count)
        self.bar_chart.set_data(
            [
                (
                    b.get("device_name") or b["backup_id"][:14],
                    int(b.get("total_original_bytes") or 0),
                    bool(b.get("encrypted")),
                )
                for b in backups[:5]
            ]
        )

        self.table.setRowCount(0)
        for row_idx, b in enumerate(backups[:15]):
            self.table.insertRow(row_idx)
            self.table.setItem(row_idx, 0, QTableWidgetItem(b["backup_id"]))
            self.table.setItem(row_idx, 1, QTableWidgetItem(b.get("device_name") or b["device_serial"]))
            self.table.setItem(row_idx, 2, QTableWidgetItem(b["created_at"][:19].replace("T", " ")))
            self.table.setItem(row_idx, 3, QTableWidgetItem(str(b.get("total_items", 0))))
            self.table.setItem(row_idx, 4, QTableWidgetItem(_fmt_bytes(int(b.get("total_stored_bytes") or 0))))
            self.table.setItem(row_idx, 5, QTableWidgetItem(b["status"]))
