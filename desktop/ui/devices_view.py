"""Device management, ADB/MTP diagnostics, and Companion App deployment view."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from desktop.core.adb_engine import AdbEngine
from desktop.core.config import AppConfig
from desktop.core.models import DeviceInfo
from desktop.core.mtp_engine import MtpEngine


class DevicesView(QWidget):
    devices_updated = Signal(list)

    def __init__(
        self,
        config: AppConfig,
        adb: AdbEngine,
        mtp: MtpEngine,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.adb = adb
        self.mtp = mtp
        self.devices: list[DeviceInfo] = []

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("Device Management & USB Diagnostics")
        title.setObjectName("PageTitle")
        header.addWidget(title)
        header.addStretch()
        self.scan_btn = QPushButton("Scan USB Devices")
        self.deploy_btn = QPushButton("Install & Launch Companion APK")
        self.deploy_btn.setObjectName("SecondaryBtn")
        header.addWidget(self.deploy_btn)
        header.addWidget(self.scan_btn)
        layout.addLayout(header)

        # Status banner
        diag_card = QFrame()
        diag_card.setObjectName("Card")
        dl = QHBoxLayout(diag_card)
        self.adb_status_lbl = QLabel()
        self.apk_status_lbl = QLabel()
        dl.addWidget(self.adb_status_lbl)
        dl.addStretch()
        dl.addWidget(self.apk_status_lbl)
        layout.addWidget(diag_card)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["Serial (Masked)", "Device", "Android", "Connection", "Authorization", "USB Debug", "Companion", "Battery"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)

        self.scan_btn.clicked.connect(self.scan_devices)
        self.deploy_btn.clicked.connect(self._deploy_companion)

    def scan_devices(self) -> list[DeviceInfo]:
        adb_ok = self.adb.is_available()
        self.adb_status_lbl.setText(
            f"ADB CLI: {'Available' if adb_ok else 'Not Found (install Android Platform Tools)'}"
        )
        apk_ok = self.config.companion_apk_path.exists()
        self.apk_status_lbl.setText(
            f"Companion APK: {'Ready' if apk_ok else 'Not built yet'}"
        )

        adb_devices = self.adb.list_devices(self.config.companion_package) if adb_ok else []
        mtp_devices = self.mtp.list_devices()

        # Merge MTP availability
        for d in adb_devices:
            if mtp_devices:
                d.mtp_available = True
                d.mtp_device_id = mtp_devices[0].device_id

        if not adb_devices and mtp_devices:
            for m in mtp_devices:
                adb_devices.append(
                    DeviceInfo(
                        serial=m.device_id[:24],
                        model=m.name,
                        adb_state="mtp_only",
                        mtp_available=True,
                        mtp_device_id=m.device_id,
                    )
                )

        self.devices = adb_devices
        self.table.setRowCount(0)
        for idx, d in enumerate(self.devices):
            self.table.insertRow(idx)
            self.table.setItem(idx, 0, QTableWidgetItem(d.masked_serial))
            self.table.setItem(idx, 1, QTableWidgetItem(d.display_name))
            android_txt = f"{d.android_version} (SDK {d.sdk_int})" if d.sdk_int else d.android_version
            if not d.supported:
                android_txt += " [Unsupported]"
            self.table.setItem(idx, 2, QTableWidgetItem(android_txt))
            self.table.setItem(idx, 3, QTableWidgetItem(d.connection_status))
            self.table.setItem(idx, 4, QTableWidgetItem(d.authorization_status))
            self.table.setItem(idx, 5, QTableWidgetItem("Enabled" if d.usb_debugging_enabled else "Disabled"))
            self.table.setItem(idx, 6, QTableWidgetItem("Installed" if d.companion_installed else "Missing"))
            self.table.setItem(idx, 7, QTableWidgetItem(f"{d.battery_level}%" if d.battery_level >= 0 else "N/A"))

        self.devices_updated.emit(self.devices)
        return self.devices

    def _deploy_companion(self) -> None:
        row = self.table.currentRow()
        if row < 0 and self.devices:
            row = 0
        if row < 0 or not self.devices:
            QMessageBox.information(self, "No Device", "Connect an authorized ADB device first.")
            return
        dev = self.devices[row]
        if dev.adb_state != "device":
            QMessageBox.warning(self, "ADB Required", f"Device {dev.serial} is in state '{dev.adb_state}'. Enable USB Debugging and authorize this PC.")
            return
        if not self.config.companion_apk_path.exists():
            QMessageBox.warning(self, "APK Missing", f"Companion APK not found at:\n{self.config.companion_apk_path}")
            return
        try:
            self.adb.install_apk(dev.serial, self.config.companion_apk_path)
            self.adb.launch_companion(dev.serial, self.config.companion_package)
            QMessageBox.information(self, "Success", f"Companion App installed and launched on {dev.display_name}.")
            self.scan_devices()
        except Exception as exc:
            QMessageBox.critical(self, "Deploy Failed", str(exc))
