"""Terrarium PNG codec tests: round-trip precision, NoData, negative and overflow."""

import numpy as np
import pytest

from heightpipe.config.settings import Settings
from heightpipe.core.errors import FormatError, TileOverflowError
from heightpipe.formats.terrarium import TerrariumFormat


def test_terrarium_roundtrip_within_256th_metre(tmp_path):
    rng = np.random.default_rng(42)
    elev = rng.uniform(-500.0, 4000.0, size=(32, 32)).astype(np.float64)
    TerrariumFormat().encode(elev, np.zeros((32, 32), bool), tmp_path / "t.png", Settings())
    decoded, mask = TerrariumFormat().decode(tmp_path / "t.png")
    assert not mask.any()
    assert np.max(np.abs(decoded - elev)) <= 1.0 / 256.0


def test_terrarium_roundtrip_supports_negative_and_nodata(tmp_path):
    elev = np.array([[-100.25, -0.5], [12.75, 0.0]], dtype=np.float64)
    nodata = np.array([[False, True], [False, False]])
    fmt = TerrariumFormat()
    fmt.encode(elev, nodata, tmp_path / "t.png", Settings())
    decoded, mask = fmt.decode(tmp_path / "t.png")
    assert np.array_equal(mask, nodata)
    assert np.isnan(decoded[0, 1])
    valid = ~nodata
    assert np.max(np.abs(decoded[valid] - elev[valid])) <= 1.0 / 256.0


def test_terrarium_rejects_out_of_range_elevation(tmp_path):
    elev = np.array([[40000.0]], dtype=np.float64)
    with pytest.raises(TileOverflowError, match="elevation range"):
        TerrariumFormat().encode(elev, np.zeros_like(elev, bool), tmp_path / "t.png", Settings())


def test_terrarium_validate_and_decode_reject_corrupt(tmp_path):
    fmt = TerrariumFormat()
    fmt.encode(np.ones((256, 256)), np.zeros((256, 256), bool), tmp_path / "ok.png", Settings())
    assert fmt.validate(tmp_path / "ok.png")
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not a png")
    assert not fmt.validate(bad)
    with pytest.raises(FormatError):
        fmt.decode(bad)
