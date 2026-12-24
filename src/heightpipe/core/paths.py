"""Path helpers for the HeightPipe output layout: <out>/<Name>/bounds.txt + <zoom>/<x>/<y>.<ext>."""

from __future__ import annotations

from pathlib import Path

BOUNDS_FILENAME = "bounds.txt"
DATASET_JSON = "dataset.json"
# Keep dataset names short enough that <out>/<name>/... stays below Windows path limits.
MAX_DATASET_NAME_LENGTH = 120


def dataset_dir(out_root: Path | str, name: str) -> Path:
    """Return <out>/<DatasetName>."""
    if not name or any(sep in name for sep in ("/", "\\")) or name in (".", ".."):
        raise ValueError(f"invalid dataset name: {name!r}")
    return Path(out_root) / name


def bounds_path(dataset_dir: Path | str) -> Path:
    """Return the bounds.txt path inside a dataset folder."""
    return Path(dataset_dir) / BOUNDS_FILENAME


def dataset_json_path(dataset_dir: Path | str) -> Path:
    """Return the dataset.json metadata path inside a dataset (or work) folder."""
    return Path(dataset_dir) / DATASET_JSON


def zoom_dir(dataset_dir: Path | str, zoom: int) -> Path:
    """Return <dataset>/<zoom>."""
    if zoom < 0:
        raise ValueError(f"zoom must be >= 0, got {zoom}")
    return Path(dataset_dir) / str(zoom)


def tile_path(dataset_dir: Path | str, zoom: int, x: int, y: int, ext: str) -> Path:
    """Return <dataset>/<zoom>/<x>/<y><ext>; ext may be given with or without a dot."""
    if x < 0 or y < 0:
        raise ValueError(f"tile indices must be >= 0, got x={x}, y={y}")
    suffix = ext if ext.startswith(".") else f".{ext}"
    return zoom_dir(dataset_dir, zoom) / str(x) / f"{y}{suffix}"


def work_dir(dataset_dir: Path | str) -> Path:
    """Return the hidden working directory used for intermediate files."""
    return Path(dataset_dir) / ".heightpipe"


def validate_dataset_name(name: str) -> str:
    """Return name if it is a safe single folder component, else raise ValueError."""
    if not name or name.strip() != name or any(c in name for c in '/\\:*?"<>|'):
        raise ValueError(f"invalid dataset name: {name!r}")
    if name in (".", ".."):
        raise ValueError(f"invalid dataset name: {name!r}")
    if len(name) > MAX_DATASET_NAME_LENGTH:
        raise ValueError(
            f"dataset name is too long ({len(name)} characters; max "
            f"{MAX_DATASET_NAME_LENGTH}) — use a shorter name"
        )
    return name
