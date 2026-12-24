"""Verify a tiled dataset: layout, bounds, tile counts, decode checks and error report."""

from __future__ import annotations

import logging
from pathlib import Path

from heightpipe.config.settings import Settings
from heightpipe.core.events import CancelToken, ProgressCallback
from heightpipe.core.paths import zoom_dir
from heightpipe.formats.registry import get_format
from heightpipe.pipeline.verify_checks import (
    VerifyReport,
    check_bounds,
    check_tiles,
    log_summary,
)
from heightpipe.pipeline.verify_progress import VerifyProgress
from heightpipe.pipeline.verify_tiles import missing_result, unexpected_result
from heightpipe.tiling.plan import TilePlan
from heightpipe.tiling.sampler import TileSampler

logger = logging.getLogger(__name__)


def verify_dataset(
    dataset_dir: Path | str,
    plan: TilePlan,
    format_name: str,
    settings: Settings,
    *,
    source_path: Path | str | None = None,
    check_source: bool = True,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> VerifyReport:
    """Verify bounds, layout and every tile in dataset_dir; returns a VerifyReport.

    With `check_source=False` the per-tile source resampling (the slow part) is skipped even
    when `source_path` is given; bounds, layout, decode, NoData and QET1 grid checks still run.
    """
    ds = Path(dataset_dir)
    fmt = get_format(format_name)
    zoom = plan.zoom
    reporter = VerifyProgress(progress, cancel_token)
    reporter.check_cancelled()
    reporter.start(1, "checking bounds and layout")
    logger.info(
        "verify: starting %s verification for %s (zoom %d, %d planned tile(s))",
        format_name.upper(),
        ds,
        zoom,
        plan.tile_count,
    )
    expected = {
        f"{zoom}/{x}/{y}{fmt.ext}": (x, y)
        for y in range(plan.tile_range.min_y, plan.tile_range.max_y + 1)
        for x in range(plan.tile_range.min_x, plan.tile_range.max_x + 1)
    }
    report = VerifyReport(
        ok=False,
        dataset_dir=ds,
        zoom=zoom,
        format_name=format_name,
        expected_tiles=len(expected),
        actual_tiles=0,
    )
    if format_name == "qet1":
        report.qet1_error_limit = 1.0 / float(settings.qet1_scale)
    check_bounds(report, plan.bounds, ds)
    root = zoom_dir(ds, zoom)
    if not root.is_dir():
        logger.warning("verify: zoom folder is missing: %s", root)
        report.issues.append(f"zoom folder is missing: {root}")
        report.missing = sorted(expected)
        report.tiles = [
            missing_result(rel, reason="zoom folder is missing") for rel in report.missing
        ]
        report.ok = False
        log_summary(report)
        reporter.finish("verification failed - zoom folder is missing")
        return report
    other_ext = ".qet1" if fmt.ext == ".png" else ".png"
    other = sorted(p for p in root.rglob(f"*{other_ext}") if p.is_file())
    if other:
        logger.warning("verify: zoom folder contains %d tile(s) of another format", len(other))
        report.issues.append(f"zoom folder contains {len(other)} tile(s) of another format")
    actual_paths = sorted(p for p in root.rglob(f"*{fmt.ext}") if p.is_file())
    actual = {p.relative_to(ds).as_posix(): p for p in actual_paths}
    report.actual_tiles = len(actual)
    report.unexpected = sorted(set(actual) - set(expected))
    if report.unexpected:
        report.issues.append(f"{len(report.unexpected)} unexpected tile(s) found")
        report.tiles.extend(unexpected_result(rel) for rel in report.unexpected)
    logger.info(
        "verify: layout - %d actual tile(s), %d unexpected, %d missing candidate(s)",
        report.actual_tiles,
        len(report.unexpected),
        len(set(expected) - set(actual)),
    )
    sampler: TileSampler | None = None
    if source_path is not None and not check_source:
        logger.info("verify: source sampling skipped (fast mode)")
    elif source_path is not None:
        logger.info("verify: sampling source %s for per-tile elevation errors", source_path)
        sampler = TileSampler(source_path, settings)
    try:
        check_tiles(report, expected, actual, fmt, settings, sampler, reporter)
    finally:
        if sampler is not None:
            sampler.close()
    report.ok = not report.issues
    log_summary(report)
    reporter.finish("verification complete" if report.ok else "verification failed")
    return report


__all__ = ["VerifyReport", "verify_dataset"]
