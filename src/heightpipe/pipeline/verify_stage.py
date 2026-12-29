"""Verify a tiled dataset: layout, bounds, tile counts, decode checks and compact error report."""

from __future__ import annotations

import itertools
import logging
import os
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from heightpipe.config import defaults
from heightpipe.config.settings import Settings
from heightpipe.core.errors import CancelledError, VerificationError
from heightpipe.core.events import CancelToken, ProgressCallback
from heightpipe.core.paths import zoom_dir
from heightpipe.formats.registry import get_format
from heightpipe.pipeline.verify_checks import (
    VerifyReport,
    apply_tile_result,
    check_bounds,
    finalize_report,
    keep_issue_record,
    log_summary,
    split_missing,
)
from heightpipe.pipeline.verify_layout import (
    iter_missing,
    iter_present,
    scan_layout,
)
from heightpipe.pipeline.verify_progress import VerifyProgress
from heightpipe.pipeline.verify_tiles import inspect_tile, missing_result, unexpected_result
from heightpipe.pipeline.verify_worker import decode_chunk, iter_decode_chunks
from heightpipe.tiling.plan import TilePlan
from heightpipe.tiling.sampler import TileSampler
from heightpipe.tiling.state import TileState, load_dataset_state

logger = logging.getLogger(__name__)


def _resolve_verify_workers(settings: Settings) -> int:
    workers = settings.workers
    if workers is None:
        workers = os.cpu_count() or 1
    return max(1, int(workers))


def _missing_zoom_report(
    report: VerifyReport, plan: TilePlan, fmt_ext: str, reporter: VerifyProgress
) -> None:
    report.missing_total = plan.tile_count
    sample = list(itertools.islice(plan.iter_tiles(), defaults.VERIFY_MAX_REPORT_ITEMS))
    rels = sorted(f"{plan.zoom}/{x}/{y}{fmt_ext}" for x, y in sample)
    report.missing = rels
    for rel in rels:
        keep_issue_record(report, missing_result(rel, reason="zoom folder is missing"))
    report.ok = False
    log_summary(report)
    reporter.finish("verification failed - zoom folder is missing")


def _process_result(
    report: VerifyReport,
    result,
    index: int,
    total: int,
    ok_seen: int,
    reporter: VerifyProgress,
    progress_mod: int,
) -> int:
    reporter.check_cancelled()
    ok_seen = apply_tile_result(report, result, ok_seen)
    logger.debug("verify: tile %s -> %s", result.rel, result.status)
    reporter.tile(index, f"checked tile {index}/{total} ({result.rel})")
    if index == total or index % progress_mod == 0:
        logger.info("verify: checked %d/%d tile(s)", index, total)
    return ok_seen


def _decode_parallel(
    report: VerifyReport,
    plan: TilePlan,
    fmt_name: str,
    settings: Settings,
    source_path: Path | None,
    items,
    present_count: int,
    ok_seen: int,
    reporter: VerifyProgress,
    cancel_token: CancelToken | None,
) -> int:
    workers = _resolve_verify_workers(settings)
    pool = ProcessPoolExecutor(max_workers=workers)
    pending: deque = deque()
    chunks = iter_decode_chunks(items, present_count, workers)
    max_in_flight = max(1, workers * 2)
    source_text = str(source_path) if source_path is not None else None
    done = 0
    progress_mod = max(1, present_count // 10)

    def submit_chunk() -> bool:
        try:
            chunk = next(chunks)
        except StopIteration:
            return False
        payload = (fmt_name, settings, plan.zoom, source_text, chunk)
        pending.append(pool.submit(decode_chunk, payload))
        return True

    try:
        while len(pending) < max_in_flight and submit_chunk():
            pass
        while pending:
            if cancel_token is not None and cancel_token.is_cancelled:
                raise CancelledError("verification cancelled")
            future = pending.popleft()
            try:
                results = future.result()
            except CancelledError:
                raise
            except Exception as exc:
                raise VerificationError(f"verification worker failed: {exc}") from exc
            for result in results:
                done += 1
                ok_seen = _process_result(
                    report, result, done, present_count, ok_seen, reporter, progress_mod
                )
            while len(pending) < max_in_flight:
                if cancel_token is not None and cancel_token.is_cancelled:
                    raise CancelledError("verification cancelled")
                if not submit_chunk():
                    break
    except BaseException:
        pool.shutdown(wait=False, cancel_futures=True)
        pending.clear()
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    return ok_seen


def verify_dataset(
    dataset_dir: Path | str,
    plan: TilePlan,
    format_name: str,
    settings: Settings,
    *,
    source_path: Path | str | None = None,
    check_source: bool = True,
    detail: str | None = None,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> VerifyReport:
    """Verify bounds, layout and every tile in dataset_dir; returns a compact VerifyReport.

    `detail` (or settings.verify_detail) selects report detail: issues (default: aggregates +
    capped issue records only), sample (issues + a capped sample of OK tiles) or full.
    With `check_source=False` per-tile source resampling is skipped even when source_path is set.
    """
    detail_mode = detail if detail is not None else settings.verify_detail
    if detail_mode not in defaults.ALLOWED_VERIFY_DETAILS:
        raise ValueError(
            f"detail must be one of {defaults.ALLOWED_VERIFY_DETAILS}, got {detail_mode!r}"
        )
    ds = Path(dataset_dir)
    fmt = get_format(format_name)
    zoom = plan.zoom
    reporter = VerifyProgress(progress, cancel_token)
    reporter.check_cancelled()
    reporter.start(1, "checking bounds and layout")
    logger.info(
        "verify: starting %s verification for %s (zoom %d, %d planned tile(s), detail=%s)",
        format_name.upper(),
        ds,
        zoom,
        plan.tile_count,
        detail_mode,
    )
    report = VerifyReport(
        ok=False,
        dataset_dir=ds,
        zoom=zoom,
        format_name=format_name,
        expected_tiles=plan.tile_count,
        actual_tiles=0,
        detail=detail_mode,
    )
    if format_name == "qet1":
        report.qet1_error_limit = 1.0 / float(settings.qet1_scale)
    check_bounds(report, plan.bounds, ds)
    root = zoom_dir(ds, zoom)
    if not root.is_dir():
        logger.warning("verify: zoom folder is missing: %s", root)
        report.issues.append(f"zoom folder is missing: {root}")
        _missing_zoom_report(report, plan, fmt.ext, reporter)
        return report
    scan = scan_layout(
        ds,
        zoom,
        fmt.ext,
        plan,
        unexpected_limit=defaults.VERIFY_MAX_REPORT_ITEMS,
        cancel_check=reporter.check_cancelled,
    )
    if scan.other_format_count:
        report.issues.append(
            f"zoom folder contains {scan.other_format_count} tile(s) of another format"
        )
    report.actual_tiles = scan.actual_tiles
    report.unexpected_total = scan.unexpected_count
    report.unexpected = scan.unexpected
    for rel in report.unexpected:
        keep_issue_record(report, unexpected_result(rel))
    present_count = scan.present.count()
    missing_total = max(0, plan.tile_count - present_count)
    logger.info(
        "verify: layout - %d actual tile(s), %d unexpected, %d missing candidate(s)",
        report.actual_tiles,
        report.unexpected_count,
        missing_total,
    )
    source = Path(source_path) if source_path is not None else None
    sampler: TileSampler | None = None
    if source is not None and not check_source:
        logger.info("verify: source sampling skipped (fast mode)")
    elif source is not None:
        logger.info("verify: sampling source %s for per-tile elevation errors", source)
        sampler = TileSampler(source, settings)
    try:
        state: TileState | None = None
        if sampler is None and missing_total:
            state = load_dataset_state(ds)
        if missing_total:
            split_missing(
                iter_missing(plan, fmt.ext, scan.present),
                missing_total,
                zoom,
                fmt.ext,
                ds,
                sampler,
                state,
                reporter,
                report,
            )
        reporter.start(present_count, f"decoding {present_count} tile(s)")
        if present_count:
            items = (
                (rel, str(path)) for rel, path in iter_present(ds, plan, fmt.ext, scan.present)
            )
            workers = _resolve_verify_workers(settings)
            use_parallel = workers > 1 and present_count >= defaults.VERIFY_PARALLEL_MIN_TILES
            progress_mod = max(1, present_count // 10)
            ok_seen = 0
            if use_parallel:
                ok_seen = _decode_parallel(
                    report,
                    plan,
                    fmt.name,
                    settings,
                    source,
                    items,
                    present_count,
                    ok_seen,
                    reporter,
                    cancel_token,
                )
            else:
                for index, (rel, path_text) in enumerate(items, start=1):
                    reporter.check_cancelled()
                    result = inspect_tile(Path(path_text), rel, fmt, settings, sampler, zoom=zoom)
                    ok_seen = _process_result(
                        report, result, index, present_count, ok_seen, reporter, progress_mod
                    )
        finalize_report(report, sampler_used=sampler is not None)
    finally:
        if sampler is not None:
            sampler.close()
    log_summary(report)
    reporter.finish("verification complete" if report.ok else "verification failed")
    return report


__all__ = ["VerifyReport", "verify_dataset"]
