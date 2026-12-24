"""Verify-report tile map helpers: status model and legend/count caption."""

from __future__ import annotations

from typing import Any

from heightpipe.gui.controllers.verify_controller import build_browser_rows, ok_tile_count
from heightpipe.pipeline.preview_stage import TileMapEntry, build_status_map_model
from heightpipe.pipeline.verify_stage import VerifyReport


def build_verify_map_model(report: VerifyReport, plan: Any) -> Any:
    """Build a tile-status map model (OK/corrupt/missing/unexpected/skipped) from a report."""
    entries: list[TileMapEntry] = []
    for row in build_browser_rows(report):
        if row.x is None or row.y is None:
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
    return build_status_map_model(
        report.dataset_dir,
        plan,
        report.format_name,
        entries,
        unexpected_count=len(report.unexpected),
    )


def verify_map_caption(report: VerifyReport) -> str:
    """Legend/count caption for the Verify report tile map (no double counting)."""
    rows = build_browser_rows(report)
    counts = {
        "ok": 0,
        "corrupt": 0,
        "missing": 0,
        "unexpected": len(report.unexpected),
        "skipped_empty": 0,
    }
    for row in rows:
        if row.status in counts and row.status != "unexpected":
            counts[row.status] += 1
    # Legacy reports without per-tile records only carry report-level counts.
    if not report.tiles:
        counts["skipped_empty"] = report.skipped_empty
        counts["ok"] = ok_tile_count(report)
        counts["missing"] = len(report.missing)
        counts["corrupt"] = len(report.corrupt)
    return (
        f"Verify tile map: OK {counts['ok']} · corrupt {counts['corrupt']} · "
        f"missing {counts['missing']} · unexpected {counts['unexpected']} · "
        f"skipped empty {counts['skipped_empty']} · click a tile to select its row"
    )


__all__ = ["build_verify_map_model", "verify_map_caption"]
