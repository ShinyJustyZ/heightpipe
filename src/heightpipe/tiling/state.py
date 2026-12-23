"""Resumable per-dataset tiling state JSON stored in <dataset>/.heightpipe/."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from heightpipe.core.errors import HeightPipeError
from heightpipe.core.paths import work_dir
from heightpipe.util.jsonio import read_json, write_json_atomic

STATE_FILENAME = "tiling_state.json"


def state_path(dataset_dir: Path | str) -> Path:
    """Return <dataset>/.heightpipe/tiling_state.json."""
    return work_dir(dataset_dir) / STATE_FILENAME


@dataclass
class TileState:
    """Cumulative per-dataset tiling accounting and failure list."""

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
    empty_tiles: list[str] = field(default_factory=list)
    complete: bool = False

    def to_dict(self) -> dict[str, Any]:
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
            "failures": list(self.failures),
            "empty_tiles": list(self.empty_tiles),
            "complete": self.complete,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TileState:
        """Build state from JSON, raising HeightPipeError on malformed data."""
        try:
            state = cls(
                zoom=int(data["zoom"]),
                format=str(data["format"]),
                scale=int(data["scale"]),
                resolution=int(data["resolution"]),
                tiles_total=int(data.get("tiles_total", 0)),
                tiles_written=int(data.get("tiles_written", 0)),
                tiles_skipped_empty=int(data.get("tiles_skipped_empty", 0)),
                tiles_skipped_existing=int(data.get("tiles_skipped_existing", 0)),
                tiles_failed=int(data.get("tiles_failed", 0)),
                bytes_written=int(data.get("bytes_written", 0)),
                failures=list(data.get("failures", [])),
                empty_tiles=list(data.get("empty_tiles", [])),
                complete=bool(data.get("complete", False)),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise HeightPipeError(f"invalid tiling state JSON: {exc}") from exc
        return state


def load_state(path: Path | str) -> TileState | None:
    """Load state if it exists and is valid, else return None."""
    target = Path(path)
    if not target.is_file():
        return None
    try:
        raw = read_json(target)
    except HeightPipeError:
        return None
    return TileState.from_dict(raw) if isinstance(raw, dict) else None


def save_state(path: Path | str, state: TileState) -> Path:
    """Atomically persist state JSON."""
    return write_json_atomic(path, state.to_dict())


def fresh_state(zoom: int, fmt: str, scale: int, resolution: int, total: int = 0) -> TileState:
    """Create a new zeroed state for one run."""
    return TileState(zoom=zoom, format=fmt, scale=scale, resolution=resolution, tiles_total=total)
