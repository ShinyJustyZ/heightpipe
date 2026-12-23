"""LiDAR tuning variant definitions (classification selection vs CSF engines)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from heightpipe.core.errors import LidarError
from heightpipe.lidar.classification import ClassSelection
from heightpipe.lidar.options import LIDAR_ENGINES, CsfParams


@dataclass(frozen=True)
class TuningVariant:
    """One filter variant to evaluate on the sample (classification or CSF engine)."""

    name: str
    engine: str = "laspy"
    description: str = ""
    selection: ClassSelection | None = None
    csf: CsfParams | None = None
    scalar_field_index: int | None = None
    filter_min: float | None = None
    filter_max: float | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise LidarError("tuning variant name must not be empty")
        if self.engine not in LIDAR_ENGINES:
            raise LidarError(f"variant engine must be one of {LIDAR_ENGINES}, got {self.engine!r}")
        if self.engine == "laspy" and self.selection is None:
            object.__setattr__(self, "selection", ClassSelection.ground())
        if self.engine in ("cloudcompare-csf", "pdal-csf") and self.csf is None:
            object.__setattr__(self, "csf", CsfParams())
        if self.engine == "cloudcompare-classified":
            if (
                self.scalar_field_index is None
                or self.filter_min is None
                or self.filter_max is None
            ):
                raise LidarError(
                    "cloudcompare-classified variant needs scalar_field_index, filter_min "
                    "and filter_max"
                )
            if self.filter_min > self.filter_max:
                raise LidarError("cloudcompare-classified filter_min > filter_max")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "engine": self.engine,
            "description": self.description,
            "selection": self.selection.to_dict() if self.selection is not None else None,
            "csf": self.csf.to_dict() if self.csf is not None else None,
            "scalar_field_index": self.scalar_field_index,
            "filter_min": self.filter_min,
            "filter_max": self.filter_max,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TuningVariant:
        selection = data.get("selection")
        csf = data.get("csf")
        return cls(
            name=str(data["name"]),
            engine=str(data.get("engine", "laspy")),
            description=str(data.get("description", "")),
            selection=ClassSelection.from_dict(dict(selection)) if selection else None,
            csf=CsfParams.from_dict(dict(csf)) if csf else None,
            scalar_field_index=(
                int(data["scalar_field_index"])
                if data.get("scalar_field_index") is not None
                else None
            ),
            filter_min=float(data["filter_min"]) if data.get("filter_min") is not None else None,
            filter_max=float(data["filter_max"]) if data.get("filter_max") is not None else None,
        )


def default_variants(selection: ClassSelection | None = None) -> tuple[TuningVariant, ...]:
    """Built-in variants: classified ground + CloudCompare/PDAL cloth filters."""
    chosen = selection if selection is not None else ClassSelection.ground()
    return (
        TuningVariant(
            name="classified-ground",
            engine="laspy",
            description=f"Classified points ({chosen.describe()})",
            selection=chosen,
        ),
        TuningVariant(
            name="cloudcompare-csf-slope",
            engine="cloudcompare-csf",
            description="CloudCompare QCSF, SLOPE scene",
            csf=CsfParams(scene="SLOPE"),
        ),
        TuningVariant(
            name="cloudcompare-csf-relief",
            engine="cloudcompare-csf",
            description="CloudCompare QCSF, RELIEF scene",
            csf=CsfParams(scene="RELIEF"),
        ),
        TuningVariant(
            name="pdal-csf",
            engine="pdal-csf",
            description="PDAL filters.csf ground filter",
            csf=CsfParams(scene="SLOPE"),
        ),
    )


__all__ = ["TuningVariant", "default_variants"]
