"""Pure text summaries and stat-chip data for the GUI pages (no Qt; unit-testable)."""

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
GEOGRAPHIC_EPSG = {4258, 4267, 4269, 4283, 4322, 4326, 4979}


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


def _fmt_km(value_m: float) -> str:
    km = value_m / 1000.0
    return f"{km:.0f}" if km >= 10 else f"{km:.1f}"


def _extent_span_text(extent: tuple[float, float, float, float], epsg: int | None) -> str:
    dx = abs(float(extent[2]) - float(extent[0]))
    dy = abs(float(extent[3]) - float(extent[1]))
    if dx <= 0.0 and dy <= 0.0:
        return ""
    looks_geographic = (
        epsg in GEOGRAPHIC_EPSG
        if epsg is not None
        else max(abs(extent[0]), abs(extent[2])) <= 180
        and max(abs(extent[1]), abs(extent[3])) <= 90
        and max(dx, dy) <= 10
    )
    if looks_geographic:
        return f"{dx:.2f}° × {dy:.2f}°"
    if max(dx, dy) >= 1000.0:
        return f"~{_fmt_km(dx)} × {_fmt_km(dy)} km"
    if max(dx, dy) >= 10.0:
        return f"~{dx:.0f} × {dy:.0f} m"
    return f"{dx:.1f} × {dy:.1f} m"


def inspection_takeaway(inspection: InputInspection) -> str:
    """Plain one-line lead sentence for the source summary card."""
    raster_n = len(inspection.raster.files) if inspection.raster is not None else 0
    lidar_n = len(inspection.lidar.files) if inspection.lidar is not None else 0
    parts: list[str] = []
    if raster_n:
        parts.append(f"{raster_n} terrain file{'s' if raster_n != 1 else ''}")
    if lidar_n:
        parts.append(f"{lidar_n} LiDAR cloud{'s' if lidar_n != 1 else ''}")
    files_text = " + ".join(parts) if parts else "No files"
    span = _extent_span_text(inspection.extent, inspection.common_epsg)
    covered = f" covering {span}" if span else ""
    detail_parts: list[str] = []
    if inspection.raster is not None:
        detail_parts.append(f"{inspection.raster.resolution:g} m detail")
    if inspection.lidar is not None:
        detail_parts.append(f"{inspection.lidar.total_points:,} LiDAR points")
    detail_text = f", {', '.join(detail_parts)}" if detail_parts else ""
    base = f"{files_text}{covered}{detail_text}"
    overview = fixes_overview(inspection)
    if overview.needs_epsg:
        return f"{base} — enter the EPSG code below to continue"
    if overview.needs_nodata:
        return f"{base} — set a NoData value below to continue"
    return f"{base}, ready to tile"


def summarize_inspection(inspection: InputInspection) -> str:
    """Multi-line secondary details of an InputInspection (muted under the takeaway)."""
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
        lines.append(f"Raster detail: {raster.resolution:g} m per pixel (source CRS units)")
        if raster.min_value is not None and raster.max_value is not None:
            lines.append(f"Elevation range: {raster.min_value:.1f} m to {raster.max_value:.1f} m")
    if inspection.lidar is not None:
        lidar = inspection.lidar
        lines.append(
            f"LiDAR points: {lidar.total_points:,}  "
            f"(elevation {lidar.min_z:.1f} m to {lidar.max_z:.1f} m)"
        )
    return "\n".join(lines)


SUMMARY_LIST_CAP = 20
MAX_FULL_DETAIL_LINES = 2000


def _inspection_row_iter(inspection: InputInspection):
    if inspection.raster is not None:
        for info in inspection.raster.files:
            issues: list[str] = []
            if not info.crs_present:
                issues.append("no CRS")
            if info.flipped:
                issues.append("flipped — fixed on working copy")
            if info.nodata is None:
                issues.append("missing NoData")
            nodata = f"{info.nodata:g}" if info.nodata is not None else "none"
            details = (
                f"{info.width}×{info.height} px · {info.dtype} · "
                f"{info.pixel_size_x:g}×{info.pixel_size_y:g} px · EPSG:{info.epsg} · "
                f"NoData:{nodata}"
            )
            yield (info.path.name, details, ", ".join(issues) or "OK")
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
            yield (info.path.name, details, ", ".join(issues) or "OK")


def inspection_file_rows(
    inspection: InputInspection, *, limit: int | None = None
) -> list[tuple[str, str, str]]:
    """Rows (file, details, issues) for the inspect page's files table.

    With `limit` set, at most `limit` rows are built and a final summary row
    ("… and N more files") replaces the rest, keeping huge sources light.
    """
    rows: list[tuple[str, str, str]] = []
    total = 0
    if inspection.raster is not None:
        total += len(inspection.raster.files)
    if inspection.lidar is not None:
        total += len(inspection.lidar.files)
    shown = total if limit is None else min(total, max(0, int(limit)))
    iterator = _inspection_row_iter(inspection)
    for _ in range(shown):
        rows.append(next(iterator))
    if limit is not None and total > shown:
        rows.append((f"… and {total - shown} more files", "", ""))
    return rows


def prepared_stats(result: PrepareResult) -> list[tuple[str, str]]:
    """Headline chip values for the Prepared DEM card."""
    elevation = "—"
    if result.elevation is not None:
        elevation = f"{result.elevation.min_value:.1f} to {result.elevation.max_value:.1f} m"
    total_fixes = sum(int(count) for _name, count in result.fixes.items() if count)
    return [
        (str(result.suggested_zoom), "Suggested zoom"),
        (f"{result.resolution_m:.2f} m", "Ground detail"),
        (elevation, "Elevation range"),
        ("None" if total_fixes == 0 else f"{total_fixes:,}", "Fixes applied"),
    ]


def _lidar_raster_line(raster: object) -> str:
    if raster.min_z is not None and raster.max_z is not None:
        z_text = f"{raster.min_z:g}..{raster.max_z:g} m"
    else:
        z_text = "empty"
    return (
        f"  {raster.path.name}: {raster.spec.width}×{raster.spec.height} cells, "
        f"filled {raster.filled_cells}, z {z_text}"
    )


def _prepared_header(result: PrepareResult) -> list[str]:
    """First two lines shared by the summary and the full-details dialog."""
    lines = [f"Bounds (WGS84): {result.bounds.format_bounds_txt()}"]
    applied = [f"{name}: {count}" for name, count in result.fixes.items() if count]
    lines.append(
        "Fixes applied to working copies: " + (", ".join(applied) if applied else "none needed")
    )
    return lines


def summarize_prepared(result: PrepareResult) -> str:
    """Quiet secondary details of a PrepareResult for the inspect page (capped lists)."""
    lines = _prepared_header(result)
    if result.lidar_rasters:
        lines.append(
            f"LiDAR DEM rasters: {len(result.lidar_rasters)} from {len(result.lidar_files)} file(s)"
        )
        for raster in result.lidar_rasters[:SUMMARY_LIST_CAP]:
            lines.append(_lidar_raster_line(raster))
        if len(result.lidar_rasters) > SUMMARY_LIST_CAP:
            lines.append(f"  … and {len(result.lidar_rasters) - SUMMARY_LIST_CAP} more")
    if result.warnings:
        for warning in result.warnings[:SUMMARY_LIST_CAP]:
            lines.append(f"Warning: {warning}")
        if len(result.warnings) > SUMMARY_LIST_CAP:
            lines.append(f"  … and {len(result.warnings) - SUMMARY_LIST_CAP} more warnings")
    lines.append(f"Working folder: {result.work_dir}")
    return "\n".join(lines)


def prepared_details_truncated(result: PrepareResult) -> bool:
    """True when summarize_prepared caps the LiDAR DEM or warning list."""
    return len(result.lidar_rasters) > SUMMARY_LIST_CAP or len(result.warnings) > SUMMARY_LIST_CAP


def _prepared_full_lines(result: PrepareResult):
    yield from _prepared_header(result)
    if result.lidar_rasters:
        yield (
            f"LiDAR DEM rasters: {len(result.lidar_rasters)} from {len(result.lidar_files)} file(s)"
        )
        for raster in result.lidar_rasters:
            yield _lidar_raster_line(raster)
    for warning in result.warnings:
        yield f"Warning: {warning}"
    yield f"Working folder: {result.work_dir}"


def prepared_details_text(result: PrepareResult, max_lines: int = MAX_FULL_DETAIL_LINES) -> str:
    """Full detail list capped to `max_lines`; meant for a read-only dialog/log."""
    iterator = _prepared_full_lines(result)
    lines: list[str] = []
    for line in iterator:
        if len(lines) >= max_lines:
            remaining = 1 + sum(1 for _ in iterator)
            lines.append(f"… and {remaining} more line(s)")
            break
        lines.append(line)
    return "\n".join(lines)


def plan_estimate_stats(estimate: object, fmt: str) -> list[tuple[str, str]]:
    """Headline chip values for the Zoom & format plan estimate."""
    return [
        (f"{estimate.tile_count:,}", "Planned tiles"),
        (f"{estimate.columns} × {estimate.rows}", "Tile grid"),
        (f"{estimate.ground_resolution_m:.2f} m", "Per pixel"),
        (format_bytes(estimate.estimated_bytes), f"Estimated size ({fmt.upper()})"),
    ]


def format_pixel_resolution(ground_resolution_m: float, source_resolution_m: float | None) -> str:
    """Plain-language ground resolution line, e.g. '1.23 m per pixel (near your 1.0 m source)'."""
    if source_resolution_m is not None and source_resolution_m > 0:
        ratio = ground_resolution_m / source_resolution_m
        source = f"{source_resolution_m:.1f}"
        if 0.75 <= ratio <= 1.35:
            qualifier = f"near your {source} m source"
        elif ratio < 0.75:
            qualifier = f"finer than your {source} m source"
        else:
            qualifier = f"coarser than your {source} m source"
        return f"{ground_resolution_m:.2f} m per pixel ({qualifier})"
    return f"{ground_resolution_m:.2f} m per pixel"


def run_result_stats(result: object) -> list[tuple[str, str]]:
    """Headline chip values for the Run result card."""
    if result.tiling is None:
        return [
            (f"{result.plan.tile_count:,}", "Planned tiles"),
            ("—", "Tiles created"),
            ("—", "Output size"),
            ("—", "Time"),
        ]
    stats = result.tiling.stats
    return [
        (f"{stats.tiles_written:,}", "Tiles created"),
        (f"{stats.tiles_skipped_empty:,}", "Empty skipped"),
        (format_bytes(stats.bytes_written), "Output size"),
        (f"{result.tiling.elapsed_s:.1f} s", "Time"),
    ]


def summarize_run_result(result: object, format_name: str = "") -> str:
    """Quiet secondary details of a pipeline RunResult for the run page."""
    lines = [f"Output: {result.dataset_dir}"]
    format_text = f"Format: {format_name.upper()}  ·  " if format_name else ""
    lines.append(
        f"{format_text}Zoom: {result.plan.zoom}  ·  Planned tiles: {result.plan.tile_count}"
    )
    if result.tiling is not None:
        stats = result.tiling.stats
        lines.append(
            f"Existing kept: {stats.tiles_skipped_existing}  ·  Failed: {stats.tiles_failed}"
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
