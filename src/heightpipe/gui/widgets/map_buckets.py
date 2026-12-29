"""Precomputed sub-pixel status bucket pyramids for tile map models (one build per model)."""

from __future__ import annotations

from typing import Any

from heightpipe.pipeline.preview_stage import (
    STATUS_EMPTY,
    STATUS_FAILED,
    STATUS_MISSING,
    STATUS_OVERFLOW,
    STATUS_READY,
)
from heightpipe.tiling.plan import TilePlan
from heightpipe.tiling.ranges import CompactRows

STATUS_PRIORITY = {
    STATUS_OVERFLOW: 6,
    STATUS_FAILED: 5,
    STATUS_MISSING: 4,
    STATUS_READY: 2,
    STATUS_EMPTY: 1,
    "corrupt": 6,
    "unexpected": 5,
    "ok": 2,
    "skipped_empty": 1,
}


class MapBucketCache:
    """Power-of-two tile buckets per level, precomputed once when a map model is set."""

    def __init__(
        self,
        max_level: int,
        levels: dict[int, dict[tuple[int, int], str]],
        *,
        base_status: str | None = None,
    ) -> None:
        self.max_level = max_level
        self.levels = levels
        self.base_status = base_status

    def level_for_step(self, step: int) -> int:
        """Choose the smallest power-of-two bucket level whose block size covers step."""
        needed = max(1, (max(1, int(step)) - 1).bit_length())
        return min(self.max_level, needed)

    def bucket_map(self, level: int) -> dict[tuple[int, int], str]:
        return self.levels.get(level, {})


def _max_level(plan: TilePlan) -> int:
    tr = plan.tile_range
    largest = max(1, tr.columns, tr.rows)
    return max(1, (largest - 1).bit_length())


def _build_explicit_levels(model: Any, max_level: int) -> dict[int, dict[tuple[int, int], str]]:
    tr = model.plan.tile_range
    level1: dict[tuple[int, int], str] = {}
    for entry in model.entries:
        col = entry.x - tr.min_x
        row = entry.y - tr.min_y
        if col < 0 or row < 0 or col >= tr.columns or row >= tr.rows:
            continue
        key = (col // 2, row // 2)
        previous = level1.get(key)
        if previous is None or STATUS_PRIORITY.get(entry.status, 0) > STATUS_PRIORITY.get(
            previous, 0
        ):
            level1[key] = entry.status
    levels: dict[int, dict[tuple[int, int], str]] = {}
    if max_level >= 1:
        levels[1] = level1
    for level in range(2, max_level + 1):
        previous_map = levels[level - 1]
        current: dict[tuple[int, int], str] = {}
        for (bucket_col, bucket_row), status in previous_map.items():
            key = (bucket_col // 2, bucket_row // 2)
            previous = current.get(key)
            if previous is None or STATUS_PRIORITY.get(status, 0) > STATUS_PRIORITY.get(
                previous, 0
            ):
                current[key] = status
        levels[level] = current
    return levels


def _aggregate_counts(
    rows: CompactRows | None, block: int, plan: TilePlan
) -> dict[tuple[int, int], int]:
    if rows is None:
        return {}
    tr = plan.tile_range
    counts: dict[tuple[int, int], int] = {}
    for y, start, end in rows.iter_ranges(tr.min_x, tr.max_x, tr.min_y, tr.max_y):
        bucket_row = (y - tr.min_y) // block
        col0 = (start - tr.min_x) // block
        col1 = (end - tr.min_x) // block
        for bucket_col in range(col0, col1 + 1):
            lo = max(start, tr.min_x + bucket_col * block)
            hi = min(end, tr.min_x + (bucket_col + 1) * block - 1)
            if lo <= hi:
                key = (bucket_col, bucket_row)
                counts[key] = counts.get(key, 0) + (hi - lo + 1)
    return counts


def _build_compact_levels(model: Any, max_level: int) -> dict[int, dict[tuple[int, int], str]]:
    plan = model.plan
    tr = plan.tile_range
    levels: dict[int, dict[tuple[int, int], str]] = {}
    for level in range(1, max_level + 1):
        block = 1 << level
        ready_counts = _aggregate_counts(model.ready, block, plan)
        empty_counts = _aggregate_counts(model.empty, block, plan)
        failure_counts: dict[tuple[int, int], int] = {}
        failure_status: dict[tuple[int, int], str] = {}
        for (x, y), failure in model.failures.items():
            col = x - tr.min_x
            row = y - tr.min_y
            if col < 0 or row < 0 or col >= tr.columns or row >= tr.rows:
                continue
            key = (col // block, row // block)
            failure_counts[key] = failure_counts.get(key, 0) + 1
            kind = str(failure.get("kind", "error"))
            status = STATUS_OVERFLOW if kind == "overflow" else STATUS_FAILED
            previous = failure_status.get(key)
            if previous is None or STATUS_PRIORITY.get(status, 0) > STATUS_PRIORITY.get(
                previous, 0
            ):
                failure_status[key] = status
        keys = set(ready_counts) | set(empty_counts) | set(failure_counts)
        bucket_map: dict[tuple[int, int], str] = {}
        for key in keys:
            bucket_col, bucket_row = key
            width = min(block, tr.columns - bucket_col * block)
            height = min(block, tr.rows - bucket_row * block)
            total = max(0, width * height)
            ready_count = ready_counts.get(key, 0)
            empty_count = empty_counts.get(key, 0)
            fail_count = failure_counts.get(key, 0)
            covered = ready_count + empty_count + fail_count
            if fail_count:
                status = failure_status[key]
            elif covered < total:
                status = STATUS_MISSING
            elif ready_count:
                status = STATUS_READY
            elif empty_count:
                status = STATUS_EMPTY
            else:
                status = STATUS_MISSING
            if status != STATUS_MISSING:
                bucket_map[key] = status
        levels[level] = bucket_map
    return levels


def build_bucket_cache(model: Any) -> MapBucketCache | None:
    """Precompute status buckets once for a map model (None for uniform planned grids)."""
    if (
        model is None
        or getattr(model, "compact", None) is None
        and not getattr(model, "entries", ())
    ):
        return None
    if not getattr(model, "entries", ()) and not getattr(model, "compact", False):
        return None
    max_level = _max_level(model.plan)
    if getattr(model, "compact", False):
        levels = _build_compact_levels(model, max_level)
        return MapBucketCache(max_level, levels, base_status=STATUS_MISSING)
    levels = _build_explicit_levels(model, max_level)
    return MapBucketCache(max_level, levels, base_status=None)


__all__ = ["MapBucketCache", "STATUS_PRIORITY", "build_bucket_cache"]
