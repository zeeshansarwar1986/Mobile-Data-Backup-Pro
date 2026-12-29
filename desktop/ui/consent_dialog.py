"""Explicit user consent and authorization dialog."""

from __future__ import annotations

import getpass
import uuid

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QTextEdit,
    QVBoxLayout,
)

from desktop.core.models import CATEGORY_LABELS, ConsentRecord, DataCategory, DeviceInfo


class ConsentDialog(QDialog):
    """Requires explicit operator authorization before accessing device data."""

    def __init__(
        self,
        device: DeviceInfo,
        categories: list[str],
        encrypted: bool,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.device = device
        self.categories = categories
        self.encrypted = encrypted
        self.setWindowTitle("User Consent & Authorization — Mobile Data Backup Pro")
        self.setMinimumWidth(540)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel("Explicit Backup Authorization Required")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        summary_lines = [
            f"Target Device: {device.display_name} (Serial: {device.serial})",
            f"Android Version: {device.android_version} (SDK {device.sdk_int})",
            f"Storage Mode: {'AES-256-GCM Encrypted Vault' if encrypted else 'Standard Unencrypted Vault'}",
            "",
            "Authorized Data Categories:",
        ]
        for c in categories:
            try:
                label = CATEGORY_LABELS[DataCategory(c)]
            except Exception:
                label = c
            summary_lines.append(f"  • {label}")

        summary_lines.extend(
            [
                "",
                "Notice: Mobile Data Backup Pro only accesses data permitted by authorized",
                "Android APIs, USB Debugging (ADB), MTP, and the Android Companion App.",
                "This consent event is permanently logged in the backup manifest and SQLite audit log.",
            ]
        )

        info_box = QTextEdit()
        info_box.setReadOnly(True)
        info_box.setPlainText("\n".join(summary_lines))
        info_box.setMinimumHeight(180)
        layout.addWidget(info_box)

        layout.addWidget(QLabel("Operator / Device Owner Name:"))
        self.operator_input = QLineEdit(getpass.getuser())
        layout.addWidget(self.operator_input)

        self.confirm_check = QCheckBox(
            "I confirm I am the authorized owner/operator of this Android device and consent to this backup."
        )
        layout.addWidget(self.confirm_check)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok_btn.setText("Authorize & Start Backup")
        self.ok_btn.setEnabled(False)

        self.confirm_check.toggled.connect(self._update_ok)
        self.operator_input.textChanged.connect(self._update_ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _update_ok(self) -> None:
        self.ok_btn.setEnabled(
            self.confirm_check.isChecked() and bool(self.operator_input.text().strip())
        )

    def build_consent_record(self) -> ConsentRecord:
        return ConsentRecord(
            consent_id=f"CONSENT_{uuid.uuid4().hex[:10].upper()}",
            device_serial=self.device.serial,
            operator_name=self.operator_input.text().strip(),
            categories=list(self.categories),
            encrypted_storage=self.encrypted,
            companion_confirmed=self.device.companion_connected or self.device.companion_installed,
        )
