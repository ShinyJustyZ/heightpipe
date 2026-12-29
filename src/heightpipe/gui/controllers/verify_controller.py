"""Pure verification-page logic: browser rows, filters, summaries and verify task wrapper."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from heightpipe.config import defaults
from heightpipe.config.settings import Settings, qet1_available
from heightpipe.core.errors import CancelledError, HeightPipeError
from heightpipe.core.events import CancelToken, ProgressCallback
from heightpipe.pipeline.planning import build_tile_plan
from heightpipe.pipeline.verify_stage import VerifyReport, verify_dataset
from heightpipe.pipeline.verify_tiles import TileVerifyResult

ERROR_FILTER_THRESHOLD = 0.01
ISSUE_STATUSES = ("corrupt", "missing", "unexpected", "failed")
STATUS_SORT_ORDER = {
    "ok": 0,
    "skipped_empty": 1,
    "corrupt": 2,
    "missing": 3,
    "unexpected": 4,
    "failed": 5,
}
SORT_COLUMNS = (
    "rel",
    "status",
    "source_error",
    "qet1_error",
    "nodata",
    "elevation",
    "reason",
)

BROWSER_FILTERS = (
    ("all", "All stored report records"),
    ("ok", "OK tile records (if kept)"),
    ("issues", "Issue records only"),
    ("corrupt", "Corrupt records"),
    ("missing", "Missing records"),
    ("skipped_empty", "Skipped empty records"),
    ("error", f"Source error > {ERROR_FILTER_THRESHOLD:g} m"),
)
DETAIL_LABELS = {
    "issues": "Issues only (default)",
    "sample": "Issues + OK tile sample",
    "full": "Full record list",
}
DETAIL_LIMITS = {
    "issues": defaults.VERIFY_MAX_TILE_RECORDS,
    "sample": defaults.VERIFY_OK_SAMPLE_RECORDS,
}


@dataclass(frozen=True)
class TileBrowserRow:
    """One row for the per-tile error browser table."""

    rel: str
    x: int | None
    y: int | None
    status: str
    reason: str = ""
    source_max_error: float | None = None
    qet1_grid_error: float | None = None
    nodata_fraction: float | None = None
    min_elevation: float | None = None
    max_elevation: float | None = None


@dataclass(frozen=True)
class VerifyJob:
    """Inputs for a background (or standalone) verification run."""

    dataset_dir: Path
    plan: Any
    format_name: str
    settings: Settings
    source_path: Path | None = None


def verify_inputs_from_state(state: Any) -> VerifyJob | None:
    """Build a VerifyJob from wizard state after a run (or from prepared DEM + zoom)."""
    last_run = getattr(state, "last_run", None)
    prepared = getattr(state, "prepared", None)
    if last_run is not None and getattr(last_run, "plan", None) is not None:
        fmt = (
            last_run.tiling.format_name
            if getattr(last_run, "tiling", None) is not None
            else state.settings.effective_output_format(available=qet1_available())
        )
        source = prepared.dem_vrt if prepared is not None else None
        return VerifyJob(last_run.dataset_dir, last_run.plan, fmt, state.settings, source)
    if prepared is None or getattr(state, "zoom", None) is None:
        return None
    try:
        plan = build_tile_plan(prepared.bounds, int(state.zoom))
    except (HeightPipeError, ValueError):
        return None
    return VerifyJob(
        dataset_dir=state.dataset_dir(),
        plan=plan,
        format_name=state.settings.effective_output_format(available=qet1_available()),
        settings=state.settings,
        source_path=prepared.dem_vrt,
    )


def verify_task(
    job: VerifyJob,
    *,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> Any:
    """Run verification for the GUI worker; never raises HeightPipeError."""
    from heightpipe.gui.workers import WorkerOutcome

    try:
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        report = verify_dataset(
            job.dataset_dir,
            job.plan,
            job.format_name,
            job.settings,
            source_path=job.source_path,
            progress=progress,
            cancel_token=cancel_token,
        )
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
    except CancelledError:
        return WorkerOutcome(kind="verify", ok=False, cancelled=True, error="cancelled")
    except (HeightPipeError, OSError, ValueError) as exc:
        return WorkerOutcome(kind="verify", ok=False, error=str(exc))
    return WorkerOutcome(
        kind="verify",
        ok=True,
        payload={"report": report, "summary": report.summary_dict()},
    )


def build_browser_rows(report: VerifyReport) -> list[TileBrowserRow]:
    """Convert a VerifyReport's detailed records (or capped legacy lists) into browser rows."""
    records: list[TileVerifyResult] = list(report.tiles)
    if not records:
        records = _legacy_records(report)
    rows: list[TileBrowserRow] = []
    for tile in records:
        fraction = tile.nodata_pixels / tile.total_pixels if tile.total_pixels else None
        rows.append(
            TileBrowserRow(
                rel=tile.rel,
                x=tile.x,
                y=tile.y,
                status=tile.status,
                reason=tile.reason,
                source_max_error=tile.source_max_error,
                qet1_grid_error=tile.qet1_grid_error,
                nodata_fraction=fraction,
                min_elevation=tile.min_elevation,
                max_elevation=tile.max_elevation,
            )
        )
    status_rank = {status: index for index, status in enumerate(ISSUE_STATUSES)}
    return sorted(
        rows,
        key=lambda row: (0 if row.status in status_rank else 1, row.rel),
    )


def _legacy_records(report: VerifyReport) -> list[TileVerifyResult]:
    from heightpipe.pipeline.verify_tiles import tile_coords

    records = [
        TileVerifyResult(
            rel=str(item.get("path", "")),
            x=tile_coords(str(item.get("path", "")))[0],
            y=tile_coords(str(item.get("path", "")))[1],
            status="corrupt",
            reason=str(item.get("reason", "")),
        )
        for item in report.corrupt
    ]
    for rel in report.missing:
        x, y = tile_coords(rel)
        records.append(TileVerifyResult(rel=rel, x=x, y=y, status="missing"))
    for rel in report.unexpected:
        x, y = tile_coords(rel)
        records.append(TileVerifyResult(rel=rel, x=x, y=y, status="unexpected"))
    return records


def status_rank(status: str) -> int:
    """Sort rank putting OK tiles first, then skipped-empty, then issue statuses."""
    return STATUS_SORT_ORDER.get(str(status), len(STATUS_SORT_ORDER))


def _row_number(row: TileBrowserRow, column: str) -> float | None:
    if column == "source_error":
        return row.source_max_error
    if column == "qet1_error":
        return row.qet1_grid_error
    if column == "nodata":
        return row.nodata_fraction
    if column == "elevation":
        return row.min_elevation
    return None


def sort_browser_rows(
    rows: list[TileBrowserRow], column: str, *, descending: bool = False
) -> list[TileBrowserRow]:
    """Stable sort of browser rows by one column (OK tiles first for 'status' ascending).

    Rows without a numeric value (e.g. no source error in fast mode) stay at the bottom in
    both directions; equal keys keep their previous order.
    """
    ordered = list(rows)
    if column == "status":
        return sorted(ordered, key=lambda row: status_rank(row.status), reverse=descending)
    if column == "rel":
        return sorted(ordered, key=lambda row: row.rel, reverse=descending)
    if column == "reason":
        return sorted(ordered, key=lambda row: row.reason or row.status, reverse=descending)
    if column not in SORT_COLUMNS:
        return ordered
    present = [row for row in ordered if _row_number(row, column) is not None]
    missing = [row for row in ordered if _row_number(row, column) is None]
    present.sort(key=lambda row: _row_number(row, column), reverse=descending)
    return present + missing


def ok_tile_count(report: VerifyReport) -> int:
    """Number of tiles that decoded cleanly (aggregate count, falling back to records)."""
    return report.ok_tile_count


def filter_browser_rows(
    rows: list[TileBrowserRow], filter_key: str, *, error_threshold: float = ERROR_FILTER_THRESHOLD
) -> list[TileBrowserRow]:
    """Apply the browser's status/error filter."""
    key = str(filter_key)
    if key == "all":
        return list(rows)
    if key == "issues":
        return [row for row in rows if row.status in ISSUE_STATUSES]
    if key == "error":
        return [
            row
            for row in rows
            if row.source_max_error is not None and row.source_max_error > error_threshold
        ]
    return [row for row in rows if row.status == key]


def report_stats(report: VerifyReport) -> list[tuple[str, str]]:
    """Headline chip values for the Verify report card."""
    issues = report.missing_count + report.corrupt_count + report.unexpected_count
    return [
        (f"{ok_tile_count(report):,}", "Tiles OK"),
        (f"{issues:,}", "Issues"),
        (f"{report.skipped_empty:,}", "Empty skipped"),
        (f"{report.nodata_fraction * 100:.1f}%", "NoData area"),
    ]


def format_report_summary(report: VerifyReport, plan: Any | None = None) -> str:
    """Readable multi-line verification details for the verify page (muted under the chips)."""
    detail_label = DETAIL_LABELS.get(report.detail or "issues", report.detail)
    lines = [
        f"Verification: {'OK' if report.ok else 'FAILED'}  ·  "
        f"Format: {report.format_name.upper()}  ·  Zoom: {report.zoom}  ·  "
        f"Report detail: {detail_label}",
        f"Dataset: {report.dataset_dir}",
        f"Tiles expected {report.expected_tiles}, actual {report.actual_tiles}, "
        f"OK {ok_tile_count(report)}, skipped empty {report.skipped_empty}",
        f"Missing: {report.missing_count}  ·  Corrupt: {report.corrupt_count}  ·  "
        f"Unexpected: {report.unexpected_count}  ·  "
        f"Bounds: {'OK' if report.bounds_ok else 'MISMATCH'}",
        f"Empty / NoData area: {report.nodata_fraction * 100:.1f}%",
    ]
    if report.min_elevation is not None and report.max_elevation is not None:
        lines.append(
            f"Elevation range in tiles: {report.min_elevation:.1f}..{report.max_elevation:.1f} m"
        )
    if report.source_max_error is not None:
        lines.append(f"Source round-trip max error: {report.source_max_error:.6f} m")
    if report.qet1_max_error is not None:
        limit = (
            f" (limit {report.qet1_error_limit:.4f} m)"
            if report.qet1_error_limit is not None
            else ""
        )
        lines.append(f"QET1 max error: {report.qet1_max_error:.6f} m{limit}")
    if report.issues:
        lines.append("Issues:")
        lines.extend(f"  • {issue}" for issue in report.issues)
    return "\n".join(lines)


def format_detail_note(report: VerifyReport) -> str:
    """Explain that table rows depend on Settings -> Verify report detail (and show counts)."""
    mode = report.detail or "issues"
    label = DETAIL_LABELS.get(mode, mode)
    ok_count = ok_tile_count(report)
    ok_records = sum(1 for tile in report.tiles if tile.status == "ok")
    other_records = len(report.tiles) - ok_records
    counted = (
        f"Counted in the summary and map: {ok_count:,} OK tiles · "
        f"{report.issue_count:,} issues · {report.skipped_empty:,} skipped empty. "
        f"Stored as table rows: {len(report.tiles):,} records "
        f"({ok_records:,} OK, {other_records:,} issue/skipped)."
    )
    if mode == "full":
        explanation = "Every decoded tile is stored as a table row."
    elif mode == "sample":
        explanation = (
            f"Up to {DETAIL_LIMITS['sample']} OK tile records are stored for the table "
            "(plus issue and skipped-empty records); all OK tiles are still counted in the "
            "summary and map."
        )
    else:
        explanation = (
            "OK tiles are counted in the summary and map but are not stored as table rows "
            "in Issues only mode; only issue and skipped-empty records are kept."
        )
    return (
        f"Verify report detail setting: {label}. {explanation}\n{counted}\n"
        "Change it in Settings (Ctrl+,) → Verify report detail, then click "
        '"Run verification again".'
    )


def format_browser_count(report: VerifyReport | None, shown: int, stored: int) -> str:
    """Table counter that distinguishes stored rows from all OK tiles counted in the report."""
    if report is None:
        return "No report yet."
    ok_count = ok_tile_count(report)
    if stored == 0:
        return (
            f"Showing 0 stored report records · {ok_count:,} OK tiles are still counted "
            "in the summary and map"
        )
    return (
        f"Showing {shown} of {stored} stored report records · "
        f"{ok_count:,} OK tiles counted in the summary and map"
    )


def bounds_display_text(report: VerifyReport | None, plan: Any | None = None) -> str:
    """Return the bounds line to display/copy (prefer the file contents, else plan bounds)."""
    if report is not None and report.bounds_text:
        return report.bounds_text
    if plan is not None and getattr(plan, "bounds", None) is not None:
        return plan.bounds.format_bounds_txt()
    return ""


__all__ = [
    "BROWSER_FILTERS",
    "ERROR_FILTER_THRESHOLD",
    "DETAIL_LABELS",
    "ISSUE_STATUSES",
    "SORT_COLUMNS",
    "STATUS_SORT_ORDER",
    "VerifyJob",
    "TileBrowserRow",
    "bounds_display_text",
    "build_browser_rows",
    "filter_browser_rows",
    "format_browser_count",
    "format_detail_note",
    "format_report_summary",
    "ok_tile_count",
    "report_stats",
    "sort_browser_rows",
    "status_rank",
    "verify_inputs_from_state",
    "verify_task",
]
