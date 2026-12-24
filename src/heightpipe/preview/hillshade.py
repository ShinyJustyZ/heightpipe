"""Hillshade and combined elevation/hillshade RGBA preview rendering (Qt-free)."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from heightpipe.preview.colormap import (
    DEFAULT_NODATA_COLOR,
    RGBA,
    ColorStop,
    blend_hillshade,
    colorize_elevation,
)


def _mask_for(elev: np.ndarray, nodata: np.ndarray | None) -> np.ndarray:
    if elev.ndim != 2:
        raise ValueError(f"elevation array must be 2D, got shape {elev.shape}")
    bad = ~np.isfinite(elev)
    if nodata is not None:
        if nodata.shape != elev.shape:
            raise ValueError(f"nodata shape {nodata.shape} does not match elevation {elev.shape}")
        bad = bad | np.asarray(nodata, dtype=bool)
    return bad


def _validate_light(azimuth: float, altitude: float, cell_size: float, z_factor: float) -> None:
    for name, value in (
        ("azimuth", azimuth),
        ("altitude", altitude),
        ("cell_size", cell_size),
        ("z_factor", z_factor),
    ):
        if not np.isfinite(value):
            raise ValueError(f"{name} must be finite, got {value!r}")
    if not 0.0 <= altitude <= 90.0:
        raise ValueError(f"altitude must be in 0..90 degrees, got {altitude!r}")
    if cell_size <= 0.0:
        raise ValueError(f"cell_size must be positive, got {cell_size!r}")
    if z_factor <= 0.0:
        raise ValueError(f"z_factor must be positive, got {z_factor!r}")


def hillshade(
    elev: np.ndarray,
    nodata: np.ndarray | None = None,
    *,
    cell_size: float = 1.0,
    azimuth: float = 315.0,
    altitude: float = 45.0,
    z_factor: float = 1.0,
) -> np.ndarray:
    """Return illumination in [0, 1] (0 on NoData), light from azimuth clockwise from north."""
    arr = np.asarray(elev, dtype=np.float64)
    bad = _mask_for(arr, nodata)
    _validate_light(float(azimuth), float(altitude), float(cell_size), float(z_factor))
    light = np.zeros(arr.shape, dtype=np.float32)
    valid = ~bad
    if not np.any(valid) or arr.size == 0:
        return light
    fill = float(arr[valid].mean())
    surface = np.where(bad, fill, arr)
    padded = np.pad(surface, 1, mode="edge")
    grad_row, grad_col = np.gradient(padded, float(cell_size))
    grad_row = grad_row[1:-1, 1:-1]
    grad_col = grad_col[1:-1, 1:-1]
    dz_dx = grad_col
    dz_dnorth = -grad_row
    az_rad = np.radians(float(azimuth))
    alt_rad = np.radians(float(altitude))
    lx = np.sin(az_rad) * np.cos(alt_rad)
    ly = np.cos(az_rad) * np.cos(alt_rad)
    lz = np.sin(alt_rad)
    norm = np.sqrt(1.0 + (z_factor**2) * (dz_dx**2 + dz_dnorth**2))
    illumin = (-z_factor * dz_dx * lx - z_factor * dz_dnorth * ly + lz) / norm
    light[valid] = np.clip(illumin[valid], 0.0, 1.0).astype(np.float32)
    return light


def hillshade_rgba(
    elev: np.ndarray,
    nodata: np.ndarray | None = None,
    *,
    cell_size: float = 1.0,
    azimuth: float = 315.0,
    altitude: float = 45.0,
    z_factor: float = 1.0,
    nodata_color: RGBA | None = None,
) -> np.ndarray:
    """Render grayscale hillshade RGBA; NoData is transparent or highlighted."""
    arr = np.asarray(elev, dtype=np.float64)
    bad = _mask_for(arr, nodata)
    shade = hillshade(
        arr,
        bad,
        cell_size=cell_size,
        azimuth=azimuth,
        altitude=altitude,
        z_factor=z_factor,
    )
    gray = np.clip(38.0 + 217.0 * shade, 0.0, 255.0).astype(np.uint8)
    rgba = np.empty((*arr.shape, 4), dtype=np.uint8)
    rgba[..., 0] = gray
    rgba[..., 1] = gray
    rgba[..., 2] = gray
    rgba[..., 3] = np.where(bad, 0, 255).astype(np.uint8)
    if nodata_color is not None:
        rgba[bad] = np.asarray(nodata_color, dtype=np.uint8)
    return rgba


def render_preview(
    elev: np.ndarray,
    nodata: np.ndarray | None = None,
    *,
    cell_size: float = 1.0,
    vmin: float | None = None,
    vmax: float | None = None,
    stops: Sequence[ColorStop] | None = None,
    azimuth: float = 315.0,
    altitude: float = 45.0,
    z_factor: float = 1.0,
    shade_strength: float = 0.55,
    nodata_color: RGBA | None = DEFAULT_NODATA_COLOR,
) -> np.ndarray:
    """Colorize elevations and modulate them with hillshade for a map-like preview."""
    arr = np.asarray(elev, dtype=np.float64)
    bad = _mask_for(arr, nodata)
    rgba = colorize_elevation(
        arr, bad, vmin=vmin, vmax=vmax, stops=stops, nodata_color=nodata_color
    )
    if not np.any(~bad):
        return rgba
    shade = hillshade(
        arr,
        bad,
        cell_size=cell_size,
        azimuth=azimuth,
        altitude=altitude,
        z_factor=z_factor,
    )
    blended = blend_hillshade(rgba, shade, strength=shade_strength)
    blended[bad] = rgba[bad]
    return blended
