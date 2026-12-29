"""Application bootstrapper for Mobile Data Backup Pro."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from desktop.core.config import AppConfig
from desktop.ui.main_window import MainWindow
from desktop.ui.theme import DARK_QSS


def run_app(argv: list[str] | None = None) -> int:
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("Mobile Data Backup Pro")
    app.setStyleSheet(DARK_QSS)

    window = MainWindow(AppConfig())
    window.show()
    return app.exec()
