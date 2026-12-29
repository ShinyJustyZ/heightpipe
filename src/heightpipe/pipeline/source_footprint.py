"""Source dataset footprints (per-file WGS84 bounds) for pre-run map views."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from heightpipe.core.errors import HeightPipeError
from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress
from heightpipe.core.models import Bounds
from heightpipe.geo.crs import transform_bounds

if TYPE_CHECKING:
    from heightpipe.pipeline.inspect_stage import InputInspection

KIND_RASTER = "raster"
KIND_LIDAR = "lidar"


@dataclass(frozen=True)
class SourceFootprint:
    """One source file's WGS84 bounding box (used to draw the pre-run footprint map)."""

    label: str
    path: Path
    bounds: Bounds
    kind: str = KIND_RASTER
    epsg: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "path": str(self.path),
            "bounds": self.bounds.as_dict(),
            "kind": self.kind,
            "epsg": self.epsg,
        }


def _footprint(
    path: Path, extent: tuple[float, float, float, float], epsg: int | None, kind: str
) -> SourceFootprint | None:
    if epsg is None:
        return None
    min_x, min_y, max_x, max_y = (float(value) for value in extent)
    if min_x == max_x or min_y == max_y:
        return None
    try:
        if epsg == 4326:
            west, south, east, north = min_x, min_y, max_x, max_y
        else:
            west, south, east, north = transform_bounds(min_x, min_y, max_x, max_y, epsg, 4326)
        bounds = Bounds(
            max(-180.0, west),
            max(-90.0, south),
            min(180.0, east),
            min(90.0, north),
        )
    except (HeightPipeError, ValueError):
        return None
    return SourceFootprint(label=path.name, path=path, bounds=bounds, kind=kind, epsg=epsg)


def compute_source_footprints(
    inspection: InputInspection | None,
    *,
    fallback: Bounds | None = None,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> tuple[SourceFootprint, ...]:
    """Return WGS84 footprints for every inspected source file that has a usable CRS.

    When the inspection was created by `inspect_inputs`, its precomputed cached tuple is
    reused so pages never repeat thousands of coordinate transforms on the GUI thread.
    When the inspection has no usable footprints, `fallback` (e.g. the prepared DEM bounds)
    is returned as a single 'prepared DEM' footprint so the pre-run map still shows the extent.
    """
    if inspection is not None and getattr(inspection, "footprints_ready", False):
        cached = inspection.footprints
        if cached or fallback is None:
            return cached
        footprints: list[SourceFootprint] = []
    else:
        footprints = []
        if inspection is not None:
            items: list[tuple[Path, tuple[float, float, float, float], int | None, str]] = []
            if inspection.raster is not None:
                for info in inspection.raster.files:
                    items.append(
                        (info.path, info.extent, info.epsg or inspection.common_epsg, KIND_RASTER)
                    )
            if inspection.lidar is not None:
                for lidar in inspection.lidar.files:
                    items.append(
                        (lidar.path, lidar.extent, lidar.epsg or inspection.common_epsg, KIND_LIDAR)
                    )
            total = len(items)
            for index, (path, extent, epsg, kind) in enumerate(items):
                if cancel_token is not None:
                    cancel_token.raise_if_cancelled()
                if progress is not None and (index == 0 or index % 50 == 0 or index + 1 == total):
                    emit_progress(progress, "inspect", index, total, "computing source footprints")
                item = _footprint(path, extent, epsg, kind)
                if item is not None:
                    footprints.append(item)
    if not footprints and fallback is not None:
        footprints.append(
            SourceFootprint(
                label="prepared DEM",
                path=fallback_path(inspection),
                bounds=fallback,
                kind="prepared",
                epsg=None,
            )
        )
    return tuple(footprints)


def fallback_path(inspection: InputInspection | None) -> Path:
    """Label path used for the fallback prepared-DEM footprint."""
    if inspection is not None:
        return Path(inspection.source_dir)
    return Path("prepared DEM")


def footprints_bounds(
    footprints: tuple[SourceFootprint, ...] | list[SourceFootprint],
) -> Bounds | None:
    """Union WGS84 bounds of all footprints, or None when empty."""
    if not footprints:
        return None
    return Bounds(
        min(item.bounds.min_x for item in footprints),
        min(item.bounds.min_z for item in footprints),
        max(item.bounds.max_x for item in footprints),
        max(item.bounds.max_z for item in footprints),
    )


def format_footprint_caption(
    footprints: tuple[SourceFootprint, ...] | list[SourceFootprint],
) -> str:
    """One-line caption listing the footprint count and combined WGS84 bounds."""
    if not footprints:
        return "No source footprint available yet — inspect a source folder with a CRS."
    combined = footprints_bounds(footprints)
    assert combined is not None
    names = ", ".join(item.label for item in footprints[:3])
    if len(footprints) > 3:
        names += f", … (+{len(footprints) - 3} more)"
    return (
        f"Source footprint: {len(footprints)} file(s) — {names}\n"
        f"Bounds (WGS84): {combined.format_bounds_txt()}"
    )


__all__ = [
    "KIND_LIDAR",
    "KIND_RASTER",
    "SourceFootprint",
    "compute_source_footprints",
    "footprints_bounds",
    "format_footprint_caption",
]
