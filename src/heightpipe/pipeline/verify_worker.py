"""Parallel tile decode workers for verification (chunked, deterministic submission order)."""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from heightpipe.formats.registry import get_format
from heightpipe.geo.gdal_env import configure_worker_gdal
from heightpipe.pipeline.verify_tiles import TileVerifyResult, inspect_tile
from heightpipe.tiling.sampler import TileSampler
from heightpipe.tiling.worker import chunk_size


def iter_decode_chunks(
    items: Iterable[tuple[str, str]], total: int, workers: int
) -> Iterator[list[tuple[str, str]]]:
    """Yield decode item chunks lazily (same chunk size policy as tiling)."""
    size = chunk_size(total, workers)
    iterator = iter(items)
    while True:
        chunk = list(itertools.islice(iterator, size))
        if not chunk:
            return
        yield chunk


def decode_chunk(payload: tuple[Any, ...]) -> list[TileVerifyResult]:
    """Worker entry point: decode/inspect one chunk of tiles; returns records in input order."""
    fmt_name, settings, format_zoom, source_path, items = payload
    configure_worker_gdal()
    fmt = get_format(fmt_name)
    results: list[TileVerifyResult] = []
    sampler = TileSampler(source_path, settings) if source_path else None
    try:
        for rel, path in items:
            results.append(inspect_tile(Path(path), rel, fmt, settings, sampler, zoom=format_zoom))
    finally:
        if sampler is not None:
            sampler.close()
    return results


__all__ = ["decode_chunk", "iter_decode_chunks"]
