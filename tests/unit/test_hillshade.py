"""Hillshade and combined preview tests: flat/slope response, NoData and RGBA output."""

import numpy as np
import pytest

from heightpipe.preview.hillshade import hillshade, hillshade_rgba, render_preview


def test_hillshade_flat_equals_sin_altitude_and_masks_nodata():
    elev = np.full((4, 5), 12.0)
    nodata = np.zeros(elev.shape, dtype=bool)
    nodata[0, 0] = True
    shade = hillshade(elev, nodata, altitude=30.0)
    assert float(shade[0, 0]) == 0.0
    assert np.allclose(shade[~nodata], np.sin(np.radians(30.0)), atol=1e-5)
    with pytest.raises(ValueError, match="altitude"):
        hillshade(elev, altitude=95.0)
    with pytest.raises(ValueError, match="cell_size"):
        hillshade(elev, cell_size=0.0)


def test_hillshade_lights_northwest_facing_slope_more_than_southeast():
    rows, cols = 16, 16
    # Elevation increases southwards and eastwards: the surface faces north-west.
    nw_facing = 100.0 + (np.arange(rows)[:, None] * 2.0) + (np.arange(cols)[None, :] * 2.0)
    # Elevation decreases southwards and eastwards: the surface faces south-east.
    se_facing = 100.0 - (np.arange(rows)[:, None] * 2.0) - (np.arange(cols)[None, :] * 2.0)
    assert nw_facing.shape == (rows, cols) and se_facing.shape == (rows, cols)
    shade_nw = hillshade(nw_facing, azimuth=315.0, altitude=45.0)
    shade_se = hillshade(se_facing, azimuth=315.0, altitude=45.0)
    assert float(shade_nw.mean()) > float(shade_se.mean()) + 0.2
    assert float(shade_se.mean()) >= 0.0
    assert np.all((shade_nw >= 0.0) & (shade_nw <= 1.0))


def test_hillshade_handles_single_row_and_all_nodata():
    single = np.array([[1.0, 2.0, 3.0]])
    shade = hillshade(single)
    assert shade.shape == single.shape
    assert np.all(np.isfinite(shade))
    empty = hillshade(np.full((3, 3), np.nan))
    assert np.all(empty == 0.0)


def test_hillshade_rgba_and_render_preview_nodata_handling():
    elev = np.array([[10.0, 10.0], [10.0, 20.0]])
    nodata = np.array([[False, False], [False, True]])
    shade_rgba = hillshade_rgba(elev, nodata)
    assert shade_rgba.shape == (2, 2, 4)
    assert shade_rgba[1, 1, 3] == 0
    assert shade_rgba[0, 0, 0] == shade_rgba[0, 0, 1] == shade_rgba[0, 0, 2]
    highlighted = hillshade_rgba(elev, nodata, nodata_color=(255, 0, 0, 255))
    assert highlighted[1, 1].tolist() == [255, 0, 0, 255]
    preview = render_preview(elev, nodata)
    assert preview.shape == (2, 2, 4) and preview.dtype == np.uint8
    assert preview[1, 1].tolist() == [230, 45, 160, 190]
    transparent = render_preview(elev, nodata, nodata_color=None)
    assert transparent[1, 1, 3] == 0
    all_bad = render_preview(np.full((2, 2), np.nan), nodata_color=(1, 2, 3, 4))
    assert np.all(all_bad == np.array([1, 2, 3, 4], dtype=np.uint8))
