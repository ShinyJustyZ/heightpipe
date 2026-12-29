"""Verify-report tile map helpers: status model and legend/count caption."""

from __future__ import annotations

from typing import Any

from heightpipe.gui.controllers.verify_controller import (
    TileBrowserRow,
    build_browser_rows,
    ok_tile_count,
)
from heightpipe.pipeline.preview_stage import TileMapEntry, build_status_map_model
from heightpipe.pipeline.verify_stage import VerifyReport


def _compact_entries(report: VerifyReport, rows: list[TileBrowserRow]) -> list[TileMapEntry]:
    """Expand compact OK/skipped rows and append capped issue records (no duplicate OK rows)."""
    entries: list[TileMapEntry] = []
    for y, ranges in sorted(report.ok_rows.items()):
        for start, end in ranges:
            for x in range(start, end + 1):
                entries.append(TileMapEntry(x=x, y=y, status="ok"))
    for y, ranges in sorted(report.skipped_empty_rows.items()):
        for start, end in ranges:
            for x in range(start, end + 1):
                entries.append(
                    TileMapEntry(x=x, y=y, status="skipped_empty", reason="all-NoData tile skipped")
                )
    for row in rows:
        if row.x is None or row.y is None or row.status in ("ok", "skipped_empty"):
            continue
        entries.append(
            TileMapEntry(
                x=row.x,
                y=row.y,
                status=row.status,
                reason=row.reason,
                min_elevation=row.min_elevation,
                max_elevation=row.max_elevation,
            )
        )
    return entries


def build_verify_map_model(
    report: VerifyReport, plan: Any, rows: list[TileBrowserRow] | None = None
) -> Any:
    """Build a tile-status map model once from compact report rows + capped issue records."""
    if rows is None:
        rows = build_browser_rows(report)
    if report.ok_rows or report.skipped_empty_rows:
        entries = _compact_entries(report, rows)
    else:
        entries = [
            TileMapEntry(
                x=row.x,
                y=row.y,
                status=row.status,
                reason=row.reason,
                min_elevation=row.min_elevation,
                max_elevation=row.max_elevation,
            )
            for row in rows
            if row.x is not None and row.y is not None
        ]
    return build_status_map_model(
        report.dataset_dir,
        plan,
        report.format_name,
        entries,
        unexpected_count=report.unexpected_count,
    )


def verify_map_caption(report: VerifyReport, rows: list[TileBrowserRow] | None = None) -> str:
    """Legend/count caption from report aggregates (never rebuilds browser rows)."""
    return (
        f"Verify tile map: OK {ok_tile_count(report)} · corrupt {report.corrupt_count} · "
        f"missing {report.missing_count} · unexpected {report.unexpected_count} · "
        f"skipped empty {report.skipped_empty} · click a tile to select its row"
    )


__all__ = ["build_verify_map_model", "verify_map_caption"]
