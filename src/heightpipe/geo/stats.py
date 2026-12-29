"""Elevation range statistics: floor/ceil bounds over rasters, optional feet -> metres."""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from heightpipe.config.defaults import FEET_TO_METERS
from heightpipe.core.errors import GeoError
from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress
from heightpipe.geo.gdal_env import get_gdal

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ElevationRange:
    """Integer elevation envelope (floor of min, ceil of max) in metres."""

    min_value: int
    max_value: int

    def to_dict(self) -> dict[str, Any]:
        return {"min_value": self.min_value, "max_value": self.max_value}


def raster_elevation_range(
    path: Path | str, *, feet_to_metres: bool = False
) -> ElevationRange | None:
    """Return the elevation envelope of band 1, or None when the band has no valid pixels."""
    gdal = get_gdal()
    source = Path(path)
    try:
        ds = gdal.Open(str(source), gdal.GA_ReadOnly)
    except RuntimeError as exc:
        raise GeoError(f"cannot open raster {source}: {exc}") from exc
    if ds is None:
        raise GeoError(f"cannot open raster {source}: GDAL returned no dataset")
    try:
        band = ds.GetRasterBand(1)
        if band is None:
            return None
        try:
            stats = band.ComputeStatistics(False)
        except RuntimeError as exc:
            logger.warning("cannot compute statistics for %s: %s", source, exc)
            return None
        if not stats or stats[0] is None or stats[1] is None:
            return None
        low, high = float(stats[0]), float(stats[1])
        if not (math.isfinite(low) and math.isfinite(high)):
            return None
        if feet_to_metres:
            low *= FEET_TO_METERS
            high *= FEET_TO_METERS
        return ElevationRange(math.floor(low), math.ceil(high))
    finally:
        ds = None


def dataset_elevation_range(
    paths: Sequence[Path | str],
    *,
    feet_to_metres: bool = False,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
    stage: str = "prepare",
) -> ElevationRange | None:
    """Aggregate elevation envelopes across rasters; empty files are ignored."""
    path_list = list(paths)
    total = len(path_list)
    ranges: list[ElevationRange] = []
    for index, path in enumerate(path_list):
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        result = raster_elevation_range(path, feet_to_metres=feet_to_metres)
        if result is not None:
            ranges.append(result)
        emit_progress(progress, stage, index + 1, total, f"elevation stats {Path(path).name}")
    if not ranges:
        return None
    return ElevationRange(
        min_value=min(r.min_value for r in ranges),
        max_value=max(r.max_value for r in ranges),
    )
