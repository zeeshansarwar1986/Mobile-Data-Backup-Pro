"""Dashboard overview widget."""

from __future__ import annotations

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


class DashboardView(QWidget):
    def __init__(self, storage: VaultStorage, parent=None) -> None:
        super().__init__(parent)
        self.storage = storage
        self.devices: list[DeviceInfo] = []

        layout = QVBoxLayout(self)
        layout.setSpacing(16)

        header = QHBoxLayout()
        title = QLabel("Dashboard")
        title.setObjectName("PageTitle")
        header.addWidget(title)
        header.addStretch()
        self.refresh_btn = QPushButton("Refresh Overview")
        self.refresh_btn.setObjectName("SecondaryBtn")
        header.addWidget(self.refresh_btn)
        layout.addLayout(header)

        # KPI Cards
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        self.kpi_devices = self._make_kpi_card("Connected Devices", "0")
        self.kpi_vaults = self._make_kpi_card("Total Backup Vaults", "0")
        self.kpi_encrypted = self._make_kpi_card("Encrypted Vaults", "0")
        self.kpi_items = self._make_kpi_card("Total Items Secured", "0")
        for card in (self.kpi_devices[0], self.kpi_vaults[0], self.kpi_encrypted[0], self.kpi_items[0]):
            kpi_row.addWidget(card)
        layout.addLayout(kpi_row)

        # Recent Backups Table
        recent_card = QFrame()
        recent_card.setObjectName("Card")
        rc_layout = QVBoxLayout(recent_card)
        rc_title = QLabel("Recent Backup Vaults")
        rc_title.setObjectName("SectionTitle")
        rc_layout.addWidget(rc_title)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Backup ID", "Device", "Created", "Items", "Encrypted", "Status"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        rc_layout.addWidget(self.table)
        layout.addWidget(recent_card)

    def _make_kpi_card(self, label: str, value: str) -> tuple[QFrame, QLabel]:
        card = QFrame()
        card.setObjectName("Card")
        v = QVBoxLayout(card)
        lbl = QLabel(label)
        lbl.setObjectName("MutedLabel")
        val = QLabel(value)
        val.setObjectName("KpiValue")
        v.addWidget(lbl)
        v.addWidget(val)
        return card, val

    def refresh(self, devices: list[DeviceInfo] | None = None) -> None:
        if devices is not None:
            self.devices = devices
        backups = self.storage.list_backups()
        encrypted_count = sum(1 for b in backups if b.get("encrypted"))
        total_items = sum(int(b.get("total_items") or 0) for b in backups)

        self.kpi_devices[1].setText(str(len(self.devices)))
        self.kpi_vaults[1].setText(str(len(backups)))
        self.kpi_encrypted[1].setText(str(encrypted_count))
        self.kpi_items[1].setText(str(total_items))

        self.table.setRowCount(0)
        for row_idx, b in enumerate(backups[:15]):
            self.table.insertRow(row_idx)
            self.table.setItem(row_idx, 0, QTableWidgetItem(b["backup_id"]))
            self.table.setItem(row_idx, 1, QTableWidgetItem(b.get("device_name") or b["device_serial"]))
            self.table.setItem(row_idx, 2, QTableWidgetItem(b["created_at"][:19].replace("T", " ")))
            self.table.setItem(row_idx, 3, QTableWidgetItem(str(b.get("total_items", 0))))
            self.table.setItem(row_idx, 4, QTableWidgetItem("AES-256-GCM" if b["encrypted"] else "Plain"))
            self.table.setItem(row_idx, 5, QTableWidgetItem(b["status"]))
