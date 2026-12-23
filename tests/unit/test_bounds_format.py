"""Bounds validation and bounds.txt formatting tests."""

import pytest

from heightpipe.core.models import Bounds


def test_format_bounds_txt_matches_reference_sample():
    bounds = Bounds(11.8034369, 57.7019627, 12.1464922, 57.7996757)
    assert bounds.format_bounds_txt() == (
        "minX: 11.8034369, minZ: 57.7019627, maxX: 12.1464922, maxZ: 57.7996757"
    )


def test_format_bounds_txt_is_single_line():
    text = Bounds(-10.5, -45.25, 10.5, 45.25).format_bounds_txt()
    assert "\n" not in text
    assert text.split(", ") == [
        "minX: -10.5",
        "minZ: -45.25",
        "maxX: 10.5",
        "maxZ: 45.25",
    ]


@pytest.mark.parametrize(
    ("kwargs", "fragment"),
    [
        (dict(min_x=5.0, min_z=0.0, max_x=4.0, max_z=1.0), "min_x"),
        (dict(min_x=0.0, min_z=5.0, max_x=1.0, max_z=4.0), "min_z"),
        (dict(min_x=-181.0, min_z=0.0, max_x=1.0, max_z=1.0), "longitude"),
        (dict(min_x=0.0, min_z=0.0, max_x=181.0, max_z=1.0), "longitude"),
        (dict(min_x=0.0, min_z=-91.0, max_x=1.0, max_z=1.0), "latitude"),
        (dict(min_x=0.0, min_z=0.0, max_x=1.0, max_z=91.0), "latitude"),
        (dict(min_x=float("nan"), min_z=0.0, max_x=1.0, max_z=1.0), "finite"),
        (dict(min_x=0.0, min_z=0.0, max_x=float("inf"), max_z=1.0), "finite"),
        (dict(min_x=1.0, min_z=0.0, max_x=1.0, max_z=1.0), "min_x"),
        (dict(min_x=0.0, min_z=1.0, max_x=1.0, max_z=1.0), "min_z"),
    ],
)
def test_bounds_reject_invalid_values(kwargs, fragment):
    with pytest.raises(ValueError, match=fragment):
        Bounds(**kwargs)


def test_bounds_as_dict_has_documented_keys():
    bounds = Bounds(1.0, 2.0, 3.0, 4.0)
    assert bounds.as_dict() == {"min_x": 1.0, "min_z": 2.0, "max_x": 3.0, "max_z": 4.0}
