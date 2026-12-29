"""Read 256x256 float elevation + NoData windows from the warped EPSG:3857 source."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from heightpipe.config.settings import Settings
from heightpipe.core.errors import GeoError, TilingError
from heightpipe.geo.gdal_env import get_gdal
from heightpipe.geo.zoom import tile_span
from heightpipe.tiling.plan import tile_mercator_bounds

_RESAMPLING = {
    "near": "GRA_NearestNeighbour",
    "bilinear": "GRA_Bilinear",
    "cubic": "GRA_Cubic",
    "lanczos": "GRA_Lanczos",
    "average": "GRA_Average",
}


@dataclass(frozen=True)
class TileSample:
    """Sampled tile elevation array and boolean NoData mask."""

    elev: np.ndarray
    nodata: np.ndarray
    _scan_cache: tuple[bool, float | None, float | None] | None = field(
        default=None, init=False, repr=False, compare=False
    )

    def scan(self) -> tuple[bool, float | None, float | None]:
        """Return (is_empty, min, max) from one masked scan, cached on the sample."""
        cached = self._scan_cache
        if cached is None:
            mask = np.asarray(self.nodata, dtype=bool)
            empty = bool(mask.all())
            low = high = None
            if not empty:
                values = self.elev[~mask]
                finite = np.isfinite(values)
                if np.any(finite):
                    valid = values[finite]
                    low, high = float(valid.min()), float(valid.max())
            cached = (empty, low, high)
            object.__setattr__(self, "_scan_cache", cached)
        return cached

    @property
    def is_empty(self) -> bool:
        """True when every pixel is NoData."""
        return self.scan()[0]

    def valid_range(self) -> tuple[float, float] | None:
        """Return (min, max) over valid finite pixels, or None when empty."""
        _empty, low, high = self.scan()
        if low is None or high is None:
            return None
        return low, high


class TileSampler:
    """GDAL-backed tile window reader; one instance per process/worker."""

    def __init__(self, source_path: Path | str, settings: Settings) -> None:
        self.source_path = Path(source_path)
        self.settings = settings
        self.resolution = settings.resolution
        if settings.resampling not in _RESAMPLING:
            raise TilingError(
                f"unsupported resampling {settings.resampling!r}; "
                f"choose one of {sorted(_RESAMPLING)}"
            )
        self._gdal = get_gdal()
        try:
            self._ds = self._gdal.Open(str(self.source_path), self._gdal.GA_ReadOnly)
        except RuntimeError as exc:
            raise GeoError(f"cannot open warped source {self.source_path}: {exc}") from exc
        if self._ds is None:
            raise GeoError(
                f"cannot open warped source {self.source_path}: GDAL returned no dataset"
            )
        gt = self._ds.GetGeoTransform(can_return_null=True)
        if gt is None:
            self._ds = None
            raise GeoError(f"warped source {self.source_path} has no geotransform")
        if abs(gt[2]) > 1e-9 or abs(gt[4]) > 1e-9:
            self._ds = None
            raise GeoError(f"warped source {self.source_path} must be north-up without rotation")
        self._gt = tuple(float(v) for v in gt)
        self._width = int(self._ds.RasterXSize)
        self._height = int(self._ds.RasterYSize)
        self._band = self._ds.GetRasterBand(1)
        if self._band is None:
            self._ds = None
            raise GeoError(f"warped source {self.source_path} has no band 1")
        self._nodata = self._band.GetNoDataValue()
        self._nodata_is_finite = self._nodata is not None and not (
            isinstance(self._nodata, float) and math.isnan(self._nodata)
        )
        self._mask_band = self._band.GetMaskBand()
        mask_flags = int(self._mask_band.GetMaskFlags())
        self._mask_all_valid = bool(mask_flags & self._gdal.GMF_ALL_VALID)
        nodata_mask_flag = int(getattr(self._gdal, "GMF_NODATA", 0))
        mask_is_pure_nodata = nodata_mask_flag and mask_flags == nodata_mask_flag
        # Skip the redundant mask-band read when the finite NoData value already handles it.
        self._read_mask = not self._mask_all_valid and not (
            mask_is_pure_nodata and self._nodata_is_finite
        )
        self._alg = getattr(self._gdal, _RESAMPLING[settings.resampling])
        self._extent = self._raster_extent()
        self._empty_sample: TileSample | None = None

    def close(self) -> None:
        """Release the GDAL dataset."""
        self._empty_sample = None
        self._mask_band = None
        self._band = None
        self._ds = None

    def __enter__(self) -> TileSampler:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _raster_extent(self) -> tuple[float, float, float, float]:
        ulx, xres, _, uly, _, yres = self._gt
        return ulx, uly + self._height * yres, ulx + self._width * xres, uly

    def _empty_tile(self) -> TileSample:
        if self._empty_sample is None:
            res = self.resolution
            self._empty_sample = TileSample(
                elev=np.full((res, res), np.nan, dtype=np.float64),
                nodata=np.ones((res, res), dtype=bool),
            )
        return self._empty_sample

    def tile_in_extent(self, zoom: int, x: int, y: int) -> bool:
        """Cheap extent test: False when tile (x, y) cannot overlap the warped raster."""
        tx0, ty0, tx1, ty1 = tile_mercator_bounds(zoom, x, y)
        rx0, ry0, rx1, ry1 = self._extent
        return min(tx1, rx1) > max(tx0, rx0) and min(ty1, ry1) > max(ty0, ry0)

    def read_tile(self, zoom: int, x: int, y: int) -> TileSample:
        """Read tile (x, y) as a res x res float64 elevation array + NoData mask."""
        res = self.resolution
        tx0, ty0, tx1, ty1 = tile_mercator_bounds(zoom, x, y)
        rx0, ry0, rx1, ry1 = self._extent
        ix0, ix1 = max(tx0, rx0), min(tx1, rx1)
        iy0, iy1 = max(ty0, ry0), min(ty1, ry1)
        if ix1 <= ix0 or iy1 <= iy0:
            return self._empty_tile()
        ulx, xres, _, uly, _, yres = self._gt
        sx0 = max(0, int(math.floor((ix0 - ulx) / xres + 1e-9)))
        sx1 = min(self._width, int(math.ceil((ix1 - ulx) / xres - 1e-9)))
        sy0 = max(0, int(math.floor((iy1 - uly) / yres + 1e-9)))
        sy1 = min(self._height, int(math.ceil((iy0 - uly) / yres - 1e-9)))
        if sx1 <= sx0 or sy1 <= sy0:
            return self._empty_tile()
        pix = tile_span(zoom) / res
        c0 = max(0, min(res, int(math.floor((ix0 - tx0) / pix))))
        c1 = max(0, min(res, int(math.ceil((ix1 - tx0) / pix))))
        r0 = max(0, min(res, int(math.floor((ty1 - iy1) / pix))))
        r1 = max(0, min(res, int(math.ceil((ty1 - iy0) / pix))))
        if c1 <= c0 or r1 <= r0:
            return self._empty_tile()
        elev = np.full((res, res), np.nan, dtype=np.float64)
        nodata = np.ones((res, res), dtype=bool)
        dw, dh = c1 - c0, r1 - r0
        try:
            data = self._band.ReadAsArray(
                sx0,
                sy0,
                sx1 - sx0,
                sy1 - sy0,
                buf_xsize=dw,
                buf_ysize=dh,
                buf_type=self._gdal.GDT_Float64,
                resample_alg=self._alg,
            )
        except RuntimeError as exc:
            raise TilingError(
                f"failed reading tile ({zoom}/{x}/{y}) from {self.source_path}: {exc}"
            ) from exc
        data = np.asarray(data, dtype=np.float64)
        bad = ~np.isfinite(data)
        if self._nodata_is_finite:
            # Exact equality, not isclose: valid near-zero heights must not become NoData.
            bad |= data == float(self._nodata)
        if self._read_mask:
            try:
                m = self._mask_band.ReadAsArray(
                    sx0,
                    sy0,
                    sx1 - sx0,
                    sy1 - sy0,
                    buf_xsize=dw,
                    buf_ysize=dh,
                    buf_type=self._gdal.GDT_Byte,
                    resample_alg=self._gdal.GRA_NearestNeighbour,
                )
                bad |= np.asarray(m) == 0
            except RuntimeError as exc:
                raise TilingError(f"failed reading mask for tile ({zoom}/{x}/{y}): {exc}") from exc
        if np.any(bad):
            data = data.copy()
            data[bad] = np.nan
        elev[r0:r1, c0:c1] = data
        nodata[r0:r1, c0:c1] = bad
        return TileSample(elev=elev, nodata=nodata)
