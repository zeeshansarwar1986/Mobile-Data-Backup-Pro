"""Dashboard overview widget with KPI cards, soft shadows, and QPainter charts."""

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
from desktop.ui.charts import DonutEncryptionChart, StorageBarChart
from desktop.ui.theme import apply_card_shadow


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
        kpi_row.setSpacing(14)
        self.kpi_devices = self._make_kpi_card("Connected Devices", "0", "KpiValue")
        self.kpi_vaults = self._make_kpi_card("Total Backup Vaults", "0", "KpiValue")
        self.kpi_encrypted = self._make_kpi_card("Encrypted Vaults", "0", "KpiSuccess")
        self.kpi_items = self._make_kpi_card("Total Items Secured", "0", "KpiWarning")
        for card in (self.kpi_devices[0], self.kpi_vaults[0], self.kpi_encrypted[0], self.kpi_items[0]):
            kpi_row.addWidget(card)
        layout.addLayout(kpi_row)

        # Charts Row
        charts_row = QHBoxLayout()
        charts_row.setSpacing(14)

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
        bc_title = QLabel("Recent Backup Footprint")
        bc_title.setObjectName("SectionTitle")
        bc_sub = QLabel("Original data volume per recent snapshot")
        bc_sub.setObjectName("MutedLabel")
        self.bar_chart = StorageBarChart()
        bc_l.addWidget(bc_title)
        bc_l.addWidget(bc_sub)
        bc_l.addWidget(self.bar_chart, 1)
        charts_row.addWidget(bar_card, 2)

        layout.addLayout(charts_row)

        # Recent Backups Table
        recent_card = QFrame()
        recent_card.setObjectName("Card")
        apply_card_shadow(recent_card)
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
        backups = self.storage.list_backups()
        encrypted_count = sum(1 for b in backups if b.get("encrypted"))
        plain_count = len(backups) - encrypted_count
        total_items = sum(int(b.get("total_items") or 0) for b in backups)

        self.kpi_devices[1].setText(str(len(self.devices)))
        self.kpi_vaults[1].setText(str(len(backups)))
        self.kpi_encrypted[1].setText(str(encrypted_count))
        self.kpi_items[1].setText(str(total_items))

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
            self.table.setItem(row_idx, 4, QTableWidgetItem("AES-256-GCM" if b["encrypted"] else "Plain"))
            self.table.setItem(row_idx, 5, QTableWidgetItem(b["status"]))
