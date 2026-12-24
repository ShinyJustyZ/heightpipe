"""Pure text summaries for the GUI pages (no Qt; unit-testable)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from heightpipe.pipeline.inspect_stage import InputInspection
from heightpipe.pipeline.prepare_stage import PrepareResult
from heightpipe.util.humanize import format_bytes

KIND_LABELS = {
    "raster": "Raster DEM(s)",
    "lidar": "LiDAR point cloud(s)",
    "mixed": "Raster DEM(s) + LiDAR point cloud(s)",
}
TILE_SUFFIXES = {".png", ".qet1"}


@dataclass(frozen=True)
class FixesOverview:
    """What the optional-fixes section should show for an inspection."""

    summary: str
    needs_epsg: bool
    needs_nodata: bool
    flipped: int
    has_raster: bool


def fixes_overview(inspection: InputInspection) -> FixesOverview:
    """Classify CRS/NoData/flip issues and build a plain-language fixes summary."""
    needs_epsg = inspection.has_missing_crs or not inspection.crs_consistent
    raster = inspection.raster
    files = raster.files if raster is not None else ()
    flipped = sum(1 for info in files if info.flipped)
    missing_nodata = sum(1 for info in files if info.nodata is None)
    needs_nodata = missing_nodata > 0
    required: list[str] = []
    auto: list[str] = []
    details: list[str] = []
    if needs_epsg:
        required.append("CRS is missing or inconsistent — enter the EPSG code below")
    elif inspection.common_epsg is not None:
        details.append(f"EPSG:{inspection.common_epsg} is consistent")
    else:
        details.append("CRS is set")
    if needs_nodata:
        required.append(f"NoData is missing on {missing_nodata} file(s) — set an override below")
    elif raster is not None:
        details.append("NoData is set")
        if flipped == 0:
            details.append("rasters are north-up")
    if flipped:
        auto.append(f"{flipped} flipped raster(s) will be corrected automatically")
    if required:
        summary = "Action needed: " + "; ".join(required) + "."
        if auto:
            summary += " Also: " + "; ".join(auto) + "."
    elif auto:
        summary = "Fixes applied automatically on working copies: " + "; ".join(auto) + "."
    else:
        summary = "No fixes needed — " + ", ".join(details) + "."
    return FixesOverview(
        summary=summary,
        needs_epsg=needs_epsg,
        needs_nodata=needs_nodata,
        flipped=flipped,
        has_raster=raster is not None,
    )


def dataset_has_tiles(dataset_dir: Path | str, zoom: int | None = None) -> bool:
    """True when the output folder already contains PNG/QET1 tiles for this dataset/zoom."""
    root = Path(dataset_dir)
    search = root / str(zoom) if zoom is not None else root
    if not search.is_dir():
        return False
    return any(
        path.is_file() and path.suffix.lower() in TILE_SUFFIXES for path in search.rglob("*")
    )


def _crs_summary(inspection: InputInspection) -> str:
    if inspection.crs_consistent and inspection.common_epsg is not None:
        return f"CRS: EPSG:{inspection.common_epsg} (consistent across all files)"
    if inspection.common_epsg is None and inspection.has_missing_crs:
        return "CRS: missing — enter the EPSG code below and it will be applied to working copies"
    if inspection.has_missing_crs:
        return "CRS: some files lack a CRS — enter the EPSG code below to assign it"
    return "CRS: files use different CRS — enter one EPSG code below to unify working copies"


def _fmt_coord(value: float) -> str:
    if abs(value) >= 1e5:
        return f"{value:.0f}"
    return f"{value:.6g}"


def summarize_inspection(inspection: InputInspection) -> str:
    """Multi-line summary of an InputInspection for the inspect page."""
    raster_n = len(inspection.raster.files) if inspection.raster is not None else 0
    lidar_n = len(inspection.lidar.files) if inspection.lidar is not None else 0
    extent = inspection.extent
    lines = [
        f"Input type: {KIND_LABELS.get(inspection.kind, inspection.kind)}",
        f"Files: {raster_n} raster(s), {lidar_n} LiDAR file(s)",
        _crs_summary(inspection),
        f"Extent: x {_fmt_coord(extent[0])} .. {_fmt_coord(extent[2])}, "
        f"y {_fmt_coord(extent[1])} .. {_fmt_coord(extent[3])} (source CRS units)",
    ]
    if inspection.raster is not None:
        raster = inspection.raster
        lines.append(f"Raster resolution: {raster.resolution:g} (source CRS units)")
        if raster.min_value is not None and raster.max_value is not None:
            lines.append(f"Elevation range: {raster.min_value:g} .. {raster.max_value:g}")
    if inspection.lidar is not None:
        lidar = inspection.lidar
        lines.append(f"LiDAR points: {lidar.total_points}  (z {lidar.min_z:g} .. {lidar.max_z:g})")
    return "\n".join(lines)


def inspection_file_rows(inspection: InputInspection) -> list[tuple[str, str, str]]:
    """Rows (file, details, issues) for the inspect page's files table."""
    rows: list[tuple[str, str, str]] = []
    if inspection.raster is not None:
        for info in inspection.raster.files:
            issues: list[str] = []
            if not info.crs_present:
                issues.append("no CRS")
            if info.flipped:
                issues.append("flipped — fixed on working copy")
            if info.nodata is None:
                issues.append("missing NoData")
            details = (
                f"{info.width}×{info.height}, {info.bands} band(s), {info.dtype}, "
                f"px ({info.pixel_size_x:g}, {info.pixel_size_y:g}), "
                f"EPSG:{info.epsg}, NoData:{info.nodata}"
            )
            rows.append((info.path.name, details, ", ".join(issues) or "OK"))
    if inspection.lidar is not None:
        for info in inspection.lidar.files:
            issues = []
            if not info.crs_present or info.epsg is None:
                issues.append("no CRS / unknown EPSG")
            details = (
                f"{info.point_count} points, x {info.min_x:g}..{info.max_x:g}, "
                f"y {info.min_y:g}..{info.max_y:g}, z {info.min_z:g}..{info.max_z:g}, "
                f"EPSG:{info.epsg}"
            )
            histogram = inspection.histogram_for(info.path)
            if histogram is not None and histogram.total:
                classes = ", ".join(
                    f"{row['code']} {row['name']}: {row['count']}" for row in histogram.rows()
                )
                details += f" | classes: {classes}"
            rows.append((info.path.name, details, ", ".join(issues) or "OK"))
    return rows


def summarize_prepared(result: PrepareResult) -> str:
    """Multi-line summary of a PrepareResult for the inspect page."""
    lines = [
        f"Bounds (WGS84): {result.bounds.format_bounds_txt()}",
        f"Suggested zoom: {result.suggested_zoom}  ·  DEM resolution: "
        f"{result.resolution_m:.3f} m/px",
    ]
    if result.elevation is not None:
        lines.append(
            f"Elevation range: {result.elevation.min_value} .. {result.elevation.max_value} m"
        )
    applied = [f"{name}: {count}" for name, count in result.fixes.items() if count]
    lines.append(
        "Fixes applied to working copies: " + (", ".join(applied) if applied else "none needed")
    )
    if result.lidar_rasters:
        lines.append(
            f"LiDAR DEM rasters: {len(result.lidar_rasters)} from {len(result.lidar_files)} file(s)"
        )
        for raster in result.lidar_rasters:
            if raster.min_z is not None and raster.max_z is not None:
                z_text = f"{raster.min_z:g}..{raster.max_z:g} m"
            else:
                z_text = "empty"
            lines.append(
                f"  {raster.path.name}: {raster.spec.width}×{raster.spec.height} cells, "
                f"filled {raster.filled_cells}, z {z_text}"
            )
    for warning in result.warnings:
        lines.append(f"Warning: {warning}")
    lines.append(f"Working folder: {result.work_dir}")
    return "\n".join(lines)


def summarize_run_result(result: object, format_name: str = "") -> str:
    """Multi-line summary of a pipeline RunResult for the run page."""
    lines = [f"Output: {result.dataset_dir}"]
    format_text = f"Format: {format_name.upper()}  ·  " if format_name else ""
    lines.append(
        f"{format_text}Zoom: {result.plan.zoom}  ·  Planned tiles: {result.plan.tile_count}"
    )
    if result.tiling is not None:
        stats = result.tiling.stats
        lines.append(
            f"Tiles: written {stats.tiles_written}, empty skipped {stats.tiles_skipped_empty}, "
            f"existing {stats.tiles_skipped_existing}, failed {stats.tiles_failed}  ·  "
            f"{format_bytes(stats.bytes_written)} in {result.tiling.elapsed_s:.1f}s"
        )
        for failure in result.tiling.failures[:10]:
            lines.append(f"  failed {failure.x}/{failure.y}: {failure.reason}")
        if len(result.tiling.failures) > 10:
            lines.append(f"  … and {len(result.tiling.failures) - 10} more failure(s)")
    if result.bounds_file is not None:
        lines.append(f"bounds.txt: {result.bounds_file}")
    verify_mode = getattr(result, "verify_mode", "full")
    if result.verify is not None:
        report = result.verify
        mode_note = "  ·  fast mode (source sampling skipped)" if verify_mode == "fast" else ""
        lines.append(
            f"Verify: {'OK' if report.ok else 'FAILED'}  ·  tiles "
            f"{report.actual_tiles}/{report.expected_tiles} "
            f"(skipped empty {report.skipped_empty})  ·  NoData {report.nodata_fraction * 100:.1f}%"
            f"{mode_note}"
        )
        if report.qet1_max_error is not None:
            lines.append(f"QET1 max error: {report.qet1_max_error:.4f} m")
        if report.issues:
            lines.extend(f"  issue: {issue}" for issue in report.issues)
    elif verify_mode == "skip":
        lines.append(
            "Verify: skipped (verify_mode=skip) — run it later from the Verify report page "
            "or the verify command."
        )
    for message in result.messages:
        lines.append(f"Note: {message}")
    return "\n".join(lines)
