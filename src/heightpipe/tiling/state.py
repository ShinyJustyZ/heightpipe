"""Compact resumable tiling state JSON stored in the work directory, not the dataset."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from heightpipe.core.errors import HeightPipeError
from heightpipe.util.jsonio import read_json, write_json_atomic

logger = logging.getLogger(__name__)

STATE_FILENAME = "tiling_state.json"
FAILURE_LOG_FILENAME = "tiling_failures.log"
MAX_STATE_FAILURES = 50
MAX_FAILURE_LOG_BYTES = 512 * 1024


def legacy_state_path(dataset_dir: Path | str) -> Path:
    """Old location inside the dataset folder (<dataset>/.heightpipe/tiling_state.json)."""
    return Path(dataset_dir) / ".heightpipe" / STATE_FILENAME


def state_path(dataset_dir: Path | str, work_dir: Path | str | None = None) -> Path:
    """Return <work_dir>/tiling_state.json.

    Without an explicit work_dir this is the default sibling work directory
    <dataset parent>/.heightpipe/<dataset name>/tiling_state.json, outside the dataset folder.
    """
    ds = Path(dataset_dir)
    if work_dir is not None:
        return Path(work_dir) / STATE_FILENAME
    return ds.parent / ".heightpipe" / ds.name / STATE_FILENAME


def failure_log_path(dataset_dir: Path | str, work_dir: Path | str | None = None) -> Path:
    """Bounded side log with full failure details, next to the state file."""
    return state_path(dataset_dir, work_dir).with_name(FAILURE_LOG_FILENAME)


@dataclass
class TileState:
    """Cumulative per-dataset tiling accounting, compact empty ranges and capped failures."""

    zoom: int
    format: str
    scale: int
    resolution: int
    tiles_total: int = 0
    tiles_written: int = 0
    tiles_skipped_empty: int = 0
    tiles_skipped_existing: int = 0
    tiles_failed: int = 0
    bytes_written: int = 0
    failures: list[dict[str, Any]] = field(default_factory=list)
    empty_rows: dict[int, list[list[int]]] = field(default_factory=dict)
    complete: bool = False

    def add_empty(self, x: int, y: int) -> bool:
        """Record (x, y) as empty, merging into per-row x-ranges; False if already present."""
        x, y = int(x), int(y)
        if self.is_empty(x, y):
            return False
        rows = self.empty_rows.setdefault(y, [])
        rows.append([x, x])
        rows.sort(key=lambda item: item[0])
        merged: list[list[int]] = []
        for start, end in rows:
            if merged and start <= merged[-1][1] + 1:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        self.empty_rows[y] = merged
        return True

    def remove_empty(self, x: int, y: int) -> bool:
        """Remove (x, y) from the empty ranges; True when it was present."""
        x, y = int(x), int(y)
        rows = self.empty_rows.get(y)
        if not rows:
            return False
        updated: list[list[int]] = []
        removed = False
        for start, end in rows:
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
                self.empty_rows[y] = updated
            else:
                del self.empty_rows[y]
        return removed

    def is_empty(self, x: int, y: int) -> bool:
        """True when (x, y) is recorded in the compact empty ranges."""
        x, y = int(x), int(y)
        rows = self.empty_rows.get(y)
        if not rows:
            return False
        for start, end in rows:
            if start <= x <= end:
                return True
            if start > x:
                break
        return False

    def remove_failure(self, x: int, y: int) -> bool:
        """Drop a stale failure record for (x, y) (e.g. the tile now succeeds)."""
        for index, item in enumerate(self.failures):
            if int(item.get("x", -1)) == int(x) and int(item.get("y", -1)) == int(y):
                del self.failures[index]
                self.tiles_failed = max(0, self.tiles_failed - 1)
                return True
        return False

    def add_failure(self, record: dict[str, Any]) -> None:
        """Count a failure and keep only the first MAX_STATE_FAILURES details."""
        self.tiles_failed += 1
        if len(self.failures) < MAX_STATE_FAILURES:
            self.failures.append(record)

    @property
    def empty_count(self) -> int:
        return sum(end - start + 1 for rows in self.empty_rows.values() for start, end in rows)

    def to_dict(self) -> dict[str, Any]:
        # failures is already capped; return it directly to avoid a full list copy.
        return {
            "zoom": self.zoom,
            "format": self.format,
            "scale": self.scale,
            "resolution": self.resolution,
            "tiles_total": self.tiles_total,
            "tiles_written": self.tiles_written,
            "tiles_skipped_empty": self.tiles_skipped_empty,
            "tiles_skipped_existing": self.tiles_skipped_existing,
            "tiles_failed": self.tiles_failed,
            "bytes_written": self.bytes_written,
            "failures": self.failures,
            "failures_count": self.tiles_failed,
            "empty_rows": {
                str(y): [[start, end] for start, end in ranges]
                for y, ranges in sorted(self.empty_rows.items())
                if ranges
            },
            "complete": self.complete,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TileState:
        """Build state from JSON (old empty_tiles lists are migrated), else HeightPipeError."""
        try:
            failures = list(data.get("failures", []))
            failures_total = int(
                data.get("failures_count", data.get("tiles_failed", len(failures)))
            )
            state = cls(
                zoom=int(data["zoom"]),
                format=str(data["format"]),
                scale=int(data["scale"]),
                resolution=int(data["resolution"]),
                tiles_total=int(data.get("tiles_total", 0)),
                tiles_written=int(data.get("tiles_written", 0)),
                tiles_skipped_empty=int(data.get("tiles_skipped_empty", 0)),
                tiles_skipped_existing=int(data.get("tiles_skipped_existing", 0)),
                tiles_failed=max(failures_total, 0),
                bytes_written=int(data.get("bytes_written", 0)),
                failures=failures[:MAX_STATE_FAILURES],
                complete=bool(data.get("complete", False)),
            )
            state.tiles_failed = max(state.tiles_failed, len(state.failures))
            state._load_empty_rows(data.get("empty_rows", {}))  # noqa: SLF001
            for item in data.get("empty_tiles", []):
                x_text, y_text = str(item).split("/", 1)
                state.add_empty(int(x_text), int(y_text))
        except (KeyError, TypeError, ValueError) as exc:
            raise HeightPipeError(f"invalid tiling state JSON: {exc}") from exc
        return state

    def _load_empty_rows(self, raw: Any) -> None:
        if not isinstance(raw, dict):
            raise ValueError("empty_rows must be an object")
        for y_text, ranges in raw.items():
            y = int(y_text)
            row: list[list[int]] = []
            for pair in ranges:
                start, end = int(pair[0]), int(pair[1])
                if start > end or start < 0:
                    raise ValueError(f"invalid empty range {pair!r} in row {y}")
                if row and start <= row[-1][1] + 1:
                    row[-1][1] = max(row[-1][1], end)
                else:
                    row.append([start, end])
            if row:
                self.empty_rows[y] = row


def load_state(path: Path | str) -> TileState | None:
    """Load state from an explicit path if it exists and is valid, else return None."""
    target = Path(path)
    if not target.is_file():
        return None
    try:
        raw = read_json(target)
    except HeightPipeError:
        return None
    return TileState.from_dict(raw) if isinstance(raw, dict) else None


def load_dataset_state(
    dataset_dir: Path | str, work_dir: Path | str | None = None
) -> TileState | None:
    """Load the work-dir state, falling back to the legacy <dataset>/.heightpipe location."""
    primary = state_path(dataset_dir, work_dir)
    state = load_state(primary)
    if state is not None:
        return state
    legacy = legacy_state_path(dataset_dir)
    if legacy != primary:
        return load_state(legacy)
    return None


def save_state(path: Path | str, state: TileState) -> Path:
    """Atomically persist state JSON."""
    return write_json_atomic(path, state.to_dict())


def append_failure_log(path: Path | str, record: dict[str, Any]) -> bool:
    """Append full failure detail to a capped side log; returns False when capped."""
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.stat().st_size >= MAX_FAILURE_LOG_BYTES:
            return False
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with target.open("a", encoding="utf-8") as handle:
            handle.write(line)
        return True
    except OSError as exc:
        logger.warning("cannot write failure log %s: %s", target, exc)
        return False


def fresh_state(zoom: int, fmt: str, scale: int, resolution: int, total: int = 0) -> TileState:
    """Create a new zeroed state for one run."""
    return TileState(zoom=zoom, format=fmt, scale=scale, resolution=resolution, tiles_total=total)


__all__ = [
    "FAILURE_LOG_FILENAME",
    "MAX_STATE_FAILURES",
    "STATE_FILENAME",
    "TileState",
    "append_failure_log",
    "failure_log_path",
    "fresh_state",
    "legacy_state_path",
    "load_dataset_state",
    "load_state",
    "save_state",
    "state_path",
]
