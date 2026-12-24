"""Named sample-area presets (center + corners) clamped inside a LiDAR extent."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from heightpipe.core.errors import LidarError
from heightpipe.lidar.sample import DEFAULT_SAMPLE_SIZE_M, SampleArea, select_sample_area

SAMPLE_PRESETS = ("center", "northwest", "northeast", "southwest", "southeast")


@dataclass(frozen=True)
class SampleAreaPreset:
    """Named sample-area choice centered on a clamped position inside the LiDAR extent."""

    key: str
    label: str
    center: tuple[float, float]
    area: SampleArea

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "center": list(self.center),
            "area": self.area.to_dict(),
        }


def sample_area_presets(
    extent: tuple[float, float, float, float], size_m: float = DEFAULT_SAMPLE_SIZE_M
) -> tuple[SampleAreaPreset, ...]:
    """Build center + four corner sample areas, clamped to the LiDAR extent."""
    if size_m <= 0:
        raise LidarError(f"sample size must be positive, got {size_m}")
    min_x, min_y, max_x, max_y = (float(value) for value in extent)
    half = min(size_m, max_x - min_x, max_y - min_y) / 2.0
    labels = {
        "center": "Center",
        "northwest": "Northwest",
        "northeast": "Northeast",
        "southwest": "Southwest",
        "southeast": "Southeast",
    }
    centers = {
        "center": ((min_x + max_x) / 2.0, (min_y + max_y) / 2.0),
        "northwest": (min_x + half, max_y - half),
        "northeast": (max_x - half, max_y - half),
        "southwest": (min_x + half, min_y + half),
        "southeast": (max_x - half, min_y + half),
    }
    presets: list[SampleAreaPreset] = []
    for key in SAMPLE_PRESETS:
        area = select_sample_area(extent, size_m=size_m, center=centers[key])
        presets.append(SampleAreaPreset(key=key, label=labels[key], center=area.center, area=area))
    return tuple(presets)


__all__ = ["SAMPLE_PRESETS", "SampleAreaPreset", "sample_area_presets"]
