"""Entry point for Mobile Data Backup Pro."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from desktop.core.config import AppConfig
from desktop.ui.main_window import MainWindow
from desktop.ui.theme import APP_QSS


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Mobile Data Backup Pro")
    app.setStyleSheet(APP_QSS)

    window = MainWindow(AppConfig())
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
