"""Terrarium RGBA PNG tile codec (default HeightPipe output format)."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError

from heightpipe.config.defaults import DEFAULT_RESOLUTION
from heightpipe.config.settings import Settings
from heightpipe.core.errors import FormatError, TileOverflowError
from heightpipe.util.atomic import atomic_write_bytes

_MIN_ELEV = -32768.0
_MAX_ELEV = 32768.0 - 1.0 / 256.0


def _as_mask(elev: np.ndarray, nodata: np.ndarray) -> np.ndarray:
    if elev.ndim != 2:
        raise ValueError(f"elevation array must be 2D, got shape {elev.shape}")
    if nodata.shape != elev.shape:
        raise ValueError(f"nodata shape {nodata.shape} does not match elevation {elev.shape}")
    return np.asarray(nodata, dtype=bool)


class TerrariumFormat:
    """Terrarium PNG: RGB = floor((elev + 32768) * 256), alpha 0 for NoData."""

    name = "png"
    ext = ".png"

    def encode(
        self, elev: np.ndarray, nodata: np.ndarray, path: Path | str, settings: Settings
    ) -> None:
        arr = np.asarray(elev, dtype=np.float64)
        mask = _as_mask(arr, nodata)
        nd = mask | ~np.isfinite(arr)
        valid = ~nd
        if np.any(valid):
            low = float(arr[valid].min())
            high = float(arr[valid].max())
            if low < _MIN_ELEV or high > _MAX_ELEV:
                raise TileOverflowError(
                    f"Terrarium elevation range {low:.3f}..{high:.3f} m does not fit "
                    f"{_MIN_ELEV:.3f}..{_MAX_ELEV:.3f} m in {path}"
                )
            v = np.floor((arr[valid] + 32768.0) * 256.0).astype(np.int64)
            if np.any(v < 0) or np.any(v > 0xFFFFFF):
                raise TileOverflowError(
                    f"Terrarium value overflow at {path}: elevation {low:.3f}..{high:.3f} m"
                )
            rgb = np.zeros((*arr.shape, 4), dtype=np.uint8)
            rgb[..., 0][valid] = ((v >> 16) & 0xFF).astype(np.uint8)
            rgb[..., 1][valid] = ((v >> 8) & 0xFF).astype(np.uint8)
            rgb[..., 2][valid] = (v & 0xFF).astype(np.uint8)
            rgb[..., 3][valid] = 255
        else:
            rgb = np.zeros((*arr.shape, 4), dtype=np.uint8)
        buf = io.BytesIO()
        Image.fromarray(rgb, mode="RGBA").save(buf, format="PNG")
        # Tiles are regenerable: atomic replace without the expensive per-tile fsync.
        atomic_write_bytes(path, buf.getvalue(), durable=False)

    def decode(self, path: Path | str) -> tuple[np.ndarray, np.ndarray]:
        try:
            with Image.open(path) as img:
                arr = np.array(img.convert("RGBA"), dtype=np.uint8)
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise FormatError(f"cannot decode Terrarium PNG {path}: {exc}") from exc
        if arr.ndim != 3 or arr.shape[2] != 4:
            raise FormatError(f"unexpected PNG array shape {arr.shape} in {path}")
        rgb = arr[..., :3].astype(np.int32)
        packed = (rgb[..., 0] << 16) + (rgb[..., 1] << 8) + rgb[..., 2]
        elev = (packed - 0x800000).astype(np.float64) / 256.0
        nodata = arr[..., 3] == 0
        if np.any(nodata):
            elev = elev.copy()
            elev[nodata] = np.nan
        return elev, nodata

    def validate(self, path: Path | str, settings: Settings | None = None) -> bool:
        expected = settings.resolution if settings is not None else DEFAULT_RESOLUTION
        try:
            with Image.open(path) as img:
                img.verify()
            with Image.open(path) as img:
                return img.size == (expected, expected)
        except (UnidentifiedImageError, OSError, ValueError):
            return False
