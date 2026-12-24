"""Elevation normalization, hypsometric color ramps and hillshade blending for previews."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

RGBA = tuple[int, int, int, int]


@dataclass(frozen=True)
class ColorStop:
    """One color-ramp stop at a normalized position in [0, 1]."""

    position: float
    color: tuple[int, int, int]


TERRAIN_STOPS: tuple[ColorStop, ...] = (
    ColorStop(0.00, (42, 110, 74)),
    ColorStop(0.25, (104, 160, 92)),
    ColorStop(0.50, (196, 188, 116)),
    ColorStop(0.75, (166, 120, 83)),
    ColorStop(1.00, (236, 231, 226)),
)
GRAY_STOPS: tuple[ColorStop, ...] = (
    ColorStop(0.0, (32, 32, 32)),
    ColorStop(1.0, (245, 245, 245)),
)
DEFAULT_NODATA_COLOR: RGBA = (230, 45, 160, 190)


def _as_mask(elev: np.ndarray, nodata: np.ndarray | None) -> np.ndarray:
    if elev.ndim != 2:
        raise ValueError(f"elevation array must be 2D, got shape {elev.shape}")
    bad = ~np.isfinite(elev)
    if nodata is not None:
        if nodata.shape != elev.shape:
            raise ValueError(f"nodata shape {nodata.shape} does not match elevation {elev.shape}")
        bad = bad | np.asarray(nodata, dtype=bool)
    return bad


def _validate_stops(stops: Sequence[ColorStop] | None) -> tuple[ColorStop, ...]:
    chosen = tuple(stops) if stops is not None else TERRAIN_STOPS
    if len(chosen) < 2:
        raise ValueError("a color ramp needs at least two stops")
    positions = [float(stop.position) for stop in chosen]
    if any(b < a for a, b in zip(positions, positions[1:], strict=False)):
        raise ValueError(f"color ramp stops must be sorted, got {positions}")
    return chosen


def normalize_elevation(
    elev: np.ndarray,
    nodata: np.ndarray | None = None,
    *,
    vmin: float | None = None,
    vmax: float | None = None,
) -> np.ndarray:
    """Scale valid elevations to [0, 1]; NoData samples become 0."""
    arr = np.asarray(elev, dtype=np.float64)
    bad = _as_mask(arr, nodata)
    out = np.zeros(arr.shape, dtype=np.float32)
    valid = ~bad
    if not np.any(valid):
        return out
    values = arr[valid]
    low = float(values.min()) if vmin is None else float(vmin)
    high = float(values.max()) if vmax is None else float(vmax)
    if not (np.isfinite(low) and np.isfinite(high)):
        raise ValueError(f"elevation limits must be finite, got {vmin!r}..{vmax!r}")
    if high <= low:
        out[valid] = 0.5
        return out
    out[valid] = np.clip((values - low) / (high - low), 0.0, 1.0).astype(np.float32)
    return out


def apply_colormap(norm: np.ndarray, stops: Sequence[ColorStop] | None = None) -> np.ndarray:
    """Map a normalized [0, 1] array to an opaque uint8 RGBA image."""
    values = np.asarray(norm, dtype=np.float64)
    if values.ndim != 2:
        raise ValueError(f"normalized array must be 2D, got shape {values.shape}")
    ramp = _validate_stops(stops)
    positions = np.array([stop.position for stop in ramp], dtype=np.float64)
    rgba = np.empty((*values.shape, 4), dtype=np.uint8)
    clipped = np.clip(values, 0.0, 1.0)
    for channel in range(3):
        colors = np.array([stop.color[channel] for stop in ramp], dtype=np.float64)
        rgba[..., channel] = np.rint(np.interp(clipped, positions, colors)).astype(np.uint8)
    rgba[..., 3] = 255
    return rgba


def colorize_elevation(
    elev: np.ndarray,
    nodata: np.ndarray | None = None,
    *,
    vmin: float | None = None,
    vmax: float | None = None,
    stops: Sequence[ColorStop] | None = None,
    nodata_color: RGBA | None = None,
) -> np.ndarray:
    """Colorize elevations with a terrain ramp; NoData is transparent or highlighted."""
    arr = np.asarray(elev, dtype=np.float64)
    bad = _as_mask(arr, nodata)
    norm = normalize_elevation(arr, bad, vmin=vmin, vmax=vmax)
    rgba = apply_colormap(norm, stops)
    if nodata_color is not None:
        rgba[bad] = np.asarray(nodata_color, dtype=np.uint8)
    else:
        rgba[bad] = 0
    return rgba


def highlight_nodata(
    rgba: np.ndarray,
    nodata: np.ndarray,
    *,
    color: RGBA = DEFAULT_NODATA_COLOR,
) -> np.ndarray:
    """Return a copy of rgba with NoData pixels painted in the highlight color."""
    arr = np.asarray(rgba, dtype=np.uint8)
    mask = np.asarray(nodata, dtype=bool)
    if arr.ndim != 3 or arr.shape[2] != 4:
        raise ValueError(f"rgba must have shape (h, w, 4), got {arr.shape}")
    if mask.shape != arr.shape[:2]:
        raise ValueError(f"nodata shape {mask.shape} does not match image {arr.shape[:2]}")
    out = arr.copy()
    out[mask] = np.asarray(color, dtype=np.uint8)
    return out


def blend_hillshade(
    rgba: np.ndarray,
    shade: np.ndarray,
    *,
    strength: float = 0.55,
    shade_floor: float = 0.25,
) -> np.ndarray:
    """Multiply RGB by a hillshade factor while preserving alpha."""
    arr = np.asarray(rgba, dtype=np.uint8)
    light = np.asarray(shade, dtype=np.float64)
    if arr.ndim != 3 or arr.shape[2] != 4:
        raise ValueError(f"rgba must have shape (h, w, 4), got {arr.shape}")
    if light.shape != arr.shape[:2]:
        raise ValueError(f"shade shape {light.shape} does not match image {arr.shape[:2]}")
    if not 0.0 <= float(strength) <= 1.0:
        raise ValueError(f"shade strength must be in [0, 1], got {strength!r}")
    factor = (1.0 - float(strength)) + float(strength) * np.clip(light, 0.0, 1.0)
    factor = np.maximum(factor, float(shade_floor))
    out = arr.copy()
    rgb = np.rint(arr[..., :3].astype(np.float64) * factor[..., None])
    out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    return out
