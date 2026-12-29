"""Tiling runner: bounded parallel execution, progress, cancel and compact state."""

from __future__ import annotations

import contextlib
import os
import time
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from heightpipe.config.settings import Settings
from heightpipe.core.errors import CancelledError, HeightPipeError, TilingError
from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress
from heightpipe.core.models import TileStats
from heightpipe.core.paths import zoom_dir
from heightpipe.formats.registry import get_format
from heightpipe.tiling.plan import TilePlan
from heightpipe.tiling.sampler import TileSampler
from heightpipe.tiling.state import (
    TileState,
    append_failure_log,
    failure_log_path,
    fresh_state,
    legacy_state_path,
    load_dataset_state,
    save_state,
    state_path,
)
from heightpipe.tiling.worker import iter_tile_chunks, process_chunk
from heightpipe.tiling.writer import (
    STATUS_EMPTY,
    STATUS_EXISTING,
    STATUS_FAILED,
    STATUS_WRITTEN,
    TileOutcome,
    write_tile,
)

STAGE_NAME = "tile"
SAVE_INTERVAL_S = 1.0
MAX_IN_FLIGHT_FACTOR = 2


@dataclass(frozen=True)
class TileJob:
    """Everything needed to tile one dataset at one zoom."""

    dataset_dir: Path
    source_path: Path
    plan: TilePlan
    format_name: str
    settings: Settings
    resume: bool = False
    workers: int | None = None
    work_dir: Path | None = None


@dataclass
class TilingResult:
    """Tiling run summary."""

    ok: bool
    dataset_dir: Path
    zoom: int
    format_name: str
    stats: TileStats
    failures: list[TileOutcome] = field(default_factory=list)
    state_file: Path | None = None
    elapsed_s: float = 0.0
    cancelled: bool = False

    def to_dict(self) -> dict[str, Any]:
        data = self.stats.__dict__.copy()
        data.update(
            {
                "ok": self.ok,
                "dataset_dir": str(self.dataset_dir),
                "zoom": self.zoom,
                "format": self.format_name,
                "state_file": str(self.state_file) if self.state_file else None,
                "elapsed_s": self.elapsed_s,
                "cancelled": self.cancelled,
                "failures": [f.to_failure_dict() for f in self.failures],
            }
        )
        return data


def _new_state(job: TileJob, total: int) -> TileState:
    existing = load_dataset_state(job.dataset_dir, job.work_dir) if job.resume else None
    if (
        existing is not None
        and existing.zoom == job.plan.zoom
        and existing.format == job.format_name
        and existing.scale == job.settings.qet1_scale
        and existing.resolution == job.settings.resolution
    ):
        existing.tiles_total = total
        existing.complete = False
        return existing
    return fresh_state(
        job.plan.zoom, job.format_name, job.settings.qet1_scale, job.settings.resolution, total
    )


def _apply_outcome(state: TileState, stats: TileStats, outcome: TileOutcome) -> None:
    if outcome.min_elevation is not None and outcome.max_elevation is not None:
        stats.record_elevation(outcome.min_elevation, outcome.max_elevation)
    # Re-running a tile replaces its record: drop any stale empty/failure entry first.
    if state.remove_empty(outcome.x, outcome.y):
        state.tiles_skipped_empty = max(0, state.tiles_skipped_empty - 1)
    state.remove_failure(outcome.x, outcome.y)
    if outcome.status == STATUS_WRITTEN:
        stats.tiles_written += 1
        stats.bytes_written += outcome.bytes_written
        state.tiles_written += 1
        state.bytes_written += outcome.bytes_written
    elif outcome.status == STATUS_EMPTY:
        stats.tiles_skipped_empty += 1
        if state.add_empty(outcome.x, outcome.y):
            state.tiles_skipped_empty += 1
    elif outcome.status == STATUS_EXISTING:
        stats.tiles_skipped_existing += 1
        state.tiles_skipped_existing += 1
        state.bytes_written += outcome.bytes_written
    elif outcome.status == STATUS_FAILED:
        stats.tiles_failed += 1
        state.add_failure(outcome.to_failure_dict())


def _resolve_workers(job: TileJob) -> int:
    workers = job.workers if job.workers is not None else job.settings.workers
    if workers is None:
        workers = os.cpu_count() or 1
    if not isinstance(workers, int) or isinstance(workers, bool) or workers < 1:
        raise ValueError(f"workers must be a positive integer, got {workers!r}")
    return workers


def _reject_mixed_formats(dataset_dir: Path, zoom: int, ext: str) -> None:
    """Cheap top-level x-directory scan that stops at the first other-format tile."""
    root = zoom_dir(dataset_dir, zoom)
    if not root.is_dir():
        return
    for other in (".png", ".qet1"):
        if other == ext:
            continue
        for x_dir in root.iterdir():
            if not x_dir.is_dir():
                continue
            try:
                if any(
                    entry.is_file() and entry.suffix.lower() == other for entry in x_dir.iterdir()
                ):
                    raise TilingError(
                        f"output folder {dataset_dir} already contains {other} tiles; one format "
                        f"per output folder — choose a new --out/--name or remove the old tiles"
                    )
            except OSError:
                continue


def _cleanup_legacy_state(dataset_dir: Path, state_file: Path) -> None:
    legacy = legacy_state_path(dataset_dir)
    if state_file == legacy or not legacy.is_file():
        return
    with contextlib.suppress(OSError):
        legacy.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            legacy.parent.rmdir()


def run_tiling(
    job: TileJob,
    *,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> TilingResult:
    """Tile all planned tiles with a bounded queue; writes compact state JSON."""
    fmt = get_format(job.format_name)
    if fmt.name != job.format_name:
        raise ValueError(f"format mismatch: {job.format_name}")
    _reject_mixed_formats(job.dataset_dir, job.plan.zoom, fmt.ext)
    settings = job.settings
    zoom = job.plan.zoom
    if zoom > 22:
        raise ValueError(f"zoom too large: {zoom}")
    start = time.monotonic()
    total = job.plan.tile_count
    stats = TileStats(tiles_total=total)
    state = _new_state(job, total)
    state_file = state_path(job.dataset_dir, job.work_dir)
    log_file = failure_log_path(job.dataset_dir, job.work_dir)
    result = TilingResult(
        ok=False,
        dataset_dir=job.dataset_dir,
        zoom=zoom,
        format_name=job.format_name,
        stats=stats,
        state_file=state_file,
    )
    done = 0
    workers = _resolve_workers(job)
    dirty = False
    last_save = time.monotonic()
    stopped_on_failure = False

    def record_outcome(outcome: TileOutcome) -> None:
        nonlocal dirty, last_save, done, stopped_on_failure
        _apply_outcome(state, stats, outcome)
        dirty = True
        if outcome.failed:
            result.failures.append(outcome)
            append_failure_log(log_file, outcome.to_failure_dict())
            stopped_on_failure = True
        done += 1
        emit_progress(progress, STAGE_NAME, done, total, f"tile {outcome.x}/{outcome.y}")
        if dirty and time.monotonic() - last_save >= SAVE_INTERVAL_S:
            save_state(state_file, state)
            dirty = False
            last_save = time.monotonic()

    emit_progress(progress, STAGE_NAME, 0, total, f"tiling {total} tiles with {workers} worker(s)")
    try:
        if workers == 1:
            with TileSampler(job.source_path, settings) as sampler:
                for x, y in job.plan.iter_tiles():
                    if cancel_token is not None and cancel_token.is_cancelled:
                        raise CancelledError("tiling cancelled")
                    if not sampler.tile_in_extent(zoom, x, y):
                        continue
                    try:
                        sample = sampler.read_tile(zoom, x, y)
                    except (HeightPipeError, ValueError) as exc:
                        outcome = TileOutcome(
                            x=x, y=y, status=STATUS_FAILED, error_kind="read", reason=str(exc)
                        )
                    else:
                        outcome = write_tile(
                            sample,
                            x=x,
                            y=y,
                            dataset_dir=job.dataset_dir,
                            zoom=zoom,
                            fmt=fmt,
                            settings=settings,
                            resume=job.resume,
                        )
                    record_outcome(outcome)
                    if stopped_on_failure:
                        break
        else:
            pool = ProcessPoolExecutor(max_workers=workers)
            max_in_flight = max(1, workers * MAX_IN_FLIGHT_FACTOR)
            pending: deque = deque()
            chunks = iter_tile_chunks(job.plan.iter_tiles(), total, workers)
            exhausted = False

            def submit_chunk() -> bool:
                nonlocal exhausted
                try:
                    chunk = next(chunks)
                except StopIteration:
                    exhausted = True
                    return False
                payload = (
                    job.dataset_dir,
                    job.source_path,
                    zoom,
                    job.format_name,
                    settings,
                    job.resume,
                    chunk,
                )
                pending.append(pool.submit(process_chunk, payload))
                return True

            try:
                while len(pending) < max_in_flight and submit_chunk():
                    pass
                while pending:
                    if cancel_token is not None and cancel_token.is_cancelled:
                        raise CancelledError("tiling cancelled")
                    future = pending.popleft()
                    try:
                        outcomes = future.result()
                    except CancelledError:
                        raise
                    except Exception as exc:
                        raise TilingError(f"tiling worker failed: {exc}") from exc
                    for outcome in outcomes:
                        record_outcome(outcome)
                    if stopped_on_failure:
                        pool.shutdown(wait=False, cancel_futures=True)
                        pending.clear()
                        break
                    while len(pending) < max_in_flight and not exhausted:
                        if cancel_token is not None and cancel_token.is_cancelled:
                            raise CancelledError("tiling cancelled")
                        if not submit_chunk():
                            break
            except BaseException:
                pool.shutdown(wait=False, cancel_futures=True)
                pending.clear()
                raise
            finally:
                pool.shutdown(wait=True, cancel_futures=True)
        if not stopped_on_failure:
            state.complete = True
            dirty = True
            result.ok = stats.tiles_failed == 0
            emit_progress(progress, STAGE_NAME, total, total, "tiling complete")
    except CancelledError:
        result.cancelled = True
        result.ok = False
        raise
    finally:
        result.elapsed_s = time.monotonic() - start
        if dirty or state.complete:
            save_state(state_file, state)
            _cleanup_legacy_state(job.dataset_dir, state_file)
    return result


__all__ = ["STAGE_NAME", "TileJob", "TilingResult", "run_tiling"]
