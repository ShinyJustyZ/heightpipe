"""End-to-end orchestrator: prepare -> tile -> bounds.txt -> verify, with progress events."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from heightpipe.config.settings import Settings
from heightpipe.core.errors import HeightPipeError, TilingError
from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress
from heightpipe.core.paths import dataset_dir, validate_dataset_name
from heightpipe.lidar.options import LidarOptions
from heightpipe.pipeline.bounds_out import write_bounds
from heightpipe.pipeline.planning import check_plan_preflight
from heightpipe.pipeline.prepare_resume import load_prepared_for_resume
from heightpipe.pipeline.prepare_stage import PrepareResult, prepare_dataset
from heightpipe.pipeline.verify_stage import VerifyReport, verify_dataset
from heightpipe.tiling.plan import TilePlan, plan_tiles
from heightpipe.tiling.runner import TileJob, TilingResult, run_tiling

STAGE_NAME = "run"


@dataclass
class RunResult:
    """Outcome of a full run: prepare, plan, tiling, bounds and verification."""

    ok: bool
    dry_run: bool
    prepare: PrepareResult
    plan: TilePlan
    dataset_dir: Path
    bounds_file: Path | None = None
    tiling: TilingResult | None = None
    verify: VerifyReport | None = None
    messages: list[str] = field(default_factory=list)
    verify_mode: str = "full"

    @property
    def verify_skipped(self) -> bool:
        """True when post-run verification was skipped by configuration."""
        return self.verify_mode == "skip"

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "dry_run": self.dry_run,
            "dataset_dir": str(self.dataset_dir),
            "bounds_file": str(self.bounds_file) if self.bounds_file else None,
            "plan": self.plan.to_dict(),
            "prepare": self.prepare.to_dict(),
            "tiling": self.tiling.to_dict() if self.tiling else None,
            "verify": self.verify.to_dict() if self.verify else None,
            "verify_mode": self.verify_mode,
            "messages": list(self.messages),
        }


def default_work_dir(out_root: Path | str, source_dir: Path | str, name: str | None = None) -> Path:
    """Return the hidden default working directory <out>/.heightpipe/<name>."""
    dataset_name = validate_dataset_name(name if name is not None else Path(source_dir).name)
    return Path(out_root) / ".heightpipe" / dataset_name


def ensure_output_root(out_root: Path) -> None:
    """Fail fast with a readable error when the output root cannot hold the run output."""
    if out_root.exists() and not out_root.is_dir():
        raise TilingError(
            f"output path {out_root} exists and is not a folder — choose a writable output "
            "folder for --out"
        )
    try:
        out_root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=out_root, prefix=".hp_write_", delete=True):
            pass
    except OSError as exc:
        raise TilingError(
            f"output folder {out_root} is not writable: {exc} — choose a writable output "
            "folder or check its permissions"
        ) from exc


def run_pipeline(
    source_dir: Path | str,
    out_root: Path | str,
    work_dir: Path | str | None,
    settings: Settings,
    *,
    name: str | None = None,
    epsg: int | None = None,
    nodata_value: float | None = None,
    feet_to_metres: bool = False,
    zoom: int | None = None,
    lidar_options: LidarOptions | None = None,
    resume: bool = False,
    dry_run: bool = False,
    force: bool = False,
    prepared: PrepareResult | None = None,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> RunResult:
    """Run prepare → tile → bounds → verify; bounds.txt is written only if tiling succeeds.

    Pass `prepared` (from an earlier prepare_dataset call) to skip re-running prepare.
    """
    settings.validate()
    if cancel_token is not None:
        cancel_token.raise_if_cancelled()
    source = Path(source_dir)
    out = Path(out_root)
    if prepared is not None:
        prepared_result = prepared
        dataset_name = validate_dataset_name(name if name is not None else prepared_result.name)
        emit_progress(progress, STAGE_NAME, 1, 4, "using prepared DEM")
    else:
        dataset_name = validate_dataset_name(name if name is not None else source.name)
        work = (
            Path(work_dir) if work_dir is not None else default_work_dir(out, source, dataset_name)
        )
        reused = None
        if resume:
            reused = load_prepared_for_resume(
                work,
                source,
                epsg=epsg,
                nodata_value=nodata_value,
                feet_to_metres=feet_to_metres,
                zoom=zoom,
                lidar_options=lidar_options,
            )
        if reused is not None:
            prepared_result = reused
            emit_progress(progress, STAGE_NAME, 1, 4, "resume — reusing prepared DEM")
        else:
            emit_progress(progress, STAGE_NAME, 0, 4, "prepare")
            prepared_result = prepare_dataset(
                source,
                work,
                name=dataset_name,
                epsg=epsg,
                nodata_value=nodata_value,
                feet_to_metres=feet_to_metres,
                zoom=zoom,
                lidar_options=lidar_options,
                progress=progress,
                cancel_token=cancel_token,
            )
    prepared = prepared_result
    plan = plan_tiles(prepared.bounds, prepared.zoom)
    out_dataset = dataset_dir(out, dataset_name)
    preflight = check_plan_preflight(out, prepared.bounds, prepared.zoom, settings.output_format)
    if dry_run:
        messages = [f"dry run: would tile {plan.tile_count} tiles to {out_dataset}"]
        messages.append(preflight.summary_text())
        if preflight.needs_force:
            messages.append(
                "preflight guard would refuse without --force: " + "; ".join(preflight.reasons())
            )
        emit_progress(progress, STAGE_NAME, 4, 4, "dry run")
        return RunResult(
            ok=True,
            dry_run=True,
            prepare=prepared,
            plan=plan,
            dataset_dir=out_dataset,
            messages=messages,
        )
    if preflight.needs_force and not force:
        raise TilingError(preflight.refusal_message())
    if cancel_token is not None:
        cancel_token.raise_if_cancelled()
    ensure_output_root(out)
    emit_progress(progress, STAGE_NAME, 1, 4, "tile")
    job = TileJob(
        dataset_dir=out_dataset,
        source_path=prepared.dem_vrt,
        plan=plan,
        format_name=settings.output_format,
        settings=settings,
        resume=resume,
        workers=settings.workers,
        work_dir=prepared.work_dir,
    )
    tiling = run_tiling(job, progress=progress, cancel_token=cancel_token)
    result = RunResult(
        ok=False,
        dry_run=False,
        prepare=prepared,
        plan=plan,
        dataset_dir=out_dataset,
        tiling=tiling,
    )
    if not tiling.ok:
        result.messages.append(
            f"tiling failed for {tiling.stats.tiles_failed} tile(s); bounds.txt was not written"
        )
        emit_progress(progress, STAGE_NAME, 4, 4, "tiling failed")
        return result
    emit_progress(progress, STAGE_NAME, 2, 4, "write bounds.txt")
    try:
        result.bounds_file = write_bounds(out_dataset, prepared.bounds)
    except (HeightPipeError, OSError, UnicodeError) as exc:
        result.messages.append(f"failed to write bounds.txt: {exc}")
        emit_progress(progress, STAGE_NAME, 4, 4, "bounds failed")
        return result
    mode = settings.verify_mode
    if mode == "skip":
        result.verify_mode = mode
        result.ok = True
        result.messages.append(
            "post-run verification skipped (verify_mode=skip); run verification later from "
            "the Verify report page or the verify command"
        )
        emit_progress(progress, STAGE_NAME, 4, 4, "verification skipped")
        return result
    emit_progress(progress, STAGE_NAME, 3, 4, "verify")
    report = verify_dataset(
        out_dataset,
        plan,
        settings.output_format,
        settings,
        source_path=prepared.dem_vrt,
        check_source=(mode == "full"),
        progress=progress,
        cancel_token=cancel_token,
    )
    result.verify = report
    result.verify_mode = mode
    result.ok = report.ok
    if mode == "fast":
        result.messages.append(
            "fast verification: bounds/layout/decode/NoData checked; source error sampling "
            "skipped (run verify again from the Verify report page for the full check)"
        )
    if not report.ok:
        result.messages.extend(report.issues)
    emit_progress(progress, STAGE_NAME, 4, 4, "run complete" if result.ok else "verify failed")
    return result
