"""Lightweight profile chart widget (pure QPainter) with hover guide, readout and sync signal."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from heightpipe.preview.profile import Profile, sample_at_distance

Series = tuple[str, Profile, str]
MARGIN_L, MARGIN_R, MARGIN_T, MARGIN_B = 58.0, 16.0, 24.0, 36.0


class ProfileChart(QWidget):
    """Draws elevation-vs-distance profiles with NoData breaks and a hover readout.

    Hovering emits `hovered(distance_m)` for the linked map/tile marker and `hovered(None)` when
    the cursor leaves; a vertical guide, elevation dot(s) and a tooltip box are painted.
    """

    hovered = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(170)
        self.setMouseTracking(True)
        self._series: list[Series] = []
        self._hover_distance: float | None = None

    @property
    def hover_distance(self) -> float | None:
        return self._hover_distance

    def set_series(self, series: Sequence[Series]) -> None:
        """Set chart series as (label, Profile, hex_color) tuples."""
        self._set_hover(None)
        self._series = list(series)
        self.update()

    def clear(self) -> None:
        self._set_hover(None)
        self._series = []
        self.update()

    # ------------------------------------------------------------------ geometry
    def _plot_rect(self) -> QRectF:
        return QRectF(
            MARGIN_L,
            MARGIN_T,
            max(10.0, self.width() - MARGIN_L - MARGIN_R),
            max(10.0, self.height() - MARGIN_T - MARGIN_B),
        )

    def _scale(self) -> tuple[QRectF, float, float, float] | None:
        if not self._series:
            return None
        values = [
            sample.elevation_m
            for _label, profile, _color in self._series
            for sample in profile.samples
            if sample.elevation_m is not None
        ]
        max_distance = max((profile.length_m for _l, profile, _c in self._series), default=0.0)
        if not values or max_distance <= 0.0:
            return None
        low, high = min(values), max(values)
        if high - low < 1e-6:
            low -= 1.0
            high += 1.0
        pad = (high - low) * 0.08
        return self._plot_rect(), low - pad, high + pad, max_distance

    def _set_hover(self, distance: float | None) -> None:
        if distance == self._hover_distance:
            return
        self._hover_distance = distance
        self.hovered.emit(distance)
        self.update()

    # ------------------------------------------------------------------ events
    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        scale = self._scale()
        if scale is None:
            self._set_hover(None)
            return
        plot, _low, _high, max_distance = scale
        pos = event.position()
        inside = (
            plot.left() - 2.0 <= pos.x() <= plot.right() + 2.0
            and plot.top() - 6.0 <= pos.y() <= plot.bottom() + 6.0
        )
        if not inside:
            self._set_hover(None)
            return
        fraction = (pos.x() - plot.left()) / max(1.0, plot.width())
        distance = max(0.0, min(max_distance, fraction * max_distance))
        self._set_hover(round(distance, 6))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._set_hover(None)
        super().leaveEvent(event)

    # ------------------------------------------------------------------ painting
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#ffffff"))
        plot = self._plot_rect()
        painter.setPen(QPen(QColor("#c3cbd6"), 1))
        painter.drawRect(plot)
        scale = self._scale()
        if scale is None:
            message = (
                "Drag left-to-right on the preview to draw a cross-section profile."
                if not self._series
                else "Profile has no valid elevation samples."
            )
            painter.setPen(QColor("#5b6b7c"))
            painter.drawText(plot, Qt.AlignmentFlag.AlignCenter, message)
            painter.end()
            return
        _plot, low, high, max_distance = scale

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
            QRectF(2, plot.top() - 6, MARGIN_L - 6, 18),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{high:.2f} m",
        )
        painter.drawText(
            QRectF(2, plot.bottom() - 10, MARGIN_L - 6, 18),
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
        if self._hover_distance is not None:
            self._paint_hover(painter, plot, low, high, max_distance, to_point)
        painter.end()

    def _paint_hover(self, painter, plot, low, high, max_distance, to_point) -> None:
        distance = float(self._hover_distance if self._hover_distance is not None else 0.0)
        x = plot.left() + (distance / max_distance) * plot.width()
        guide = QPen(QColor("#475569"), 1.2, Qt.PenStyle.DashLine)
        painter.setPen(guide)
        painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
        lines = [f"{distance:.2f} m"]
        for label, profile, color in self._series:
            sample = sample_at_distance(profile, distance)
            if sample is None or sample.elevation_m is None:
                lines.append(f"{label}: NoData")
                continue
            point = to_point(distance, sample.elevation_m)
            painter.setPen(QPen(QColor("#ffffff"), 2))
            painter.setBrush(QColor(color))
            painter.drawEllipse(point, 4.5, 4.5)
            lines.append(f"{label}: {sample.elevation_m:.2f} m")
        metrics = painter.fontMetrics()
        width = max(metrics.horizontalAdvance(line) for line in lines) + 16.0
        height = (metrics.height() + 2.0) * len(lines) + 8.0
        box = QRectF(
            max(plot.left() + 4.0, plot.right() - width - 8.0), plot.top() + 8.0, width, height
        )
        painter.setPen(QPen(QColor("#94a3b8"), 1))
        painter.setBrush(QColor(255, 255, 255, 238))
        painter.drawRoundedRect(box, 4.0, 4.0)
        painter.setPen(QColor("#1f2933"))
        for index, line in enumerate(lines):
            line_rect = QRectF(
                box.left() + 8.0,
                box.top() + 4.0 + index * (metrics.height() + 2.0),
                width - 16.0,
                metrics.height() + 2.0,
            )
            painter.drawText(
                line_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line
            )


__all__ = ["ProfileChart", "Series"]
