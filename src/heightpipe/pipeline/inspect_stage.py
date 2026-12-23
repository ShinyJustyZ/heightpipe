"""Inspect a source folder (rasters and/or LiDAR) for CLI inspect and GUI pages."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from heightpipe.core.errors import GeoError
from heightpipe.geo.inspect import DatasetInspection, discover_rasters, inspect_source
from heightpipe.lidar.classification import ClassificationHistogram, classification_histogram
from heightpipe.lidar.discover import LidarDiscovery, discover_lidar, inspect_lidar_source

KIND_RASTER = "raster"
KIND_LIDAR = "lidar"
KIND_MIXED = "mixed"


@dataclass(frozen=True)
class InputInspection:
    """Combined inspection of raster and LiDAR inputs under one source folder."""

    source_dir: Path
    raster: DatasetInspection | None
    lidar: LidarDiscovery | None
    histograms: tuple[tuple[Path, ClassificationHistogram], ...] = ()

    @property
    def kind(self) -> str:
        if self.raster is not None and self.lidar is not None:
            return KIND_MIXED
        return KIND_RASTER if self.raster is not None else KIND_LIDAR

    @property
    def common_epsg(self) -> int | None:
        if self.raster is not None:
            return self.raster.common_epsg
        return self.lidar.common_epsg if self.lidar is not None else None

    @property
    def crs_consistent(self) -> bool:
        if self.raster is not None:
            return self.raster.crs_consistent
        return self.lidar.crs_consistent if self.lidar is not None else False

    @property
    def has_missing_crs(self) -> bool:
        if self.raster is not None:
            return self.raster.has_missing_crs
        return self.lidar.has_missing_crs if self.lidar is not None else False

    @property
    def extent(self) -> tuple[float, float, float, float]:
        if self.raster is not None:
            return self.raster.extent
        return self.lidar.extent if self.lidar is not None else (0.0, 0.0, 0.0, 0.0)

    def histogram_for(self, path: Path) -> ClassificationHistogram | None:
        """Return the cached classification histogram for a LiDAR path, if any."""
        for known, histogram in self.histograms:
            if known == path:
                return histogram
        return None

    def to_dict(self) -> dict[str, Any]:
        """JSON-able summary; raster keys stay top-level for backwards compatibility."""
        if self.raster is not None:
            data: dict[str, Any] = self.raster.to_dict()
            data["file_count"] = len(self.raster.files) + (
                len(self.lidar.files) if self.lidar is not None else 0
            )
            data["raster_file_count"] = len(self.raster.files)
        else:
            assert self.lidar is not None
            data = {
                "source_dir": str(self.source_dir),
                "file_count": len(self.lidar.files),
                "common_epsg": self.lidar.common_epsg,
                "crs_consistent": self.lidar.crs_consistent,
                "has_missing_crs": self.lidar.has_missing_crs,
                "extent": list(self.lidar.extent),
                "files": [],
                "raster_file_count": 0,
            }
        data["kind"] = self.kind
        data["lidar_file_count"] = len(self.lidar.files) if self.lidar is not None else 0
        if self.lidar is not None:
            lidar_data = self.lidar.to_dict()
            if self.histograms:
                lidar_data["histograms"] = {
                    str(path): histogram.to_dict() for path, histogram in self.histograms
                }
            data["lidar"] = lidar_data
        if self.raster is not None and self.lidar is not None:
            data["raster"] = self.raster.to_dict()
        return data


def inspect_inputs(
    source_dir: Path | str, *, compute_stats: bool = True, with_histograms: bool = False
) -> InputInspection:
    """Discover and inspect raster and LiDAR inputs under source_dir."""
    root = Path(source_dir)
    raster_paths = discover_rasters(root)
    lidar_paths = discover_lidar(root)
    if not raster_paths and not lidar_paths:
        raise GeoError(
            f"no raster files (.tif/.tiff/.img) or LiDAR files (.las/.laz) found in {root}"
        )
    raster = inspect_source(root, compute_stats=compute_stats) if raster_paths else None
    lidar = inspect_lidar_source(root) if lidar_paths else None
    histograms: tuple[tuple[Path, ClassificationHistogram], ...] = ()
    if lidar is not None and with_histograms:
        histograms = tuple((info.path, classification_histogram(info.path)) for info in lidar.files)
    return InputInspection(source_dir=root, raster=raster, lidar=lidar, histograms=histograms)
