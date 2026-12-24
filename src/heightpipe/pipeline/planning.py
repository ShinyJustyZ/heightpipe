"""Tile-plan estimates for the GUI zoom page: tile counts, resolution, output size."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from heightpipe.config import defaults
from heightpipe.core.models import Bounds
from heightpipe.geo.zoom import resolution_at_zoom, tile_span
from heightpipe.tiling.plan import TilePlan, plan_tiles

DEFAULT_ESTIMATE_BYTES = 20000


def build_tile_plan(bounds: Bounds, zoom: int) -> TilePlan:
    """Public pipeline helper for GUI pages that need the exact tile plan object."""
    return plan_tiles(bounds, zoom)


@dataclass(frozen=True)
class PlanEstimate:
    """What a tile plan at one zoom/format would cover and roughly weigh."""

    zoom: int
    tile_count: int
    columns: int
    rows: int
    ground_resolution_m: float
    tile_span_m: float
    format_name: str
    estimated_bytes: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "zoom": self.zoom,
            "tile_count": self.tile_count,
            "columns": self.columns,
            "rows": self.rows,
            "ground_resolution_m": self.ground_resolution_m,
            "tile_span_m": self.tile_span_m,
            "format": self.format_name,
            "estimated_bytes": self.estimated_bytes,
        }


def estimate_plan(
    bounds: Bounds,
    zoom: int,
    format_name: str = "png",
    *,
    bytes_per_tile: int | None = None,
) -> PlanEstimate:
    """Plan tiles for bounds/zoom and estimate resolution and output size."""
    if format_name not in defaults.ALLOWED_OUTPUT_FORMATS:
        raise ValueError(
            f"format must be one of {defaults.ALLOWED_OUTPUT_FORMATS}, got {format_name!r}"
        )
    plan = build_tile_plan(bounds, zoom)
    center_lat = (bounds.min_z + bounds.max_z) / 2.0
    resolution = resolution_at_zoom(zoom, center_lat)
    if not math.isfinite(resolution):
        resolution = 0.0
    per_tile = (
        int(bytes_per_tile)
        if bytes_per_tile is not None
        else int(defaults.ESTIMATED_TILE_BYTES.get(format_name, DEFAULT_ESTIMATE_BYTES))
    )
    return PlanEstimate(
        zoom=plan.zoom,
        tile_count=plan.tile_count,
        columns=plan.tile_range.columns,
        rows=plan.tile_range.rows,
        ground_resolution_m=resolution,
        tile_span_m=tile_span(plan.zoom),
        format_name=format_name,
        estimated_bytes=plan.tile_count * max(0, per_tile),
    )
