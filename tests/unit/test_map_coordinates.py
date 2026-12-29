"""Unit tests for map click coordinate formatting and BTE Minecraft conversion."""

from __future__ import annotations

import math

import pytest

from heightpipe.gui import basemap, map_coordinates

KAUNAS_LAT = 54.930432718281715
KAUNAS_LON = 23.98875819654678
KAUNAS_MINECRAFT = (4609950.667868622, -5361554.179854786)

# Fixed reference vectors from BuildTheEarth/projection util/coord-pairs.
OFFICIAL_BTE_PAIRS = [
    (64.09210139661488, -152.77394238922625, -12773730.188904662, -9799226.02058184),
    (49.55843154291236, 22.810606562070433, 4411832.184222013, -4736410.598983684),
    (0.225492002438642, -76.57276340205209, -8454731.284659173, -1061719.209764685),
    (-5.811676100933937, 121.9359934762802, 15549961.61251288, -2631604.667114386),
    (-82.58586036177792, 105.66131638389618, -11092222.541567378, 9741799.760337679),
    (37.81667708660916, 101.28195093757472, 10708210.225186575, -5216872.706408132),
]


def _converter_raising(error: Exception):
    def _converter():
        raise error

    return _converter


def _converter_returning(value):
    def _converter():
        return lambda _lat, _lon: value

    return _converter


def test_geographic_text_matches_google_maps_decimal_format() -> None:
    coords = map_coordinates.MapCoordinates(lat=KAUNAS_LAT, lon=KAUNAS_LON)
    assert coords.geographic_text() == "54.930432718281715, 23.98875819654678"
    assert coords.geographic_preview() == "54.930433, 23.988758"


def test_geographic_text_keeps_signs_and_avoids_scientific_notation() -> None:
    assert (
        map_coordinates.MapCoordinates(lat=-34.6036844, lon=-58.3815591).geographic_text()
        == "-34.6036844, -58.3815591"
    )
    assert (
        map_coordinates.MapCoordinates(lat=0.0000123456789, lon=-0.00001).geographic_text()
        == "0.0000123456789, -0.00001"
    )


def test_minecraft_text_rounds_to_two_decimal_places() -> None:
    coords = map_coordinates.MapCoordinates(
        lat=KAUNAS_LAT,
        lon=KAUNAS_LON,
        minecraft_x=KAUNAS_MINECRAFT[0],
        minecraft_z=KAUNAS_MINECRAFT[1],
    )
    assert coords.has_minecraft
    assert coords.minecraft_text() == "4609950.67, -5361554.18"


def test_minecraft_text_normalizes_negative_zero_and_is_empty_when_unavailable() -> None:
    rounded = map_coordinates.MapCoordinates(0.0, 0.0, minecraft_x=-0.004, minecraft_z=0.004)
    assert rounded.minecraft_text() == "0.00, 0.00"
    assert map_coordinates.MapCoordinates(0.0, 0.0).minecraft_text() == ""


def test_kaunas_world_point_roundtrips_to_bte_minecraft_coordinates() -> None:
    pytest.importorskip("terrapyconvert")
    world = basemap.lonlat_to_world(KAUNAS_LON, KAUNAS_LAT)
    coords = map_coordinates.coordinates_for_world(*world)
    assert coords is not None
    assert coords.lat == pytest.approx(KAUNAS_LAT, abs=1e-12)
    assert coords.lon == pytest.approx(KAUNAS_LON, abs=1e-12)
    assert coords.minecraft_x == pytest.approx(KAUNAS_MINECRAFT[0], abs=1e-5)
    assert coords.minecraft_z == pytest.approx(KAUNAS_MINECRAFT[1], abs=1e-5)
    assert coords.minecraft_text() == "4609950.67, -5361554.18"


@pytest.mark.parametrize(("lat", "lon", "x", "z"), OFFICIAL_BTE_PAIRS)
def test_coordinates_for_world_matches_official_bte_reference_vectors(
    lat: float, lon: float, x: float, z: float
) -> None:
    pytest.importorskip("terrapyconvert")
    world = basemap.lonlat_to_world(lon, lat)
    coords = map_coordinates.coordinates_for_world(*world)
    assert coords is not None
    assert coords.minecraft_x == pytest.approx(x, abs=1e-5)
    assert coords.minecraft_z == pytest.approx(z, abs=1e-5)
    assert coords.minecraft_error == ""


@pytest.mark.parametrize(
    ("world_x", "world_y"),
    [
        (-0.0001, 0.5),
        (1.0001, 0.5),
        (0.5, -0.0001),
        (0.5, 1.0001),
        (math.nan, 0.5),
        (0.5, math.inf),
    ],
)
def test_coordinates_for_world_rejects_points_outside_the_map(world_x: float, world_y: float):
    assert map_coordinates.coordinates_for_world(world_x, world_y) is None


@pytest.mark.parametrize(("world_x", "world_y"), [(0.0, 0.5), (1.0, 0.5), (0.5, 0.0), (0.5, 1.0)])
def test_coordinates_for_world_accepts_world_edges(world_x: float, world_y: float) -> None:
    coords = map_coordinates.coordinates_for_world(world_x, world_y)
    assert coords is not None
    assert coords.geographic_text()


def test_missing_terrapyconvert_keeps_geographic_copy_and_explains_minecraft(monkeypatch) -> None:
    monkeypatch.setattr(
        map_coordinates,
        "_converter",
        _converter_raising(ImportError("No module named 'terrapyconvert'")),
    )
    coords = map_coordinates.coordinates_for_world(0.5, 0.5)
    assert coords is not None
    assert coords.geographic_text() == "0.0, 0.0"
    assert not coords.has_minecraft
    assert coords.minecraft_error == map_coordinates.MINECRAFT_UNAVAILABLE
    assert coords.minecraft_text() == ""


def test_bte_conversion_failure_and_non_finite_output_are_reported(monkeypatch) -> None:
    monkeypatch.setattr(map_coordinates, "_converter", _converter_raising(ValueError("bad input")))
    failed = map_coordinates.coordinates_for_world(0.5, 0.5)
    assert failed is not None and failed.minecraft_error == map_coordinates.MINECRAFT_FAILED

    monkeypatch.setattr(map_coordinates, "_converter", _converter_returning((math.nan, 123.0)))
    non_finite = map_coordinates.coordinates_for_world(0.5, 0.5)
    assert non_finite is not None and non_finite.minecraft_error == map_coordinates.MINECRAFT_FAILED
    assert not non_finite.has_minecraft
