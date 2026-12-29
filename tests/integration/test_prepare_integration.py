"""End-to-end prepare on a tiny synthetic two-raster dataset (no committed data)."""

import importlib.util

import numpy as np
import pytest

from heightpipe.core.errors import CancelledError
from heightpipe.core.events import CancelToken
from heightpipe.geo.footprint import extent_from_geotransform, tile_range_for_mercator_bounds
from heightpipe.geo.gdal_env import get_gdal
from heightpipe.geo.inspect import inspect_raster
from heightpipe.pipeline.prepare_resume import load_prepared_for_resume
from heightpipe.pipeline.prepare_stage import prepare_dataset
from heightpipe.util.jsonio import read_json

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("osgeo") is None,
    reason="GDAL Python bindings (osgeo) not installed",
)


def test_prepare_end_to_end_produces_3857_vrt_bounds_and_zoom(make_geotiff, tmp_path):
    source_dir = tmp_path / "source"
    make_geotiff(
        source_dir / "west.tif",
        np.arange(100, 200, dtype="float32").reshape(10, 10),
        epsg=4326,
        nodata=-9999.0,
        geotransform=(11.8, 0.01, 0.0, 57.8, 0.0, -0.01),
    )
    make_geotiff(
        source_dir / "east.tif",
        np.arange(200, 300, dtype="float32").reshape(10, 10),
        epsg=4326,
        nodata=-9999.0,
        geotransform=(11.9, 0.01, 0.0, 57.8, 0.0, -0.01),
    )
    before = {p.name: p.read_bytes() for p in source_dir.iterdir()}
    work = tmp_path / "work"

    result = prepare_dataset(source_dir, work, name="synthetic")

    assert result.name == "synthetic"
    assert result.dem_vrt.is_file() and result.dem_vrt.suffix == ".vrt"
    assert result.crs_epsg == 4326
    warped = inspect_raster(result.dem_vrt, compute_stats=False)
    assert warped.epsg == 3857 and warped.crs_present is True
    assert result.bounds.min_x == pytest.approx(11.8, abs=0.02)
    assert result.bounds.max_x == pytest.approx(12.0, abs=0.02)
    assert result.bounds.min_z == pytest.approx(57.7, abs=0.02)
    assert result.bounds.max_z == pytest.approx(57.8, abs=0.02)
    assert result.zoom == result.suggested_zoom
    assert 5 <= result.zoom <= 9
    assert result.elevation is not None
    assert (result.elevation.min_value, result.elevation.max_value) == (100, 299)
    assert result.fixes == {"projection": 0, "flip": 0, "nodata": 0}

    gdal = get_gdal()
    ds = gdal.Open(str(result.dem_vrt), gdal.GA_ReadOnly)
    try:
        gt = ds.GetGeoTransform()
        extent = extent_from_geotransform(gt, ds.RasterXSize, ds.RasterYSize)
        tile_range = tile_range_for_mercator_bounds(*extent, result.zoom)
        assert tile_range.tile_count >= 1
        assert 0 <= tile_range.min_x <= tile_range.max_x < 2**result.zoom
        assert 0 <= tile_range.min_y <= tile_range.max_y < 2**result.zoom
        data = ds.GetRasterBand(1).ReadAsArray()
        valid = data[np.isfinite(data) & (data != -9999.0)]
        assert valid.size > 0
        assert valid.min() >= 100.0 and valid.max() <= 299.0
    finally:
        ds = None

    payload = read_json(result.dataset_json)
    assert payload["name"] == "synthetic" and payload["zoom"] == result.zoom
    assert payload["warnings"] == []
    after = {p.name: p.read_bytes() for p in source_dir.iterdir()}
    assert after == before, "source folder must not be modified by prepare"
    assert (work / "dem" / ".heightpipe_work").is_file()


def test_resume_load_reuses_matching_prepare_and_rejects_changes(make_geotiff, tmp_path):
    import os

    source_dir = tmp_path / "source"
    source = make_geotiff(
        source_dir / "dem.tif",
        np.arange(100, 200, dtype="float32").reshape(10, 10),
        epsg=4326,
        nodata=-9999.0,
        geotransform=(11.8, 0.01, 0.0, 57.8, 0.0, -0.01),
    )
    work = tmp_path / "work"
    first = prepare_dataset(source_dir, work, name="resume", zoom=8)
    resumed = load_prepared_for_resume(work, source_dir, zoom=8)
    assert resumed is not None
    assert resumed.name == "resume" and resumed.zoom == 8
    assert resumed.dem_vrt == first.dem_vrt and resumed.bounds == first.bounds
    assert resumed.elevation == first.elevation
    assert resumed.dataset_json == first.dataset_json
    assert resumed.working_files == first.working_files
    assert resumed.to_dict()["files"][0]["path"] == str(source)

    assert load_prepared_for_resume(work, source_dir, zoom=7) is None
    assert load_prepared_for_resume(work, source_dir, zoom=8, feet_to_metres=True) is None
    assert load_prepared_for_resume(work, source_dir, zoom=8, nodata_value=-1.0) is None
    stat = source.stat()
    os.utime(source, (stat.st_atime, stat.st_mtime + 5))
    assert load_prepared_for_resume(work, source_dir, zoom=8) is None


def test_resume_load_ignores_legacy_dataset_json_without_signature(make_geotiff, tmp_path):
    source_dir = tmp_path / "source"
    make_geotiff(
        source_dir / "dem.tif",
        np.arange(100, 200, dtype="float32").reshape(10, 10),
        epsg=4326,
        nodata=-9999.0,
        geotransform=(11.8, 0.01, 0.0, 57.8, 0.0, -0.01),
    )
    work = tmp_path / "work"
    result = prepare_dataset(source_dir, work, name="legacy")
    payload = read_json(result.dataset_json)
    payload.pop("resume_signature")
    result.dataset_json.write_text(__import__("json").dumps(payload), encoding="utf-8")
    assert load_prepared_for_resume(work, source_dir) is None


def test_prepare_cancel_stops_inside_per_file_loop(make_geotiff, tmp_path):
    source = tmp_path / "source"
    for index in range(4):
        make_geotiff(
            source / f"tile_{index}.tif",
            np.arange(100, 200, dtype="float32").reshape(10, 10) + index,
            epsg=4326,
            nodata=-9999.0,
            geotransform=(11.8 + index * 0.01, 0.01, 0.0, 57.8, 0.0, -0.01),
        )
    token = CancelToken()
    events = []

    def on_progress(event):
        events.append(event)
        if event.message.startswith("working copy 2/"):
            token.cancel()

    work = tmp_path / "work"
    with pytest.raises(CancelledError):
        prepare_dataset(source, work, name="cancel", progress=on_progress, cancel_token=token)
    assert events and any(event.message.startswith("working copy ") for event in events)
    assert not (work / "dataset.json").exists()
