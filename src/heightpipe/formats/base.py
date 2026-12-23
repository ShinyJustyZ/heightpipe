"""TileFormat protocol shared by PNG (Terrarium) and QET1 tile codecs."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

import numpy as np

from heightpipe.config.settings import Settings


@runtime_checkable
class TileFormat(Protocol):
    """Encode, decode and validate one tile format."""

    name: str
    ext: str

    def encode(
        self, elev: np.ndarray, nodata: np.ndarray, path: Path | str, settings: Settings
    ) -> None:
        """Encode a 2D float elevation array + boolean NoData mask to path atomically."""
        ...

    def decode(self, path: Path | str) -> tuple[np.ndarray, np.ndarray]:
        """Decode path into (float64 elevations with NaN at NoData, boolean NoData mask)."""
        ...

    def validate(self, path: Path | str, settings: Settings | None = None) -> bool:
        """Return True when path is a structurally valid tile of this format."""
        ...
