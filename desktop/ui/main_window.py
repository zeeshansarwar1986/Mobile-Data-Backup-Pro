"""Main window for Mobile Data Backup Pro with Dark/Light toggle and smooth transitions."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from desktop.core.adb_engine import AdbEngine
from desktop.core.backup_manager import BackupManager
from desktop.core.config import AppConfig
from desktop.core.mtp_engine import MtpEngine
from desktop.core.restore_manager import RestoreManager
from desktop.core.storage import VaultStorage
from desktop.core.verifier import BackupVerifier
from desktop.ui.backup_view import BackupView
from desktop.ui.dashboard_view import DashboardView
from desktop.ui.devices_view import DevicesView
from desktop.ui.reports_view import ReportsView
from desktop.ui.restore_view import RestoreView
from desktop.ui.theme import DARK_QSS, LIGHT_QSS


class MainWindow(QMainWindow):
    def __init__(self, config: AppConfig | None = None) -> None:
        super().__init__()
        self.config = config or AppConfig()
        self.config.ensure_dirs()
        self._is_dark = True
        self._fade_anim: QPropertyAnimation | None = None

        self.storage = VaultStorage(self.config)
        self.adb = AdbEngine(self.config.adb_path)
        self.mtp = MtpEngine()
        self.verifier = BackupVerifier(self.storage)
        self.backup_manager = BackupManager(self.config, self.storage, self.adb, self.mtp)
        self.restore_manager = RestoreManager(self.config, self.storage, self.adb)

        self.setWindowTitle(f"{self.config.app_name} v{self.config.app_version}")
        self.resize(1220, 780)
        self.setMinimumSize(960, 640)

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(240)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(16, 20, 16, 20)
        sb_layout.setSpacing(6)

        brand = QLabel("Mobile Data\nBackup Pro")
        brand.setObjectName("BrandTitle")
        sub = QLabel("ENTERPRISE USB • AES-256-GCM")
        sub.setObjectName("BrandSubtitle")
        sb_layout.addWidget(brand)
        sb_layout.addWidget(sub)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        style = self.style()
        nav_items = [
            ("Dashboard", QStyle.StandardPixmap.SP_ComputerIcon),
            ("Create Backup", QStyle.StandardPixmap.SP_DriveHDIcon),
            ("Verify & Restore", QStyle.StandardPixmap.SP_DialogApplyButton),
            ("Devices & Companion", QStyle.StandardPixmap.SP_DriveNetIcon),
            ("Backup Reports", QStyle.StandardPixmap.SP_FileDialogDetailedView),
        ]
        self.stack = QStackedWidget()

        self.dashboard_view = DashboardView(self.storage)
        self.backup_view = BackupView(self.backup_manager)
        self.restore_view = RestoreView(self.storage, self.verifier, self.restore_manager)
        self.devices_view = DevicesView(self.config, self.adb, self.mtp)
        self.reports_view = ReportsView(self.storage)

        views = [
            self.dashboard_view,
            self.backup_view,
            self.restore_view,
            self.devices_view,
            self.reports_view,
        ]

        for idx, ((label, icon_enum), view) in enumerate(zip(nav_items, views)):
            btn = QPushButton(f"  {label}")
            btn.setIcon(style.standardIcon(icon_enum))
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if idx == 0:
                btn.setChecked(True)
            self.nav_group.addButton(btn, idx)
            sb_layout.addWidget(btn)
            self.stack.addWidget(view)

        sb_layout.addStretch()

        self.theme_btn = QPushButton("Switch to Light Theme")
        self.theme_btn.setObjectName("SecondaryBtn")
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.clicked.connect(self._toggle_theme)
        sb_layout.addWidget(self.theme_btn)

        vault_lbl = QLabel(f"Vault:\n{self.config.vault_root}")
        vault_lbl.setObjectName("MutedLabel")
        vault_lbl.setWordWrap(True)
        sb_layout.addWidget(vault_lbl)

        root.addWidget(sidebar)
        content_wrap = QWidget()
        cw_layout = QVBoxLayout(content_wrap)
        cw_layout.setContentsMargins(22, 22, 22, 22)
        cw_layout.addWidget(self.stack)
        root.addWidget(content_wrap, 1)

        self.nav_group.idClicked.connect(self._on_nav)
        self.devices_view.devices_updated.connect(self._on_devices_updated)
        self.dashboard_view.refresh_btn.clicked.connect(self.refresh_all)
        self.backup_view.backup_completed.connect(self.refresh_all)
        self.restore_view.vaults_changed.connect(self.refresh_all)

        self.refresh_all()

    def _toggle_theme(self) -> None:
        self._is_dark = not self._is_dark
        app = QApplication.instance()
        if app:
            app.setStyleSheet(DARK_QSS if self._is_dark else LIGHT_QSS)
        self.theme_btn.setText("Switch to Light Theme" if self._is_dark else "Switch to Dark Theme")

    def _on_nav(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        target = self.stack.currentWidget()
        if target:
            effect = QGraphicsOpacityEffect(target)
            target.setGraphicsEffect(effect)
            anim = QPropertyAnimation(effect, b"opacity", self)
            anim.setDuration(180)
            anim.setStartValue(0.35)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.finished.connect(lambda: target.setGraphicsEffect(None))
            anim.start()
            self._fade_anim = anim

        if idx == 0:
            self.dashboard_view.refresh()
        elif idx == 2:
            self.restore_view.refresh()
        elif idx == 4:
            self.reports_view.refresh()

    def _on_devices_updated(self, devices: list) -> None:
        self.dashboard_view.refresh(devices)
        self.backup_view.set_devices(devices)
        self.restore_view.set_devices(devices)
        self.statusBar().showMessage(f"USB Scan complete: {len(devices)} device(s) detected.")

    def refresh_all(self) -> None:
        devices = self.devices_view.scan_devices()
        self.dashboard_view.refresh(devices)
        self.restore_view.refresh()
        self.reports_view.refresh()
