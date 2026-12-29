"""Inspect a source folder (rasters and/or LiDAR) for CLI inspect and GUI pages."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from heightpipe.core.errors import GeoError
from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress
from heightpipe.geo.inspect import DatasetInspection, discover_rasters, inspect_source
from heightpipe.lidar.classification import ClassificationHistogram, classification_histogram
from heightpipe.lidar.discover import LidarDiscovery, discover_lidar, inspect_lidar_source
from heightpipe.pipeline.source_footprint import SourceFootprint, compute_source_footprints

KIND_RASTER = "raster"
KIND_LIDAR = "lidar"
KIND_MIXED = "mixed"
FILE_SUMMARY_LIMIT = 20


@dataclass(frozen=True)
class InputInspection:
    """Combined inspection of raster and LiDAR inputs under one source folder."""

    source_dir: Path
    raster: DatasetInspection | None
    lidar: LidarDiscovery | None
    histograms: tuple[tuple[Path, ClassificationHistogram], ...] = ()
    footprints: tuple[SourceFootprint, ...] = ()
    footprints_ready: bool = False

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

    def to_summary_dict(self, limit: int = FILE_SUMMARY_LIMIT) -> dict[str, Any]:
        """Lightweight payload summary: counts + first N files, never all per-file dicts."""
        raster = self.raster
        lidar = self.lidar
        raster_n = len(raster.files) if raster is not None else 0
        lidar_n = len(lidar.files) if lidar is not None else 0
        if raster is not None:
            data: dict[str, Any] = {
                "source_dir": str(self.source_dir),
                "kind": self.kind,
                "file_count": raster_n + lidar_n,
                "raster_file_count": raster_n,
                "lidar_file_count": lidar_n,
                "common_epsg": raster.common_epsg,
                "crs_consistent": raster.crs_consistent,
                "has_missing_crs": raster.has_missing_crs,
                "resolution": raster.resolution,
                "extent": list(raster.extent),
                "min_value": raster.min_value,
                "max_value": raster.max_value,
                "files": [info.to_dict() for info in raster.files[:limit]],
                "files_total": raster_n,
                "files_truncated": raster_n > limit,
            }
        else:
            assert lidar is not None
            data = {
                "source_dir": str(self.source_dir),
                "kind": self.kind,
                "file_count": lidar_n,
                "raster_file_count": 0,
                "lidar_file_count": lidar_n,
                "common_epsg": lidar.common_epsg,
                "crs_consistent": lidar.crs_consistent,
                "has_missing_crs": lidar.has_missing_crs,
                "extent": list(lidar.extent),
                "files": [],
                "files_total": 0,
                "files_truncated": False,
            }
        if lidar is not None:
            data["lidar"] = {
                "source_dir": str(lidar.source_dir),
                "file_count": lidar_n,
                "total_points": lidar.total_points,
                "common_epsg": lidar.common_epsg,
                "crs_consistent": lidar.crs_consistent,
                "has_missing_crs": lidar.has_missing_crs,
                "extent": list(lidar.extent),
                "min_z": lidar.min_z,
                "max_z": lidar.max_z,
                "files": [info.to_dict() for info in lidar.files[:limit]],
                "files_total": lidar_n,
                "files_truncated": lidar_n > limit,
            }
        return data


def inspect_inputs(
    source_dir: Path | str,
    *,
    compute_stats: bool = True,
    with_histograms: bool = False,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> InputInspection:
    """Discover and inspect raster and LiDAR inputs under source_dir."""
    if cancel_token is not None:
        cancel_token.raise_if_cancelled()
    root = Path(source_dir)
    raster_paths = discover_rasters(root)
    lidar_paths = discover_lidar(root)
    if not raster_paths and not lidar_paths:
        raise GeoError(
            f"no raster files (.tif/.tiff/.img) or LiDAR files (.las/.laz) found in {root}"
        )
    raster = (
        inspect_source(
            root,
            compute_stats=compute_stats,
            progress=progress,
            cancel_token=cancel_token,
        )
        if raster_paths
        else None
    )
    lidar = (
        inspect_lidar_source(root, progress=progress, cancel_token=cancel_token)
        if lidar_paths
        else None
    )
    histograms: tuple[tuple[Path, ClassificationHistogram], ...] = ()
    if lidar is not None and with_histograms:
        items: list[tuple[Path, ClassificationHistogram]] = []
        total = len(lidar.files)
        for index, info in enumerate(lidar.files):
            if cancel_token is not None:
                cancel_token.raise_if_cancelled()
            emit_progress(
                progress, "inspect", index, total, f"classification histogram {info.path.name}"
            )
            items.append(
                (info.path, classification_histogram(info.path, cancel_token=cancel_token))
            )
        histograms = tuple(items)
    inspection = InputInspection(source_dir=root, raster=raster, lidar=lidar, histograms=histograms)
    footprints = compute_source_footprints(inspection, progress=progress, cancel_token=cancel_token)
    return replace(inspection, footprints=footprints, footprints_ready=True)
