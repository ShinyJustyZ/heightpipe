"""Stage 3 end-to-end: prepare -> tile -> bounds -> verify, CLI run/verify, layout mock."""

import importlib.util
import json
import math
import re

import numpy as np
import pytest

from heightpipe import cli
from heightpipe.config.settings import Settings
from heightpipe.pipeline.bounds_out import parse_bounds_txt
from heightpipe.pipeline.orchestrator import run_pipeline

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("osgeo") is None or importlib.util.find_spec("zstandard") is None,
    reason="GDAL and zstandard required",
)


def _make_source(make_geotiff, root, values=None, name="source"):
    data = np.arange(100, 200, dtype=np.float32).reshape(10, 10) if values is None else values
    make_geotiff(
        root / name / "dem.tif",
        data,
        epsg=4326,
        nodata=-9999.0,
        geotransform=(11.8, 0.01, 0.0, 57.8, 0.0, -0.01),
    )
    return root / name


def _mock_processor_discovery(folder):
    """Mirror the downstream folder/bounds/zoom discovery rules."""
    txts = sorted(p for p in folder.glob("*.txt") if p.is_file())
    assert len(txts) == 1, "processor expects exactly one .txt bounds file"
    content = txts[0].read_text(encoding="utf-8-sig").strip()
    parts = [p.strip() for p in re.split(r"[,\r\n]+", content) if p.strip()]
    bounds = {}
    for part in parts:
        key, raw = part.split(":", 1)
        bounds[key.strip()] = float(raw.strip())
    assert all(k in bounds for k in ("minX", "maxX", "minZ", "maxZ"))
    assert all(math.isfinite(v) for v in bounds.values())
    zoom_dirs = [d for d in folder.iterdir() if d.is_dir() and d.name.isdigit()]
    assert len(zoom_dirs) == 1
    zoom = int(zoom_dirs[0].name)
    return bounds, zoom, zoom_dirs[0]


def test_run_pipeline_png_and_qet1_layout_and_bounds(make_geotiff, tmp_path):
    source = _make_source(make_geotiff, tmp_path)
    out = tmp_path / "out"
    settings = Settings(output_format="png", workers=2)
    result = run_pipeline(source, out, None, settings, name="Demo", zoom=8)
    assert result.ok and result.verify is not None and result.verify.ok
    assert result.bounds_file == out / "Demo" / "bounds.txt"
    assert parse_bounds_txt(result.bounds_file) == result.prepare.bounds
    assert result.verify.source_max_error is not None
    assert result.verify.source_max_error <= 1.0 / 256.0 + 0.001
    assert result.verify.ok_tiles == result.plan.tile_count
    bounds, zoom, zoom_dir = _mock_processor_discovery(out / "Demo")
    assert zoom == 8 and bounds["minX"] == pytest.approx(result.prepare.bounds.min_x)
    png_tiles = list(zoom_dir.rglob("*.png"))
    assert len(png_tiles) == result.tiling.stats.tiles_written == result.plan.tile_count
    assert not list((out / "Demo").rglob("*.qet1"))
    assert not list(out.rglob("heights.json"))

    qsettings = Settings(output_format="qet1", qet1_scale=4, workers=1)
    qresult = run_pipeline(source, out, None, qsettings, name="DemoQ", zoom=8)
    assert qresult.ok and qresult.verify is not None and qresult.verify.ok
    assert qresult.verify.qet1_max_error is not None
    assert qresult.verify.qet1_max_error <= 0.25 + 0.001
    qbounds, qzoom, qzoom_dir = _mock_processor_discovery(out / "DemoQ")
    assert qzoom == 8 and qbounds["maxZ"] == pytest.approx(qresult.prepare.bounds.max_z)
    qet1_tiles = list(qzoom_dir.rglob("*.qet1"))
    assert len(qet1_tiles) == qresult.plan.tile_count
    assert not list((out / "DemoQ").rglob("*.png"))


def test_run_resume_reuses_matching_prepared_dem(make_geotiff, tmp_path, monkeypatch):
    source = _make_source(make_geotiff, tmp_path)
    out = tmp_path / "out_resume"
    settings = Settings(output_format="png", workers=1)
    first = run_pipeline(source, out, None, settings, name="Resume", zoom=8)
    assert first.ok and first.verify is not None and first.verify.ok
    import heightpipe.pipeline.orchestrator as orchestrator

    real_prepare = orchestrator.prepare_dataset
    calls: list[int] = []

    def counting_prepare(*args, **kwargs):
        calls.append(1)
        return real_prepare(*args, **kwargs)

    monkeypatch.setattr(orchestrator, "prepare_dataset", counting_prepare)
    second = run_pipeline(source, out, None, settings, name="Resume", zoom=8, resume=True)
    assert second.ok and calls == []
    assert second.prepare.dem_vrt == first.prepare.dem_vrt
    third = run_pipeline(source, out, None, settings, name="Resume", zoom=7, resume=True)
    assert third.ok and len(calls) == 1 and third.prepare.zoom == 7


def test_dry_run_writes_no_dataset_and_failed_tiling_writes_no_bounds(make_geotiff, tmp_path):
    source = _make_source(make_geotiff, tmp_path)
    out = tmp_path / "dry"
    dry = run_pipeline(source, out, None, Settings(workers=1), name="Dry", zoom=8, dry_run=True)
    assert dry.ok and dry.dry_run and dry.tiling is None and dry.bounds_file is None
    assert not (out / "Dry").exists()

    high = np.full((10, 10), 9000.0, dtype=np.float32)
    high_source = _make_source(make_geotiff, tmp_path / "high", values=high)
    fail = run_pipeline(
        high_source,
        tmp_path / "out_fail",
        None,
        Settings(output_format="qet1", qet1_scale=4, workers=1),
        name="High",
        zoom=8,
    )
    assert not fail.ok and fail.verify is None and fail.bounds_file is None
    assert fail.tiling is not None and fail.tiling.stats.tiles_failed >= 1
    assert not (tmp_path / "out_fail" / "High" / "bounds.txt").exists()
    assert any("bounds.txt was not written" in m for m in fail.messages)
    failure = fail.tiling.failures[0]
    assert failure.error_kind == "overflow"
    assert failure.min_elevation == failure.max_elevation == 9000.0
    assert failure.to_failure_dict()["min_elevation"] == 9000.0
    from heightpipe.pipeline.preview_stage import STATUS_OVERFLOW, build_preview_model

    model = build_preview_model(fail.dataset_dir, fail.plan, "qet1", state=None)
    overflow = model.entries_by_status(STATUS_OVERFLOW)
    assert overflow and overflow[0].elevation_range == (9000.0, 9000.0)


def test_cli_run_and_verify_end_to_end(make_geotiff, tmp_path, capsys):
    source = _make_source(make_geotiff, tmp_path)
    out = tmp_path / "cli_out"
    rc = cli.main(
        [
            "run",
            "--source",
            str(source),
            "--out",
            str(out),
            "--name",
            "CliDemo",
            "--format",
            "qet1",
            "--zoom",
            "8",
            "--scale",
            "4",
            "--workers",
            "1",
            "--json",
        ]
    )
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    payload = json.loads(captured.out)
    assert payload["ok"] and payload["verify"]["ok"]
    assert payload["plan"]["tile_count"] >= 1
    dataset = out / "CliDemo"
    rc_v = cli.main(["verify", "--dataset", str(dataset), "--json"])
    out_v = capsys.readouterr().out
    assert rc_v == 0, out_v
    verified = json.loads(out_v)
    assert verified["ok"] and verified["format"] == "qet1"
    rc_bad = cli.main(["verify", "--dataset", str(dataset), "--scale", "2"])
    assert rc_bad == 1
    capsys.readouterr()


def test_verify_modes_fast_skip_and_cli_flags(make_geotiff, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HEIGHTPIPE_CONFIG_DIR", str(tmp_path / "cfg"))
    source = _make_source(make_geotiff, tmp_path)
    out = tmp_path / "modes"
    fast = run_pipeline(
        source, out, None, Settings(workers=1, verify_mode="fast"), name="Fast", zoom=8
    )
    assert fast.ok and fast.verify is not None and fast.verify.ok
    assert fast.verify_mode == "fast" and fast.verify.source_max_error is None
    assert fast.verify.actual_tiles == fast.plan.tile_count
    assert fast.verify.ok_tiles == fast.plan.tile_count
    assert fast.verify.source_max_error is None
    assert any("fast verification" in message for message in fast.messages)
    assert fast.verify.qet1_max_error is None

    skip = run_pipeline(
        source, out, None, Settings(workers=1, verify_mode="skip"), name="Skip", zoom=8
    )
    assert skip.ok and skip.verify is None and skip.verify_mode == "skip" and skip.verify_skipped
    assert skip.bounds_file is not None and (out / "Skip" / "bounds.txt").is_file()
    assert any("verification skipped" in message for message in skip.messages)
    payload = skip.to_dict()
    assert payload["verify"] is None and payload["verify_mode"] == "skip"

    rc = cli.main(
        [
            "run",
            "--source",
            str(source),
            "--out",
            str(out),
            "--name",
            "CliSkip",
            "--zoom",
            "8",
            "--workers",
            "1",
            "--no-verify",
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0 and payload["verify"] is None and payload["verify_mode"] == "skip"
    rc = cli.main(
        [
            "run",
            "--source",
            str(source),
            "--out",
            str(out),
            "--name",
            "CliFast",
            "--zoom",
            "8",
            "--workers",
            "1",
            "--verify-mode",
            "fast",
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0 and payload["verify_mode"] == "fast"
    assert payload["verify"]["ok"] and payload["verify"]["source_max_error"] is None
    # A skipped dataset can still be verified later with the standalone verify command.
    rc = cli.main(["verify", "--dataset", str(out / "Skip"), "--json"])
    verified = json.loads(capsys.readouterr().out)
    assert rc == 0 and verified["ok"]
    rc = cli.main(["run", "--source", str(source), "--out", str(out), "--name", "x", "--no-verify"])
    assert rc == 0
    capsys.readouterr()


def test_cli_prepare_then_tile_resume_and_verify(make_geotiff, tmp_path, capsys):
    source = _make_source(make_geotiff, tmp_path)
    work = tmp_path / "work"
    assert cli.main(["prepare", "--source", str(source), "--work", str(work), "--zoom", "8"]) == 0
    capsys.readouterr()
    out = tmp_path / "tile_out"
    rc = cli.main(
        [
            "tile",
            "--work",
            str(work),
            "--out",
            str(out),
            "--name",
            "Tiled",
            "--format",
            "png",
            "--workers",
            "1",
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0 and payload["tiles_written"] >= 1
    assert (out / "Tiled" / "bounds.txt").is_file()
    rc2 = cli.main(
        [
            "tile",
            "--work",
            str(work),
            "--out",
            str(out),
            "--name",
            "Tiled",
            "--format",
            "png",
            "--workers",
            "1",
            "--resume",
            "--json",
        ]
    )
    payload2 = json.loads(capsys.readouterr().out)
    assert rc2 == 0 and payload2["tiles_written"] == 0
    assert payload2["tiles_skipped_existing"] == payload["tiles_written"]
    rc_v = cli.main(["verify", "--dataset", str(out / "Tiled")])
    assert rc_v == 0
    capsys.readouterr()


def test_cli_run_dry_run_preflight_estimate_and_force_guard(
    make_geotiff, tmp_path, monkeypatch, capsys
):
    from heightpipe.config import defaults

    source = _make_source(make_geotiff, tmp_path)
    out = tmp_path / "preflight_out"
    rc = cli.main(
        [
            "run",
            "--source",
            str(source),
            "--out",
            str(out),
            "--name",
            "DryEstimate",
            "--zoom",
            "8",
            "--workers",
            "1",
            "--dry-run",
        ]
    )
    printed = capsys.readouterr().out
    assert rc == 0
    assert "dry run: would tile" in printed and "preflight estimate:" in printed

    monkeypatch.setattr(defaults, "PREFLIGHT_MAX_TILES", 0)
    args = [
        "run",
        "--source",
        str(source),
        "--out",
        str(out),
        "--name",
        "Guarded",
        "--zoom",
        "8",
        "--workers",
        "1",
        "--no-verify",
    ]
    assert cli.main(args) == cli.EXIT_ERROR
    error_text = capsys.readouterr().err
    assert "preflight guard" in error_text and "--force" in error_text
    assert not (out / "Guarded").exists()
    assert cli.main([*args, "--force"]) == 0
    capsys.readouterr()
    assert (out / "Guarded" / "bounds.txt").is_file()


def test_cli_tile_dry_run_prints_estimate(make_geotiff, tmp_path, capsys):
    source = _make_source(make_geotiff, tmp_path)
    work = tmp_path / "tile_dry_work"
    assert cli.main(["prepare", "--source", str(source), "--work", str(work), "--zoom", "8"]) == 0
    capsys.readouterr()
    out = tmp_path / "tile_dry_out"
    rc = cli.main(["tile", "--work", str(work), "--out", str(out), "--name", "Dry", "--dry-run"])
    printed = capsys.readouterr().out
    assert rc == 0 and "preflight estimate:" in printed
    assert not (out / "Dry").exists()
