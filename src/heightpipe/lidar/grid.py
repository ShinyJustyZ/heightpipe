"""In-memory LiDAR grid math: north-up GridSpec, min/avg cell accumulator, RasterGrid."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from heightpipe.config import defaults
from heightpipe.core.errors import LidarError
from heightpipe.lidar.options import RasterizeParams

_FILL_EPS = 1e-9
CELL_BYTES = {"min": 8, "avg": 16}


def estimated_grid_bytes(spec: GridSpec, cell_stat: str) -> int:
    """Bytes needed for the dense accumulator arrays of spec."""
    per_cell = CELL_BYTES.get(cell_stat, 16)
    return int(spec.width) * int(spec.height) * per_cell


def check_grid_budget(
    spec: GridSpec, cell_stat: str, memory_budget_bytes: int | None = None
) -> None:
    """Raise an actionable LidarError before allocating an oversized dense grid."""
    budget = (
        defaults.LIDAR_MAX_GRID_MEMORY_BYTES
        if memory_budget_bytes is None
        else int(memory_budget_bytes)
    )
    required = estimated_grid_bytes(spec, cell_stat)
    if required <= budget:
        return
    suggested = spec.grid_step * math.sqrt(required / max(budget, 1))
    suggested = math.ceil(suggested * 10.0) / 10.0
    raise LidarError(
        f"LiDAR grid {spec.width} x {spec.height} cells at grid_step {spec.grid_step:g} "
        f"would need about {required / (1024 * 1024):.0f} MB "
        f"(budget {budget / (1024 * 1024):.0f} MB); increase the cell size "
        f"(--lidar-grid-step, at least {suggested:g}) or split the LiDAR file into smaller "
        "extents"
    )


@dataclass(frozen=True)
class GridSpec:
    """North-up raster grid: upper-left origin, cell size and pixel dimensions."""

    origin_x: float
    origin_y: float
    grid_step: float
    width: int
    height: int

    def geotransform(self) -> tuple[float, float, float, float, float, float]:
        return (self.origin_x, self.grid_step, 0.0, self.origin_y, 0.0, -self.grid_step)

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        """(min_x, min_y, max_x, max_y) of the grid."""
        return (
            self.origin_x,
            self.origin_y - self.height * self.grid_step,
            self.origin_x + self.width * self.grid_step,
            self.origin_y,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "origin_x": self.origin_x,
            "origin_y": self.origin_y,
            "grid_step": self.grid_step,
            "width": self.width,
            "height": self.height,
            "bounds": list(self.bounds),
        }


@dataclass(frozen=True)
class RasterGrid:
    """In-memory rasterized DEM grid (NoData cells hold RasterizeParams.nodata)."""

    data: np.ndarray
    spec: GridSpec
    nodata: float
    cell_stat: str
    point_count: int
    filled_cells: int

    def valid_mask(self) -> np.ndarray:
        return np.isfinite(self.data) & (self.data != self.nodata)

    def value_range(self) -> tuple[float, float] | None:
        valid = self.valid_mask()
        if not np.any(valid):
            return None
        values = self.data[valid]
        return float(values.min()), float(values.max())

    @property
    def valid_fraction(self) -> float:
        return self.filled_cells / float(self.data.size) if self.data.size else 0.0

    def to_dict(self) -> dict[str, Any]:
        low_high = self.value_range()
        return {
            "spec": self.spec.to_dict(),
            "nodata": self.nodata,
            "cell_stat": self.cell_stat,
            "point_count": self.point_count,
            "filled_cells": self.filled_cells,
            "valid_fraction": self.valid_fraction,
            "min_z": low_high[0] if low_high else None,
            "max_z": low_high[1] if low_high else None,
        }


@dataclass(frozen=True)
class RasterizeResult:
    """Summary of one written LiDAR DEM GeoTIFF."""

    path: Path
    spec: GridSpec
    nodata: float
    cell_stat: str
    point_count: int
    filled_cells: int
    min_z: float | None
    max_z: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "spec": self.spec.to_dict(),
            "nodata": self.nodata,
            "cell_stat": self.cell_stat,
            "point_count": self.point_count,
            "filled_cells": self.filled_cells,
            "min_z": self.min_z,
            "max_z": self.max_z,
        }


def grid_spec_for_bounds(
    min_x: float, min_y: float, max_x: float, max_y: float, grid_step: float
) -> GridSpec:
    """Snap a bounds rectangle outward to a north-up grid of grid_step cells."""
    if grid_step <= 0 or not math.isfinite(grid_step):
        raise LidarError(f"grid_step must be a positive number, got {grid_step!r}")
    values = (min_x, min_y, max_x, max_y)
    if not all(math.isfinite(v) for v in values):
        raise LidarError(f"LiDAR bounds must be finite, got {values!r}")
    if max_x < min_x or max_y < min_y:
        raise LidarError(f"invalid LiDAR bounds: {values!r}")
    origin_x = math.floor(min_x / grid_step) * grid_step
    origin_y = math.ceil(max_y / grid_step) * grid_step
    width = max(1, int(math.ceil((max_x - origin_x) / grid_step - _FILL_EPS)))
    height = max(1, int(math.ceil((origin_y - min_y) / grid_step - _FILL_EPS)))
    return GridSpec(origin_x, origin_y, float(grid_step), width, height)


class CellAccumulator:
    """Stream points into a fixed grid, keeping per-cell min or mean elevation."""

    def __init__(
        self,
        spec: GridSpec,
        cell_stat: str,
        *,
        memory_budget_bytes: int | None = None,
    ) -> None:
        if cell_stat not in ("min", "avg"):
            raise LidarError(f"cell_stat must be 'min' or 'avg', got {cell_stat!r}")
        check_grid_budget(spec, cell_stat, memory_budget_bytes)
        self.spec = spec
        self.cell_stat = cell_stat
        cells = int(spec.width) * int(spec.height)
        self._min = np.full(cells, np.inf, dtype=np.float64) if cell_stat == "min" else None
        self._sum = np.zeros(cells, dtype=np.float64) if cell_stat == "avg" else None
        self._counts = np.zeros(cells, dtype=np.int64) if cell_stat == "avg" else None
        self.point_count = 0

    def add(self, x: np.ndarray, y: np.ndarray, z: np.ndarray) -> int:
        """Accumulate one chunk of points; returns how many valid points were added."""
        xs = np.asarray(x, dtype=np.float64).ravel()
        ys = np.asarray(y, dtype=np.float64).ravel()
        zs = np.asarray(z, dtype=np.float64).ravel()
        keep = np.isfinite(xs) & np.isfinite(ys) & np.isfinite(zs)
        if not np.any(keep):
            return 0
        xs, ys, zs = xs[keep], ys[keep], zs[keep]
        spec = self.spec
        cols = np.floor((xs - spec.origin_x) / spec.grid_step).astype(np.int64)
        rows = np.floor((spec.origin_y - ys) / spec.grid_step).astype(np.int64)
        cols = np.clip(cols, 0, spec.width - 1)
        rows = np.clip(rows, 0, spec.height - 1)
        flat = rows * spec.width + cols
        if self.cell_stat == "min":
            assert self._min is not None
            order = np.lexsort((zs, flat))
            sorted_cells = flat[order]
            sorted_z = zs[order]
            first = np.empty(sorted_cells.size, dtype=bool)
            first[0] = True
            first[1:] = sorted_cells[1:] != sorted_cells[:-1]
            cells = sorted_cells[first]
            self._min[cells] = np.minimum(self._min[cells], sorted_z[first])
        else:
            assert self._sum is not None and self._counts is not None
            np.add.at(self._sum, flat, zs)
            np.add.at(self._counts, flat, 1)
        self.point_count += int(zs.size)
        return int(zs.size)

    def finalize(self) -> tuple[np.ndarray, np.ndarray]:
        """Return (values 2-D float64, valid mask); invalid entries are undefined."""
        if self.cell_stat == "min":
            assert self._min is not None
            values = self._min
            valid = np.isfinite(values)
        else:
            assert self._sum is not None and self._counts is not None
            valid = self._counts > 0
            values = self._sum
            np.divide(values, self._counts, out=values, where=valid)
        shape = (self.spec.height, self.spec.width)
        return values.reshape(shape), valid.reshape(shape)


def _crop_to_valid(
    values: np.ndarray, valid: np.ndarray, spec: GridSpec
) -> tuple[np.ndarray, np.ndarray, GridSpec]:
    rows = np.flatnonzero(np.any(valid, axis=1))
    cols = np.flatnonzero(np.any(valid, axis=0))
    if rows.size == 0 or cols.size == 0:
        return values, valid, spec
    r0, r1, c0, c1 = int(rows[0]), int(rows[-1]), int(cols[0]), int(cols[-1])
    cropped = GridSpec(
        origin_x=spec.origin_x + c0 * spec.grid_step,
        origin_y=spec.origin_y - r0 * spec.grid_step,
        grid_step=spec.grid_step,
        width=c1 - c0 + 1,
        height=r1 - r0 + 1,
    )
    window = (slice(r0, r1 + 1), slice(c0, c1 + 1))
    return values[window], valid[window], cropped


def _fill_nearest(
    values: np.ndarray, valid: np.ndarray, iterations: int
) -> tuple[np.ndarray, np.ndarray]:
    if iterations <= 0 or valid.all() or not valid.any():
        return values, valid
    height, width = values.shape
    cur_values, cur_valid = values, valid
    offsets = [(dr, dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1) if not (dr == 0 and dc == 0)]
    regions = []
    for dr, dc in offsets:
        rows = slice(max(0, -dr), min(height, height - dr))
        cols = slice(max(0, -dc), min(width, width - dc))
        src_rows = slice(rows.start + dr, rows.stop + dr)
        src_cols = slice(cols.start + dc, cols.stop + dc)
        regions.append(((src_rows, src_cols), (rows, cols)))
    for _ in range(iterations):
        result = cur_values.copy()
        filled = cur_valid.copy()
        changed = False
        for src, dst in regions:
            neighbor_v = cur_valid[src]
            take = (~filled[dst]) & neighbor_v
            if np.any(take):
                dst_values = result[dst]
                dst_values[take] = cur_values[src][take]
                filled[dst] |= take
                changed = True
        if not changed:
            break
        cur_values, cur_valid = result, filled
    return cur_values, cur_valid


def grid_from_accumulator(
    acc: CellAccumulator, spec: GridSpec, params: RasterizeParams
) -> RasterGrid:
    """Finalize an accumulator: fill gaps (optional), crop to data, apply NoData."""
    values, valid = acc.finalize()
    if not valid.any():
        raise LidarError("no LiDAR points landed inside the raster grid")
    if params.empty_fill == "nearest":
        values, valid = _fill_nearest(values, valid, params.max_fill_iterations)
    values, valid, cropped = _crop_to_valid(values, valid, spec)
    data = np.full(values.shape, params.nodata, dtype=np.float32)
    np.copyto(data, values, where=valid, casting="unsafe")
    return RasterGrid(
        data=data,
        spec=cropped,
        nodata=params.nodata,
        cell_stat=params.cell_stat,
        point_count=acc.point_count,
        filled_cells=int(np.count_nonzero(valid)),
    )


def build_grid(
    x: np.ndarray,
    y: np.ndarray,
    z: np.ndarray,
    params: RasterizeParams,
    *,
    bounds: tuple[float, float, float, float] | None = None,
    memory_budget_bytes: int | None = None,
) -> RasterGrid:
    """Rasterize in-memory point arrays into a RasterGrid (used by tuning/preview)."""
    xs = np.asarray(x, dtype=np.float64).ravel()
    ys = np.asarray(y, dtype=np.float64).ravel()
    zs = np.asarray(z, dtype=np.float64).ravel()
    finite = np.isfinite(xs) & np.isfinite(ys) & np.isfinite(zs)
    if not np.any(finite):
        raise LidarError("no valid points to rasterize (all coordinates are NaN/infinite)")
    xs, ys, zs = xs[finite], ys[finite], zs[finite]
    if bounds is None:
        bounds = (float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max()))
    spec = grid_spec_for_bounds(*bounds, params.grid_step)
    acc = CellAccumulator(spec, params.cell_stat, memory_budget_bytes=memory_budget_bytes)
    acc.add(xs, ys, zs)
    return grid_from_accumulator(acc, spec, params)
