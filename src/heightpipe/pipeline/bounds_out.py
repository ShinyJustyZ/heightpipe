"""Write/parse <out>/<DatasetName>/bounds.txt for Terra++ / TerraPlusMinus datasets."""

from __future__ import annotations

import math
import re
from pathlib import Path

from heightpipe.core.errors import HeightPipeError
from heightpipe.core.models import Bounds
from heightpipe.core.paths import bounds_path
from heightpipe.util.atomic import atomic_write_text

_REQUIRED = ("minX", "maxX", "minZ", "maxZ")


def write_bounds(dataset_dir: Path | str, bounds: Bounds) -> Path:
    """Atomically write a single-line EPSG:4326 bounds.txt into the dataset folder."""
    target = bounds_path(dataset_dir)
    atomic_write_text(target, bounds.format_bounds_txt())
    return target


def parse_bounds_txt(path: Path | str) -> Bounds:
    """Parse a bounds.txt into Bounds; raise HeightPipeError with a readable message."""
    source = Path(path)
    try:
        content = source.read_text(encoding="utf-8-sig", errors="strict").strip()
    except (OSError, UnicodeDecodeError) as exc:
        raise HeightPipeError(f"cannot read bounds file {source}: {exc}") from exc
    parts = [p.strip() for p in re.split(r"[,\r\n]+", content) if p.strip()]
    values: dict[str, float] = {}
    for part in parts:
        if ":" not in part:
            continue
        key, raw = part.split(":", 1)
        key = key.strip()
        try:
            number = float(raw.strip())
        except ValueError as exc:
            raise HeightPipeError(f"invalid number for {key!r} in {source}: {raw!r}") from exc
        if not math.isfinite(number):
            raise HeightPipeError(f"non-finite value for {key!r} in {source}")
        values[key] = number
    missing = [key for key in _REQUIRED if key not in values]
    if missing:
        raise HeightPipeError(f"missing bounds key(s) {missing} in {source}")
    try:
        return Bounds(values["minX"], values["minZ"], values["maxX"], values["maxZ"])
    except ValueError as exc:
        raise HeightPipeError(f"invalid bounds in {source}: {exc}") from exc


def bounds_match(left: Bounds, right: Bounds, tolerance: float = 1e-7) -> bool:
    """Compare two Bounds objects within a coordinate tolerance."""
    return (
        abs(left.min_x - right.min_x) <= tolerance
        and abs(left.min_z - right.min_z) <= tolerance
        and abs(left.max_x - right.max_x) <= tolerance
        and abs(left.max_z - right.max_z) <= tolerance
    )
