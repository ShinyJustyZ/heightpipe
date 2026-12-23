"""Shared synthetic fixtures for HeightPipe tests (no committed binary data)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

_GDAL_DTYPES = {
    "float32": "GDT_Float32",
    "float64": "GDT_Float64",
    "int16": "GDT_Int16",
    "uint16": "GDT_UInt16",
}


@pytest.fixture
def make_geotiff():
    """Return a factory writing a small single-band GeoTIFF with GDAL."""
    pytest.importorskip("osgeo.gdal")

    def _make(
        path: Path | str,
        data,
        *,
        epsg: int | None = 3857,
        geotransform: tuple[float, ...] | None = None,
        nodata: float | None = None,
        dtype: str = "float32",
    ) -> Path:
        from osgeo import gdal, osr

        gdal.UseExceptions()
        gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
        arr = np.asarray(data, dtype=dtype)
        height, width = arr.shape
        gt = geotransform or (
            -500.0,
            1000.0 / width,
            0.0,
            500.0,
            0.0,
            -1000.0 / height,
        )
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        ds = gdal.GetDriverByName("GTiff").Create(
            str(target), width, height, 1, getattr(gdal, _GDAL_DTYPES[dtype])
        )
        ds.SetGeoTransform(tuple(float(v) for v in gt))
        if epsg is not None:
            srs = osr.SpatialReference()
            srs.ImportFromEPSG(epsg)
            ds.SetProjection(srs.ExportToWkt())
        band = ds.GetRasterBand(1)
        band.WriteArray(arr)
        if nodata is not None:
            band.SetNoDataValue(float(nodata))
        band.FlushCache()
        ds.FlushCache()
        ds = None
        return target

    return _make


@pytest.fixture
def ramp():
    """8x8 float32 ramp from 100 to 163 m in 1 m steps (row-major)."""

    def _ramp(rows: int = 8, cols: int = 8, start: float = 100.0) -> np.ndarray:
        return (start + np.arange(rows * cols, dtype="float32").reshape(rows, cols)).astype(
            "float32"
        )

    return _ramp
