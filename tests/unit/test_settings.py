"""Tests for Settings defaults, validation and JSON load/save."""

import pytest

from heightpipe.config import settings as settings_module
from heightpipe.config.settings import Settings, load, qet1_available, save
from heightpipe.core.errors import ConfigError


def test_settings_defaults_match_plan():
    s = Settings()
    assert s.output_format == "png"
    assert s.show_advanced_qet1 is False
    assert s.qet1_scale == 4
    assert s.zstd_level == 3
    assert s.resampling == "near"
    assert s.workers is None
    assert s.resolution == 256
    assert s.verify_mode == "full"
    assert s.basemap_enabled is True
    assert s.basemap_opacity == 0.65
    assert s.tile_opacity == 0.75
    assert s.basemap_tile_url == "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
    assert s.basemap_attribution == "© OpenStreetMap contributors"
    assert s.basemap_attribution_url == "https://www.openstreetmap.org/copyright"
    assert s.basemap_issue_url == "https://www.openstreetmap.org/fixthemap"


@pytest.mark.parametrize("mode", ["full", "fast", "skip"])
def test_settings_verify_mode_and_basemap_roundtrip(tmp_path, mode):
    path = tmp_path / "settings.json"
    original = Settings(
        verify_mode=mode,
        basemap_enabled=False,
        basemap_opacity=0.4,
        tile_opacity=0.35,
        basemap_tile_url="https://tiles.example.org/{z}/{x}/{y}.png",
        basemap_attribution="© Example Maps",
        basemap_attribution_url="https://example.org/copyright",
        basemap_issue_url="",
    )
    save(path, original)
    loaded = load(path)
    assert loaded.verify_mode == mode
    assert loaded.basemap_enabled is False
    assert loaded.basemap_opacity == 0.4
    assert loaded.tile_opacity == 0.35
    assert loaded.basemap_tile_url == "https://tiles.example.org/{z}/{x}/{y}.png"
    assert loaded.basemap_attribution == "© Example Maps"
    assert loaded.basemap_attribution_url == "https://example.org/copyright"
    assert loaded.basemap_issue_url == ""
    assert loaded.to_dict()["verify_mode"] == mode


def test_settings_roundtrip_in_temp_dir(tmp_path):
    path = tmp_path / "settings.json"
    original = Settings(
        output_format="qet1",
        show_advanced_qet1=True,
        qet1_scale=10,
        zstd_level=9,
        resampling="bilinear",
        workers=4,
        resolution=256,
    )
    returned = save(path, original)
    assert returned == path
    assert load(path) == original


def test_effective_output_format_hides_qet1_until_opted_in():
    assert Settings(output_format="qet1").effective_output_format() == "png"
    assert (
        Settings(output_format="qet1", show_advanced_qet1=False).effective_output_format(
            available=True
        )
        == "png"
    )
    assert (
        Settings(output_format="qet1", show_advanced_qet1=True).effective_output_format(
            available=True
        )
        == "qet1"
    )
    assert (
        Settings(output_format="qet1", show_advanced_qet1=True).effective_output_format(
            available=False
        )
        == "png"
    )
    assert Settings(output_format="png", show_advanced_qet1=True).effective_output_format() == "png"


def test_load_missing_file_returns_defaults(tmp_path):
    assert load(tmp_path / "nope.json") == Settings()


def test_settings_lidar_config_roundtrip_and_validation(tmp_path):
    config = {
        "engine": "pdal-csf",
        "selection_text": "2",
        "scene": "FLAT",
        "cloth_resolution": 0.4,
        "class_threshold": 0.25,
        "grid_step": 0.5,
        "cell_stat": "avg",
        "empty_fill": "nearest",
    }
    settings = Settings(lidar_config=config)
    path = tmp_path / "settings.json"
    save(path, settings)
    loaded = load(path)
    assert loaded == settings and loaded.lidar_config == config
    with pytest.raises(ConfigError, match="lidar_config"):
        Settings(lidar_config=["not", "an", "object"])


def test_load_unknown_keys_ignored_and_missing_keys_defaulted(tmp_path, caplog):
    path = tmp_path / "settings.json"
    path.write_text('{"output_format": "qet1", "future_option": 1}', encoding="utf-8")
    loaded = load(path)
    assert loaded.output_format == "qet1"
    assert loaded.show_advanced_qet1 is False
    assert loaded.effective_output_format() == "png"
    assert loaded.qet1_scale == 4
    assert "future_option" in caplog.text


def test_load_bom_json(tmp_path):
    path = tmp_path / "settings.json"
    path.write_bytes(b'\xef\xbb\xbf{"workers": 2}')
    assert load(path).workers == 2


def test_load_invalid_json_raises_config_error(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ConfigError, match="cannot load settings"):
        load(path)


def test_load_non_object_raises_config_error(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(ConfigError, match="JSON object"):
        load(path)


def test_load_invalid_value_raises_config_error(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"output_format": "webp"}', encoding="utf-8")
    with pytest.raises(ConfigError, match="output_format"):
        load(path)


@pytest.mark.parametrize(
    ("kwargs", "fragment"),
    [
        (dict(output_format="jpg"), "output_format"),
        (dict(show_advanced_qet1="yes"), "show_advanced_qet1"),
        (dict(show_advanced_qet1=None), "show_advanced_qet1"),
        (dict(qet1_scale=0), "qet1_scale"),
        (dict(qet1_scale=True), "qet1_scale"),
        (dict(zstd_level=0), "zstd_level"),
        (dict(zstd_level=23), "zstd_level"),
        (dict(resampling="magic"), "resampling"),
        (dict(workers=0), "workers"),
        (dict(resolution=0), "resolution"),
        (dict(resolution=256.0), "resolution"),
        (dict(verify_mode="quick"), "verify_mode"),
        (dict(verify_mode=None), "verify_mode"),
        (dict(verify_detail="everything"), "verify_detail"),
        (dict(verify_detail=None), "verify_detail"),
        (dict(basemap_enabled="yes"), "basemap_enabled"),
        (dict(basemap_opacity=-0.1), "basemap_opacity"),
        (dict(basemap_opacity=1.1), "basemap_opacity"),
        (dict(basemap_opacity=True), "basemap_opacity"),
        (dict(basemap_opacity="high"), "basemap_opacity"),
        (dict(tile_opacity=-0.1), "tile_opacity"),
        (dict(tile_opacity=1.1), "tile_opacity"),
        (dict(tile_opacity=False), "tile_opacity"),
        (dict(basemap_tile_url="https://tile.example.org/{z}/{x}.png"), "basemap_tile_url"),
        (dict(basemap_tile_url="ftp://tile.example.org/{z}/{x}/{y}.png"), "basemap_tile_url"),
        (dict(basemap_tile_url=None), "basemap_tile_url"),
        (dict(basemap_attribution="   "), "basemap_attribution"),
        (dict(basemap_attribution=123), "basemap_attribution"),
        (dict(basemap_attribution_url="javascript:alert(1)"), "basemap_attribution_url"),
        (dict(basemap_attribution_url=5), "basemap_attribution_url"),
        (dict(basemap_issue_url="not a url"), "basemap_issue_url"),
    ],
)
def test_settings_reject_invalid_values(kwargs, fragment):
    with pytest.raises(ConfigError, match=fragment):
        Settings(**kwargs)


def test_default_path_uses_config_dir_env(tmp_path, monkeypatch):
    monkeypatch.setenv(settings_module.CONFIG_DIR_ENV, str(tmp_path))
    assert settings_module.default_settings_path() == tmp_path / "settings.json"
    save(None, Settings(workers=3))
    assert (tmp_path / "settings.json").is_file()
    assert load().workers == 3


def test_save_validates_before_writing(tmp_path):
    path = tmp_path / "settings.json"
    bad = Settings()
    bad.output_format = "bmp"
    with pytest.raises(ConfigError):
        save(path, bad)
    assert not path.exists()


def test_qet1_available_reflects_zstandard_import(monkeypatch):
    import sys

    assert qet1_available() is True
    monkeypatch.setitem(sys.modules, "zstandard", None)
    assert qet1_available() is False
