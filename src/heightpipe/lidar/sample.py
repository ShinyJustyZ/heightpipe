"""Sample-area selection and point sampling for LiDAR filter tuning."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from heightpipe.core.errors import LidarError
from heightpipe.geo.crs import wkt_for_epsg
from heightpipe.lidar.classification import iter_point_chunks
from heightpipe.lidar.discover import DEFAULT_CHUNK_SIZE, LidarInfo, get_laspy

DEFAULT_SAMPLE_SIZE_M = 200.0
DEFAULT_MAX_SAMPLE_POINTS = 2_000_000


@dataclass(frozen=True)
class SampleArea:
    """Rectangular XY sample area (in the LiDAR CRS units) used for tuning."""

    min_x: float
    min_y: float
    max_x: float
    max_y: float

    def __post_init__(self) -> None:
        if self.max_x <= self.min_x or self.max_y <= self.min_y:
            raise LidarError(f"invalid sample area: {self.to_dict()}")

    @property
    def width(self) -> float:
        return self.max_x - self.min_x

    @property
    def height(self) -> float:
        return self.max_y - self.min_y

    @property
    def center(self) -> tuple[float, float]:
        return (self.min_x + self.max_x) / 2.0, (self.min_y + self.max_y) / 2.0

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        return self.min_x, self.min_y, self.max_x, self.max_y

    def to_dict(self) -> dict[str, float]:
        return {
            "min_x": self.min_x,
            "min_y": self.min_y,
            "max_x": self.max_x,
            "max_y": self.max_y,
            "width": self.width,
            "height": self.height,
        }


def select_sample_area(
    info_or_bounds: LidarInfo | tuple[float, float, float, float],
    *,
    size_m: float = DEFAULT_SAMPLE_SIZE_M,
    center: tuple[float, float] | None = None,
) -> SampleArea:
    """Pick a square sample area of size_m inside the LiDAR bounds (clamped at edges)."""
    if size_m <= 0:
        raise LidarError(f"sample size must be positive, got {size_m}")
    if isinstance(info_or_bounds, LidarInfo):
        min_x, min_y, max_x, max_y = info_or_bounds.extent
    else:
        min_x, min_y, max_x, max_y = (float(v) for v in info_or_bounds)
    if max_x <= min_x or max_y <= min_y:
        raise LidarError("LiDAR bounds are empty; cannot choose a sample area")
    cx, cy = center if center is not None else ((min_x + max_x) / 2.0, (min_y + max_y) / 2.0)
    half_w = min(size_m, max_x - min_x) / 2.0
    half_h = min(size_m, max_y - min_y) / 2.0
    lo_x, hi_x = min_x + half_w, max_x - half_w
    lo_y, hi_y = min_y + half_h, max_y - half_h
    sx = min(max(cx, lo_x), hi_x)
    sy = min(max(cy, lo_y), hi_y)
    return SampleArea(sx - half_w, sy - half_h, sx + half_w, sy + half_h)


@dataclass(frozen=True)
class PointSample:
    """Points inside a SampleArea (optionally subsampled to max_points)."""

    x: np.ndarray
    y: np.ndarray
    z: np.ndarray
    classification: np.ndarray
    total_in_area: int

    @property
    def point_count(self) -> int:
        return int(self.classification.shape[0])

    def take(self, mask: np.ndarray) -> PointSample:
        """Return a new PointSample with the masked points (same total_in_area)."""
        return PointSample(
            x=self.x[mask],
            y=self.y[mask],
            z=self.z[mask],
            classification=self.classification[mask],
            total_in_area=self.total_in_area,
        )

    def to_dict(self) -> dict[str, Any]:
        return {"point_count": self.point_count, "total_in_area": self.total_in_area}


def _empty_sample(total_in_area: int = 0) -> PointSample:
    return PointSample(
        x=np.empty(0, dtype=np.float64),
        y=np.empty(0, dtype=np.float64),
        z=np.empty(0, dtype=np.float64),
        classification=np.empty(0, dtype=np.uint8),
        total_in_area=total_in_area,
    )


def read_sample(
    path: Path | str,
    area: SampleArea,
    *,
    max_points: int = DEFAULT_MAX_SAMPLE_POINTS,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> PointSample:
    """Read the points inside area (streaming) and deterministically subsample."""
    if max_points < 1:
        raise LidarError(f"max_points must be >= 1, got {max_points}")
    xs: list[np.ndarray] = []
    ys: list[np.ndarray] = []
    zs: list[np.ndarray] = []
    classes: list[np.ndarray] = []
    for chunk in iter_point_chunks(path, chunk_size=chunk_size):
        inside = (
            (chunk.x >= area.min_x)
            & (chunk.x <= area.max_x)
            & (chunk.y >= area.min_y)
            & (chunk.y <= area.max_y)
        )
        if np.any(inside):
            xs.append(chunk.x[inside])
            ys.append(chunk.y[inside])
            zs.append(chunk.z[inside])
            classes.append(chunk.classification[inside])
    if not xs:
        return _empty_sample(0)
    sample = PointSample(
        x=np.concatenate(xs),
        y=np.concatenate(ys),
        z=np.concatenate(zs),
        classification=np.concatenate(classes),
        total_in_area=int(sum(arr.size for arr in classes)),
    )
    if sample.point_count <= max_points:
        return sample
    picks = np.linspace(0, sample.point_count - 1, max_points).astype(np.int64)
    return PointSample(
        x=sample.x[picks],
        y=sample.y[picks],
        z=sample.z[picks],
        classification=sample.classification[picks],
        total_in_area=sample.total_in_area,
    )


def write_points_las(
    path: Path | str,
    sample: PointSample,
    *,
    epsg: int | None = None,
    source_path: Path | str | None = None,
) -> Path:
    """Write a PointSample to a temporary LAS file (for external tuning engines)."""
    laspy = get_laspy()
    target = Path(path)
    try:
        scales = np.array([0.001, 0.001, 0.001], dtype=np.float64)
        offsets = np.zeros(3, dtype=np.float64)
        if source_path is not None:
            with laspy.open(str(source_path)) as reader:
                scales = np.asarray(reader.header.scales, dtype=np.float64).copy()
                offsets = np.asarray(reader.header.offsets, dtype=np.float64).copy()
        header = laspy.LasHeader(point_format=3, version="1.2")
        header.scales = scales
        header.offsets = offsets
        las = laspy.LasData(header)
        las.x, las.y, las.z = sample.x, sample.y, sample.z
        las.classification = sample.classification.astype(np.uint8)
        if epsg is not None:
            from laspy.vlrs.known import WktCoordinateSystemVlr

            las.header.vlrs.append(WktCoordinateSystemVlr(wkt_for_epsg(epsg)))
        target.parent.mkdir(parents=True, exist_ok=True)
        las.write(str(target))
    except LidarError:
        raise
    except Exception as exc:  # laspy/lazrs raise several backend-specific errors
        raise LidarError(f"cannot write sample LAS {target}: {exc}") from exc
    return target
