"""Lightweight profile chart widget (pure QPainter) for before/after elevation cross-sections."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from heightpipe.preview.profile import Profile

Series = tuple[str, Profile, str]


class ProfileChart(QWidget):
    """Draws one or more elevation-vs-distance profiles with NoData line breaks."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(170)
        self._series: list[Series] = []

    def set_series(self, series: Sequence[Series]) -> None:
        """Set chart series as (label, Profile, hex_color) tuples."""
        self._series = list(series)
        self.update()

    def clear(self) -> None:
        self._series = []
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#ffffff"))
        margin_l, margin_r, margin_t, margin_b = 58.0, 16.0, 24.0, 36.0
        plot = QRectF(
            margin_l,
            margin_t,
            max(10.0, self.width() - margin_l - margin_r),
            max(10.0, self.height() - margin_t - margin_b),
        )
        painter.setPen(QPen(QColor("#c3cbd6"), 1))
        painter.drawRect(plot)
        if not self._series:
            painter.setPen(QColor("#5b6b7c"))
            painter.drawText(
                plot,
                Qt.AlignmentFlag.AlignCenter,
                "Drag left-to-right on the preview to draw a cross-section profile.",
            )
            painter.end()
            return
        values = [
            sample.elevation_m
            for _label, profile, _color in self._series
            for sample in profile.samples
            if sample.elevation_m is not None
        ]
        max_distance = max((profile.length_m for _l, profile, _c in self._series), default=0.0)
        if not values or max_distance <= 0.0:
            painter.setPen(QColor("#5b6b7c"))
            painter.drawText(
                plot, Qt.AlignmentFlag.AlignCenter, "Profile has no valid elevation samples."
            )
            painter.end()
            return
        low, high = min(values), max(values)
        if high - low < 1e-6:
            low -= 1.0
            high += 1.0
        pad = (high - low) * 0.08
        low -= pad
        high += pad

        def to_point(distance_m: float, value: float) -> QPointF:
            x = plot.left() + (distance_m / max_distance) * plot.width()
            y = plot.bottom() - ((value - low) / (high - low)) * plot.height()
            return QPointF(x, y)

        painter.setPen(QPen(QColor("#e5e9ef"), 1))
        for step in range(1, 4):
            y = plot.top() + plot.height() * step / 4.0
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
        painter.setPen(QColor("#334155"))
        painter.drawText(
            QRectF(2, plot.top() - 6, margin_l - 6, 18),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{high:.2f} m",
        )
        painter.drawText(
            QRectF(2, plot.bottom() - 10, margin_l - 6, 18),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{low:.2f} m",
        )
        painter.drawText(
            QRectF(plot.left(), plot.bottom() + 6, plot.width() / 2.0, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "0 m",
        )
        painter.drawText(
            QRectF(plot.center().x(), plot.bottom() + 6, plot.width() / 2.0, 20),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{max_distance:.1f} m",
        )
        legend_x = plot.left()
        for label, profile, color in self._series:
            pen = QPen(QColor(color), 2)
            painter.setPen(pen)
            segment: list[QPointF] = []
            for sample in profile.samples:
                if sample.elevation_m is None:
                    if len(segment) >= 2:
                        painter.drawPolyline(segment)
                    elif len(segment) == 1:
                        painter.drawPoint(segment[0])
                    segment = []
                    continue
                segment.append(to_point(sample.distance_m, sample.elevation_m))
            if len(segment) >= 2:
                painter.drawPolyline(segment)
            elif len(segment) == 1:
                painter.drawPoint(segment[0])
            painter.setPen(QColor("#1f2933"))
            painter.drawText(
                QRectF(legend_x, 4, 180, 16),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                label,
            )
            legend_x += max(110.0, float(painter.fontMetrics().horizontalAdvance(label)) + 36.0)
            painter.setPen(pen)
            painter.drawLine(QPointF(legend_x - 28, 12), QPointF(legend_x - 8, 12))
        painter.end()
