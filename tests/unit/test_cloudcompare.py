"""CloudCompare wrapper tests: argument construction, discovery, error capture (no subprocess)."""

import subprocess
from pathlib import Path

import pytest

from heightpipe.core.errors import ExternalToolError, LidarError
from heightpipe.lidar import cloudcompare
from heightpipe.lidar.cloudcompare import (
    CloudCompareRequest,
    build_cloudcompare_args,
    cloudcompare_available,
    find_cloudcompare,
    rasterize_with_cloudcompare,
    require_cloudcompare,
    run_cloudcompare,
)
from heightpipe.lidar.options import CsfParams


def _request(tmp_path: Path, **overrides) -> CloudCompareRequest:
    values = {
        "input_path": tmp_path / "cloud.las",
        "output_path": tmp_path / "out" / "cloud.tif",
    }
    values.update(overrides)
    return CloudCompareRequest(**values)


def test_build_args_plain_rasterize_matches_reference(tmp_path):
    args = build_cloudcompare_args(_request(tmp_path), "CloudCompare")
    assert args[:6] == [
        "CloudCompare",
        "-SILENT",
        "-O",
        "-GLOBAL_SHIFT",
        "AUTO",
        str(tmp_path / "cloud.las"),
    ]
    assert args[6:] == [
        "-RASTERIZE",
        "-GRID_STEP",
        "1",
        "-VERT_DIR",
        "2",
        "-PROJ",
        "MIN",
        "-SF_PROJ",
        "AVG",
        "-EMPTY_FILL",
        "INTERP",
        "-OUTPUT_RASTER_Z",
    ]


def test_build_args_with_csf_ground_filter_and_avg_stat(tmp_path):
    request = _request(
        tmp_path,
        grid_step=0.5,
        cell_stat="avg",
        csf=CsfParams(scene="RELIEF", cloth_resolution=1.25, class_threshold=0.3),
    )
    args = build_cloudcompare_args(request, "C:/tools/CloudCompare.exe")
    assert args[0] == "C:/tools/CloudCompare.exe"
    assert args[6:13] == [
        "-CSF",
        "-SCENES",
        "RELIEF",
        "-CLOTH_RESOLUTION",
        "1.25",
        "-CLASS_THRESHOLD",
        "0.3",
    ]
    assert args[13] == "-RASTERIZE"
    assert "-SET_ACTIVE_SF" not in args
    assert args[args.index("-GRID_STEP") + 1] == "0.5"
    assert args[args.index("-PROJ") + 1] == "AVG"


def test_build_args_with_scalar_field_classification_filter(tmp_path):
    request = _request(
        tmp_path, scalar_field_index=5, filter_min=1.5, filter_max=2.0, cell_stat="avg"
    )
    args = build_cloudcompare_args(request, "CloudCompare")
    assert args[6:16] == [
        "-AUTO_SAVE",
        "OFF",
        "-SET_ACTIVE_SF",
        "5",
        "-FILTER_SF",
        "1.5",
        "2",
        "-RASTERIZE",
        "-GRID_STEP",
        "1",
    ]
    assert "-CSF" not in args


def test_request_validation_rejects_conflicts(tmp_path):
    with pytest.raises(LidarError, match="cannot combine"):
        build_cloudcompare_args(
            _request(
                tmp_path, csf=CsfParams(), scalar_field_index=5, filter_min=1.0, filter_max=2.0
            ),
            "CloudCompare",
        )
    with pytest.raises(LidarError, match="needs both filter_min and filter_max"):
        build_cloudcompare_args(_request(tmp_path, scalar_field_index=5), "CloudCompare")
    with pytest.raises(LidarError, match="greater than filter_max"):
        build_cloudcompare_args(
            _request(tmp_path, scalar_field_index=5, filter_min=3.0, filter_max=2.0),
            "CloudCompare",
        )
    with pytest.raises(LidarError, match="require a scalar_field_index"):
        build_cloudcompare_args(_request(tmp_path, filter_min=1.0, filter_max=2.0), "CloudCompare")
    with pytest.raises(LidarError, match="grid_step"):
        build_cloudcompare_args(_request(tmp_path, grid_step=0.0), "CloudCompare")
    with pytest.raises(LidarError, match="cell_stat"):
        build_cloudcompare_args(_request(tmp_path, cell_stat="max"), "CloudCompare")
    with pytest.raises(LidarError, match="timeout_s"):
        build_cloudcompare_args(_request(tmp_path, timeout_s=0), "CloudCompare")


def test_find_cloudcompare_configured_env_and_missing(tmp_path, monkeypatch):
    exe = tmp_path / "CloudCompare.exe"
    exe.write_bytes(b"")
    assert find_cloudcompare(exe) == exe
    assert cloudcompare_available(exe) is True

    monkeypatch.setenv(cloudcompare.ENV_VAR, str(exe))
    monkeypatch.setattr(cloudcompare.shutil, "which", lambda _name: None)
    assert find_cloudcompare() == exe

    monkeypatch.delenv(cloudcompare.ENV_VAR)
    assert find_cloudcompare() is None
    assert cloudcompare_available() is False
    with pytest.raises(ExternalToolError, match="CloudCompare is not installed"):
        require_cloudcompare()


def test_rasterize_without_binary_raises_clear_error(tmp_path, monkeypatch):
    monkeypatch.delenv(cloudcompare.ENV_VAR, raising=False)
    monkeypatch.setattr(cloudcompare.shutil, "which", lambda _name: None)
    source = tmp_path / "cloud.las"
    source.write_bytes(b"x")
    with pytest.raises(ExternalToolError, match="not installed"):
        rasterize_with_cloudcompare(_request(tmp_path))


def test_run_cloudcompare_missing_executable_raises(tmp_path):
    missing = str(tmp_path / "no-such-CloudCompare.exe")
    with pytest.raises(ExternalToolError, match="executable not found"):
        run_cloudcompare([missing, "-SILENT"])


def test_run_cloudcompare_captures_failure_and_timeout(monkeypatch):
    def fake_fail(*_args, **_kwargs):
        return subprocess.CompletedProcess(
            args=["CloudCompare"], returncode=3, stdout="opening", stderr="boom: bad cloud"
        )

    monkeypatch.setattr(cloudcompare.subprocess, "run", fake_fail)
    with pytest.raises(ExternalToolError, match="exit code 3.*boom: bad cloud"):
        run_cloudcompare(["CloudCompare", "-SILENT"])

    def fake_timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired(cmd=["CloudCompare"], timeout=5)

    monkeypatch.setattr(cloudcompare.subprocess, "run", fake_timeout)
    with pytest.raises(ExternalToolError, match="timed out after 5s"):
        run_cloudcompare(["CloudCompare", "-SILENT"], timeout_s=5)

    def fake_ok(*_args, **_kwargs):
        return subprocess.CompletedProcess(
            args=["CloudCompare"], returncode=0, stdout="ok", stderr=""
        )

    monkeypatch.setattr(cloudcompare.subprocess, "run", fake_ok)
    process = run_cloudcompare(["CloudCompare", "-SILENT"])
    assert process.returncode == 0
    with pytest.raises(ExternalToolError, match="empty"):
        run_cloudcompare([])
