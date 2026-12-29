"""Stage 5 tests: persistent elevation stats cache and VRT-level metadata overrides."""

import importlib.util

import numpy as np
import pytest

from heightpipe.geo import stats
from heightpipe.geo.inspect import inspect_raster
from heightpipe.geo.stats import dataset_elevation_range
from heightpipe.geo.stats_cache import RasterStatsCache, source_identity
from heightpipe.geo.vrt import read_vrt_nodata
from heightpipe.pipeline.prepare_stage import prepare_dataset

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("osgeo") is None,
    reason="GDAL Python bindings (osgeo) not installed",
)


def _grid_source(make_geotiff, tmp_path, **kwargs):
    arr = np.arange(100, 200, dtype="float32").reshape(10, 10)
    return make_geotiff(
        tmp_path / "src" / "dem.tif",
        arr,
        geotransform=(11.8, 0.01, 0.0, 57.8, 0.0, -0.01),
        **kwargs,
    )


def test_stats_cache_roundtrip_handles_empty_and_corrupt_files(tmp_path):
    cache = RasterStatsCache.load(tmp_path)
    cache.put("k", (10.5, 20.25))
    cache.put("empty", None)
    cache.save()
    loaded = RasterStatsCache.load(tmp_path)
    assert loaded.lookup("k") == (True, (10.5, 20.25))
    assert loaded.lookup("empty") == (True, None)
    assert loaded.lookup("missing") == (False, None)
    assert loaded.hits == 2 and loaded.misses == 1

    (tmp_path / "elevation_stats.json").write_text("{not json", encoding="utf-8")
    assert RasterStatsCache.load(tmp_path).lookup("k") == (False, None)


def test_dataset_elevation_range_uses_cache_and_validates_identity(
    make_geotiff, tmp_path, monkeypatch
):
    path = make_geotiff(tmp_path / "r.tif", [[1.0, 2.0], [3.0, 4.0]], nodata=-9999.0)
    cache = RasterStatsCache(tmp_path / "work" / "elevation_stats.json")
    key = source_identity(path)
    first = dataset_elevation_range([path], cache=cache, cache_keys=[key])
    assert (first.min_value, first.max_value) == (1, 4)
    cache.save()

    def fail_rescan(_path):
        raise AssertionError("cached stats must not re-read the source")

    monkeypatch.setattr(stats, "raster_raw_range", fail_rescan)
    loaded = RasterStatsCache.load(tmp_path / "work")
    second = dataset_elevation_range([path], cache=loaded, cache_keys=[key])
    assert second == first
    assert loaded.hits == 1 and loaded.misses == 0


def test_second_prepare_reuses_elevation_stats_without_rescanning(
    make_geotiff, tmp_path, monkeypatch
):
    _grid_source(make_geotiff, tmp_path, epsg=4326, nodata=-9999.0)
    work = tmp_path / "work"
    first = prepare_dataset(tmp_path / "src", work, name="cache")
    assert (work / "elevation_stats.json").is_file()

    def fail_rescan(_path):
        raise AssertionError("repeated prepare must reuse cached elevation stats")

    monkeypatch.setattr(stats, "raster_raw_range", fail_rescan)
    second = prepare_dataset(tmp_path / "src", work, name="cache")
    assert second.elevation == first.elevation
    assert first.elevation is not None
    assert (first.elevation.min_value, first.elevation.max_value) == (100, 199)


def test_prepare_metadata_fixes_create_tiny_vrt_overrides(make_geotiff, tmp_path):
    data = np.full((128, 128), 7.5, dtype="float32")
    source = make_geotiff(
        tmp_path / "src" / "big.tif",
        data,
        epsg=None,
        nodata=None,
        geotransform=(11.8, 0.01, 0.0, 57.8, 0.0, -0.01),
    )
    before = source.read_bytes()
    result = prepare_dataset(tmp_path / "src", tmp_path / "work", epsg=4326, nodata_value=-9999.0)
    assert result.fixes == {"projection": 1, "flip": 0, "nodata": 1}
    working = result.working_files[0]
    assert working.suffix == ".vrt"
    assert working.stat().st_size < len(before) / 5, "working copy must not duplicate pixels"
    info = inspect_raster(working, compute_stats=False)
    assert info.driver == "VRT" and info.epsg == 4326
    assert info.nodata == pytest.approx(-9999.0)
    assert read_vrt_nodata(result.org_vrt) == pytest.approx(-9999.0)
    assert source.read_bytes() == before
    assert result.elevation is not None
    assert (result.elevation.min_value, result.elevation.max_value) == (7, 8)


def test_prepare_flipped_missing_crs_warps_once_with_compression(make_geotiff, tmp_path):
    from osgeo import gdal

    arr = np.arange(16, dtype="float32").reshape(4, 4)
    make_geotiff(
        tmp_path / "src" / "flip.tif",
        arr,
        epsg=None,
        nodata=-9999.0,
        geotransform=(11.8, 0.01, 0.0, 57.8, 0.0, 0.01),
    )
    result = prepare_dataset(tmp_path / "src", tmp_path / "work", epsg=4326)
    assert result.fixes == {"projection": 1, "flip": 1, "nodata": 0}
    fixed = result.working_files[0]
    assert fixed.suffix == ".tif"
    info = inspect_raster(fixed, compute_stats=False)
    assert info.epsg == 4326 and info.flipped is False
    ds = gdal.Open(str(fixed), gdal.GA_ReadOnly)
    try:
        structure = ds.GetMetadata("IMAGE_STRUCTURE")
    finally:
        ds = None
    assert structure.get("COMPRESSION") == "DEFLATE"
