"""PDAL CSF backend tests: pipeline construction, discovery and failure capture (no subprocess)."""

import subprocess

import pytest

from heightpipe.core.errors import ExternalToolError, LidarError
from heightpipe.lidar import pdal_ground
from heightpipe.lidar.options import RasterizeParams
from heightpipe.lidar.pdal_ground import (
    PdalCsfRequest,
    build_csf_pipeline,
    build_pdal_args,
    find_pdal,
    pdal_available,
    require_pdal,
    run_pdal,
    run_pdal_csf,
)


def _request(tmp_path, **overrides) -> PdalCsfRequest:
    values = {
        "input_path": tmp_path / "cloud.las",
        "output_path": tmp_path / "out" / "cloud.tif",
    }
    values.update(overrides)
    return PdalCsfRequest(**values)


def test_build_pipeline_min_and_avg(tmp_path):
    pipeline = build_csf_pipeline(
        _request(tmp_path, cloth_resolution=0.75, class_threshold=0.4, epsg=25833)
    )
    assert [stage["type"] for stage in pipeline] == [
        "readers.las",
        "filters.csf",
        "filters.range",
        "writers.gdal",
    ]
    assert pipeline[0]["filename"] == str(tmp_path / "cloud.las")
    assert pipeline[1]["resolution"] == 0.75 and pipeline[1]["threshold"] == 0.4
    assert pipeline[2]["limits"] == "Classification[2:2]"
    writer = pipeline[3]
    assert writer["filename"] == str(tmp_path / "out" / "cloud.tif")
    assert writer["resolution"] == 1.0
    assert writer["output_type"] == "min"
    assert writer["nodata"] == -32768.0
    assert writer["data_type"] == "float32"
    assert writer["override_srs"] == "EPSG:25833"

    avg_pipeline = build_csf_pipeline(
        _request(
            tmp_path,
            raster=RasterizeParams(grid_step=2.0, cell_stat="avg", nodata=-9999.0),
        )
    )
    avg_writer = avg_pipeline[3]
    assert avg_writer["output_type"] == "mean"
    assert avg_writer["resolution"] == 2.0
    assert avg_writer["nodata"] == -9999.0
    assert "override_srs" not in avg_writer


def test_request_validation_and_pdal_args(tmp_path):
    with pytest.raises(LidarError, match="positive"):
        build_csf_pipeline(_request(tmp_path, cloth_resolution=0))
    with pytest.raises(LidarError, match="positive"):
        build_csf_pipeline(_request(tmp_path, class_threshold=-1))
    with pytest.raises(LidarError, match="timeout_s"):
        build_csf_pipeline(_request(tmp_path, timeout_s=0))
    assert build_pdal_args("pdal", tmp_path / "pipeline.json") == [
        "pdal",
        "pipeline",
        str(tmp_path / "pipeline.json"),
    ]


def test_find_pdal_missing_and_env_override(tmp_path, monkeypatch):
    monkeypatch.delenv(pdal_ground.ENV_VAR, raising=False)
    monkeypatch.setattr(pdal_ground.shutil, "which", lambda _name: None)
    assert find_pdal() is None
    assert pdal_available() is False
    with pytest.raises(ExternalToolError, match="PDAL is not installed"):
        require_pdal()

    exe = tmp_path / "pdal.exe"
    exe.write_bytes(b"")
    monkeypatch.setenv(pdal_ground.ENV_VAR, str(exe))
    assert find_pdal() == exe
    assert pdal_available() is True


def test_run_pdal_without_binary_fails_before_writing(tmp_path, monkeypatch):
    monkeypatch.delenv(pdal_ground.ENV_VAR, raising=False)
    monkeypatch.setattr(pdal_ground.shutil, "which", lambda _name: None)
    source = tmp_path / "cloud.las"
    source.write_bytes(b"x")
    request = _request(tmp_path)
    with pytest.raises(ExternalToolError, match="PDAL is not installed"):
        run_pdal_csf(request)
    assert not request.output_path.exists()
    assert not request.output_path.parent.exists()


def test_run_pdal_captures_failure_and_timeout(monkeypatch):
    def fake_fail(*_args, **_kwargs):
        return subprocess.CompletedProcess(
            args=["pdal"], returncode=1, stdout="", stderr="CSF exploded"
        )

    monkeypatch.setattr(pdal_ground.subprocess, "run", fake_fail)
    with pytest.raises(ExternalToolError, match="exit code 1.*CSF exploded"):
        run_pdal(["pdal", "pipeline", "p.json"])

    def fake_timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired(cmd=["pdal"], timeout=2)

    monkeypatch.setattr(pdal_ground.subprocess, "run", fake_timeout)
    with pytest.raises(ExternalToolError, match="timed out after 2s"):
        run_pdal(["pdal", "pipeline", "p.json"], timeout_s=2)
    with pytest.raises(ExternalToolError, match="empty"):
        run_pdal([])


def test_run_pdal_csf_success_cleans_pipeline_file(tmp_path, monkeypatch):
    exe = tmp_path / "pdal.exe"
    exe.write_bytes(b"")
    monkeypatch.setenv(pdal_ground.ENV_VAR, str(exe))
    source = tmp_path / "cloud.las"
    source.write_bytes(b"x")
    request = _request(tmp_path)
    seen: list[list[str]] = []

    def fake_run(args, **_kwargs):
        seen.append(list(args))
        request.output_path.parent.mkdir(parents=True, exist_ok=True)
        request.output_path.write_bytes(b"tif")
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(pdal_ground.subprocess, "run", fake_run)
    target = run_pdal_csf(request)
    assert target == request.output_path
    assert seen == [
        [str(exe), "pipeline", str(request.output_path.with_name(".cloud.pdal_pipeline.json"))]
    ]
    assert not request.output_path.with_name(".cloud.pdal_pipeline.json").exists()


def test_run_pdal_csf_missing_output_raises(tmp_path, monkeypatch):
    exe = tmp_path / "pdal.exe"
    exe.write_bytes(b"")
    monkeypatch.setenv(pdal_ground.ENV_VAR, str(exe))
    source = tmp_path / "cloud.las"
    source.write_bytes(b"x")

    def fake_ok(args, **_kwargs):
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(pdal_ground.subprocess, "run", fake_ok)
    with pytest.raises(ExternalToolError, match="did not write"):
        run_pdal_csf(_request(tmp_path))
