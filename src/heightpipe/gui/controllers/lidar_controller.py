"""Pure LiDAR tuning-page logic: histogram aggregation, request building, task wrapper."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from heightpipe.core.errors import CancelledError, HeightPipeError
from heightpipe.core.events import CancelToken, ProgressCallback
from heightpipe.pipeline.inspect_stage import InputInspection
from heightpipe.pipeline.tuning_stage import (
    TuningJobRequest,
    TuningJobResult,
    build_tuning_request,
    run_tuning_job,
    selection_codes_from_text,
)


def lidar_source_paths(inspection: InputInspection | None) -> list[Path]:
    """Return the LiDAR file paths in inspection order."""
    if inspection is None or inspection.lidar is None:
        return []
    return [info.path for info in inspection.lidar.files]


def lidar_extent(inspection: InputInspection | None) -> tuple[float, float, float, float] | None:
    """Return LiDAR bounds for the sample-area presets, if any."""
    if inspection is None or inspection.lidar is None:
        return None
    return inspection.lidar.extent


def aggregated_histogram_rows(inspection: InputInspection | None) -> list[dict[str, Any]]:
    """Merge per-file classification histograms into sorted picker rows."""
    if inspection is None or not inspection.histograms:
        return []
    totals: dict[int, tuple[str, int]] = {}
    overall = 0
    for _path, histogram in inspection.histograms:
        overall += histogram.total
        for row in histogram.rows():
            code = int(row["code"])
            name = str(row["name"])
            previous = totals.get(code, (name, 0))[1]
            totals[code] = (name, previous + int(row["count"]))
    return [
        {
            "code": code,
            "name": name,
            "count": count,
            "fraction": count / overall if overall else 0.0,
        }
        for code, (name, count) in sorted(totals.items())
    ]


def selection_text_from_codes(codes: list[int]) -> str:
    """Render checked histogram codes as comma-separated text."""
    unique = sorted({int(code) for code in codes})
    return ",".join(str(code) for code in unique)


def checked_codes_from_text(text: str) -> set[int]:
    """Return explicit codes (or range members) from selection text for checkbox state."""
    try:
        return set(selection_codes_from_text(text))
    except HeightPipeError:
        return set()


def make_tuning_request(
    *,
    source_path: Path | str,
    selection_text: str,
    engine: str,
    scene: str,
    cloth_resolution: float,
    class_threshold: float,
    grid_step: float,
    cell_stat: str,
    empty_fill: str,
    size_m: float,
    center: tuple[float, float] | None,
    epsg: int | None,
) -> TuningJobRequest:
    """Build a validated tuning request from UI field values; raises HeightPipeError."""
    return build_tuning_request(
        source_path,
        selection_text=selection_text,
        engine=engine,
        scene=scene,
        cloth_resolution=cloth_resolution,
        class_threshold=class_threshold,
        grid_step=grid_step,
        cell_stat=cell_stat,
        empty_fill=empty_fill,
        size_m=size_m,
        center=center,
        epsg=epsg,
    )


def tuning_task(
    request: TuningJobRequest,
    *,
    external_runner: Any | None = None,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> Any:
    """Run a tuning job for the GUI worker and convert errors into a WorkerOutcome."""
    from heightpipe.gui.workers import WorkerOutcome

    try:
        result: TuningJobResult = run_tuning_job(
            request,
            external_runner=external_runner,
            progress=progress,
            cancel_token=cancel_token,
        )
    except CancelledError:
        return WorkerOutcome(kind="tuning", ok=False, cancelled=True, error="cancelled")
    except (HeightPipeError, OSError, ValueError) as exc:
        return WorkerOutcome(kind="tuning", ok=False, error=str(exc))
    error = None if result.ok else (result.error or "ground filter failed")
    return WorkerOutcome(
        kind="tuning",
        ok=result.ok,
        error=error,
        payload={"result": result, "summary": result.to_dict()},
    )


def format_tuning_summary(result: TuningJobResult) -> str:
    """Multi-line before/after text summary for the LiDAR tuning page."""
    before = result.before.grid.value_range() if result.before.grid is not None else None
    after = result.after.grid.value_range() if result.after.grid is not None else None
    area = result.area
    lines = [
        f"Sample area: {area.width:g}×{area.height:g} m at "
        f"({area.center[0]:.1f}, {area.center[1]:.1f})  ·  "
        f"points sampled {result.sample_points}/{result.total_in_area}",
        f"Before (all points): {result.before.filtered_points} points"
        + (f", z {before[0]:.2f}..{before[1]:.2f} m" if before else ", empty grid"),
    ]
    if result.after.ok and result.after.grid is not None:
        filtered = result.after.filtered_points
        filtered_text = f"{filtered} points" if filtered is not None else "external engine output"
        lines.append(
            f"After ({result.request.engine}): {filtered_text}"
            + (f", z {after[0]:.2f}..{after[1]:.2f} m" if after else ", empty grid")
        )
    else:
        lines.append(f"After ({result.request.engine}) failed: {result.error or 'unknown error'}")
    return "\n".join(lines)


__all__ = [
    "aggregated_histogram_rows",
    "checked_codes_from_text",
    "format_tuning_summary",
    "lidar_extent",
    "lidar_source_paths",
    "make_tuning_request",
    "selection_text_from_codes",
    "tuning_task",
]
