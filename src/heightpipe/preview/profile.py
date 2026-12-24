"""Cross-section profile sampling along a line through an elevation grid."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class ProfileSample:
    """One sample along a profile: distance in metres, elevation or None for NoData/void."""

    distance_m: float
    elevation_m: float | None
    col: float
    row: float
    nodata: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "distance_m": self.distance_m,
            "elevation_m": self.elevation_m,
            "col": self.col,
            "row": self.row,
            "nodata": self.nodata,
        }


@dataclass(frozen=True)
class Profile:
    """Sampled cross-section with length and valid-elevation summary."""

    samples: tuple[ProfileSample, ...]
    length_m: float
    cell_size: float
    min_elevation: float | None
    max_elevation: float | None
    nodata_fraction: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "samples": [sample.to_dict() for sample in self.samples],
            "length_m": self.length_m,
            "cell_size": self.cell_size,
            "min_elevation": self.min_elevation,
            "max_elevation": self.max_elevation,
            "nodata_fraction": self.nodata_fraction,
        }


def _validate_line(
    shape: tuple[int, int], start: tuple[float, float], end: tuple[float, float]
) -> tuple[float, float, float, float]:
    height, width = shape
    if height < 1 or width < 1:
        raise ValueError(f"elevation grid is empty: {shape}")
    x0, y0 = float(start[0]), float(start[1])
    x1, y1 = float(end[0]), float(end[1])
    for name, value, limit in (
        ("start col", x0, width - 1),
        ("start row", y0, height - 1),
        ("end col", x1, width - 1),
        ("end row", y1, height - 1),
    ):
        if not math.isfinite(value) or value < 0.0 or value > float(limit):
            raise ValueError(f"{name} {value} is outside image coordinates 0..{limit}")
    return x0, y0, x1, y1


def _bilinear_sample(
    values: np.ndarray, bad: np.ndarray, col: float, row: float
) -> tuple[float | None, bool]:
    height, width = values.shape
    c0 = min(int(math.floor(col)), max(0, width - 2)) if width > 1 else 0
    r0 = min(int(math.floor(row)), max(0, height - 2)) if height > 1 else 0
    c1 = min(width - 1, c0 + 1) if width > 1 else c0
    r1 = min(height - 1, r0 + 1) if height > 1 else r0
    fx = max(0.0, min(1.0, col - c0)) if width > 1 else 0.0
    fy = max(0.0, min(1.0, row - r0)) if height > 1 else 0.0
    neighbors = (
        (r0, c0, (1.0 - fx) * (1.0 - fy)),
        (r0, c1, fx * (1.0 - fy)),
        (r1, c0, (1.0 - fx) * fy),
        (r1, c1, fx * fy),
    )
    total = 0.0
    for r, c, weight in neighbors:
        if weight <= 1e-12:
            continue
        if bad[r, c]:
            return None, True
        total += float(values[r, c]) * weight
    return total, False


def _nearest_sample(
    values: np.ndarray, bad: np.ndarray, col: float, row: float
) -> tuple[float | None, bool]:
    c = max(0, min(values.shape[1] - 1, int(round(col))))
    r = max(0, min(values.shape[0] - 1, int(round(row))))
    if bad[r, c]:
        return None, True
    return float(values[r, c]), False


def sample_profile(
    elev: np.ndarray,
    nodata: np.ndarray | None = None,
    start: tuple[float, float] = (0.0, 0.0),
    end: tuple[float, float] = (1.0, 1.0),
    *,
    cell_size: float = 1.0,
    samples: int | None = None,
    method: str = "bilinear",
) -> Profile:
    """Sample a profile between pixel-center coordinates (col, row), bilinear or nearest."""
    arr = np.asarray(elev, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError(f"elevation array must be 2D, got shape {arr.shape}")
    bad = ~np.isfinite(arr)
    if nodata is not None:
        mask = np.asarray(nodata, dtype=bool)
        if mask.shape != arr.shape:
            raise ValueError(f"nodata shape {mask.shape} does not match elevation {arr.shape}")
        bad = bad | mask
    if not math.isfinite(cell_size) or float(cell_size) <= 0.0:
        raise ValueError(f"cell_size must be a positive finite number, got {cell_size!r}")
    if method not in ("bilinear", "nearest"):
        raise ValueError(f"method must be 'bilinear' or 'nearest', got {method!r}")
    x0, y0, x1, y1 = _validate_line(arr.shape, start, end)
    length_px = math.hypot(x1 - x0, y1 - y0)
    count = int(samples) if samples is not None else max(2, int(math.ceil(length_px)) + 1)
    if count < 1:
        raise ValueError(f"samples must be >= 1, got {samples!r}")
    sampler = _bilinear_sample if method == "bilinear" else _nearest_sample
    points: list[ProfileSample] = []
    valid_values: list[float] = []
    for index in range(count):
        t = 0.0 if count == 1 else index / (count - 1)
        col = x0 + (x1 - x0) * t
        row = y0 + (y1 - y0) * t
        value, is_bad = sampler(arr, bad, col, row)
        if is_bad:
            value = None
        else:
            valid_values.append(float(value))
        points.append(
            ProfileSample(
                distance_m=length_px * t * float(cell_size),
                elevation_m=value,
                col=col,
                row=row,
                nodata=is_bad,
            )
        )
    nodata_fraction = sum(1 for p in points if p.nodata) / len(points)
    return Profile(
        samples=tuple(points),
        length_m=length_px * float(cell_size),
        cell_size=float(cell_size),
        min_elevation=min(valid_values) if valid_values else None,
        max_elevation=max(valid_values) if valid_values else None,
        nodata_fraction=nodata_fraction,
    )


def sample_at_distance(profile: Profile, distance_m: float) -> ProfileSample | None:
    """Interpolate a profile at a distance along the line (None for empty profiles).

    Image-space (col, row) is interpolated linearly between the two nearest samples so a hover
    readout can be synchronised with a marker on the linked tile/map view.
    """
    samples = profile.samples
    if not samples or not math.isfinite(distance_m):
        return None
    target = max(0.0, min(float(profile.length_m), float(distance_m)))
    count = len(samples)
    if count == 1 or profile.length_m <= 0.0:
        first = samples[0]
        return ProfileSample(
            distance_m=target,
            elevation_m=first.elevation_m,
            col=first.col,
            row=first.row,
            nodata=first.nodata,
        )
    position = target / profile.length_m * (count - 1)
    low = min(count - 2, max(0, int(math.floor(position))))
    high = min(count - 1, low + 1)
    frac = position - low
    start, end = samples[low], samples[high]
    col = start.col + (end.col - start.col) * frac
    row = start.row + (end.row - start.row) * frac
    if start.elevation_m is None or end.elevation_m is None:
        return ProfileSample(distance_m=target, elevation_m=None, col=col, row=row, nodata=True)
    elevation = start.elevation_m + (end.elevation_m - start.elevation_m) * frac
    return ProfileSample(distance_m=target, elevation_m=elevation, col=col, row=row, nodata=False)


def profile_from_tile(tile: Any, start: tuple[float, float], end: tuple[float, float]) -> Profile:
    """Sample a profile directly from a preview TilePreview-like object."""
    return sample_profile(tile.elev, tile.nodata, start, end)


def default_profile_line(
    width: int, height: int
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Horizontal center line used as the initial LiDAR before/after profile."""
    if width < 2 or height < 1:
        return (0.0, 0.0), (float(max(0, width - 1)), float(max(0, height - 1)))
    row = (height - 1) / 2.0
    return (0.0, row), (float(width - 1), row)


__all__ = [
    "Profile",
    "ProfileSample",
    "default_profile_line",
    "profile_from_tile",
    "sample_at_distance",
    "sample_profile",
]
