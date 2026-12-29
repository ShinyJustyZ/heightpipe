"""Compact verification report model: aggregates, capped issue lists and optional tile detail."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from heightpipe.pipeline.verify_tiles import TileVerifyResult
from heightpipe.tiling.ranges import CompactRows


@dataclass
class VerifyReport:
    """Verification outcome for one dataset zoom folder.

    Aggregate fields are always exact. `missing`/`unexpected`/`corrupt` keep only the first
    capped entries (totals live in the `*_total` fields), and `tiles` holds detailed records
    only as requested by `detail` (issues | sample | full).
    """

    ok: bool
    dataset_dir: Path
    zoom: int
    format_name: str
    expected_tiles: int
    actual_tiles: int
    skipped_empty: int = 0
    missing: list[str] = field(default_factory=list)
    missing_total: int = 0
    unexpected: list[str] = field(default_factory=list)
    unexpected_total: int = 0
    corrupt: list[dict[str, str]] = field(default_factory=list)
    corrupt_total: int = 0
    bounds_ok: bool = False
    bounds_text: str = ""
    nodata_pixels: int = 0
    total_pixels: int = 0
    nodata_fraction: float = 0.0
    min_elevation: float | None = None
    max_elevation: float | None = None
    source_max_error: float | None = None
    qet1_max_error: float | None = None
    qet1_error_limit: float | None = None
    ok_tiles: int = 0
    detail: str = "issues"
    tiles: list[TileVerifyResult] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    ok_rows: dict[int, list[list[int]]] = field(default_factory=dict, repr=False)
    skipped_empty_rows: dict[int, list[list[int]]] = field(default_factory=dict, repr=False)

    @property
    def missing_count(self) -> int:
        return max(self.missing_total, len(self.missing))

    @property
    def unexpected_count(self) -> int:
        return max(self.unexpected_total, len(self.unexpected))

    @property
    def corrupt_count(self) -> int:
        return max(self.corrupt_total, len(self.corrupt))

    @property
    def issue_count(self) -> int:
        return self.missing_count + self.corrupt_count + self.unexpected_count

    @property
    def ok_tile_count(self) -> int:
        if self.ok_tiles:
            return self.ok_tiles
        if self.tiles:
            return sum(1 for tile in self.tiles if tile.status == "ok")
        return max(0, self.actual_tiles - self.corrupt_count)

    def add_ok_tile(self, x: int, y: int) -> None:
        _add_range(self.ok_rows, x, y)

    def add_skipped_empty(self, x: int, y: int) -> None:
        _add_range(self.skipped_empty_rows, x, y)

    def summary_dict(self) -> dict[str, Any]:
        """Lightweight aggregate summary (never includes per-tile lists)."""
        return {
            "ok": self.ok,
            "dataset_dir": str(self.dataset_dir),
            "zoom": self.zoom,
            "format": self.format_name,
            "detail": self.detail,
            "expected_tiles": self.expected_tiles,
            "actual_tiles": self.actual_tiles,
            "ok_tiles": self.ok_tile_count,
            "skipped_empty": self.skipped_empty,
            "missing_count": self.missing_count,
            "corrupt_count": self.corrupt_count,
            "unexpected_count": self.unexpected_count,
            "bounds_ok": self.bounds_ok,
            "nodata_pixels": self.nodata_pixels,
            "total_pixels": self.total_pixels,
            "nodata_fraction": self.nodata_fraction,
            "min_elevation": self.min_elevation,
            "max_elevation": self.max_elevation,
            "source_max_error": self.source_max_error,
            "qet1_max_error": self.qet1_max_error,
            "qet1_error_limit": self.qet1_error_limit,
            "issues": list(self.issues),
        }

    def to_dict(self, *, include_tiles: bool = False) -> dict[str, Any]:
        """JSON-ready report; per-tile records are expanded only when explicitly requested."""
        data = self.summary_dict()
        data.update(
            {
                "bounds_text": self.bounds_text,
                "missing": list(self.missing),
                "unexpected": list(self.unexpected),
                "corrupt": list(self.corrupt),
                "tile_records": len(self.tiles),
            }
        )
        if include_tiles:
            data["tiles"] = [tile.to_dict() for tile in self.tiles]
        return data


def _add_range(rows: dict[int, list[list[int]]], x: int, y: int) -> None:
    """Merge one x into a per-row range table (small local helper, no object overhead)."""
    y = int(y)
    x = int(x)
    ranges = rows.setdefault(y, [])
    ranges.append([x, x])
    ranges.sort(key=lambda item: item[0])
    merged: list[list[int]] = []
    for start, end in ranges:
        if merged and start <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    rows[y] = merged


def compact_rows_from_dict(rows: dict[int, list[list[int]]]) -> CompactRows:
    """Rebuild a CompactRows lookup from VerifyReport.ok_rows/skipped_empty_rows."""
    return CompactRows(rows)


__all__ = ["VerifyReport", "compact_rows_from_dict"]
