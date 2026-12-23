"""Point chunk containers and fast boolean-mask point filters for LAS/LAZ clouds."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from heightpipe.lidar.discover import DEFAULT_CHUNK_SIZE, iter_las_chunks

if TYPE_CHECKING:
    from heightpipe.lidar.classification import ClassSelection


@dataclass(frozen=True)
class PointChunk:
    """Point coordinates and classification codes for a set of LAS points."""

    x: np.ndarray
    y: np.ndarray
    z: np.ndarray
    classification: np.ndarray

    def __len__(self) -> int:
        return int(self.classification.shape[0])

    def to_dict(self) -> dict[str, Any]:
        return {"point_count": len(self)}


def _chunk_to_points(chunk: Any) -> PointChunk:
    return PointChunk(
        x=np.asarray(chunk.x, dtype=np.float64).ravel(),
        y=np.asarray(chunk.y, dtype=np.float64).ravel(),
        z=np.asarray(chunk.z, dtype=np.float64).ravel(),
        classification=np.asarray(chunk.classification).ravel(),
    )


def iter_point_chunks(
    path: Path | str, *, chunk_size: int = DEFAULT_CHUNK_SIZE
) -> Iterator[PointChunk]:
    """Yield scaled x/y/z plus classification arrays chunk by chunk."""
    for chunk in iter_las_chunks(path, chunk_size=chunk_size):
        yield _chunk_to_points(chunk)


def filter_point_chunk(points: PointChunk, selection: ClassSelection) -> PointChunk:
    """Return only points matching selection (boolean mask filter, no copy if all match)."""
    mask = selection.matches(points.classification)
    if not np.any(mask):
        return PointChunk(
            x=points.x[:0],
            y=points.y[:0],
            z=points.z[:0],
            classification=points.classification[:0],
        )
    if bool(np.all(mask)):
        return points
    return PointChunk(
        x=points.x[mask],
        y=points.y[mask],
        z=points.z[mask],
        classification=points.classification[mask],
    )


def iter_selected_points(
    path: Path | str,
    selection: ClassSelection,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> Iterator[PointChunk]:
    """Yield only the chunks of points matching selection."""
    for points in iter_point_chunks(path, chunk_size=chunk_size):
        selected = filter_point_chunk(points, selection)
        if len(selected):
            yield selected


def load_selected_points(
    path: Path | str,
    selection: ClassSelection,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> PointChunk:
    """Load all points matching selection into contiguous arrays."""
    xs: list[np.ndarray] = []
    ys: list[np.ndarray] = []
    zs: list[np.ndarray] = []
    classes: list[np.ndarray] = []
    for points in iter_selected_points(path, selection, chunk_size=chunk_size):
        xs.append(points.x)
        ys.append(points.y)
        zs.append(points.z)
        classes.append(points.classification)
    if not xs:
        return PointChunk(
            x=np.empty(0, dtype=np.float64),
            y=np.empty(0, dtype=np.float64),
            z=np.empty(0, dtype=np.float64),
            classification=np.empty(0, dtype=np.uint8),
        )
    return PointChunk(
        x=np.concatenate(xs),
        y=np.concatenate(ys),
        z=np.concatenate(zs),
        classification=np.concatenate(classes),
    )
