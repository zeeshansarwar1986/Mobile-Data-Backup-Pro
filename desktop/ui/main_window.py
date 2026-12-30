"""Main window for Mobile Data Backup Pro with fixed 20-item sidebar and dynamic content area."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QTimer, Qt
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QStyle,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from desktop.core.adb_engine import AdbEngine
from desktop.core.backup_manager import BackupManager
from desktop.core.config import AppConfig
from desktop.core.models import DataCategory
from desktop.core.mtp_engine import MtpEngine
from desktop.core.restore_manager import RestoreManager
from desktop.core.storage import VaultStorage
from desktop.core.verifier import BackupVerifier
from desktop.ui.backup_view import BackupView
from desktop.ui.dashboard_view import DashboardView
from desktop.ui.devices_view import DevicesView
from desktop.ui.extra_views import DeviceInfoView, HelpView, SecurityCenterView, SettingsView
from desktop.ui.reports_view import ReportsView
from desktop.ui.restore_view import RestoreView
from desktop.ui.theme import DARK_QSS, LIGHT_QSS


class MainWindow(QMainWindow):
    def __init__(self, config: AppConfig | None = None, skip_scan: bool = False) -> None:
        super().__init__()
        self.config = config or AppConfig()
        self.config.ensure_dirs()
        self._is_dark = True
        self._skip_scan = skip_scan
        self._fade_anim: QPropertyAnimation | None = None

        self.storage = VaultStorage(self.config)
        self.adb = AdbEngine(self.config.adb_path)
        self.mtp = MtpEngine()
        self.verifier = BackupVerifier(self.storage)
        self.backup_manager = BackupManager(self.config, self.storage, self.adb, self.mtp)
        self.restore_manager = RestoreManager(self.config, self.storage, self.adb)

        self.setWindowTitle(f"{self.config.app_name} v{self.config.app_version}")
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.resize(min(1280, int(avail.width() * 0.88)), min(820, int(avail.height() * 0.88)))
        else:
            self.resize(1200, 760)
        self.setMinimumSize(820, 560)

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Fixed Responsive Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setMinimumWidth(245)
        sidebar.setMaximumWidth(275)
        sb_outer = QVBoxLayout(sidebar)
        sb_outer.setContentsMargins(14, 16, 10, 14)
        sb_outer.setSpacing(6)

        brand = QLabel("Mobile Data\nBackup Pro")
        brand.setObjectName("BrandTitle")
        sub = QLabel("ENTERPRISE USB • AES-256-GCM")
        sub.setObjectName("BrandSubtitle")
        sb_outer.addWidget(brand)
        sb_outer.addWidget(sub)

        # Dynamic views
        self.stack = QStackedWidget()
        self.dashboard_view = DashboardView(self.storage)
        self.devices_view = DevicesView(self.config, self.adb, self.mtp)
        self.device_info_view = DeviceInfoView()
        self.backup_view = BackupView(self.backup_manager)
        self.restore_view = RestoreView(self.storage, self.verifier, self.restore_manager)
        self.reports_view = ReportsView(self.storage)
        self.security_view = SecurityCenterView(self.storage)
        self.settings_view = SettingsView(self.config, self._toggle_theme)
        self.help_view = HelpView()

        for v in (
            self.dashboard_view,
            self.devices_view,
            self.device_info_view,
            self.backup_view,
            self.restore_view,
            self.reports_view,
            self.security_view,
            self.settings_view,
            self.help_view,
        ):
            self.stack.addWidget(v)

        all_cats = [c.value for c in DataCategory]
        smart_cats = [
            DataCategory.DEVICE_INFO.value,
            DataCategory.CONTACTS.value,
            DataCategory.SMS_MESSAGES.value,
            DataCategory.CALL_LOGS.value,
            DataCategory.CALENDAR.value,
            DataCategory.MEDIA_PHOTOS_VIDEOS.value,
            DataCategory.DOCUMENTS_DOWNLOADS.value,
        ]

        style = self.style()
        # (label, icon, target_widget, optional_backup_preset)
        self.nav_specs = [
            ("Dashboard", QStyle.StandardPixmap.SP_ComputerIcon, self.dashboard_view, None),
            ("Connect Device", QStyle.StandardPixmap.SP_DriveNetIcon, self.devices_view, None),
            ("Device Information", QStyle.StandardPixmap.SP_MessageBoxInformation, self.device_info_view, None),
            ("Smart Backup", QStyle.StandardPixmap.SP_DialogYesButton, self.backup_view, ("Smart Backup (Recommended)", smart_cats)),
            ("Full Backup", QStyle.StandardPixmap.SP_DriveHDIcon, self.backup_view, ("Full Device Backup", all_cats)),
            ("Selective Backup", QStyle.StandardPixmap.SP_FileDialogListView, self.backup_view, ("Selective Backup", None)),
            ("Restore Center", QStyle.StandardPixmap.SP_DialogApplyButton, self.restore_view, None),
            ("Contacts Backup", QStyle.StandardPixmap.SP_DirHomeIcon, self.backup_view, ("Contacts Backup", [DataCategory.CONTACTS.value])),
            ("SMS Backup", QStyle.StandardPixmap.SP_FileIcon, self.backup_view, ("SMS Messages Backup", [DataCategory.SMS_MESSAGES.value])),
            ("Call History", QStyle.StandardPixmap.SP_ArrowForward, self.backup_view, ("Call History Backup", [DataCategory.CALL_LOGS.value])),
            ("Photos & Videos", QStyle.StandardPixmap.SP_DesktopIcon, self.backup_view, ("Photos & Videos Backup", [DataCategory.MEDIA_PHOTOS_VIDEOS.value])),
            ("Documents & Files", QStyle.StandardPixmap.SP_DirIcon, self.backup_view, ("Documents & Files Backup", [DataCategory.DOCUMENTS_DOWNLOADS.value])),
            ("Audio & Music", QStyle.StandardPixmap.SP_MediaPlay, self.backup_view, ("Audio & Music Backup", [DataCategory.AUDIO_MUSIC.value])),
            ("WhatsApp Media", QStyle.StandardPixmap.SP_DialogOpenButton, self.backup_view, ("WhatsApp Media Backup", [DataCategory.WHATSAPP_MEDIA.value])),
            ("Applications", QStyle.StandardPixmap.SP_FileDialogContentsView, self.backup_view, ("Applications & APKs Backup", [DataCategory.INSTALLED_APPS.value, DataCategory.APP_APKS.value])),
            ("Backup History", QStyle.StandardPixmap.SP_FileDialogDetailedView, self.restore_view, None),
            ("Reports", QStyle.StandardPixmap.SP_FileDialogInfoView, self.reports_view, None),
            ("Security Center", QStyle.StandardPixmap.SP_VistaShield, self.security_view, None),
            ("Settings", QStyle.StandardPixmap.SP_FileDialogToParent, self.settings_view, None),
            ("Help & Support", QStyle.StandardPixmap.SP_DialogHelpButton, self.help_view, None),
        ]

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")
        nav_container = QWidget()
        nav_container.setStyleSheet("background: transparent;")
        sb_layout = QVBoxLayout(nav_container)
        sb_layout.setContentsMargins(0, 0, 4, 0)
        sb_layout.setSpacing(3)

        from PySide6.QtCore import QSize

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for idx, (label, icon_enum, _, _) in enumerate(self.nav_specs):
            btn = QPushButton(f"  {label.replace('&', '&&')}")
            btn.setIcon(style.standardIcon(icon_enum))
            btn.setIconSize(QSize(18, 18))
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if idx == 0:
                btn.setChecked(True)
            self.nav_group.addButton(btn, idx)
            sb_layout.addWidget(btn)
        sb_layout.addStretch()
        scroll.setWidget(nav_container)
        sb_outer.addWidget(scroll, 1)

        self.theme_btn = QPushButton("Switch to Light Theme")
        self.theme_btn.setObjectName("SecondaryBtn")
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.clicked.connect(self._toggle_theme)
        sb_outer.addWidget(self.theme_btn)

        root.addWidget(sidebar)
        content_wrap = QWidget()
        cw_layout = QVBoxLayout(content_wrap)
        cw_layout.setContentsMargins(22, 22, 22, 22)
        cw_layout.addWidget(self.stack)
        root.addWidget(content_wrap, 1)

        self.nav_group.idClicked.connect(self._on_nav)
        self.devices_view.devices_updated.connect(self._on_devices_updated)
        self.dashboard_view.refresh_btn.clicked.connect(self.refresh_all)
        self.dashboard_view.action_connect.connect(lambda: self._navigate_to(1))
        self.dashboard_view.action_full_backup.connect(lambda: self._navigate_to(4))
        self.dashboard_view.action_selective_backup.connect(lambda: self._navigate_to(5))
        self.dashboard_view.action_restore.connect(lambda: self._navigate_to(6))
        self.backup_view.backup_completed.connect(self._on_backup_completed)
        self.restore_view.vaults_changed.connect(self.refresh_all)
        self.settings_view.settings_saved.connect(self.backup_view.sync_config)

        self.tray_icon = QSystemTrayIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_DriveHDIcon), self
        )
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon.show()

        self.schedule_timer = QTimer(self)
        self.schedule_timer.timeout.connect(self._on_scheduled_tick)
        self.schedule_timer.start(60_000)

        self.refresh_all()

    def _on_backup_completed(self, backup_id: str) -> None:
        self.refresh_all()
        self.statusBar().showMessage(f"Backup completed: {backup_id}")
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon.showMessage(
                "Mobile Data Backup Pro",
                f"Backup {backup_id} completed and verified.",
                QSystemTrayIcon.MessageIcon.Information,
                5000,
            )

    def _on_scheduled_tick(self) -> None:
        if self.backup_view.scheduled_check.isChecked() and self.devices_view.devices:
            self.statusBar().showMessage(
                "Scheduled backup window active — authorized device ready."
            )

    def _navigate_to(self, idx: int) -> None:
        btn = self.nav_group.button(idx)
        if btn:
            btn.setChecked(True)
        self._on_nav(idx)

    def _toggle_theme(self) -> None:
        self._is_dark = not self._is_dark
        app = QApplication.instance()
        if app:
            app.setStyleSheet(DARK_QSS if self._is_dark else LIGHT_QSS)
        self.theme_btn.setText("Switch to Light Theme" if self._is_dark else "Switch to Dark Theme")

    def _on_nav(self, idx: int) -> None:
        _, _, target_widget, preset = self.nav_specs[idx]
        if preset is not None:
            title, cats = preset
            self.backup_view.apply_preset(title, cats)

        self.stack.setCurrentWidget(target_widget)
        effect = QGraphicsOpacityEffect(target_widget)
        target_widget.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(180)
        anim.setStartValue(0.35)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda: target_widget.setGraphicsEffect(None))
        anim.start()
        self._fade_anim = anim

        if target_widget is self.dashboard_view:
            self.dashboard_view.refresh()
        elif target_widget is self.restore_view:
            self.restore_view.refresh()
        elif target_widget is self.reports_view:
            self.reports_view.refresh()
        elif target_widget is self.security_view:
            self.security_view.refresh()

    def _on_devices_updated(self, devices: list) -> None:
        self.dashboard_view.refresh(devices)
        self.device_info_view.set_devices(devices)
        self.backup_view.set_devices(devices)
        self.restore_view.set_devices(devices)
        self.statusBar().showMessage(f"USB Scan complete: {len(devices)} device(s) detected.")

    def refresh_all(self) -> None:
        devices = [] if self._skip_scan else self.devices_view.scan_devices()
        self.dashboard_view.refresh(devices)
        self.device_info_view.set_devices(devices)
        self.restore_view.refresh()
        self.reports_view.refresh()
        self.security_view.refresh()
