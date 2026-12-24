"""Cross-section profile sampling tests: bilinear/nearest interpolation, NoData, distances."""

import numpy as np
import pytest

from heightpipe.preview.profile import (
    default_profile_line,
    profile_from_tile,
    sample_profile,
)


def test_horizontal_profile_bilinear_and_distance_in_metres():
    row = np.arange(5, dtype=np.float64)
    elev = np.tile(row, (3, 1))  # columns 0..4 hold 0,1,2,3,4
    profile = sample_profile(elev, start=(0.0, 1.0), end=(4.0, 1.0), cell_size=10.0)
    assert len(profile.samples) == 5
    assert [p.elevation_m for p in profile.samples] == pytest.approx([0.0, 1.0, 2.0, 3.0, 4.0])
    assert profile.samples[0].distance_m == 0.0
    assert profile.samples[-1].distance_m == pytest.approx(40.0)
    assert profile.length_m == pytest.approx(40.0)
    assert profile.min_elevation == 0.0 and profile.max_elevation == 4.0
    assert profile.nodata_fraction == 0.0


def test_bilinear_interpolates_fractional_coordinates():
    elev = np.array([[0.0, 10.0], [20.0, 40.0]])
    profile = sample_profile(elev, start=(0.5, 0.5), end=(0.5, 0.5), samples=1, method="bilinear")
    assert len(profile.samples) == 1
    assert profile.samples[0].elevation_m == pytest.approx(17.5)
    diagonal = sample_profile(elev, start=(0.0, 0.0), end=(1.0, 1.0), samples=3)
    assert [p.elevation_m for p in diagonal.samples] == pytest.approx([0.0, 17.5, 40.0])
    nearest = sample_profile(elev, start=(0.0, 0.0), end=(1.0, 1.0), samples=2, method="nearest")
    assert [p.elevation_m for p in nearest.samples] == pytest.approx([0.0, 40.0])


def test_profile_marks_nodata_samples_and_ignores_nonfinite_values():
    elev = np.array([[1.0, 2.0, 3.0, 4.0], [1.0, 999.0, 3.0, 4.0]])
    nodata = np.array([[False, False, False, False], [False, True, False, False]])
    profile = sample_profile(elev, nodata, start=(0.0, 0.0), end=(3.0, 0.0))
    assert all(not p.nodata for p in profile.samples)
    crossing = sample_profile(elev, nodata, start=(1.0, 0.0), end=(1.0, 1.0), samples=3)
    assert [p.elevation_m for p in crossing.samples] == [2.0, None, None]
    assert [p.nodata for p in crossing.samples] == [False, True, True]
    assert crossing.nodata_fraction == pytest.approx(2.0 / 3.0)
    assert crossing.min_elevation == 2.0 and crossing.max_elevation == 2.0
    nan_grid = np.array([[1.0, np.nan, 3.0]])
    masked = sample_profile(nan_grid, start=(0.0, 0.0), end=(2.0, 0.0), method="nearest")
    assert masked.samples[1].elevation_m is None and masked.samples[1].nodata


def test_profile_validates_coordinates_and_shapes():
    elev = np.zeros((3, 4))
    with pytest.raises(ValueError, match="outside"):
        sample_profile(elev, start=(0.0, 0.0), end=(4.0, 0.0))
    with pytest.raises(ValueError, match="cell_size"):
        sample_profile(elev, cell_size=0.0)
    with pytest.raises(ValueError, match="method"):
        sample_profile(elev, method="cubic")
    with pytest.raises(ValueError, match="samples"):
        sample_profile(elev, samples=0)
    with pytest.raises(ValueError, match="does not match"):
        sample_profile(elev, np.zeros((2, 2), dtype=bool))
    with pytest.raises(ValueError, match="2D"):
        sample_profile(np.zeros(4))


def test_profile_handles_single_pixel_and_tile_helper():
    one = np.array([[7.0]])
    profile = sample_profile(one, start=(0.0, 0.0), end=(0.0, 0.0), samples=3)
    assert [p.elevation_m for p in profile.samples] == [7.0, 7.0, 7.0]
    assert profile.length_m == 0.0
    tile = type(
        "Tile", (), {"elev": np.arange(9.0).reshape(3, 3), "nodata": np.zeros((3, 3), bool)}
    )
    diagonal = profile_from_tile(tile, (0.0, 0.0), (2.0, 2.0))
    assert diagonal.max_elevation == pytest.approx(8.0)
    assert default_profile_line(5, 4) == ((0.0, 1.5), (4.0, 1.5))
