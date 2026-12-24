"""Pure elevation colorization, NoData highlighting and shade-blend tests."""

import numpy as np
import pytest

from heightpipe.preview.colormap import (
    GRAY_STOPS,
    TERRAIN_STOPS,
    ColorStop,
    apply_colormap,
    blend_hillshade,
    colorize_elevation,
    highlight_nodata,
    normalize_elevation,
)


def test_normalize_elevation_scales_valid_and_masks_nodata():
    elev = np.array([[100.0, 110.0], [120.0, np.nan]])
    nodata = np.array([[False, False], [False, True]])
    norm = normalize_elevation(elev, nodata)
    assert norm[0, 0] == pytest.approx(0.0)
    assert norm[1, 0] == pytest.approx(1.0)
    assert norm[0, 1] == pytest.approx(0.5)
    assert norm[1, 1] == 0.0
    fixed = normalize_elevation(elev, nodata, vmin=100.0, vmax=140.0)
    assert fixed[1, 0] == pytest.approx(0.5)
    flat = normalize_elevation(np.full((2, 2), 5.0))
    assert np.all(flat == 0.5)
    empty = normalize_elevation(np.full((2, 2), np.nan))
    assert np.all(empty == 0.0)
    with pytest.raises(ValueError, match="2D"):
        normalize_elevation(np.zeros(3))
    with pytest.raises(ValueError, match="does not match"):
        normalize_elevation(np.zeros((2, 2)), np.zeros(3, dtype=bool))


def test_apply_colormap_hits_stops_and_rejects_bad_ramps():
    norm = np.array([[0.0, 0.5, 1.0]])
    rgba = apply_colormap(norm, TERRAIN_STOPS)
    assert tuple(rgba[0, 0]) == (*TERRAIN_STOPS[0].color, 255)
    assert tuple(rgba[0, 1]) == (*TERRAIN_STOPS[2].color, 255)
    assert tuple(rgba[0, 2]) == (*TERRAIN_STOPS[-1].color, 255)
    gray = apply_colormap(norm, GRAY_STOPS)
    assert gray[0, 0, 0] == 32 and gray[0, 2, 0] == 245
    assert apply_colormap(np.array([[-1.0, 2.0]]), GRAY_STOPS)[0, :, 0].tolist() == [32, 245]
    with pytest.raises(ValueError, match="at least two"):
        apply_colormap(norm, (ColorStop(0.0, (0, 0, 0)),))
    with pytest.raises(ValueError, match="sorted"):
        apply_colormap(norm, (ColorStop(1.0, (0, 0, 0)), ColorStop(0.0, (9, 9, 9))))


def test_colorize_elevation_transparent_or_highlighted_nodata():
    elev = np.array([[10.0, 20.0], [30.0, 999.0]])
    nodata = np.array([[False, False], [False, True]])
    transparent = colorize_elevation(elev, nodata)
    assert transparent[..., 3].tolist() == [[255, 255], [255, 0]]
    assert transparent[1, 1].tolist() == [0, 0, 0, 0]
    highlighted = colorize_elevation(elev, nodata, nodata_color=(255, 0, 255, 128))
    assert highlighted[1, 1].tolist() == [255, 0, 255, 128]
    painted = highlight_nodata(transparent, nodata)
    assert tuple(painted[1, 1]) == (230, 45, 160, 190)
    assert tuple(painted[0, 0]) == tuple(transparent[0, 0])
    assert transparent[1, 1, 3] == 0


def test_blend_hillshade_preserves_alpha_and_rejects_bad_shapes():
    rgba = np.full((2, 2, 4), 200, dtype=np.uint8)
    rgba[..., 3] = 255
    shade = np.array([[0.0, 0.5], [1.0, 0.25]])
    out = blend_hillshade(rgba, shade, strength=1.0, shade_floor=0.0)
    assert out[0, 0].tolist() == [0, 0, 0, 255]
    assert out[0, 1].tolist() == [100, 100, 100, 255]
    assert out[1, 0].tolist() == [200, 200, 200, 255]
    assert out[1, 1, 0] == 50
    half = blend_hillshade(rgba, shade, strength=0.5, shade_floor=0.0)
    assert half[0, 0, 0] == 100
    with pytest.raises(ValueError, match="strength"):
        blend_hillshade(rgba, shade, strength=1.5)
    with pytest.raises(ValueError, match="does not match"):
        blend_hillshade(rgba, np.zeros((3, 3)))
