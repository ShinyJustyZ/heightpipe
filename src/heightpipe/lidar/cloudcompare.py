"""Headless CloudCompare CLI wrapper: rasterize, optional QCSF ground filter, SF filter."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from heightpipe.core.errors import ExternalToolError, LidarError
from heightpipe.geo.crs import wkt_for_epsg
from heightpipe.geo.gdal_env import get_gdal
from heightpipe.lidar.options import CELL_STATS, CsfParams

logger = logging.getLogger(__name__)

ENV_VAR = "HEIGHTPIPE_CLOUDCOMPARE"
EXECUTABLE_NAMES = ("CloudCompare", "CloudCompare.exe", "cloudcompare")
INSTALL_HINT = (
    "CloudCompare is not installed or not on PATH — install CloudCompare 2.11+ from "
    "cloudcompare.org, put it on PATH or set HEIGHTPIPE_CLOUDCOMPARE to the executable, "
    "or use the classified 'laspy' engine for classified LAS/LAZ files"
)
DEFAULT_TIMEOUT_S = 3600.0
_OUTPUT_TAIL_CHARS = 500


@dataclass(frozen=True)
class CloudCompareRequest:
    """One headless CloudCompare rasterization job."""

    input_path: Path
    output_path: Path
    grid_step: float = 1.0
    cell_stat: str = "min"
    csf: CsfParams | None = None
    scalar_field_index: int | None = None
    filter_min: float | None = None
    filter_max: float | None = None
    nodata: float = -32768.0
    epsg: int | None = None
    executable: Path | str | None = None
    timeout_s: float = DEFAULT_TIMEOUT_S

    def __post_init__(self) -> None:
        object.__setattr__(self, "input_path", Path(self.input_path))
        object.__setattr__(self, "output_path", Path(self.output_path))

    def validate(self) -> None:
        """Raise LidarError when the request has invalid or conflicting options."""
        if abs(self.grid_step) <= 0:
            raise LidarError(f"grid_step must be positive, got {self.grid_step}")
        if self.cell_stat not in CELL_STATS:
            raise LidarError(f"cell_stat must be one of {CELL_STATS}, got {self.cell_stat!r}")
        if self.timeout_s <= 0:
            raise LidarError(f"timeout_s must be positive, got {self.timeout_s}")
        if self.csf is not None and self.scalar_field_index is not None:
            raise LidarError(
                "CloudCompare request cannot combine CSF ground filtering with a scalar "
                "field filter; choose one"
            )
        if self.scalar_field_index is not None:
            if self.scalar_field_index < 0:
                raise LidarError(f"scalar_field_index must be >= 0, got {self.scalar_field_index}")
            if self.filter_min is None or self.filter_max is None:
                raise LidarError("scalar field filter needs both filter_min and filter_max values")
            if self.filter_min > self.filter_max:
                raise LidarError(
                    f"filter_min {self.filter_min} is greater than filter_max {self.filter_max}"
                )
        elif self.filter_min is not None or self.filter_max is not None:
            raise LidarError("filter_min/filter_max require a scalar_field_index")


def _number(value: float) -> str:
    return f"{float(value):g}"


def _resolve_candidate(candidate: Path | str) -> Path | None:
    text = str(candidate)
    as_path = Path(text)
    if as_path.is_file():
        return as_path
    found = shutil.which(text)
    return Path(found) if found else None


def find_cloudcompare(configured: Path | str | None = None) -> Path | None:
    """Locate CloudCompare: configured path -> HEIGHTPIPE_CLOUDCOMPARE -> PATH."""
    candidates: list[Path | str] = []
    if configured:
        candidates.append(configured)
    env_value = os.environ.get(ENV_VAR)
    if env_value:
        candidates.append(env_value)
    candidates.extend(EXECUTABLE_NAMES)
    for candidate in candidates:
        resolved = _resolve_candidate(candidate)
        if resolved is not None:
            return resolved
    return None


def cloudcompare_available(configured: Path | str | None = None) -> bool:
    """True when a CloudCompare executable can be found."""
    return find_cloudcompare(configured) is not None


def require_cloudcompare(configured: Path | str | None = None) -> Path:
    """Return the CloudCompare executable path or raise ExternalToolError."""
    executable = find_cloudcompare(configured)
    if executable is None:
        raise ExternalToolError(INSTALL_HINT)
    return executable


def build_cloudcompare_args(request: CloudCompareRequest, executable: Path | str) -> list[str]:
    """Build the headless CloudCompare argument list (pure; never runs a process)."""
    request.validate()
    args: list[str] = [
        str(executable),
        "-SILENT",
        "-O",
        "-GLOBAL_SHIFT",
        "AUTO",
        str(request.input_path),
    ]
    if request.csf is not None:
        args += [
            "-CSF",
            "-SCENES",
            request.csf.scene,
            "-CLOTH_RESOLUTION",
            _number(request.csf.cloth_resolution),
            "-CLASS_THRESHOLD",
            _number(request.csf.class_threshold),
        ]
    elif request.scalar_field_index is not None:
        assert request.filter_min is not None and request.filter_max is not None
        args += [
            "-AUTO_SAVE",
            "OFF",
            "-SET_ACTIVE_SF",
            str(int(request.scalar_field_index)),
            "-FILTER_SF",
            _number(request.filter_min),
            _number(request.filter_max),
        ]
    projection = "MIN" if request.cell_stat == "min" else "AVG"
    args += [
        "-RASTERIZE",
        "-GRID_STEP",
        _number(request.grid_step),
        "-VERT_DIR",
        "2",
        "-PROJ",
        projection,
        "-SF_PROJ",
        "AVG",
        "-EMPTY_FILL",
        "INTERP",
        "-OUTPUT_RASTER_Z",
    ]
    return args


def run_cloudcompare(
    args: list[str], *, cwd: Path | str | None = None, timeout_s: float = DEFAULT_TIMEOUT_S
) -> subprocess.CompletedProcess[str]:
    """Run CloudCompare and raise ExternalToolError with captured output on failure."""
    if not args:
        raise ExternalToolError("CloudCompare argument list is empty")
    try:
        process = subprocess.run(
            args,
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            check=False,
        )
    except FileNotFoundError as exc:
        raise ExternalToolError(
            f"CloudCompare executable not found: {args[0]} — {INSTALL_HINT}"
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise ExternalToolError(
            f"CloudCompare timed out after {timeout_s:g}s: {' '.join(args[:8])}"
        ) from exc
    except OSError as exc:
        raise ExternalToolError(f"failed to start CloudCompare ({args[0]}): {exc}") from exc
    if process.returncode != 0:
        output = ((process.stderr or "") + "\n" + (process.stdout or "")).strip()
        tail = output[-_OUTPUT_TAIL_CHARS:] if output else "no output"
        raise ExternalToolError(f"CloudCompare failed with exit code {process.returncode}: {tail}")
    return process


def _candidate_rasters(directory: Path, stem: str) -> set[Path]:
    if not directory.is_dir():
        return set()
    return {p for p in directory.glob(f"{stem}_*.tif") if p.is_file()}


def _finalize_raster(path: Path, *, nodata: float, epsg: int | None) -> None:
    """Ensure NoData is set and optionally stamp the projection on a working copy."""
    gdal = get_gdal()
    try:
        ds = gdal.Open(str(path), gdal.GA_Update)
        if ds is None:
            raise LidarError(f"cannot open CloudCompare output raster {path} for update")
        try:
            band = ds.GetRasterBand(1)
            if band is not None and band.GetNoDataValue() is None:
                band.SetNoDataValue(float(nodata))
            if epsg is not None:
                ds.SetProjection(wkt_for_epsg(epsg))
            ds.FlushCache()
        finally:
            ds = None
    except RuntimeError as exc:
        raise LidarError(f"failed to finalize CloudCompare raster {path}: {exc}") from exc


def rasterize_with_cloudcompare(request: CloudCompareRequest) -> Path:
    """Run CloudCompare on request.input_path and move its raster to request.output_path."""
    request.validate()
    executable = require_cloudcompare(request.executable)
    source = request.input_path
    if not source.is_file():
        raise LidarError(f"LiDAR input file does not exist: {source}")
    target = request.output_path
    target.parent.mkdir(parents=True, exist_ok=True)
    args = build_cloudcompare_args(request, executable)
    source_dir, target_dir = source.parent, target.parent
    stem = source.stem
    before = _candidate_rasters(source_dir, stem) | _candidate_rasters(target_dir, stem)
    logger.info("running CloudCompare on %s", source)
    run_cloudcompare(args, cwd=source_dir, timeout_s=request.timeout_s)
    produced = (
        _candidate_rasters(source_dir, stem) | _candidate_rasters(target_dir, stem)
    ) - before
    if not produced:
        raise ExternalToolError(
            f"CloudCompare finished but produced no raster for {source} "
            f"(expected {stem}_*.tif next to the input or in {target_dir})"
        )
    newest = max(produced, key=lambda p: p.stat().st_mtime)
    tmp = target.with_name(f".{target.name}.cc-moving{target.suffix}")
    try:
        shutil.move(str(newest), str(tmp))
        os.replace(tmp, target)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise LidarError(f"cannot move CloudCompare output {newest} to {target}: {exc}") from exc
    for leftover in produced - {newest}:
        leftover.unlink(missing_ok=True)
    _finalize_raster(target, nodata=request.nodata, epsg=request.epsg)
    return target
