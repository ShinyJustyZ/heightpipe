"""Classification histogram, class selection (codes/range); re-exports point filters."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from heightpipe.config.defaults import DEFAULT_ASPRS_GROUND_CODE
from heightpipe.core.errors import LidarError
from heightpipe.core.events import CancelToken
from heightpipe.lidar.discover import DEFAULT_CHUNK_SIZE, iter_las_chunks
from heightpipe.lidar.points import (
    PointChunk,
    filter_point_chunk,
    iter_point_chunks,
    iter_selected_points,
    load_selected_points,
)

MAX_CLASS_CODE = 255

ASPRS_CLASS_NAMES: dict[int, str] = {
    0: "never classified",
    1: "unclassified",
    2: "ground",
    3: "low vegetation",
    4: "medium vegetation",
    5: "high vegetation",
    6: "building",
    7: "low point (noise)",
    8: "model key-point",
    9: "water",
    10: "rail",
    11: "road surface",
    12: "overlap",
    13: "wire guard",
    14: "wire conductor",
    15: "transmission tower",
    16: "wire connector",
    17: "bridge deck",
    18: "high noise",
}


def class_name(code: int) -> str:
    """Return the ASPRS name of a classification code (or 'class N')."""
    return ASPRS_CLASS_NAMES.get(int(code), f"class {int(code)}")


@dataclass(frozen=True)
class ClassificationHistogram:
    """Counts of LAS classification codes, sorted by code."""

    counts: tuple[tuple[int, int], ...]
    total: int

    @classmethod
    def from_array(cls, codes: np.ndarray | Iterable[int]) -> ClassificationHistogram:
        """Build a histogram from an array of classification codes."""
        array = np.asarray(codes).ravel()
        if array.size == 0:
            return cls(counts=(), total=0)
        values = array.astype(np.int64)
        if values.min() < 0 or values.max() > MAX_CLASS_CODE:
            raise LidarError(f"classification codes must be in 0..{MAX_CLASS_CODE}")
        unique, counts = np.unique(values, return_counts=True)
        pairs = tuple((int(code), int(count)) for code, count in zip(unique, counts, strict=True))
        return cls(counts=pairs, total=int(array.size))

    def count(self, code: int) -> int:
        """Number of points with classification code."""
        for known, amount in self.counts:
            if known == int(code):
                return amount
        return 0

    def fraction(self, code: int) -> float:
        """Fraction of all points with classification code."""
        return self.count(code) / self.total if self.total else 0.0

    def codes(self) -> tuple[int, ...]:
        """Classification codes present, ascending."""
        return tuple(code for code, _ in self.counts)

    def rows(self) -> list[dict[str, Any]]:
        """Readable histogram rows (code, name, count, fraction)."""
        return [
            {
                "code": code,
                "name": class_name(code),
                "count": amount,
                "fraction": amount / self.total if self.total else 0.0,
            }
            for code, amount in self.counts
        ]

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "counts": {str(code): amount for code, amount in self.counts},
            "rows": self.rows(),
        }


def classification_histogram(
    path: Path | str,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    cancel_token: CancelToken | None = None,
) -> ClassificationHistogram:
    """Read classification codes chunk by chunk and return their histogram."""
    totals = np.zeros(MAX_CLASS_CODE + 1, dtype=np.int64)
    for chunk in iter_las_chunks(path, chunk_size=chunk_size):
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        codes = np.asarray(chunk.classification).ravel().astype(np.int64)
        if codes.size:
            totals += np.bincount(codes, minlength=MAX_CLASS_CODE + 1)
    pairs = tuple((code, int(totals[code])) for code in np.nonzero(totals)[0])
    return ClassificationHistogram(counts=pairs, total=int(totals.sum()))


@dataclass(frozen=True)
class ClassSelection:
    """Union of explicit classification codes and an optional inclusive range."""

    codes: tuple[int, ...] = ()
    min_code: int | None = None
    max_code: int | None = None

    def __post_init__(self) -> None:
        normalized = tuple(sorted({int(code) for code in self.codes}))
        for code in normalized:
            if not 0 <= code <= MAX_CLASS_CODE:
                raise LidarError(f"classification code must be in 0..{MAX_CLASS_CODE}, got {code}")
        bounds = []
        for name, value in (("min_code", self.min_code), ("max_code", self.max_code)):
            if value is not None:
                if isinstance(value, bool) or not isinstance(value, int):
                    raise LidarError(f"{name} must be an integer, got {value!r}")
                if not 0 <= value <= MAX_CLASS_CODE:
                    raise LidarError(f"{name} must be in 0..{MAX_CLASS_CODE}, got {value}")
                bounds.append(value)
        if (
            self.min_code is not None
            and self.max_code is not None
            and self.min_code > self.max_code
        ):
            raise LidarError(
                f"classification range min_code {self.min_code} > max_code {self.max_code}"
            )
        object.__setattr__(self, "codes", normalized)

    @classmethod
    def ground(cls) -> ClassSelection:
        """ASPRS ground points (classification code 2)."""
        return cls(codes=(DEFAULT_ASPRS_GROUND_CODE,))

    @classmethod
    def from_codes(cls, codes: Iterable[int]) -> ClassSelection:
        """Select an explicit set of classification codes."""
        normalized = tuple(sorted({int(code) for code in codes}))
        if not normalized:
            raise LidarError("classification code selection must not be empty")
        return cls(codes=normalized)

    @classmethod
    def from_range(cls, min_code: int, max_code: int) -> ClassSelection:
        """Select an inclusive range of classification codes."""
        return cls(min_code=int(min_code), max_code=int(max_code))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ClassSelection:
        """Rebuild a selection from to_dict() output."""
        return cls(
            codes=tuple(int(code) for code in data.get("codes", ())),
            min_code=(int(data["min_code"]) if data.get("min_code") is not None else None),
            max_code=(int(data["max_code"]) if data.get("max_code") is not None else None),
        )

    @property
    def is_empty(self) -> bool:
        """True when neither codes nor a range are set (matches nothing)."""
        return not self.codes and self.min_code is None and self.max_code is None

    def matches(self, classification: np.ndarray) -> np.ndarray:
        """Return a boolean mask of points whose classification is selected."""
        codes = np.asarray(classification)
        mask = np.zeros(codes.shape, dtype=bool)
        if self.codes:
            mask |= np.isin(codes, np.asarray(self.codes, dtype=codes.dtype))
        if self.min_code is not None or self.max_code is not None:
            lower = self.min_code if self.min_code is not None else 0
            upper = self.max_code if self.max_code is not None else MAX_CLASS_CODE
            mask |= (codes >= lower) & (codes <= upper)
        return mask

    def describe(self) -> str:
        """Short human description such as 'codes 2' or 'codes 1,2 range 4-6'."""
        parts: list[str] = []
        if self.codes:
            parts.append("codes " + ",".join(str(code) for code in self.codes))
        if self.min_code is not None or self.max_code is not None:
            lower = self.min_code if self.min_code is not None else 0
            upper = self.max_code if self.max_code is not None else MAX_CLASS_CODE
            parts.append(f"range {lower}-{upper}")
        return " ".join(parts) if parts else "(empty)"

    def to_dict(self) -> dict[str, Any]:
        return {
            "codes": list(self.codes),
            "min_code": self.min_code,
            "max_code": self.max_code,
        }


def parse_class_selection(text: str) -> ClassSelection:
    """Parse '2', '1,2' and/or '1-3' into a ClassSelection."""
    raw = str(text).strip()
    if not raw:
        raise LidarError("empty classification selection; use e.g. '2', '1,2' or '1-2'")
    codes: list[int] = []
    low: int | None = None
    high: int | None = None
    for part in raw.split(","):
        token = part.strip()
        if not token:
            raise LidarError(f"invalid classification selection {text!r}: empty item")
        if "-" in token:
            pieces = token.split("-")
            if len(pieces) != 2 or not all(p.strip().isdigit() for p in pieces):
                raise LidarError(
                    f"invalid classification range {token!r} in {text!r}; use e.g. '1-3'"
                )
            start, end = int(pieces[0]), int(pieces[1])
            low = start if low is None else min(low, start)
            high = end if high is None else max(high, end)
        else:
            if not token.isdigit():
                raise LidarError(
                    f"invalid classification code {token!r} in {text!r}; use integers like '2'"
                )
            codes.append(int(token))
    if codes and (low is not None or high is not None):
        raise LidarError(
            f"mix of codes and ranges in {text!r} is ambiguous; use only codes or one range"
        )
    if low is not None or high is not None:
        return ClassSelection(min_code=low, max_code=high)
    return ClassSelection.from_codes(codes)


__all__ = [
    "ASPRS_CLASS_NAMES",
    "MAX_CLASS_CODE",
    "ClassificationHistogram",
    "ClassSelection",
    "PointChunk",
    "class_name",
    "classification_histogram",
    "filter_point_chunk",
    "iter_point_chunks",
    "iter_selected_points",
    "load_selected_points",
    "parse_class_selection",
]
