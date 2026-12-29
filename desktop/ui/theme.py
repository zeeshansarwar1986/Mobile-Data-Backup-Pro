"""Modern Dark + Light QSS design system for Mobile Data Backup Pro."""

from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QWidget

DARK_QSS = """
QMainWindow, QDialog {
    background-color: #101827;
    color: #e2e8f0;
    font-family: "Inter", "Segoe UI", sans-serif;
    font-size: 13px;
}

#Sidebar {
    background-color: #172338;
    border-right: 1px solid #24344d;
}

#BrandTitle {
    color: #f8fafc;
    font-size: 17px;
    font-weight: 700;
    padding: 6px 4px 2px 4px;
}

#BrandSubtitle {
    color: #38bdf8;
    font-size: 11px;
    font-weight: 600;
    padding-bottom: 14px;
}

QPushButton#NavButton {
    background-color: transparent;
    color: #cbd5e1;
    border: none;
    border-radius: 8px;
    padding: 10px 14px;
    text-align: left;
    font-weight: 500;
}

QPushButton#NavButton:hover {
    background-color: #1D2B40;
    color: #ffffff;
}

QPushButton#NavButton:checked {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284c7, stop:1 #06b6d4);
    color: #ffffff;
    font-weight: 600;
}

QFrame#Card {
    background-color: #1D2B40;
    border: 1px solid #2a3c57;
    border-radius: 12px;
}

QLabel#PageTitle {
    font-size: 21px;
    font-weight: 700;
    color: #f8fafc;
}

QLabel#SectionTitle {
    font-size: 14px;
    font-weight: 600;
    color: #f1f5f9;
}

QLabel#MutedLabel {
    color: #94a3b8;
    font-size: 12px;
}

QLabel#KpiValue {
    font-size: 26px;
    font-weight: 700;
    color: #38bdf8;
}

QLabel#KpiSuccess {
    font-size: 26px;
    font-weight: 700;
    color: #10b981;
}

QLabel#KpiWarning {
    font-size: 26px;
    font-weight: 700;
    color: #f59e0b;
}

QPushButton {
    background-color: #0284c7;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 9px 16px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #0ea5e9;
}

QPushButton:disabled {
    background-color: #24344d;
    color: #64748b;
}

QPushButton#SecondaryBtn {
    background-color: #24344d;
    color: #e2e8f0;
    border: 1px solid #334868;
}

QPushButton#SecondaryBtn:hover {
    background-color: #2e4261;
}

QPushButton#DangerBtn {
    background-color: #ef4444;
    color: #ffffff;
}

QPushButton#DangerBtn:hover {
    background-color: #dc2626;
}

QLineEdit, QComboBox, QTextEdit, QPlainTextEdit, QTextBrowser {
    background-color: #101827;
    color: #f1f5f9;
    border: 1px solid #2a3c57;
    border-radius: 8px;
    padding: 7px 10px;
}

QLineEdit:focus, QComboBox:focus {
    border: 1px solid #38bdf8;
}

QTableWidget {
    background-color: #101827;
    color: #e2e8f0;
    gridline-color: #1D2B40;
    border: 1px solid #2a3c57;
    border-radius: 8px;
    selection-background-color: #0284c7;
}

QHeaderView::section {
    background-color: #172338;
    color: #cbd5e1;
    padding: 7px 8px;
    border: none;
    border-bottom: 1px solid #2a3c57;
    font-weight: 600;
}

QProgressBar {
    background-color: #101827;
    border: 1px solid #2a3c57;
    border-radius: 8px;
    text-align: center;
    color: #f8fafc;
    height: 20px;
    font-weight: 600;
}

QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10b981, stop:1 #06b6d4);
    border-radius: 7px;
}

QCheckBox {
    spacing: 8px;
    color: #e2e8f0;
}

QStatusBar {
    background-color: #172338;
    color: #94a3b8;
    border-top: 1px solid #24344d;
}
"""

LIGHT_QSS = """
QMainWindow, QDialog {
    background-color: #f1f5f9;
    color: #0f172a;
    font-family: "Inter", "Segoe UI", sans-serif;
    font-size: 13px;
}

#Sidebar {
    background-color: #172338;
    border-right: 1px solid #cbd5e1;
}

#BrandTitle {
    color: #f8fafc;
    font-size: 17px;
    font-weight: 700;
    padding: 6px 4px 2px 4px;
}

#BrandSubtitle {
    color: #38bdf8;
    font-size: 11px;
    font-weight: 600;
    padding-bottom: 14px;
}

QPushButton#NavButton {
    background-color: transparent;
    color: #cbd5e1;
    border: none;
    border-radius: 8px;
    padding: 10px 14px;
    text-align: left;
    font-weight: 500;
}

QPushButton#NavButton:hover {
    background-color: #1D2B40;
    color: #ffffff;
}

QPushButton#NavButton:checked {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284c7, stop:1 #06b6d4);
    color: #ffffff;
    font-weight: 600;
}

QFrame#Card {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
}

QLabel#PageTitle {
    font-size: 21px;
    font-weight: 700;
    color: #0f172a;
}

QLabel#SectionTitle {
    font-size: 14px;
    font-weight: 600;
    color: #1e293b;
}

QLabel#MutedLabel {
    color: #64748b;
    font-size: 12px;
}

QLabel#KpiValue {
    font-size: 26px;
    font-weight: 700;
    color: #0284c7;
}

QLabel#KpiSuccess {
    font-size: 26px;
    font-weight: 700;
    color: #10b981;
}

QLabel#KpiWarning {
    font-size: 26px;
    font-weight: 700;
    color: #f59e0b;
}

QPushButton {
    background-color: #0284c7;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 9px 16px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #0ea5e9;
}

QPushButton:disabled {
    background-color: #cbd5e1;
    color: #64748b;
}

QPushButton#SecondaryBtn {
    background-color: #e2e8f0;
    color: #0f172a;
    border: 1px solid #cbd5e1;
}

QPushButton#SecondaryBtn:hover {
    background-color: #cbd5e1;
}

QPushButton#DangerBtn {
    background-color: #ef4444;
    color: #ffffff;
}

QPushButton#DangerBtn:hover {
    background-color: #dc2626;
}

QLineEdit, QComboBox, QTextEdit, QPlainTextEdit, QTextBrowser {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 7px 10px;
}

QTableWidget {
    background-color: #ffffff;
    color: #0f172a;
    gridline-color: #e2e8f0;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    selection-background-color: #0284c7;
    selection-color: #ffffff;
}

QHeaderView::section {
    background-color: #f8fafc;
    color: #334155;
    padding: 7px 8px;
    border: none;
    border-bottom: 1px solid #cbd5e1;
    font-weight: 600;
}

QProgressBar {
    background-color: #e2e8f0;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    text-align: center;
    color: #0f172a;
    height: 20px;
    font-weight: 600;
}

QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10b981, stop:1 #06b6d4);
    border-radius: 7px;
}

QCheckBox {
    spacing: 8px;
    color: #0f172a;
}

QStatusBar {
    background-color: #e2e8f0;
    color: #334155;
    border-top: 1px solid #cbd5e1;
}
"""

APP_QSS = DARK_QSS


def apply_card_shadow(widget: QWidget) -> None:
    """Apply a soft elevation drop shadow to rounded card widgets."""
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(18)
    shadow.setOffset(0, 4)
    shadow.setColor(QColor(0, 0, 0, 80))
    widget.setGraphicsEffect(shadow)
