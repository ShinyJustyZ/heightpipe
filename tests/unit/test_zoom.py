"""Zoom resolution and zoom-suggestion math tests."""

import math

import pytest

from heightpipe.config.defaults import HALF_CIRCUMFERENCE, ZOOM_RESOLUTION_BASE
from heightpipe.geo import zoom


def test_resolution_at_zoom_equator():
    assert zoom.resolution_at_zoom(0) == pytest.approx(ZOOM_RESOLUTION_BASE)
    assert zoom.resolution_at_zoom(1) == pytest.approx(ZOOM_RESOLUTION_BASE / 2)
    assert zoom.resolution_at_zoom(15) == pytest.approx(156543.03392 / 2**15)


def test_resolution_at_zoom_scales_with_cos_latitude():
    assert zoom.resolution_at_zoom(10, 60) == pytest.approx(
        zoom.resolution_at_zoom(10, 0) * math.cos(math.radians(60))
    )
    huge = zoom.resolution_at_zoom(5, 90)
    assert huge == pytest.approx(zoom.resolution_at_zoom(5, 85.0511287798066))


def test_resolution_at_zoom_rejects_negative_zoom():
    with pytest.raises(ValueError):
        zoom.resolution_at_zoom(-1)


def test_tile_span_and_pixel_size():
    assert zoom.tile_span(0) == pytest.approx(2 * HALF_CIRCUMFERENCE)
    assert zoom.tile_span(1) == pytest.approx(HALF_CIRCUMFERENCE)
    assert zoom.tile_span(16) == pytest.approx(2 * HALF_CIRCUMFERENCE / 2**16)
    assert zoom.mercator_pixel_size(16) == pytest.approx(zoom.tile_span(16) / 256)
    with pytest.raises(ValueError):
        zoom.tile_span(-1)
    with pytest.raises(ValueError):
        zoom.mercator_pixel_size(5, 0)


@pytest.mark.parametrize("lat", [0.0, 45.0, 60.0, -30.0])
@pytest.mark.parametrize("target_zoom", [0, 5, 12, 18, 22])
def test_suggest_zoom_recovers_exact_zoom(lat, target_zoom):
    resolution = zoom.resolution_at_zoom(target_zoom, lat)
    assert zoom.suggest_zoom(resolution, lat) == target_zoom


def test_suggest_zoom_picks_closest_resolution():
    base = zoom.resolution_at_zoom(10, 0)
    # Slightly coarser than zoom 10 -> still closer to 10 than to 9.
    assert zoom.suggest_zoom(base * 1.3, 0) == 10
    # Much coarser -> zoom 9.
    assert zoom.suggest_zoom(base * 1.6, 0) == 9
    # Slightly finer than zoom 10 -> closer to 10 than 11.
    assert zoom.suggest_zoom(base / 1.3, 0) == 10


def test_suggest_zoom_clamps_to_bounds():
    assert zoom.suggest_zoom(1e9, 0) == 0
    assert zoom.suggest_zoom(1e-9, 0) == 22
    assert zoom.suggest_zoom(1e9, 0, min_zoom=3, max_zoom=9) == 3
    assert zoom.suggest_zoom(1e-9, 0, min_zoom=3, max_zoom=9) == 9


@pytest.mark.parametrize("bad", [0, -5, float("nan"), float("inf")])
def test_suggest_zoom_rejects_bad_resolution(bad):
    with pytest.raises(ValueError):
        zoom.suggest_zoom(bad)


def test_suggest_zoom_rejects_bad_zoom_bounds():
    with pytest.raises(ValueError):
        zoom.suggest_zoom(100.0, 0, min_zoom=10, max_zoom=5)
    with pytest.raises(ValueError):
        zoom.suggest_zoom(100.0, 0, min_zoom=-1)
    with pytest.raises(ValueError):
        zoom.suggest_zoom(100.0, 0, max_zoom=23)


def test_resolutions_in_range():
    table = zoom.resolutions_in_range(10, 12, 45.0)
    assert set(table) == {10, 11, 12}
    assert table[11] == pytest.approx(table[10] / 2)
