"""Per-tile writer: skip empty, resume validation, atomic encode, outcome stats."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from heightpipe.config.settings import Settings
from heightpipe.core.errors import FormatError, TileOverflowError
from heightpipe.core.paths import tile_path
from heightpipe.formats.base import TileFormat
from heightpipe.tiling.sampler import TileSample

STATUS_WRITTEN = "written"
STATUS_EMPTY = "skipped_empty"
STATUS_EXISTING = "skipped_existing"
STATUS_FAILED = "failed"


@dataclass(frozen=True)
class TileOutcome:
    """Result of processing one tile."""

    x: int
    y: int
    status: str
    path: Path | None = None
    error_kind: str = ""
    reason: str = ""
    bytes_written: int = 0
    min_elevation: float | None = None
    max_elevation: float | None = None

    @property
    def failed(self) -> bool:
        return self.status == STATUS_FAILED

    def to_failure_dict(self) -> dict[str, object]:
        return {
            "x": self.x,
            "y": self.y,
            "status": self.status,
            "kind": self.error_kind,
            "reason": self.reason,
            "min_elevation": self.min_elevation,
            "max_elevation": self.max_elevation,
        }


def output_path(dataset_dir: Path | str, zoom: int, x: int, y: int, fmt: TileFormat) -> Path:
    """Return the tile path for a format inside the dataset output folder."""
    return tile_path(dataset_dir, zoom, x, y, fmt.ext)


def write_tile(
    sample: TileSample,
    *,
    x: int,
    y: int,
    dataset_dir: Path,
    zoom: int,
    fmt: TileFormat,
    settings: Settings,
    resume: bool,
) -> TileOutcome:
    """Process one sampled tile and return its outcome; never raises for tile errors."""
    low_high = sample.valid_range()
    low = low_high[0] if low_high else None
    high = low_high[1] if low_high else None
    if sample.is_empty:
        return TileOutcome(x=x, y=y, status=STATUS_EMPTY, min_elevation=low, max_elevation=high)
    path = output_path(dataset_dir, zoom, x, y, fmt)
    if resume and path.is_file() and fmt.validate(path, settings):
        size = path.stat().st_size
        return TileOutcome(
            x=x,
            y=y,
            status=STATUS_EXISTING,
            path=path,
            bytes_written=size,
            min_elevation=low,
            max_elevation=high,
        )
    try:
        fmt.encode(sample.elev, sample.nodata, path, settings)
    except TileOverflowError as exc:
        return TileOutcome(
            x=x,
            y=y,
            status=STATUS_FAILED,
            path=path,
            error_kind="overflow",
            reason=str(exc),
            min_elevation=low,
            max_elevation=high,
        )
    except (FormatError, OSError, ValueError) as exc:
        return TileOutcome(
            x=x,
            y=y,
            status=STATUS_FAILED,
            path=path,
            error_kind="error",
            reason=f"{type(exc).__name__}: {exc}",
            min_elevation=low,
            max_elevation=high,
        )
    size = path.stat().st_size if path.exists() else 0
    return TileOutcome(
        x=x,
        y=y,
        status=STATUS_WRITTEN,
        path=path,
        bytes_written=size,
        min_elevation=low,
        max_elevation=high,
    )
