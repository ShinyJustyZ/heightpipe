"""TileSampler tests: extent skip before allocation, exact NoData equality, mask skip."""

import numpy as np
import pytest

from heightpipe.config.defaults import HALF_CIRCUMFERENCE
from heightpipe.config.settings import Settings
from heightpipe.geo.footprint import tile_range_for_mercator_bounds
from heightpipe.tiling.plan import lonlat_to_mercator
from heightpipe.tiling.sampler import TileSample, TileSampler

pytest.importorskip("osgeo.gdal")


def test_sampler_skips_out_of_extent_tile_and_reuses_empty_sample(make_geotiff, tmp_path):
    x0, y0 = lonlat_to_mercator(12.0, 57.0)
    x0 -= 500.0
    xres = 10.0
    path = make_geotiff(
        tmp_path / "dem.tif",
        np.arange(100 * 100, dtype=np.float32).reshape(100, 100),
        epsg=3857,
        nodata=-9999.0,
        geotransform=(x0, xres, 0.0, y0, 0.0, -xres),
    )
    tr = tile_range_for_mercator_bounds(x0, y0 - 1000.0, x0 + 1000.0, y0, 14)
    inside = (tr.min_x, tr.min_y)
    with TileSampler(path, Settings(resolution=16)) as sampler:
        assert sampler.tile_in_extent(14, *inside) is True
        assert sampler.tile_in_extent(14, tr.max_x + 50, tr.max_y + 50) is False
        inside_sample = sampler.read_tile(14, *inside)
        assert not inside_sample.is_empty
        empty_a = sampler.read_tile(14, tr.max_x + 50, tr.max_y + 50)
        empty_b = sampler.read_tile(14, tr.max_x + 51, tr.max_y + 50)
        assert empty_a.is_empty and empty_a.valid_range() is None
        assert empty_a is empty_b  # shared cached empty sample, no per-tile allocation


def test_sampler_exact_nodata_equality_keeps_tiny_valid_values(make_geotiff, tmp_path):
    res = 4
    pixel = HALF_CIRCUMFERENCE / res
    gt = (-HALF_CIRCUMFERENCE, pixel, 0.0, HALF_CIRCUMFERENCE, 0.0, -pixel)
    data = np.full((res, res), 1e-9, dtype=np.float32)
    data[0, 0] = 0.0  # exact NoData value
    path = make_geotiff(tmp_path / "near_zero.tif", data, epsg=3857, nodata=0.0, geotransform=gt)
    settings = Settings(resolution=res, resampling="near")
    with TileSampler(path, settings) as sampler:
        assert sampler._read_mask is False  # pure NoData mask: redundant mask read skipped
        sample = sampler.read_tile(1, 0, 0)
    assert int(sample.nodata.sum()) == 1
    assert bool(sample.nodata[0, 0]) is True
    assert bool(sample.nodata[0, 1]) is False
    low, high = sample.valid_range()
    assert low == pytest.approx(1e-9, rel=1e-6) and low > 0.0
    assert high == pytest.approx(1e-9, rel=1e-6)
    assert not sample.is_empty


def test_tile_sample_scan_is_cached_and_consistent():
    elev = np.array([[1.0, np.nan], [5.0, 9.0]], dtype=np.float64)
    nodata = np.array([[False, True], [False, False]], dtype=bool)
    sample = TileSample(elev=elev, nodata=nodata)
    assert sample.scan() == (False, 1.0, 9.0)
    assert sample.is_empty is False and sample.valid_range() == (1.0, 9.0)
    empty = TileSample(elev=np.full((2, 2), np.nan), nodata=np.ones((2, 2), dtype=bool))
    assert empty.scan() == (True, None, None)
    assert empty.is_empty and empty.valid_range() is None
