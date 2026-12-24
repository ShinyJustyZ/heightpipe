"""Source-footprint map widget: per-file WGS84 boxes, combined bounds and basemap."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from heightpipe.gui import basemap
from heightpipe.gui.widgets.map_canvas import MapCanvas
from heightpipe.pipeline.source_footprint import SourceFootprint, footprints_bounds

FOOTPRINT_COLORS = {
    "raster": (QColor("#22d3ee"), QColor(34, 211, 238, 60)),
    "lidar": (QColor("#a78bfa"), QColor(167, 139, 250, 60)),
    "prepared": (QColor("#fbbf24"), QColor(251, 191, 36, 50)),
}


class FootprintView(MapCanvas):
    """Pre-run source footprint map (per-file WGS84 boxes + combined bounds)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(240)
        self._footprints: tuple[SourceFootprint, ...] = ()

    def _has_content(self) -> bool:
        return bool(self._footprints)

    def set_footprints(
        self, footprints: tuple[SourceFootprint, ...] | list[SourceFootprint]
    ) -> None:
        """Show footprints and fit the view to their combined WGS84 bounds."""
        self._footprints = tuple(footprints)
        combined = footprints_bounds(self._footprints)
        if combined is None:
            self._fit_bounds = None
            self.update()
            return
        x0, y0, x1, y1 = basemap.bounds_to_world(combined)
        self.set_fit_bounds(x0, y0, x1, y1)
        if self._fit_mode or not self.isVisible():
            self.fit_view()
        else:
            self.update()

    def paint_empty(self, painter: QPainter) -> None:
        painter.setPen(QColor("#cbd5e1"))
        painter.drawText(
            self.rect(),
            Qt.AlignmentFlag.AlignCenter,
            "No source footprint yet — inspect a source folder with a CRS.",
        )

    def paint_overlay(self, painter: QPainter) -> None:
        combined = footprints_bounds(self._footprints)
        for footprint in self._footprints:
            edge, fill = FOOTPRINT_COLORS.get(footprint.kind, FOOTPRINT_COLORS["raster"])
            x0, y0, x1, y1 = basemap.bounds_to_world(footprint.bounds)
            sx0, sy0 = self.transform.world_to_screen(x0, y0)
            sx1, sy1 = self.transform.world_to_screen(x1, y1)
            rect = QRectF(sx0, sy0, max(2.0, sx1 - sx0), max(2.0, sy1 - sy0))
            painter.fillRect(rect, fill)
            painter.setPen(QPen(edge, 1.8))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect)
            if rect.width() >= 60.0 and rect.height() >= 18.0:
                painter.setPen(QColor("#f8fafc"))
                text = painter.fontMetrics().elidedText(
                    footprint.label, Qt.TextElideMode.ElideMiddle, int(rect.width() - 8)
                )
                painter.drawText(rect.adjusted(4, 2, -4, -2), Qt.AlignmentFlag.AlignCenter, text)
        if combined is not None and len(self._footprints) > 1:
            x0, y0, x1, y1 = basemap.bounds_to_world(combined)
            sx0, sy0 = self.transform.world_to_screen(x0, y0)
            sx1, sy1 = self.transform.world_to_screen(x1, y1)
            painter.setPen(QPen(QColor("#fbbf24"), 2, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRectF(sx0, sy0, sx1 - sx0, sy1 - sy0))

    def _on_hover(self, pos: QPointF) -> None:
        wx, wy = self.transform.screen_to_world(pos.x(), pos.y())
        for footprint in reversed(self._footprints):
            x0, y0, x1, y1 = basemap.bounds_to_world(footprint.bounds)
            if x0 <= wx <= x1 and y0 <= wy <= y1:
                self.setToolTip(
                    f"{footprint.label} ({footprint.kind}, EPSG:{footprint.epsg})\n"
                    f"{footprint.bounds.format_bounds_txt()}"
                )
                return
        self.setToolTip("")


__all__ = ["FOOTPRINT_COLORS", "FootprintView"]
