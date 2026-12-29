"""Lazy chunking and worker-side per-chunk tile processing for the tiling runner."""

from __future__ import annotations

import itertools
import math
from collections.abc import Iterable, Iterator
from typing import Any

from heightpipe.core.errors import HeightPipeError
from heightpipe.formats.registry import get_format
from heightpipe.geo.gdal_env import configure_worker_gdal
from heightpipe.tiling.sampler import TileSampler
from heightpipe.tiling.writer import STATUS_FAILED, TileOutcome, write_tile


def chunk_size(total: int, workers: int) -> int:
    """Chunk size for a plan of `total` tiles and `workers` processes (bounded 1..64)."""
    return max(1, min(64, math.ceil(max(0, int(total)) / max(1, int(workers) * 4))))


def iter_tile_chunks(
    tiles: Iterable[tuple[int, int]], total: int, workers: int
) -> Iterator[list[tuple[int, int]]]:
    """Yield tile chunks lazily without materialising the full plan or payload list."""
    size = chunk_size(total, workers)
    iterator = iter(tiles)
    while True:
        chunk = list(itertools.islice(iterator, size))
        if not chunk:
            return
        yield chunk


def process_chunk(payload: tuple[Any, ...]) -> list[TileOutcome]:
    """Worker entry point: tile one chunk and return its non-skipped tile outcomes."""
    dataset_dir, source, zoom, fmt_name, settings, resume, tiles = payload
    configure_worker_gdal()
    fmt = get_format(fmt_name)
    outcomes: list[TileOutcome] = []
    with TileSampler(source, settings) as sampler:
        for x, y in tiles:
            if not sampler.tile_in_extent(zoom, x, y):
                continue  # fully out-of-extent tile: no state or progress entry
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
                    dataset_dir=dataset_dir,
                    zoom=zoom,
                    fmt=fmt,
                    settings=settings,
                    resume=resume,
                )
            )
    return outcomes


__all__ = ["chunk_size", "iter_tile_chunks", "process_chunk"]
