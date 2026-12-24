"""Tiny Low-to-High elevation color legend for the tile preview."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from heightpipe.preview.colormap import TERRAIN_STOPS


class ElevationLegend(QWidget):
    """Horizontal terrain ramp with Low/High labels (and optional min/max values)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("elevationLegend")
        self.setFixedHeight(38)
        self.setMinimumWidth(180)
        self._low: float | None = None
        self._high: float | None = None

    def set_range(self, low: float | None, high: float | None) -> None:
        self._low = float(low) if low is not None else None
        self._high = float(high) if high is not None else None
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        width = self.width()
        left, right = 4.0, width - 4.0
        bar_rect = QRectF(left, 23.0, max(1.0, right - left), 8.0)
        gradient = QLinearGradient(QPointF(bar_rect.left(), 0), QPointF(bar_rect.right(), 0))
        for stop in TERRAIN_STOPS:
            color = QColor(*stop.color)
            gradient.setColorAt(max(0.0, min(1.0, stop.position)), color)
        path = QPainterPath()
        path.addRoundedRect(bar_rect, 4.0, 4.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawPath(path)
        painter.setPen(QColor("#cbd5e1"))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(bar_rect, 4.0, 4.0)
        muted = self._low is None or self._high is None
        painter.setPen(QColor("#64748b" if muted else "#334155"))
        low_text = "Low" if self._low is None else f"Low {self._low:.1f} m"
        high_text = "High" if self._high is None else f"High {self._high:.1f} m"
        text_rect = QRectF(left, 1.0, max(1.0, right - left), 18.0)
        painter.drawText(
            text_rect,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            low_text,
        )
        painter.drawText(
            text_rect,
            int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
            high_text,
        )
        painter.end()


__all__ = ["ElevationLegend"]
