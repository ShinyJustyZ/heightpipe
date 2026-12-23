"""Optional PDAL CSF ground-filter backend (graceful when PDAL is not installed)."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from heightpipe.core.errors import ExternalToolError, LidarError
from heightpipe.lidar.options import RasterizeParams
from heightpipe.util.jsonio import write_json_atomic

logger = logging.getLogger(__name__)

ENV_VAR = "HEIGHTPIPE_PDAL"
EXECUTABLE_NAMES = ("pdal", "pdal.exe")
INSTALL_HINT = (
    "PDAL is not installed or not on PATH — install PDAL (https://pdal.io, e.g. conda-forge "
    "'pdal' or OSGeo4W) and put 'pdal' on PATH or set HEIGHTPIPE_PDAL, or use the classified "
    "'laspy' engine / CloudCompare QCSF instead"
)
DEFAULT_TIMEOUT_S = 3600.0
STAT_TO_OUTPUT = {"min": "min", "avg": "mean"}


@dataclass(frozen=True)
class PdalCsfRequest:
    """One PDAL CSF pipeline run producing a DEM GeoTIFF."""

    input_path: Path
    output_path: Path
    raster: RasterizeParams = RasterizeParams()
    cloth_resolution: float = 0.5
    class_threshold: float = 0.5
    epsg: int | None = None
    executable: Path | str | None = None
    timeout_s: float = DEFAULT_TIMEOUT_S

    def __post_init__(self) -> None:
        object.__setattr__(self, "input_path", Path(self.input_path))
        object.__setattr__(self, "output_path", Path(self.output_path))

    def validate(self) -> None:
        if self.cloth_resolution <= 0 or self.class_threshold <= 0:
            raise LidarError("PDAL CSF cloth_resolution and class_threshold must be positive")
        if self.timeout_s <= 0:
            raise LidarError(f"timeout_s must be positive, got {self.timeout_s}")


def _resolve_candidate(candidate: Path | str) -> Path | None:
    as_path = Path(str(candidate))
    if as_path.is_file():
        return as_path
    found = shutil.which(str(candidate))
    return Path(found) if found else None


def find_pdal(configured: Path | str | None = None) -> Path | None:
    """Locate pdal: configured path -> HEIGHTPIPE_PDAL -> PATH."""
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


def pdal_available(configured: Path | str | None = None) -> bool:
    """True when a pdal executable can be found."""
    return find_pdal(configured) is not None


def require_pdal(configured: Path | str | None = None) -> Path:
    """Return the pdal executable path or raise ExternalToolError with a hint."""
    executable = find_pdal(configured)
    if executable is None:
        raise ExternalToolError(INSTALL_HINT)
    return executable


def build_csf_pipeline(request: PdalCsfRequest) -> list[dict[str, Any]]:
    """Build the PDAL JSON pipeline: LAS -> CSF -> keep ground -> writers.gdal."""
    request.validate()
    output_type = STAT_TO_OUTPUT[request.raster.cell_stat]
    writer: dict[str, Any] = {
        "type": "writers.gdal",
        "filename": str(request.output_path),
        "resolution": request.raster.grid_step,
        "output_type": output_type,
        "nodata": request.raster.nodata,
        "data_type": "float32",
        "gdalopts": "COMPRESS=DEFLATE",
    }
    if request.epsg is not None:
        writer["override_srs"] = f"EPSG:{request.epsg}"
    return [
        {"type": "readers.las", "filename": str(request.input_path)},
        {
            "type": "filters.csf",
            "resolution": request.cloth_resolution,
            "threshold": request.class_threshold,
        },
        {"type": "filters.range", "limits": "Classification[2:2]"},
        writer,
    ]


def build_pdal_args(executable: Path | str, pipeline_path: Path | str) -> list[str]:
    """Argument list for running a PDAL pipeline JSON file (pure)."""
    return [str(executable), "pipeline", str(pipeline_path)]


def run_pdal(
    args: list[str], *, timeout_s: float = DEFAULT_TIMEOUT_S
) -> subprocess.CompletedProcess[str]:
    """Run pdal and raise ExternalToolError with captured output on failure."""
    if not args:
        raise ExternalToolError("PDAL argument list is empty")
    try:
        process = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            check=False,
        )
    except FileNotFoundError as exc:
        raise ExternalToolError(f"PDAL executable not found: {args[0]} — {INSTALL_HINT}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ExternalToolError(f"PDAL timed out after {timeout_s:g}s: {' '.join(args)}") from exc
    except OSError as exc:
        raise ExternalToolError(f"failed to start PDAL ({args[0]}): {exc}") from exc
    if process.returncode != 0:
        output = ((process.stderr or "") + "\n" + (process.stdout or "")).strip()
        tail = output[-500:] if output else "no output"
        raise ExternalToolError(f"PDAL failed with exit code {process.returncode}: {tail}")
    return process


def run_pdal_csf(request: PdalCsfRequest) -> Path:
    """Run a PDAL CSF pipeline and return the produced GeoTIFF path."""
    request.validate()
    executable = require_pdal(request.executable)
    if not request.input_path.is_file():
        raise LidarError(f"LiDAR input file does not exist: {request.input_path}")
    target = request.output_path
    target.parent.mkdir(parents=True, exist_ok=True)
    pipeline = build_csf_pipeline(request)
    pipeline_file = target.with_name(f".{target.stem}.pdal_pipeline.json")
    write_json_atomic(pipeline_file, pipeline)
    try:
        logger.info("running PDAL CSF on %s", request.input_path)
        run_pdal(build_pdal_args(executable, pipeline_file), timeout_s=request.timeout_s)
    finally:
        pipeline_file.unlink(missing_ok=True)
    if not target.is_file():
        raise ExternalToolError(f"PDAL finished but did not write the expected raster {target}")
    return target
