"""Tile-plan estimates for the GUI zoom page: tile counts, resolution, output size."""

from __future__ import annotations

import math
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from heightpipe.config import defaults
from heightpipe.core.models import Bounds
from heightpipe.geo.zoom import resolution_at_zoom, tile_span
from heightpipe.tiling.plan import TilePlan, plan_tiles
from heightpipe.util.humanize import format_bytes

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


def free_bytes_for(path: Path | str) -> int | None:
    """Free bytes on the volume that will hold path (walks up to an existing ancestor)."""
    probe = Path(path).resolve()
    while not probe.exists():
        parent = probe.parent
        if parent == probe:
            return None
        probe = parent
    try:
        return int(shutil.disk_usage(probe).free)
    except OSError:
        return None


@dataclass(frozen=True)
class PreflightReport:
    """Tile-count and output-disk preflight estimate for one plan."""

    estimate: PlanEstimate
    free_bytes: int | None
    required_bytes: int
    tile_limit: int
    exceeds_tile_threshold: bool
    exceeds_disk: bool

    @property
    def needs_force(self) -> bool:
        return self.exceeds_tile_threshold or self.exceeds_disk

    def reasons(self) -> list[str]:
        items: list[str] = []
        if self.exceeds_tile_threshold:
            items.append(
                f"{self.estimate.tile_count:,} tiles is above the configured preflight "
                f"limit of {self.tile_limit:,}"
            )
        if self.exceeds_disk:
            items.append(
                f"estimated output {format_bytes(self.required_bytes)} exceeds free space "
                f"{format_bytes(self.free_bytes or 0)} on the output volume"
            )
        return items

    def summary_text(self) -> str:
        free_text = format_bytes(self.free_bytes) if self.free_bytes is not None else "unavailable"
        return (
            f"preflight estimate: {self.estimate.tile_count:,} tiles at zoom "
            f"{self.estimate.zoom} ({self.estimate.format_name.upper()}), about "
            f"{format_bytes(self.estimate.estimated_bytes)}; free space on output volume: "
            f"{free_text}"
        )

    def refusal_message(self) -> str:
        details = "; ".join(self.reasons()) or "plan exceeds the preflight guard"
        return (
            f"preflight guard: {details} — pass --force to continue or choose a lower zoom / "
            "another output folder"
        )


def check_plan_preflight(
    out_root: Path | str,
    bounds: Bounds,
    zoom: int,
    format_name: str = "png",
    *,
    bytes_per_tile: int | None = None,
    tile_limit: int | None = None,
) -> PreflightReport:
    """Estimate plan size and compare it with the tile threshold and free output disk space."""
    estimate = estimate_plan(bounds, zoom, format_name, bytes_per_tile=bytes_per_tile)
    limit = int(defaults.PREFLIGHT_MAX_TILES if tile_limit is None else tile_limit)
    required = int(estimate.estimated_bytes * float(defaults.PREFLIGHT_DISK_HEADROOM))
    free = free_bytes_for(out_root)
    exceeds_disk = free is not None and free < required
    return PreflightReport(
        estimate=estimate,
        free_bytes=free,
        required_bytes=required,
        tile_limit=limit,
        exceeds_tile_threshold=estimate.tile_count > limit,
        exceeds_disk=exceeds_disk,
    )


__all__ = [
    "PlanEstimate",
    "PreflightReport",
    "build_tile_plan",
    "check_plan_preflight",
    "estimate_plan",
    "free_bytes_for",
]
