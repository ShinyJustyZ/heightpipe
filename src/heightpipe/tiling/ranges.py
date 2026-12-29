"""Compact per-row merged x-ranges for flat-memory tile presence and empty sets."""

from __future__ import annotations

from collections.abc import Iterator


class CompactRows:
    """Map rows y to sorted, merged inclusive x-ranges [[start, end], ...]."""

    def __init__(self, rows: dict[int, list[list[int]]] | None = None) -> None:
        self.rows: dict[int, list[list[int]]] = {}
        if rows:
            for y, ranges in rows.items():
                for start, end in ranges:
                    if start <= end:
                        self.add(int(y), int(start), int(end))

    def add(self, y: int, x: int, end: int | None = None) -> None:
        """Add x (or inclusive range x..end) to row y, merging adjacent ranges."""
        y = int(y)
        start = int(x)
        stop = int(end if end is not None else x)
        if start > stop:
            return
        if self.contains(y, start) and self.contains(y, stop):
            # Fast path: range already covered.
            return
        ranges = self.rows.setdefault(y, [])
        ranges.append([start, stop])
        ranges.sort(key=lambda item: item[0])
        merged: list[list[int]] = []
        for lo, hi in ranges:
            if merged and lo <= merged[-1][1] + 1:
                merged[-1][1] = max(merged[-1][1], hi)
            else:
                merged.append([lo, hi])
        self.rows[y] = merged

    def remove(self, x: int, y: int) -> bool:
        """Remove one tile; True when it was present."""
        x, y = int(x), int(y)
        ranges = self.rows.get(y)
        if not ranges:
            return False
        updated: list[list[int]] = []
        removed = False
        for start, end in ranges:
            if start <= x <= end:
                removed = True
                if start <= x - 1:
                    updated.append([start, x - 1])
                if x + 1 <= end:
                    updated.append([x + 1, end])
            else:
                updated.append([start, end])
        if removed:
            if updated:
                self.rows[y] = updated
            else:
                del self.rows[y]
        return removed

    def contains(self, y: int, x: int) -> bool:
        """True when tile (x, y) is in the compact ranges."""
        rows = self.rows.get(int(y))
        if not rows:
            return False
        target = int(x)
        for start, end in rows:
            if start <= target <= end:
                return True
            if start > target:
                break
        return False

    def count(
        self,
        min_x: int | None = None,
        max_x: int | None = None,
        min_y: int | None = None,
        max_y: int | None = None,
    ) -> int:
        """Count tiles, optionally clipped to an inclusive plan rectangle."""
        total = 0
        for y, ranges in self.rows.items():
            if min_y is not None and y < min_y or max_y is not None and y > max_y:
                continue
            for start, end in ranges:
                lo = start if min_x is None else max(start, min_x)
                hi = end if max_x is None else min(end, max_x)
                if lo <= hi:
                    total += hi - lo + 1
        return total

    def iter_ranges(
        self,
        min_x: int | None = None,
        max_x: int | None = None,
        min_y: int | None = None,
        max_y: int | None = None,
    ) -> Iterator[tuple[int, int, int]]:
        """Yield (y, start, end) clipped to the optional inclusive plan rectangle."""
        for y in sorted(self.rows):
            if min_y is not None and y < min_y or max_y is not None and y > max_y:
                continue
            for start, end in self.rows[y]:
                lo = start if min_x is None else max(start, min_x)
                hi = end if max_x is None else min(end, max_x)
                if lo <= hi:
                    yield y, lo, hi

    def __bool__(self) -> bool:
        return bool(self.rows)


__all__ = ["CompactRows"]
