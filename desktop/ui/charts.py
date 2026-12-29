"""Custom QPainter charts and progress ring widgets for Mobile Data Backup Pro."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget


class DonutEncryptionChart(QWidget):
    """Renders an anti-aliased donut chart showing Encrypted vs Standard vaults."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.encrypted_count = 0
        self.plain_count = 0
        self.setMinimumSize(170, 150)

    def set_counts(self, encrypted: int, plain: int) -> None:
        self.encrypted_count = encrypted
        self.plain_count = plain
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        total = self.encrypted_count + self.plain_count
        size = min(self.width(), self.height()) - 28
        rect = QRectF((self.width() - size) / 2, (self.height() - size) / 2, size, size)

        # Base ring
        p.setPen(QPen(QColor("#24344d"), 14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(rect, 0, 360 * 16)

        if total > 0:
            enc_span = int((self.encrypted_count / total) * 360 * 16)
            plain_span = (360 * 16) - enc_span

            if enc_span > 0:
                p.setPen(QPen(QColor("#06b6d4"), 14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(rect, 90 * 16, -enc_span)

            if plain_span > 0:
                p.setPen(QPen(QColor("#f59e0b"), 14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(rect, (90 * 16) - enc_span, -plain_span)

        # Center text
        pct = int((self.encrypted_count / total) * 100) if total > 0 else 0
        p.setPen(QColor("#38bdf8"))
        p.setFont(QFont("Inter", 16, QFont.Weight.Bold))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{pct}%")


class StorageBarChart(QWidget):
    """Renders a horizontal bar chart of recent backup vault sizes."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.bars: list[tuple[str, int, bool]] = []  # (label, bytes, encrypted)
        self.setMinimumHeight(150)

    def set_data(self, bars: list[tuple[str, int, bool]]) -> None:
        self.bars = bars[:5]
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        if not self.bars:
            p.setPen(QColor("#94a3b8"))
            p.setFont(QFont("Inter", 11))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No backup vaults recorded yet.")
            return

        max_val = max((b[1] for b in self.bars), default=1) or 1
        row_h = min(34, max(24, (self.height() - 16) // max(len(self.bars), 1)))
        label_w = 135
        bar_area_w = max(60, self.width() - label_w - 80)

        for idx, (label, size_bytes, encrypted) in enumerate(self.bars):
            y = 8 + idx * row_h
            p.setPen(QColor("#94a3b8"))
            p.setFont(QFont("Inter", 10))
            p.drawText(QRectF(4, y, label_w - 8, row_h), Qt.AlignmentFlag.AlignVCenter, label[:18])

            ratio = size_bytes / max_val
            w = max(6.0, ratio * bar_area_w)
            color = QColor("#0ea5e9") if encrypted else QColor("#10b981")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(label_w, y + 6, w, row_h - 14), 5, 5)

            kb = size_bytes / 1024.0
            size_txt = f"{kb:.1f} KB" if kb < 1024 else f"{kb / 1024:.1f} MB"
            p.setPen(QColor("#cbd5e1"))
            p.drawText(
                QRectF(label_w + w + 8, y, 70, row_h),
                Qt.AlignmentFlag.AlignVCenter,
                size_txt,
            )
