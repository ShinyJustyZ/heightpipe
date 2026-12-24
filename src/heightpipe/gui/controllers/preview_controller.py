"""Pure preview-page helpers: pick a default tile, format dataset/tile details (no Qt)."""

from __future__ import annotations

from heightpipe.pipeline.preview_stage import (
    STATUS_OVERFLOW,
    STATUS_READY,
    DatasetPreviewModel,
    TileMapEntry,
)
from heightpipe.preview.tiles import TilePreview
from heightpipe.util.humanize import format_bytes


def default_preview_tile(model: DatasetPreviewModel) -> tuple[int, int] | None:
    """Prefer the first ready tile for viewing; otherwise the first overflow or planned tile."""
    ready = model.entries_by_status(STATUS_READY)
    if ready:
        return ready[0].x, ready[0].y
    overflow = model.entries_by_status(STATUS_OVERFLOW)
    if overflow:
        return overflow[0].x, overflow[0].y
    if model.entries:
        return model.entries[0].x, model.entries[0].y
    return None


def format_preview_summary(model: DatasetPreviewModel) -> str:
    """Multi-line dataset/map summary shown above the tile map."""
    counts = model.counts
    lines = [
        f"Dataset: {model.dataset_dir}",
        f"Format: {model.format_name.upper()}  ·  Zoom: {model.zoom}  ·  "
        f"Planned tiles: {model.total_tiles}  ·  Ground resolution: "
        f"{model.ground_resolution_m:.3f} m/px",
        f"Tiles on disk: {counts.get('ready', 0)}  ·  empty skipped: "
        f"{counts.get('empty', 0)}  ·  overflow rejected: {counts.get('overflow', 0)}  ·  "
        f"failed: {counts.get('failed', 0)}  ·  missing: {counts.get('missing', 0)}",
        f"Bounds (WGS84): {model.bounds_text}",
    ]
    if model.unexpected_count:
        lines.append(f"Unexpected extra tile files: {model.unexpected_count}")
    overflow = model.entries_by_status(STATUS_OVERFLOW)
    if overflow:
        first = overflow[0]
        span = (
            f" ({first.min_elevation:.2f}..{first.max_elevation:.2f} m)"
            if first.elevation_range
            else ""
        )
        lines.append(
            f"Overflow tiles are red on the map: {len(overflow)} rejected{span}; "
            "click a red cell for its min/max elevation."
        )
    return "\n".join(lines)


def format_tile_details(tile: TilePreview) -> str:
    """One-tile stats shown under the preview image."""
    stats = tile.stats
    if stats.min_elevation is None or stats.max_elevation is None:
        elev = "no valid elevation"
    else:
        elev = f"elevation {stats.min_elevation:.3f}..{stats.max_elevation:.3f} m"
    lines = [
        f"Tile: {tile.path.name}  ·  {tile.format_name.upper()}  ·  "
        f"{tile.width}×{tile.height}  ·  {format_bytes(tile.size_bytes)}",
        f"{elev}  ·  NoData {stats.nodata_pixels}/{stats.total_pixels} "
        f"({stats.nodata_fraction * 100:.2f}%)",
    ]
    if tile.format_name == "qet1" and tile.qet1_scale is not None:
        error = tile.qet1_grid_error if tile.qet1_grid_error is not None else 0.0
        lines.append(
            f"QET1 scale {tile.qet1_scale}: quantization limit ±{tile.qet1_error_limit:.4f} m, "
            f"grid residual {error:.6f} m"
        )
    else:
        lines.append("PNG Terrarium precision: 1/256 m (quantization error ≤ 0.003906 m)")
    return "\n".join(lines)


def format_entry_details(entry: TileMapEntry) -> str:
    """Details for an empty/overflow/failed/missing map cell."""
    header = f"Tile x={entry.x}, y={entry.y} — {entry.label}"
    lines = [header]
    if entry.reason:
        lines.append(f"Reason: {entry.reason}")
    if entry.elevation_range is not None:
        lines.append(f"Elevation range: {entry.min_elevation:.3f}..{entry.max_elevation:.3f} m")
    if entry.status == "overflow":
        lines.append(
            "This tile was rejected by the tile format's numeric range limit and was not written."
        )
    elif entry.status == "empty":
        lines.append("Every pixel is NoData — the tile was intentionally skipped.")
    return "\n".join(lines)


__all__ = [
    "default_preview_tile",
    "format_entry_details",
    "format_preview_summary",
    "format_tile_details",
]
