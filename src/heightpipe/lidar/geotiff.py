"""Read/write LiDAR DEM grids as georeferenced float32 GeoTIFFs (atomic writes)."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np

from heightpipe.core.errors import LidarError
from heightpipe.geo.crs import wkt_for_epsg
from heightpipe.geo.gdal_env import get_gdal
from heightpipe.lidar.grid import GridSpec, RasterGrid, RasterizeResult

_BLOCK_TARGET_PIXELS = 1_048_576


def _block_rows(width: int, height: int) -> int:
    width = max(1, int(width))
    return max(1, min(int(height), _BLOCK_TARGET_PIXELS // width))


def write_geotiff(path: Path | str, grid: RasterGrid, *, epsg: int | None = None) -> Path:
    """Atomically write a RasterGrid as a single-band float32 GeoTIFF."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    gdal = get_gdal()
    tmp = target.with_name(f".{target.stem}.writing{target.suffix or '.tif'}")
    try:
        driver = gdal.GetDriverByName("GTiff")
        ds = driver.Create(
            str(tmp),
            int(grid.spec.width),
            int(grid.spec.height),
            1,
            gdal.GDT_Float32,
            options=["COMPRESS=DEFLATE", "TILED=YES"],
        )
        if ds is None:
            raise LidarError(f"GDAL could not create GeoTIFF {target}")
        try:
            ds.SetGeoTransform(grid.spec.geotransform())
            if epsg is not None:
                ds.SetProjection(wkt_for_epsg(epsg))
            band = ds.GetRasterBand(1)
            band.WriteArray(np.asarray(grid.data, dtype=np.float32))
            band.SetNoDataValue(float(grid.nodata))
            band.FlushCache()
            ds.FlushCache()
        finally:
            ds = None
        os.replace(tmp, target)
    except RuntimeError as exc:
        tmp.unlink(missing_ok=True)
        raise LidarError(f"failed to write LiDAR DEM GeoTIFF {target}: {exc}") from exc
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return target


def _open_geotiff(path: Path | str):
    gdal = get_gdal()
    source = Path(path)
    try:
        ds = gdal.Open(str(source), gdal.GA_ReadOnly)
    except RuntimeError as exc:
        raise LidarError(f"cannot open DEM GeoTIFF {source}: {exc}") from exc
    if ds is None:
        raise LidarError(f"cannot open DEM GeoTIFF {source}")
    return gdal, source, ds


def _open_grid_meta(ds, band, source: Path, fallback_nodata: float) -> tuple[GridSpec, float]:
    gt = ds.GetGeoTransform(can_return_null=True)
    if gt is None:
        raise LidarError(f"DEM GeoTIFF {source} has no geotransform")
    band_nodata = band.GetNoDataValue()
    effective_nodata = float(band_nodata) if band_nodata is not None else float(fallback_nodata)
    spec = GridSpec(
        origin_x=float(gt[0]),
        origin_y=float(gt[3]),
        grid_step=abs(float(gt[1])),
        width=int(ds.RasterXSize),
        height=int(ds.RasterYSize),
    )
    return spec, effective_nodata


def _valid_values(block: np.ndarray, nodata: float) -> tuple[int, float | None, float | None]:
    valid = np.isfinite(block) & (block != np.float32(nodata))
    count = int(np.count_nonzero(valid))
    if count == 0:
        return 0, None, None
    values = block[valid]
    return count, float(values.min()), float(values.max())


def read_geotiff_grid(
    path: Path | str, *, nodata: float = -32768.0, cell_stat: str = "min"
) -> RasterGrid:
    """Read a single-band GeoTIFF into a RasterGrid using bounded windowed reads."""
    gdal, source, ds = _open_geotiff(path)
    try:
        band = ds.GetRasterBand(1)
        spec, effective_nodata = _open_grid_meta(ds, band, source, nodata)
        data = np.empty((spec.height, spec.width), dtype=np.float32)
        filled = 0
        rows_per_block = _block_rows(spec.width, spec.height)
        for row in range(0, spec.height, rows_per_block):
            rows = min(rows_per_block, spec.height - row)
            try:
                block = np.asarray(
                    band.ReadAsArray(0, row, spec.width, rows, buf_type=gdal.GDT_Float32),
                    dtype=np.float32,
                ).reshape(rows, spec.width)
            except RuntimeError as exc:
                raise LidarError(f"failed reading DEM GeoTIFF {source}: {exc}") from exc
            count, _low, _high = _valid_values(block, effective_nodata)
            filled += count
            data[row : row + rows, :] = block
    finally:
        ds = None
    return RasterGrid(
        data=data,
        spec=spec,
        nodata=effective_nodata,
        cell_stat=cell_stat,
        point_count=0,
        filled_cells=filled,
    )


def describe_geotiff(
    path: Path | str, *, nodata: float = -32768.0, cell_stat: str = "min"
) -> RasterizeResult:
    """Summarize an external engine's GeoTIFF by windowed reads (never loads the whole grid)."""
    gdal, source, ds = _open_geotiff(path)
    try:
        band = ds.GetRasterBand(1)
        spec, effective_nodata = _open_grid_meta(ds, band, source, nodata)
        filled = 0
        low: float | None = None
        high: float | None = None
        rows_per_block = _block_rows(spec.width, spec.height)
        for row in range(0, spec.height, rows_per_block):
            rows = min(rows_per_block, spec.height - row)
            try:
                block = np.asarray(
                    band.ReadAsArray(0, row, spec.width, rows, buf_type=gdal.GDT_Float32),
                    dtype=np.float32,
                ).reshape(rows, spec.width)
            except RuntimeError as exc:
                raise LidarError(f"failed reading DEM GeoTIFF {source}: {exc}") from exc
            count, block_low, block_high = _valid_values(block, effective_nodata)
            filled += count
            if count:
                assert block_low is not None and block_high is not None
                low = block_low if low is None else min(low, block_low)
                high = block_high if high is None else max(high, block_high)
    finally:
        ds = None
    return RasterizeResult(
        path=source,
        spec=spec,
        nodata=effective_nodata,
        cell_stat=cell_stat,
        point_count=0,
        filled_cells=filled,
        min_z=low,
        max_z=high,
    )
