"""Read/write LiDAR DEM grids as georeferenced float32 GeoTIFFs (atomic writes)."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np

from heightpipe.core.errors import LidarError
from heightpipe.geo.crs import wkt_for_epsg
from heightpipe.geo.gdal_env import get_gdal
from heightpipe.lidar.grid import GridSpec, RasterGrid, RasterizeResult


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


def read_geotiff_grid(
    path: Path | str, *, nodata: float = -32768.0, cell_stat: str = "min"
) -> RasterGrid:
    """Read a single-band GeoTIFF back into a RasterGrid."""
    source = Path(path)
    gdal = get_gdal()
    try:
        ds = gdal.Open(str(source), gdal.GA_ReadOnly)
    except RuntimeError as exc:
        raise LidarError(f"cannot open DEM GeoTIFF {source}: {exc}") from exc
    if ds is None:
        raise LidarError(f"cannot open DEM GeoTIFF {source}")
    try:
        gt = ds.GetGeoTransform(can_return_null=True)
        if gt is None:
            raise LidarError(f"DEM GeoTIFF {source} has no geotransform")
        band = ds.GetRasterBand(1)
        data = np.asarray(band.ReadAsArray(buf_type=gdal.GDT_Float32), dtype=np.float32).reshape(
            ds.RasterYSize, ds.RasterXSize
        )
        band_nodata = band.GetNoDataValue()
    except RuntimeError as exc:
        raise LidarError(f"failed reading DEM GeoTIFF {source}: {exc}") from exc
    finally:
        ds = None
    spec = GridSpec(
        origin_x=float(gt[0]),
        origin_y=float(gt[3]),
        grid_step=abs(float(gt[1])),
        width=int(data.shape[1]),
        height=int(data.shape[0]),
    )
    effective_nodata = float(band_nodata) if band_nodata is not None else float(nodata)
    valid = np.isfinite(data) & (data != effective_nodata)
    return RasterGrid(
        data=data,
        spec=spec,
        nodata=effective_nodata,
        cell_stat=cell_stat,
        point_count=0,
        filled_cells=int(valid.sum()),
    )


def describe_geotiff(
    path: Path | str, *, nodata: float = -32768.0, cell_stat: str = "min"
) -> RasterizeResult:
    """Build a RasterizeResult summary for an external engine's GeoTIFF output."""
    grid = read_geotiff_grid(path, nodata=nodata, cell_stat=cell_stat)
    low_high = grid.value_range()
    return RasterizeResult(
        path=Path(path),
        spec=grid.spec,
        nodata=grid.nodata,
        cell_stat=cell_stat,
        point_count=0,
        filled_cells=grid.filled_cells,
        min_z=low_high[0] if low_high else None,
        max_z=low_high[1] if low_high else None,
    )
