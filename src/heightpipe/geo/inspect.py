"""Raster discovery and inspection: CRS, pixel size, flip state, NoData, stats."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from heightpipe.config.defaults import RASTER_EXTENSIONS
from heightpipe.core.errors import GeoError
from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress
from heightpipe.geo import crs
from heightpipe.geo.footprint import extent_from_geotransform
from heightpipe.geo.gdal_env import get_gdal

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RasterInfo:
    """Per-file inspection summary."""

    path: Path
    driver: str
    width: int
    height: int
    bands: int
    dtype: str
    crs_present: bool
    epsg: int | None
    pixel_size_x: float
    pixel_size_y: float
    flipped: bool
    nodata: float | None
    min_value: float | None
    max_value: float | None
    extent: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "driver": self.driver,
            "width": self.width,
            "height": self.height,
            "bands": self.bands,
            "dtype": self.dtype,
            "crs_present": self.crs_present,
            "epsg": self.epsg,
            "pixel_size_x": self.pixel_size_x,
            "pixel_size_y": self.pixel_size_y,
            "flipped": self.flipped,
            "nodata": self.nodata,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "extent": list(self.extent),
        }


@dataclass(frozen=True)
class DatasetInspection:
    """Dataset-level aggregate over all discovered rasters."""

    source_dir: Path
    files: tuple[RasterInfo, ...]
    common_epsg: int | None
    crs_consistent: bool
    has_missing_crs: bool
    resolution: float
    extent: tuple[float, float, float, float]
    min_value: float | None
    max_value: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_dir": str(self.source_dir),
            "file_count": len(self.files),
            "common_epsg": self.common_epsg,
            "crs_consistent": self.crs_consistent,
            "has_missing_crs": self.has_missing_crs,
            "resolution": self.resolution,
            "extent": list(self.extent),
            "min_value": self.min_value,
            "max_value": self.max_value,
            "files": [info.to_dict() for info in self.files],
        }


def discover_rasters(source_dir: Path | str) -> list[Path]:
    """Recursively find .tif/.tiff/.img rasters under source_dir (sorted, case-insensitive)."""
    root = Path(source_dir)
    if not root.exists():
        raise GeoError(f"source folder does not exist: {root}")
    if not root.is_dir():
        raise GeoError(f"source path is not a folder: {root}")
    found = [
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in RASTER_EXTENSIONS
    ]
    return sorted(found, key=lambda p: str(p).lower())


def _band_min_max(band: Any) -> tuple[float | None, float | None]:
    try:
        if band.GetMinimum() is None or band.GetMaximum() is None:
            stats = band.ComputeStatistics(False)
            if stats and stats[0] is not None and stats[1] is not None:
                return float(stats[0]), float(stats[1])
        low, high = band.GetMinimum(), band.GetMaximum()
        if low is None or high is None:
            return None, None
        return float(low), float(high)
    except RuntimeError as exc:
        logger.warning("statistics unavailable for band: %s", exc)
        return None, None


def inspect_raster(path: Path | str, *, compute_stats: bool = True) -> RasterInfo:
    """Open one raster read-only and summarize its metadata (and optional value range)."""
    gdal = get_gdal()
    source = Path(path)
    try:
        ds = gdal.Open(str(source), gdal.GA_ReadOnly)
    except RuntimeError as exc:
        raise GeoError(f"cannot open raster {source}: {exc}") from exc
    if ds is None:
        raise GeoError(f"cannot open raster {source}: GDAL returned no dataset")
    try:
        gt = ds.GetGeoTransform(can_return_null=True)
        if gt is None:
            raise GeoError(f"raster {source} has no geotransform (not georeferenced)")
        band = ds.GetRasterBand(1)
        if band is None:
            raise GeoError(f"raster {source} has no raster bands")
        present, epsg, _wkt = crs.raster_crs(source)
        nodata = band.GetNoDataValue()
        min_value, max_value = _band_min_max(band) if compute_stats else (None, None)
        extent = extent_from_geotransform(gt, ds.RasterXSize, ds.RasterYSize)
        return RasterInfo(
            path=source,
            driver=ds.GetDriver().ShortName,
            width=ds.RasterXSize,
            height=ds.RasterYSize,
            bands=ds.RasterCount,
            dtype=gdal.GetDataTypeName(band.DataType),
            crs_present=present,
            epsg=epsg,
            pixel_size_x=float(gt[1]),
            pixel_size_y=float(gt[5]),
            flipped=float(gt[5]) > 0,
            nodata=(float(nodata) if nodata is not None else None),
            min_value=min_value,
            max_value=max_value,
            extent=extent,
        )
    finally:
        ds = None


def inspect_rasters(
    paths: Sequence[Path | str],
    *,
    source_dir: Path | str | None = None,
    compute_stats: bool = True,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
    stage: str = "inspect",
) -> DatasetInspection:
    """Inspect explicit raster paths and aggregate them into a DatasetInspection."""
    path_list = [Path(p) for p in paths]
    if not path_list:
        raise GeoError("no raster files to inspect")
    total = len(path_list)
    files_list: list[RasterInfo] = []
    for index, path in enumerate(path_list):
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        emit_progress(progress, stage, index, total, f"inspecting {path.name}")
        files_list.append(inspect_raster(path, compute_stats=compute_stats))
    emit_progress(progress, stage, total, total, f"inspected {total} raster file(s)")
    files = tuple(files_list)
    crs_keys = {(info.crs_present, info.epsg) for info in files}
    epsg_values = {info.epsg for info in files if info.crs_present and info.epsg is not None}
    common_epsg = next(iter(epsg_values)) if len(epsg_values) == 1 else None
    crs_consistent = len(crs_keys) == 1 and files[0].crs_present and files[0].epsg is not None
    has_missing_crs = any(not info.crs_present for info in files)
    resolution = min(min(abs(info.pixel_size_x), abs(info.pixel_size_y)) for info in files)

    extents = [info.extent for info in files if any(info.extent)]
    if extents:
        extent = (
            min(e[0] for e in extents),
            min(e[1] for e in extents),
            max(e[2] for e in extents),
            max(e[3] for e in extents),
        )
    else:
        extent = (0.0, 0.0, 0.0, 0.0)
    lows = [info.min_value for info in files if info.min_value is not None]
    highs = [info.max_value for info in files if info.max_value is not None]
    return DatasetInspection(
        source_dir=Path(source_dir) if source_dir is not None else path_list[0].parent,
        files=files,
        common_epsg=common_epsg,
        crs_consistent=crs_consistent,
        has_missing_crs=has_missing_crs,
        resolution=float(resolution),
        extent=extent,
        min_value=(min(lows) if lows else None),
        max_value=(max(highs) if highs else None),
    )


def inspect_source(
    source_dir: Path | str,
    *,
    compute_stats: bool = True,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
    stage: str = "inspect",
) -> DatasetInspection:
    """Discover and inspect all rasters in source_dir and aggregate the results."""
    if cancel_token is not None:
        cancel_token.raise_if_cancelled()
    root = Path(source_dir)
    paths = discover_rasters(root)
    if not paths:
        raise GeoError(f"no raster files (.tif/.tiff/.img) found in {root}")
    return inspect_rasters(
        paths,
        source_dir=root,
        compute_stats=compute_stats,
        progress=progress,
        cancel_token=cancel_token,
        stage=stage,
    )
