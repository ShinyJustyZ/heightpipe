"""Bounds, missing-tile splitting, result aggregation and report finalization for verification."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from heightpipe.config import defaults
from heightpipe.core.errors import HeightPipeError
from heightpipe.core.paths import bounds_path
from heightpipe.pipeline.bounds_out import bounds_match, parse_bounds_txt
from heightpipe.pipeline.verify_progress import VerifyProgress
from heightpipe.pipeline.verify_report import VerifyReport
from heightpipe.pipeline.verify_tiles import (
    STATUS_OK,
    STATUS_SKIPPED_EMPTY,
    TileVerifyResult,
    missing_result,
)
from heightpipe.tiling.sampler import TileSampler
from heightpipe.tiling.state import TileState, load_dataset_state

TOLERANCE_MARGIN = 0.001
logger = logging.getLogger(__name__)


def check_bounds(report: VerifyReport, expected_bounds: Any, dataset_dir: Path) -> None:
    """Compare bounds.txt on disk with the planned bounds; log what happened."""
    path = bounds_path(dataset_dir)
    logger.info("verify: checking %s", path)
    if not path.is_file():
        logger.warning("verify: bounds.txt is missing at %s", path)
        report.issues.append(f"bounds.txt is missing at {path}")
        return
    try:
        report.bounds_text = path.read_text(encoding="utf-8-sig").strip()
        parsed = parse_bounds_txt(path)
    except (HeightPipeError, OSError, UnicodeDecodeError) as exc:
        logger.warning("verify: bounds.txt is unreadable (%s)", exc)
        report.issues.append(f"bounds.txt is unreadable: {exc}")
        return
    if bounds_match(parsed, expected_bounds):
        report.bounds_ok = True
        logger.info("verify: bounds.txt matches expected bounds")
    else:
        logger.warning("verify: bounds.txt does not match expected bounds")
        report.issues.append(f"bounds.txt does not match expected bounds: {report.bounds_text}")


def keep_issue_record(report: VerifyReport, result: TileVerifyResult) -> None:
    """Append an issue/skipped record when the capped detail budget allows it."""
    if len(report.tiles) < defaults.VERIFY_MAX_TILE_RECORDS:
        report.tiles.append(result)


def _keep_ok_record(report: VerifyReport, result: TileVerifyResult, ok_seen: int) -> int:
    if report.detail == defaults.VERIFY_DETAIL_FULL or (
        report.detail == defaults.VERIFY_DETAIL_SAMPLE
        and ok_seen < defaults.VERIFY_OK_SAMPLE_RECORDS
    ):
        report.tiles.append(result)
    return ok_seen + 1


def split_missing(
    candidates: Iterable[tuple[int, int]],
    total: int,
    zoom: int,
    ext: str,
    dataset_dir: Path,
    sampler: TileSampler | None,
    state: TileState | None,
    reporter: VerifyProgress,
    report: VerifyReport,
) -> None:
    """Stream missing candidates in row order, separating skipped-empty tiles from real gaps."""
    if state is None and sampler is None:
        state = load_dataset_state(dataset_dir)
    if total > 0:
        reporter.start(total, f"checking {total} missing tile candidate(s)")
    for done, (x, y) in enumerate(candidates, start=1):
        rel = f"{zoom}/{x}/{y}{ext}"
        is_empty = False
        if sampler is not None:
            try:
                is_empty = sampler.read_tile(zoom, x, y).is_empty
            except (HeightPipeError, ValueError):
                is_empty = False
        elif state is not None and state.is_empty(x, y):
            is_empty = True
        if is_empty:
            report.skipped_empty += 1
            report.add_skipped_empty(x, y)
            keep_issue_record(
                report,
                missing_result(rel, STATUS_SKIPPED_EMPTY, "all-NoData tile skipped by design"),
            )
        else:
            report.missing_total += 1
            if len(report.missing) < defaults.VERIFY_MAX_REPORT_ITEMS:
                report.missing.append(rel)
            keep_issue_record(report, missing_result(rel, reason="expected tile is missing"))
        reporter.tile(done, f"checked missing {done}/{total}")
    report.missing.sort()


def apply_tile_result(report: VerifyReport, result: TileVerifyResult, ok_seen: int) -> int:
    """Fold one decoded tile result into report aggregates, capped lists and detail records."""
    if result.status != STATUS_OK:
        report.corrupt_total += 1
        if len(report.corrupt) < defaults.VERIFY_MAX_REPORT_ITEMS:
            report.corrupt.append({"path": result.rel, "reason": result.reason})
        keep_issue_record(report, result)
        return ok_seen
    report.ok_tiles += 1
    if result.x is not None and result.y is not None:
        report.add_ok_tile(result.x, result.y)
    report.total_pixels += result.total_pixels
    report.nodata_pixels += result.nodata_pixels
    if result.min_elevation is not None:
        report.min_elevation = (
            result.min_elevation
            if report.min_elevation is None
            else min(report.min_elevation, result.min_elevation)
        )
    if result.max_elevation is not None:
        report.max_elevation = (
            result.max_elevation
            if report.max_elevation is None
            else max(report.max_elevation, result.max_elevation)
        )
    if report.format_name == "qet1" and result.qet1_grid_error is not None:
        report.qet1_max_error = (
            result.qet1_grid_error
            if report.qet1_max_error is None
            else max(report.qet1_max_error, result.qet1_grid_error)
        )
    if result.source_max_error is not None:
        report.source_max_error = (
            result.source_max_error
            if report.source_max_error is None
            else max(report.source_max_error, result.source_max_error)
        )
    return _keep_ok_record(report, result, ok_seen)


def finalize_report(report: VerifyReport, *, sampler_used: bool) -> None:
    """Compute fractions, totals-based issues and QET1 round-trip limits."""
    if report.total_pixels:
        report.nodata_fraction = report.nodata_pixels / report.total_pixels
    if report.unexpected_count:
        report.issues.append(f"{report.unexpected_count} unexpected tile(s) found")
    if report.missing_count:
        report.issues.append(f"{report.missing_count} expected tile(s) are missing")
    if report.corrupt_count:
        report.issues.append(f"{report.corrupt_count} corrupt tile(s) failed decode")
    if sampler_used:
        decoded_any = report.ok_tiles > 0
        report.source_max_error = report.source_max_error if decoded_any else None
        if report.format_name == "qet1":
            report.qet1_max_error = report.source_max_error
        limit = report.qet1_error_limit
        if (
            report.source_max_error is not None
            and limit is not None
            and report.source_max_error > limit + TOLERANCE_MARGIN
        ):
            report.issues.append(
                f"QET1 source round-trip max error {report.source_max_error:.6f} m exceeds "
                f"limit {limit:.4f} m"
            )
    report.ok = not report.issues


def log_summary(report: VerifyReport) -> None:
    """Log the final verification counts, max errors and issues."""
    logger.info(
        "verify: %s - expected %d, actual %d, missing %d, corrupt %d, unexpected %d, "
        "skipped empty %d, NoData %.2f%%",
        "OK" if report.ok else "FAILED",
        report.expected_tiles,
        report.actual_tiles,
        report.missing_count,
        report.corrupt_count,
        report.unexpected_count,
        report.skipped_empty,
        report.nodata_fraction * 100.0,
    )
    if report.source_max_error is not None:
        logger.info("verify: source round-trip max error %.6f m", report.source_max_error)
    if report.qet1_max_error is not None:
        logger.info("verify: QET1 max error %.6f m", report.qet1_max_error)
    for issue in report.issues:
        logger.warning("verify: issue - %s", issue)


__all__ = [
    "TOLERANCE_MARGIN",
    "VerifyReport",
    "apply_tile_result",
    "check_bounds",
    "finalize_report",
    "keep_issue_record",
    "log_summary",
    "split_missing",
]
