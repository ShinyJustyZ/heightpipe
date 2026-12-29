"""Single-pass zoom layout scan and row-order arithmetic tile iteration for verification."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from heightpipe.core.paths import tile_path, zoom_dir
from heightpipe.tiling.plan import TilePlan
from heightpipe.tiling.ranges import CompactRows

logger = logging.getLogger(__name__)


@dataclass
class LayoutScan:
    """Compact result of one directory walk over a dataset zoom folder."""

    present: CompactRows = field(default_factory=CompactRows)
    actual_tiles: int = 0
    unexpected_count: int = 0
    unexpected: list[str] = field(default_factory=list)
    other_format_count: int = 0


def scan_layout(
    dataset_dir: Path,
    zoom: int,
    ext: str,
    plan: TilePlan,
    *,
    unexpected_limit: int = 50,
    cancel_check: Callable[[], None] | None = None,
) -> LayoutScan:
    """Walk <dataset>/<zoom> once: classify expected tiles into compact ranges and cap issues."""
    other_ext = ".qet1" if ext == ".png" else ".png"
    result = LayoutScan()
    root = zoom_dir(dataset_dir, zoom)
    tr = plan.tile_range
    if not root.is_dir():
        return result
    for dirpath, dirnames, filenames in os.walk(root):
        if cancel_check is not None:
            cancel_check()
        dirnames.sort()
        filenames.sort()
        current = Path(dirpath)
        for name in filenames:
            path = current / name
            suffix = path.suffix
            if suffix == other_ext:
                result.other_format_count += 1
                continue
            if suffix != ext:
                continue
            result.actual_tiles += 1
            rel_parts = path.relative_to(root).parts
            is_expected = False
            if len(rel_parts) == 2:
                x_text = rel_parts[0]
                y_text = Path(rel_parts[1]).stem
                try:
                    x, y = int(x_text), int(y_text)
                except ValueError:
                    x = y = -1
                if (
                    tr.min_x <= x <= tr.max_x
                    and tr.min_y <= y <= tr.max_y
                    and rel_parts[1] == f"{y}{ext}"
                ):
                    result.present.add(y, x)
                    is_expected = True
            if not is_expected:
                result.unexpected_count += 1
                if len(result.unexpected) < unexpected_limit:
                    result.unexpected.append(path.relative_to(dataset_dir).as_posix())
    if result.other_format_count:
        logger.warning(
            "verify: zoom folder contains %d tile(s) of another format", result.other_format_count
        )
    return result


def _iter_plan_cells(plan: TilePlan) -> Iterator[tuple[int, int]]:
    """Arithmetic row-major iteration over the rectangular plan (no tile list)."""
    tr = plan.tile_range
    for y in range(tr.min_y, tr.max_y + 1):
        for x in range(tr.min_x, tr.max_x + 1):
            yield x, y


def matches_plan(plan: TilePlan, x: int, y: int) -> bool:
    tr = plan.tile_range
    return tr.min_x <= x <= tr.max_x and tr.min_y <= y <= tr.max_y


def iter_missing(plan: TilePlan, ext: str, present: CompactRows) -> Iterator[tuple[int, int]]:
    """Yield planned (x, y) positions not present on disk in row order."""
    for x, y in _iter_plan_cells(plan):
        if not present.contains(y, x):
            yield x, y


def iter_present(
    dataset_dir: Path, plan: TilePlan, ext: str, present: CompactRows
) -> Iterator[tuple[str, Path]]:
    """Yield (rel, path) for present planned tiles in deterministic row order."""
    zoom = plan.zoom
    for x, y in _iter_plan_cells(plan):
        if present.contains(y, x):
            yield f"{zoom}/{x}/{y}{ext}", tile_path(dataset_dir, zoom, x, y, ext)


__all__ = [
    "LayoutScan",
    "iter_missing",
    "iter_present",
    "matches_plan",
    "scan_layout",
]
