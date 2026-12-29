"""Shared value objects and enums crossing HeightPipe layers."""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from heightpipe.config.defaults import DEFAULT_RESOLUTION


class OutputFormat(Enum):
    """Supported tile output formats; values match file extensions without a dot."""

    PNG = "png"
    QET1 = "qet1"

    @property
    def extension(self) -> str:
        """Return the file extension including the leading dot."""
        return f".{self.value}"


def _format_coord(value: float) -> str:
    """Format a coordinate with full float precision, without trailing .0 noise."""
    return repr(float(value))


@dataclass(frozen=True)
class Bounds:
    """WGS84 (EPSG:4326) geographic bounds; min_z/max_z are latitudes."""

    min_x: float
    min_z: float
    max_x: float
    max_z: float

    def __post_init__(self) -> None:
        for name in ("min_x", "min_z", "max_x", "max_z"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"bounds {name} must be a finite number, got {value!r}")
        if not -180.0 <= self.min_x <= 180.0 or not -180.0 <= self.max_x <= 180.0:
            raise ValueError(f"longitude out of range [-180, 180]: {self.min_x}..{self.max_x}")
        if not -90.0 <= self.min_z <= 90.0 or not -90.0 <= self.max_z <= 90.0:
            raise ValueError(f"latitude out of range [-90, 90]: {self.min_z}..{self.max_z}")
        if self.min_x >= self.max_x:
            raise ValueError(f"min_x ({self.min_x}) must be less than max_x ({self.max_x})")
        if self.min_z >= self.max_z:
            raise ValueError(f"min_z ({self.min_z}) must be less than max_z ({self.max_z})")

    def format_bounds_txt(self) -> str:
        """Render the single-line bounds.txt contract string."""
        return (
            f"minX: {_format_coord(self.min_x)}, minZ: {_format_coord(self.min_z)}, "
            f"maxX: {_format_coord(self.max_x)}, maxZ: {_format_coord(self.max_z)}"
        )

    def as_dict(self) -> dict[str, float]:
        """Return the bounds as a plain dictionary."""
        return {
            "min_x": self.min_x,
            "min_z": self.min_z,
            "max_x": self.max_x,
            "max_z": self.max_z,
        }


@dataclass(frozen=True)
class TileRange:
    """Inclusive XYZ web-mercator tile index range at one zoom level."""

    zoom: int
    min_x: int
    max_x: int
    min_y: int
    max_y: int

    def __post_init__(self) -> None:
        if self.zoom < 0:
            raise ValueError(f"zoom must be >= 0, got {self.zoom}")
        if self.min_x > self.max_x or self.min_y > self.max_y:
            raise ValueError(
                f"invalid tile range: x {self.min_x}..{self.max_x}, y {self.min_y}..{self.max_y}"
            )

    @property
    def columns(self) -> int:
        """Number of tile columns in the range."""
        return self.max_x - self.min_x + 1

    @property
    def rows(self) -> int:
        """Number of tile rows in the range."""
        return self.max_y - self.min_y + 1

    @property
    def tile_count(self) -> int:
        """Total number of tiles covered by this range."""
        return self.columns * self.rows

    def iter_xy(self) -> Iterator[tuple[int, int]]:
        """Yield all (x, y) tile indices lazily, row-major."""
        for y in range(self.min_y, self.max_y + 1):
            for x in range(self.min_x, self.max_x + 1):
                yield x, y


@dataclass(frozen=True)
class DatasetSpec:
    """What to produce for one dataset: identity, area, zoom and format."""

    name: str
    bounds: Bounds
    zoom: int
    output_format: OutputFormat = OutputFormat.PNG
    resolution: int = DEFAULT_RESOLUTION
    source_dir: Path | None = None
    crs_epsg: int | None = None


@dataclass
class TileStats:
    """Per-run tile accounting; mutable accumulator owned by the runner."""

    tiles_total: int = 0
    tiles_written: int = 0
    tiles_skipped_empty: int = 0
    tiles_skipped_existing: int = 0
    tiles_failed: int = 0
    bytes_written: int = 0
    min_elevation: float | None = None
    max_elevation: float | None = None

    def record_elevation(self, low: float, high: float) -> None:
        """Widen the observed elevation range."""
        if self.min_elevation is None or low < self.min_elevation:
            self.min_elevation = low
        if self.max_elevation is None or high > self.max_elevation:
            self.max_elevation = high


@dataclass
class StageResult:
    """Outcome of a pipeline stage: success flag, message and JSON-able data."""

    stage: str
    ok: bool = True
    message: str = ""
    elapsed_s: float = 0.0
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ProgressEvent:
    """Progress notification emitted by pipeline/tiling stages."""

    stage: str
    done: int
    total: int
    message: str = ""

    @property
    def fraction(self) -> float:
        """Progress in [0, 1]; 0 when total is unknown/zero."""
        if self.total <= 0:
            return 0.0
        return max(0.0, min(1.0, self.done / self.total))
