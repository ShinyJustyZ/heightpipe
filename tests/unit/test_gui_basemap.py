"""Pure basemap math/view-transform and source-footprint tests (no Qt, no network)."""

from __future__ import annotations

import pytest

from heightpipe.config import defaults
from heightpipe.core.models import Bounds
from heightpipe.gui import basemap
from heightpipe.pipeline.source_footprint import (
    compute_source_footprints,
    footprints_bounds,
    format_footprint_caption,
)


def test_lonlat_world_roundtrip_and_extremes():
    x, y = basemap.lonlat_to_world(10.5, 59.0)
    lon, lat = basemap.world_to_lonlat(x, y)
    assert lon == pytest.approx(10.5)
    assert lat == pytest.approx(59.0)
    assert basemap.lonlat_to_world(0.0, 0.0) == pytest.approx((0.5, 0.5))
    assert basemap.lonlat_to_world(-180.0, 0.0) == pytest.approx((0.0, 0.5), abs=1e-12)
    # Mercator clamps latitude so the north/south edges stay inside [0, 1].
    _x, north = basemap.lonlat_to_world(0.0, 90.0)
    _x, south = basemap.lonlat_to_world(0.0, -90.0)
    assert 0.0 <= north <= 0.5 and 0.5 <= south <= 1.0
    b = basemap.bounds_to_world(Bounds(10.0, 59.0, 11.0, 60.0))
    assert b[0] < b[2] and b[1] < b[3]


def test_tile_world_rect_plan_rect_and_mercator():
    assert basemap.tile_world_rect(0, 0, 0) == (0.0, 0.0, 1.0, 1.0)
    assert basemap.tile_world_rect(1, 1, 0) == (0.5, 0.0, 1.0, 0.5)
    assert basemap.plan_cells_world_rect(1, 0, 0, 1, 1) == pytest.approx((0.0, 0.0, 1.0, 1.0))
    x, y = basemap.mercator_to_world(0.0, 0.0)
    assert (x, y) == pytest.approx((0.5, 0.5))
    x0, y0 = basemap.mercator_to_world(-basemap.WORLD_HALF, basemap.WORLD_HALF)
    assert (x0, y0) == pytest.approx((0.0, 0.0))


def test_tile_url_and_cache_path(tmp_path):
    assert basemap.tile_url("https://t/{z}/{x}/{y}.png", 3, 5, 7) == "https://t/3/5/7.png"
    assert basemap.cache_path(tmp_path, 3, 5, 7) == tmp_path / "3" / "5" / "7.png"


def test_provider_cache_is_separate_per_host_and_meta_path(tmp_path):
    assert basemap.provider_key(defaults.BASEMAP_URL_TEMPLATE) == "tile.openstreetmap.org"
    osm = basemap.provider_cache_dir(tmp_path, defaults.BASEMAP_URL_TEMPLATE)
    other = basemap.provider_cache_dir(tmp_path, "https://tiles.example.org/{z}/{x}/{y}.png")
    local = basemap.provider_cache_dir(tmp_path, "http://127.0.0.1:8080/t/{z}/{x}/{y}.png")
    assert osm != other and osm != local
    assert osm == tmp_path / "tile.openstreetmap.org"
    assert other == tmp_path / "tiles.example.org"
    assert ":" not in local.name
    tile = basemap.provider_tile_path(
        tmp_path, "https://tiles.example.org/{z}/{x}/{y}.png", 3, 5, 7
    )
    assert tile == other / "3" / "5" / "7.png"
    assert basemap.meta_path(tile) == other / "3" / "5" / "7.json"
    assert basemap.is_default_osm_provider(defaults.BASEMAP_URL_TEMPLATE) is True
    assert basemap.is_default_osm_provider("https://tiles.example.org/{z}/{x}/{y}.png") is False


def test_pick_tile_zoom_keeps_tiles_near_256px():
    assert basemap.pick_tile_zoom(256.0) == 0
    assert basemap.pick_tile_zoom(256.0 * 2**10) == 10
    assert basemap.pick_tile_zoom(0.0) == 0
    assert basemap.pick_tile_zoom(float("inf")) == 0
    assert basemap.pick_tile_zoom(1e30) == basemap.BASEMAP_MAX_ZOOM


def test_visible_tiles_clamps_and_handles_empty_world_rect():
    stacked = basemap.visible_tiles(1, -0.1, -0.1, 1.1, 1.1)
    assert stacked == [(0, 0), (1, 0), (0, 1), (1, 1)]
    assert basemap.visible_tiles(1, 0.25, 0.25, 0.26, 0.26) == [(0, 0)]
    assert basemap.visible_tiles(0, 2.0, 2.0, 3.0, 3.0) == []


def test_basemap_enabled_from_env():
    assert basemap.basemap_enabled_from_env({}) is True
    assert basemap.basemap_enabled_from_env({"HEIGHTPIPE_BASEMAP": "on"}) is True
    for value in ("0", "off", "FALSE", "no", "none"):
        assert basemap.basemap_enabled_from_env({"HEIGHTPIPE_BASEMAP": value}) is False


def test_view_transform_roundtrip_zoom_pan_and_clamps():
    t = basemap.ViewTransform(width=800.0, height=400.0)
    t.fit(0.25, 0.25, 0.75, 0.75)
    assert (t.center_x, t.center_y) == (0.5, 0.5)
    assert t.scale == pytest.approx((400.0 - 24.0) / 0.5)  # height-limited: 376 px for 0.5 world
    assert t.world_to_screen(0.5, 0.5) == pytest.approx((400.0, 200.0))
    assert t.screen_to_world(400.0, 200.0) == pytest.approx((0.5, 0.5))

    # Zooming keeps the world point under the cursor fixed.
    before = t.screen_to_world(123.0, 77.0)
    t.zoom_at(123.0, 77.0, 1.5)
    after = t.screen_to_world(123.0, 77.0)
    assert after == pytest.approx(before, abs=1e-9)
    assert t.scale == pytest.approx(752.0 * 1.5)

    # Panning moves the centre opposite to the cursor drag.
    centre_world = (t.center_x, t.center_y)
    t.pan_pixels(40.0, -20.0)
    assert t.screen_to_world(400.0, 200.0) == pytest.approx(
        (centre_world[0] - 40.0 / t.scale, centre_world[1] + 20.0 / t.scale), abs=1e-9
    )

    t.zoom_at(400.0, 200.0, 1e12)
    assert t.scale == t.max_scale
    t.zoom_at(400.0, 200.0, 1e-12)
    assert t.scale == t.min_scale
    x0, y0, x1, y1 = t.visible_world()
    assert x0 < x1 and y0 < y1


def _inspection_with_wgs84_raster(tmp_path):
    from heightpipe.geo.inspect import DatasetInspection, RasterInfo
    from heightpipe.pipeline.inspect_stage import InputInspection

    info = RasterInfo(
        path=tmp_path / "tile_a.tif",
        driver="GTiff",
        width=10,
        height=10,
        bands=1,
        dtype="Float32",
        crs_present=True,
        epsg=4326,
        pixel_size_x=0.01,
        pixel_size_y=-0.01,
        flipped=False,
        nodata=None,
        min_value=None,
        max_value=None,
        extent=(11.0, 59.0, 11.1, 59.1),
    )
    dataset = DatasetInspection(
        source_dir=tmp_path,
        files=(info,),
        common_epsg=4326,
        crs_consistent=True,
        has_missing_crs=False,
        resolution=0.01,
        extent=(11.0, 59.0, 11.1, 59.1),
        min_value=None,
        max_value=None,
    )
    return InputInspection(source_dir=tmp_path, raster=dataset, lidar=None)


def test_source_footprints_wgs84_caption_and_fallback(tmp_path):
    inspection = _inspection_with_wgs84_raster(tmp_path)
    footprints = compute_source_footprints(inspection)
    assert len(footprints) == 1
    assert footprints[0].label == "tile_a.tif" and footprints[0].kind == "raster"
    assert footprints[0].bounds == Bounds(11.0, 59.0, 11.1, 59.1)
    assert footprints_bounds(footprints) == footprints[0].bounds
    caption = format_footprint_caption(footprints)
    assert "tile_a.tif" in caption and "minX: 11.0" in caption
    assert "No source footprint" in format_footprint_caption(())

    fallback = compute_source_footprints(None, fallback=Bounds(11.0, 59.0, 11.1, 59.1))
    assert len(fallback) == 1 and fallback[0].kind == "prepared"
    assert fallback[0].bounds == Bounds(11.0, 59.0, 11.1, 59.1)


def test_source_footprints_reproject_projected_raster(tmp_path):
    pytest.importorskip("osgeo")
    from heightpipe.geo.inspect import DatasetInspection, RasterInfo
    from heightpipe.pipeline.inspect_stage import InputInspection

    info = RasterInfo(
        path=tmp_path / "utm.tif",
        driver="GTiff",
        width=100,
        height=100,
        bands=1,
        dtype="Float32",
        crs_present=True,
        epsg=25833,
        pixel_size_x=1.0,
        pixel_size_y=-1.0,
        flipped=False,
        nodata=None,
        min_value=None,
        max_value=None,
        extent=(580000.0, 6550000.0, 580100.0, 6550100.0),
    )
    dataset = DatasetInspection(
        source_dir=tmp_path,
        files=(info,),
        common_epsg=25833,
        crs_consistent=True,
        has_missing_crs=False,
        resolution=1.0,
        extent=info.extent,
        min_value=None,
        max_value=None,
    )
    inspection = InputInspection(source_dir=tmp_path, raster=dataset, lidar=None)
    footprints = compute_source_footprints(inspection)
    assert len(footprints) == 1
    bounds = footprints[0].bounds
    assert 15.0 < bounds.min_x < 17.0 and 59.0 < bounds.min_z < 60.0
    assert bounds.min_x < bounds.max_x and bounds.min_z < bounds.max_z
    # A file with no CRS yields no footprint (the pre-run map falls back to the DEM bounds).
    no_crs = RasterInfo(**{**info.__dict__, "epsg": None, "crs_present": False})
    dataset2 = DatasetInspection(
        source_dir=tmp_path,
        files=(no_crs,),
        common_epsg=None,
        crs_consistent=False,
        has_missing_crs=True,
        resolution=1.0,
        extent=info.extent,
        min_value=None,
        max_value=None,
    )
    inspection2 = InputInspection(source_dir=tmp_path, raster=dataset2, lidar=None)
    assert compute_source_footprints(inspection2) == ()
