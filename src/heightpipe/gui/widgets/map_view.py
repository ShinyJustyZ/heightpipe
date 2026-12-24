"""Tile-grid map + source-footprint map widgets built on the pan/zoom MapCanvas."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from heightpipe.config.defaults import DEFAULT_TILE_OPACITY
from heightpipe.gui import basemap
from heightpipe.gui.widgets.footprint_view import FOOTPRINT_COLORS, FootprintView
from heightpipe.gui.widgets.map_canvas import MapCanvas
from heightpipe.pipeline.preview_stage import (
    STATUS_EMPTY,
    STATUS_FAILED,
    STATUS_MISSING,
    STATUS_OVERFLOW,
    STATUS_READY,
    DatasetPreviewModel,
    PlannedGridModel,
)
from heightpipe.pipeline.source_footprint import SourceFootprint

# Dark, saturated status fills keep the tile grid readable over the light OSM basemap (KI-20).
STATUS_COLORS = {
    STATUS_READY: QColor("#1565b8"),
    STATUS_EMPTY: QColor("#5b6b7f"),
    STATUS_OVERFLOW: QColor("#b42318"),
    STATUS_FAILED: QColor("#b45309"),
    STATUS_MISSING: QColor("#ca8a04"),
    # Verify report statuses (KI-22).
    "ok": QColor("#15803d"),
    "corrupt": QColor("#b42318"),
    "unexpected": QColor("#7e22ce"),
    "skipped_empty": QColor("#475569"),
}
PLANNED_COLOR = QColor("#1b5f97")
MAP_HINT = "Wheel zoom · drag pan · click selects · R reset"
_GRID_PEN = QPen(QColor(11, 18, 32, 220), 1.0)
_STATUS_PRIORITY = {
    STATUS_OVERFLOW: 6,
    "corrupt": 6,
    STATUS_FAILED: 5,
    "unexpected": 5,
    STATUS_MISSING: 4,
    "ok": 2,
    STATUS_READY: 2,
    "skipped_empty": 1,
    STATUS_EMPTY: 1,
}


class MapView(MapCanvas):
    """Pan/zoom planned tile grid with status colours, bounds/footprints and tile clicks."""

    tileClicked = Signal(int, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(240)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._model: DatasetPreviewModel | PlannedGridModel | None = None
        self._selected: tuple[int, int] | None = None
        self._by_tile: dict[tuple[int, int], object] = {}
        self._footprints: tuple[SourceFootprint, ...] = ()
        self._planned = False
        self._tile_opacity = float(DEFAULT_TILE_OPACITY)
        self._empty_text = "No tile map yet — prepare the DEM, then adjust the plan."

    # ------------------------------------------------------------------ content
    def set_model(
        self,
        model: DatasetPreviewModel | PlannedGridModel | None,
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

    def set_empty_text(self, text: str) -> None:
        """Message shown (word-wrapped) while the map has no model."""
        self._empty_text = str(text)
        self.update()

    def set_selected(self, selected: tuple[int, int] | None) -> None:
        """Highlight one tile cell."""
        if selected == self._selected:
            return
        self._selected = selected
        self.update()

    def selected(self) -> tuple[int, int] | None:
        """Currently highlighted tile cell, if any."""
        return self._selected

    def set_tile_opacity(self, opacity: float) -> None:
        """Set the tile-status fill opacity in [0, 1] (basemap shows through when lowered)."""
        self._tile_opacity = max(0.0, min(1.0, float(opacity)))
        self.update()

    @property
    def tile_opacity(self) -> float:
        return self._tile_opacity

    def ensure_tile_visible(self, x: int, y: int) -> None:
        """Centre the view on a tile when it is outside the current viewport."""
        if self._model is None:
            return
        self.transform.width = float(max(1, self.width()))
        self.transform.height = float(max(1, self.height()))
        rect = self._tile_screen_rect(x, y)
        if QRectF(self.rect()).intersects(rect):
            return
        wx0, wy0, wx1, wy1 = basemap.tile_world_rect(self._model.plan.zoom, x, y)
        self.transform.center_x = (wx0 + wx1) / 2.0
        self.transform.center_y = (wy0 + wy1) / 2.0
        self._fit_mode = False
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
            entry = self._model.entry(*cell)
        if entry is None:
            self.setToolTip("")
            return
        label = "planned" if self._planned and entry.status == STATUS_MISSING else entry.label
        span = ""
        if entry.elevation_range is not None:
            span = f" · z {entry.min_elevation:.2f}..{entry.max_elevation:.2f} m"
        reason = f" · {entry.reason}" if entry.reason else ""
        self.setToolTip(f"Tile x={entry.x}, y={entry.y} — {label}{span}{reason}")

    # ------------------------------------------------------------------ painting
    def paint_empty(self, painter: QPainter) -> None:
        painter.setPen(QColor("#cbd5e1"))
        flags = Qt.AlignmentFlag.AlignCenter.value | Qt.TextFlag.TextWordWrap.value
        rect = QRectF(self.rect()).adjusted(16.0, 16.0, -16.0, -16.0)
        painter.drawText(rect, flags, self._empty_text)

    def paint_overlay(self, painter: QPainter) -> None:
        model = self._model
        if model is None:
            return
        cell_px = self.transform.scale / float(2**model.plan.zoom)
        self._paint_visible_cells(painter, model, cell_px)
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
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor("#0f172a"), 4))
                painter.drawRect(selected_rect)
                painter.setPen(QPen(QColor("#ffffff"), 2))
                painter.drawRect(selected_rect)
        self._paint_hint(painter)

    def _cell_color(self, status: str) -> QColor:
        color = STATUS_COLORS.get(status, QColor("#64748b"))
        if self._planned and status == STATUS_MISSING:
            color = PLANNED_COLOR
        fill = QColor(color)
        fill.setAlpha(max(0, min(255, int(round(255.0 * self._tile_opacity)))))
        return fill

    def _visible_cell_bounds(
        self, model: DatasetPreviewModel | PlannedGridModel
    ) -> tuple[int, int, int, int] | None:
        """Visible (col0, col1, row0, row1) offsets inside the plan's tile range."""
        tr = model.plan.tile_range
        count = float(2**model.plan.zoom)
        x0, y0, x1, y1 = self.transform.visible_world()
        col0 = max(0, int(math.floor(x0 * count)) - tr.min_x)
        col1 = min(tr.columns - 1, int(math.floor(x1 * count)) - tr.min_x)
        row0 = max(0, int(math.floor(y0 * count)) - tr.min_y)
        row1 = min(tr.rows - 1, int(math.floor(y1 * count)) - tr.min_y)
        if col0 > col1 or row0 > row1:
            return None
        return col0, col1, row0, row1

    def _paint_visible_cells(
        self,
        painter: QPainter,
        model: DatasetPreviewModel | PlannedGridModel,
        cell_px: float,
    ) -> None:
        bounds = self._visible_cell_bounds(model)
        if bounds is None:
            return
        col0, col1, row0, row1 = bounds
        plan = model.plan
        tr = plan.tile_range
        count = float(2**plan.zoom)
        if self._planned and not self._by_tile:
            # Uniform planned grid: one rectangle regardless of the tile count (KI-21).
            wx0, wy0, wx1, wy1 = basemap.plan_cells_world_rect(
                plan.zoom,
                tr.min_x + col0,
                tr.min_y + row0,
                tr.min_x + col1,
                tr.min_y + row1,
            )
            rect = self._world_rect_to_screen(wx0, wy0, wx1, wy1)
            painter.fillRect(rect, self._cell_color(STATUS_MISSING))
            if cell_px >= 3.0:
                self._paint_grid_lines(painter, plan, col0, col1, row0, row1)
            return
        if cell_px < 1.0:
            self._paint_bucketed(painter, model, col0, col1, row0, row1, cell_px)
            return
        draw_grid = cell_px >= 3.0
        cx, cy = self.transform.center_x, self.transform.center_y
        scale = self.transform.scale
        half_w = self.transform.width / 2.0
        half_h = self.transform.height / 2.0
        for row in range(row0, row1 + 1):
            y = tr.min_y + row
            sy0 = (y / count - cy) * scale + half_h
            for col in range(col0, col1 + 1):
                x = tr.min_x + col
                entry = self._by_tile.get((x, y))
                if entry is None:
                    continue
                sx0 = (x / count - cx) * scale + half_w
                rect = QRectF(sx0, sy0, cell_px, cell_px)
                painter.fillRect(rect, self._cell_color(entry.status))
                if draw_grid:
                    painter.setPen(_GRID_PEN)
                    painter.drawRect(rect)

    def _paint_bucketed(
        self,
        painter: QPainter,
        model: DatasetPreviewModel | PlannedGridModel,
        col0: int,
        col1: int,
        row0: int,
        row1: int,
        cell_px: float,
    ) -> None:
        """Aggregate sub-pixel tiles into pixel-sized buckets (keeps huge maps smooth)."""
        tr = model.plan.tile_range
        step = max(1, int(math.ceil(1.0 / max(cell_px, 1e-9))))
        buckets: dict[tuple[int, int], str] = {}
        for (x, y), entry in self._by_tile.items():
            col = x - tr.min_x
            row = y - tr.min_y
            if col < col0 or col > col1 or row < row0 or row > row1:
                continue
            key = (col // step, row // step)
            previous = buckets.get(key)
            if previous is None or _STATUS_PRIORITY.get(entry.status, 0) > _STATUS_PRIORITY.get(
                previous, 0
            ):
                buckets[key] = entry.status
        count = float(2**model.plan.zoom)
        for (bucket_col, bucket_row), status in buckets.items():
            col = tr.min_x + bucket_col * step
            row = tr.min_y + bucket_row * step
            end_col = min(tr.min_x + col1, col + step - 1)
            end_row = min(tr.min_y + row1, row + step - 1)
            rect = self._world_rect_to_screen(
                col / count,
                row / count,
                (end_col + 1) / count,
                (end_row + 1) / count,
            )
            painter.fillRect(rect, self._cell_color(status))

    def _paint_grid_lines(
        self,
        painter: QPainter,
        plan,
        col0: int,
        col1: int,
        row0: int,
        row1: int,
    ) -> None:
        tr = plan.tile_range
        count = float(2**plan.zoom)
        cx, cy = self.transform.center_x, self.transform.center_y
        scale = self.transform.scale
        half_w = self.transform.width / 2.0
        half_h = self.transform.height / 2.0
        left = (tr.min_x + col0) / count
        right = (tr.min_x + col1 + 1) / count
        top = (tr.min_y + row0) / count
        bottom = (tr.min_y + row1 + 1) / count
        sx0 = (left - cx) * scale + half_w
        sx1 = (right - cx) * scale + half_w
        sy0 = (top - cy) * scale + half_h
        sy1 = (bottom - cy) * scale + half_h
        painter.setPen(_GRID_PEN)
        for col in range(col0, col1 + 2):
            sx = ((tr.min_x + col) / count - cx) * scale + half_w
            painter.drawLine(QPointF(sx, sy0), QPointF(sx, sy1))
        for row in range(row0, row1 + 2):
            sy = ((tr.min_y + row) / count - cy) * scale + half_h
            painter.drawLine(QPointF(sx0, sy), QPointF(sx1, sy))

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
        max_text = max(20, self.width() - 26)
        text = metrics.elidedText(MAP_HINT, Qt.TextElideMode.ElideRight, max_text)
        width = min(float(self.width() - 12), metrics.horizontalAdvance(text) + 10.0)
        height = metrics.height() + 4.0
        reserve = max(metrics.height() + 16, self.attribution_reserved_height() + 8)
        bottom = self.height() - (reserve if self._basemap_enabled else 6)
        rect = QRectF(6, bottom - height, width, height)
        painter.fillRect(rect, QColor(15, 23, 42, 190))
        painter.setPen(QColor("#cbd5e1"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)


__all__ = ["FOOTPRINT_COLORS", "STATUS_COLORS", "FootprintView", "MapView"]
