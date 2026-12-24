"""Tile-grid map + source-footprint map widgets built on the pan/zoom MapCanvas."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from heightpipe.gui import basemap
from heightpipe.gui.widgets.map_canvas import MapCanvas
from heightpipe.pipeline.preview_stage import (
    STATUS_EMPTY,
    STATUS_FAILED,
    STATUS_MISSING,
    STATUS_OVERFLOW,
    STATUS_READY,
    DatasetPreviewModel,
)
from heightpipe.pipeline.source_footprint import SourceFootprint, footprints_bounds

STATUS_COLORS = {
    STATUS_READY: QColor("#2f7fc1"),
    STATUS_EMPTY: QColor("#94a3b8"),
    STATUS_OVERFLOW: QColor("#dc2626"),
    STATUS_FAILED: QColor("#b45309"),
    STATUS_MISSING: QColor("#eab308"),
}
PLANNED_COLOR = QColor("#3b6f9c")
FOOTPRINT_COLORS = {
    "raster": (QColor("#22d3ee"), QColor(34, 211, 238, 60)),
    "lidar": (QColor("#a78bfa"), QColor(167, 139, 250, 60)),
    "prepared": (QColor("#fbbf24"), QColor(251, 191, 36, 50)),
}
CELL_ALPHA = 205
MAP_HINT = "Wheel zooms · drag pans · click selects a tile · R resets"


class MapView(MapCanvas):
    """Pan/zoom planned tile grid with status colours, bounds/footprints and tile clicks."""

    tileClicked = Signal(int, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(200)
        self.setMaximumHeight(300)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._model: DatasetPreviewModel | None = None
        self._selected: tuple[int, int] | None = None
        self._by_tile: dict[tuple[int, int], object] = {}
        self._footprints: tuple[SourceFootprint, ...] = ()
        self._planned = False

    # ------------------------------------------------------------------ content
    def set_model(
        self,
        model: DatasetPreviewModel | None,
        selected: tuple[int, int] | None = None,
        *,
        footprints: tuple[SourceFootprint, ...] | list[SourceFootprint] | None = None,
        planned: bool = False,
    ) -> None:
        """Show a preview/plan model, optional source footprints and the selected tile."""
        if footprints is not None:
            self._footprints = tuple(footprints)
        model_changed = model is not self._model or bool(planned) != self._planned
        self._model = model
        self._selected = selected
        self._planned = bool(planned)
        self._by_tile = {(entry.x, entry.y): entry for entry in model.entries} if model else {}
        if model is None:
            self._fit_bounds = None
            self.update()
            return
        tr = model.plan.tile_range
        self.set_fit_bounds(
            *basemap.plan_cells_world_rect(model.plan.zoom, tr.min_x, tr.min_y, tr.max_x, tr.max_y)
        )
        if model_changed or self._fit_mode:
            self.fit_view()
        else:
            self.update()

    def set_footprints(
        self, footprints: tuple[SourceFootprint, ...] | list[SourceFootprint]
    ) -> None:
        """Update the source footprint outlines drawn over the tile grid."""
        self._footprints = tuple(footprints)
        self.update()

    def set_selected(self, selected: tuple[int, int] | None) -> None:
        """Highlight one tile cell."""
        self._selected = selected
        self.update()

    # ------------------------------------------------------------------ helpers
    def _has_content(self) -> bool:
        return self._model is not None

    def _cell_at_world(self, wx: float, wy: float) -> tuple[int, int] | None:
        if self._model is None:
            return None
        plan = self._model.plan
        tr = plan.tile_range
        count = float(2**plan.zoom)
        col = int(math.floor(wx * count)) - tr.min_x
        row = int(math.floor(wy * count)) - tr.min_y
        if 0 <= col < tr.columns and 0 <= row < tr.rows:
            return tr.min_x + col, tr.min_y + row
        return None

    def _world_rect_to_screen(self, x0: float, y0: float, x1: float, y1: float) -> QRectF:
        sx0, sy0 = self.transform.world_to_screen(x0, y0)
        sx1, sy1 = self.transform.world_to_screen(x1, y1)
        return QRectF(sx0, sy0, sx1 - sx0, sy1 - sy0)

    def _tile_screen_rect(self, x: int, y: int) -> QRectF:
        assert self._model is not None
        wx0, wy0, wx1, wy1 = basemap.tile_world_rect(self._model.plan.zoom, x, y)
        return self._world_rect_to_screen(wx0, wy0, wx1, wy1)

    # ------------------------------------------------------------------ events
    def _on_click(self, pos: QPointF) -> None:
        wx, wy = self.transform.screen_to_world(pos.x(), pos.y())
        cell = self._cell_at_world(wx, wy)
        if cell is not None:
            self._selected = cell
            self.tileClicked.emit(cell[0], cell[1])
            self.update()

    def _on_hover(self, pos: QPointF) -> None:
        if self._model is None:
            self.setToolTip("")
            return
        wx, wy = self.transform.screen_to_world(pos.x(), pos.y())
        cell = self._cell_at_world(wx, wy)
        if cell is None:
            self.setToolTip("")
            return
        entry = self._by_tile.get(cell)
        if entry is None:
            self.setToolTip("")
            return
        span = ""
        if entry.elevation_range is not None:
            span = f" · z {entry.min_elevation:.2f}..{entry.max_elevation:.2f} m"
        self.setToolTip(f"Tile x={entry.x}, y={entry.y} — {entry.label}{span}")

    # ------------------------------------------------------------------ painting
    def paint_empty(self, painter: QPainter) -> None:
        painter.setPen(QColor("#cbd5e1"))
        painter.drawText(
            self.rect(),
            Qt.AlignmentFlag.AlignCenter,
            "No tile map yet — prepare the DEM, then adjust the plan.",
        )

    def paint_overlay(self, painter: QPainter) -> None:
        model = self._model
        if model is None:
            return
        cell_px = self.transform.scale / float(2**model.plan.zoom)
        draw_grid = cell_px >= 3.0
        view_rect = QRectF(self.rect())
        for entry in model.entries:
            rect = self._tile_screen_rect(entry.x, entry.y)
            if not rect.intersects(view_rect):
                continue
            color = STATUS_COLORS.get(entry.status, QColor("#64748b"))
            if self._planned and entry.status == STATUS_MISSING:
                color = PLANNED_COLOR
            fill = QColor(color)
            fill.setAlpha(CELL_ALPHA)
            painter.fillRect(rect, fill)
            if draw_grid:
                painter.setPen(QPen(QColor("#0f172a"), 0.6))
                painter.drawRect(rect)
        for footprint in self._footprints:
            self._paint_footprint(painter, footprint)
        x0, y0, x1, y1 = basemap.bounds_to_world(model.plan.bounds)
        overlay = self._world_rect_to_screen(x0, y0, x1, y1)
        painter.setPen(QPen(QColor("#fbbf24"), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(overlay)
        if self._selected is not None:
            sx, sy = self._selected
            if model.entry(sx, sy) is not None:
                selected_rect = self._tile_screen_rect(sx, sy)
                painter.setPen(QPen(QColor("#ffffff"), 2))
                painter.drawRect(selected_rect)
        self._paint_hint(painter)

    def _paint_footprint(self, painter: QPainter, footprint: SourceFootprint) -> None:
        edge, fill = FOOTPRINT_COLORS.get(footprint.kind, FOOTPRINT_COLORS["raster"])
        wx0, wy0, wx1, wy1 = basemap.bounds_to_world(footprint.bounds)
        rect = self._world_rect_to_screen(wx0, wy0, wx1, wy1)
        fill_color = QColor(fill)
        painter.fillRect(rect, fill_color)
        pen = QPen(edge, 1.8, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)
        if rect.width() >= 54.0 and rect.height() >= 18.0 and len(self._footprints) <= 12:
            painter.setPen(QColor("#f8fafc"))
            label_rect = rect.adjusted(4.0, 2.0, -4.0, -2.0)
            text = painter.fontMetrics().elidedText(
                footprint.label, Qt.TextElideMode.ElideMiddle, int(label_rect.width())
            )
            painter.drawText(
                label_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, text
            )

    def _paint_hint(self, painter: QPainter) -> None:
        metrics = painter.fontMetrics()
        width = metrics.horizontalAdvance(MAP_HINT) + 10
        height = metrics.height() + 4
        bottom = self.height() - (metrics.height() + 16 if self._basemap_enabled else 6)
        rect = QRectF(6, bottom - height, width, height)
        painter.fillRect(rect, QColor(15, 23, 42, 190))
        painter.setPen(QColor("#cbd5e1"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, MAP_HINT)


class FootprintView(MapCanvas):
    """Compact pre-run source footprint map (per-file WGS84 boxes + combined bounds)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(170)
        self.setMaximumHeight(200)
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


__all__ = ["FOOTPRINT_COLORS", "STATUS_COLORS", "FootprintView", "MapView"]
