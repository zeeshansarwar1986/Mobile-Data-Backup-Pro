"""Modern dark-slate Qt stylesheet for Mobile Data Backup Pro."""

APP_QSS = """
QMainWindow, QDialog {
    background-color: #0f172a;
    color: #e2e8f0;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

#Sidebar {
    background-color: #111827;
    border-right: 1px solid #1e293b;
}

#BrandTitle {
    color: #f8fafc;
    font-size: 16px;
    font-weight: 700;
    padding: 8px 4px;
}

#BrandSubtitle {
    color: #94a3b8;
    font-size: 11px;
    padding-bottom: 12px;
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
    background-color: #1e293b;
    color: #ffffff;
}

QPushButton#NavButton:checked {
    background-color: #2563eb;
    color: #ffffff;
    font-weight: 600;
}

QFrame#Card {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 10px;
}

QLabel#PageTitle {
    font-size: 20px;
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
    font-size: 24px;
    font-weight: 700;
    color: #38bdf8;
}

QPushButton {
    background-color: #2563eb;
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #1d4ed8;
}

QPushButton:disabled {
    background-color: #334155;
    color: #64748b;
}

QPushButton#SecondaryBtn {
    background-color: #334155;
    color: #e2e8f0;
}

QPushButton#SecondaryBtn:hover {
    background-color: #475569;
}

QPushButton#DangerBtn {
    background-color: #dc2626;
    color: #ffffff;
}

QPushButton#DangerBtn:hover {
    background-color: #b91c1c;
}

QLineEdit, QComboBox, QTextEdit, QPlainTextEdit, QTextBrowser {
    background-color: #0f172a;
    color: #f1f5f9;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px 10px;
}

QTableWidget {
    background-color: #0f172a;
    color: #e2e8f0;
    gridline-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 6px;
    selection-background-color: #1d4ed8;
}

QHeaderView::section {
    background-color: #1e293b;
    color: #cbd5e1;
    padding: 6px 8px;
    border: none;
    border-bottom: 1px solid #334155;
    font-weight: 600;
}

QProgressBar {
    background-color: #0f172a;
    border: 1px solid #334155;
    border-radius: 6px;
    text-align: center;
    color: #f8fafc;
    height: 20px;
}

QProgressBar::chunk {
    background-color: #10b981;
    border-radius: 5px;
}

QCheckBox {
    spacing: 8px;
    color: #e2e8f0;
}
"""
