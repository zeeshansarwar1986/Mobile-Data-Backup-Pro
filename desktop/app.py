"""Application bootstrapper for Mobile Data Backup Pro."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from desktop.core.config import AppConfig
from desktop.core.database import DatabaseManager
from desktop.ui.first_run_wizard import FirstRunWizard
from desktop.ui.main_window import MainWindow
from desktop.ui.theme import DARK_QSS


def run_app(argv: list[str] | None = None, skip_wizard: bool = False) -> int:
    args = argv if argv is not None else sys.argv
    smoke_test = "--smoke-test" in args

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(args)
    app.setApplicationName("Mobile Data Backup Pro")
    app.setStyleSheet(DARK_QSS)

    icon_path = Path(__file__).resolve().parents[1] / "installer" / "assets" / "app_icon.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    config = AppConfig()
    config.ensure_dirs()
    db = DatabaseManager(config.db_path)

    if not smoke_test and not skip_wizard and db.get_setting("first_run_completed", "0") != "1":
        wizard = FirstRunWizard(config, db)
        wizard.exec()

    saved_vault = db.get_setting("vault_root", "")
    if saved_vault:
        config.vault_root = Path(saved_vault)
        config.ensure_dirs()

    window = MainWindow(config, skip_scan=smoke_test)
    if smoke_test:
        print(f"SMOKE_TEST_OK: {window.windowTitle()} | Tables: {len(db.list_tables())}")
        return 0

    window.show()
    return app.exec()
