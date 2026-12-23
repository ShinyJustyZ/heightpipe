"""Tiling runner: sequential or ProcessPool execution, progress, cancel, state."""

from __future__ import annotations

import math
import os
import time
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
from heightpipe.tiling.state import TileState, fresh_state, load_state, save_state, state_path
from heightpipe.tiling.writer import (
    STATUS_EMPTY,
    STATUS_EXISTING,
    STATUS_FAILED,
    STATUS_WRITTEN,
    TileOutcome,
    write_tile,
)

# Sequential runs check cancellation before every tile; parallel runs per chunk.

STAGE_NAME = "tile"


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


def _process_chunk(payload: tuple) -> list[TileOutcome]:
    dataset_dir, source, zoom, fmt_name, settings, resume, tiles = payload
    fmt = get_format(fmt_name)
    outcomes: list[TileOutcome] = []
    with TileSampler(source, settings) as sampler:
        for x, y in tiles:
            try:
                sample = sampler.read_tile(zoom, x, y)
            except (HeightPipeError, ValueError) as exc:
                outcomes.append(
                    TileOutcome(x=x, y=y, status=STATUS_FAILED, error_kind="read", reason=str(exc))
                )
                continue
            outcomes.append(
                write_tile(
                    sample,
                    x=x,
                    y=y,
                    dataset_dir=Path(dataset_dir),
                    zoom=zoom,
                    fmt=fmt,
                    settings=settings,
                    resume=resume,
                )
            )
    return outcomes


def _chunk_tiles(tiles: list[tuple[int, int]], workers: int) -> list[list[tuple[int, int]]]:
    if workers <= 1:
        return [tiles]
    size = max(1, min(64, math.ceil(len(tiles) / (workers * 4))))
    return [tiles[i : i + size] for i in range(0, len(tiles), size)]


def _new_state(job: TileJob, total: int) -> TileState:
    path = state_path(job.dataset_dir)
    existing = load_state(path) if job.resume else None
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
    if outcome.status == STATUS_WRITTEN:
        stats.tiles_written += 1
        stats.bytes_written += outcome.bytes_written
        state.tiles_written += 1
        state.bytes_written += outcome.bytes_written
    elif outcome.status == STATUS_EMPTY:
        stats.tiles_skipped_empty += 1
        state.tiles_skipped_empty += 1
        state.empty_tiles.append(f"{outcome.x}/{outcome.y}")
    elif outcome.status == STATUS_EXISTING:
        stats.tiles_skipped_existing += 1
        state.tiles_skipped_existing += 1
        state.bytes_written += outcome.bytes_written
    elif outcome.status == STATUS_FAILED:
        stats.tiles_failed += 1
        state.tiles_failed += 1
        state.failures.append(outcome.to_failure_dict())


def _resolve_workers(job: TileJob) -> int:
    workers = job.workers if job.workers is not None else job.settings.workers
    if workers is None:
        workers = os.cpu_count() or 1
    if not isinstance(workers, int) or isinstance(workers, bool) or workers < 1:
        raise ValueError(f"workers must be a positive integer, got {workers!r}")
    return workers


def _reject_mixed_formats(dataset_dir: Path, zoom: int, ext: str) -> None:
    root = zoom_dir(dataset_dir, zoom)
    if not root.is_dir():
        return
    for other in (".png", ".qet1"):
        if other == ext:
            continue
        if any(root.rglob(f"*{other}")):
            raise TilingError(
                f"output folder {dataset_dir} already contains {other} tiles; one format per "
                f"output folder — choose a new --out/--name or remove the old tiles"
            )


def run_tiling(
    job: TileJob,
    *,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> TilingResult:
    """Tile all planned tiles; writes state JSON and returns stats/failures."""
    fmt = get_format(job.format_name)
    if fmt.name != job.format_name:
        raise ValueError(f"format mismatch: {job.format_name}")
    _reject_mixed_formats(job.dataset_dir, job.plan.zoom, fmt.ext)
    settings = job.settings
    if job.plan.zoom > 22:
        raise ValueError(f"zoom too large: {job.plan.zoom}")
    start = time.monotonic()
    tiles = job.plan.iter_tiles()
    total = len(tiles)
    stats = TileStats(tiles_total=total)
    state = _new_state(job, total)
    state_file = state_path(job.dataset_dir)
    result = TilingResult(
        ok=False,
        dataset_dir=job.dataset_dir,
        zoom=job.plan.zoom,
        format_name=job.format_name,
        stats=stats,
        state_file=state_file,
    )
    done = 0
    workers = _resolve_workers(job)
    emit_progress(progress, STAGE_NAME, 0, total, f"tiling {total} tiles with {workers} worker(s)")
    chunk_list = _chunk_tiles(tiles, workers)
    last_save = time.monotonic()
    try:
        if workers == 1:
            with TileSampler(job.source_path, settings) as sampler:
                for x, y in tiles:
                    if cancel_token is not None and cancel_token.is_cancelled:
                        raise CancelledError("tiling cancelled")
                    try:
                        sample = sampler.read_tile(job.plan.zoom, x, y)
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
                            zoom=job.plan.zoom,
                            fmt=fmt,
                            settings=settings,
                            resume=job.resume,
                        )
                    _apply_outcome(state, stats, outcome)
                    if outcome.failed:
                        result.failures.append(outcome)
                    done += 1
                    emit_progress(
                        progress, STAGE_NAME, done, total, f"tile {outcome.x}/{outcome.y}"
                    )
                    if time.monotonic() - last_save > 1.0:
                        save_state(state_file, state)
                        last_save = time.monotonic()
        else:
            with ProcessPoolExecutor(max_workers=workers) as pool:
                payloads = [
                    (
                        str(job.dataset_dir),
                        str(job.source_path),
                        job.plan.zoom,
                        job.format_name,
                        settings,
                        job.resume,
                        chunk,
                    )
                    for chunk in chunk_list
                ]
                futures = [pool.submit(_process_chunk, payload) for payload in payloads]
                for future in futures:
                    if cancel_token is not None and cancel_token.is_cancelled:
                        for pending in futures:
                            pending.cancel()
                        raise CancelledError("tiling cancelled")
                    outcomes = future.result()
                    for outcome in outcomes:
                        _apply_outcome(state, stats, outcome)
                        if outcome.failed:
                            result.failures.append(outcome)
                        done += 1
                        emit_progress(
                            progress, STAGE_NAME, done, total, f"tile {outcome.x}/{outcome.y}"
                        )
                    if time.monotonic() - last_save > 1.0:
                        save_state(state_file, state)
                        last_save = time.monotonic()
        state.complete = True
        result.ok = stats.tiles_failed == 0
        emit_progress(progress, STAGE_NAME, total, total, "tiling complete")
    except CancelledError:
        result.cancelled = True
        result.ok = False
        raise
    finally:
        result.elapsed_s = time.monotonic() - start
        save_state(state_file, state)
    return result
