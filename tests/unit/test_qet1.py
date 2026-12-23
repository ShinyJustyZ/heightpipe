"""QET1 codec tests: round-trip, NoData mask, overflow, validation, reference cross-check."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from heightpipe.config.settings import Settings
from heightpipe.core.errors import FormatError, TileOverflowError
from heightpipe.formats.qet1 import Qet1Format, read_header

ZSTD_MISSING = importlib.util.find_spec("zstandard") is None
pytestmark = pytest.mark.skipif(ZSTD_MISSING, reason="zstandard not installed")
REF_CODEC = Path(__file__).resolve().parents[3] / "proprietary" / "qet1_processor" / "qet1_codec.py"


def _settings(**kwargs) -> Settings:
    return Settings(**kwargs)


def test_qet1_roundtrip_scale4_with_nodata(tmp_path):
    elev = np.arange(256 * 256, dtype=np.float64).reshape(256, 256) / 8.0 - 1000.0
    nodata = np.zeros(elev.shape, dtype=bool)
    nodata[0, 0] = True
    nodata[10:20, 30:40] = True
    fmt = Qet1Format()
    fmt.encode(elev, nodata, tmp_path / "t.qet1", _settings(qet1_scale=4))
    decoded, mask = fmt.decode(tmp_path / "t.qet1")
    assert np.array_equal(mask, nodata)
    valid = ~nodata
    assert np.isnan(decoded[nodata]).all()
    assert np.max(np.abs(decoded[valid] - elev[valid])) <= 1.0 / 4


def test_qet1_no_nodata_omits_mask(tmp_path):
    elev = np.full((256, 256), -50.25)
    fmt = Qet1Format()
    fmt.encode(elev, np.zeros(elev.shape, bool), tmp_path / "t.qet1", _settings())
    header = read_header(tmp_path / "t.qet1")
    assert header.has_nodata is False and header.offset == 10 and header.nodata_count == 0
    decoded, mask = fmt.decode(tmp_path / "t.qet1")
    assert not mask.any() and np.allclose(decoded, -50.25)


def test_qet1_overflow_reports_range_and_skips(tmp_path):
    elev = np.full((256, 256), 9000.0)
    with pytest.raises(TileOverflowError, match="elevation 9000.000"):
        Qet1Format().encode(elev, np.zeros(elev.shape, bool), tmp_path / "t.qet1", _settings())
    assert not (tmp_path / "t.qet1").exists()


def test_qet1_validate_checks_scale_and_corruption(tmp_path):
    elev = np.ones((256, 256)) * 5.0
    path = tmp_path / "t.qet1"
    Qet1Format().encode(elev, np.zeros(elev.shape, bool), path, _settings(qet1_scale=4))
    fmt = Qet1Format()
    assert fmt.validate(path)
    assert fmt.validate(path, _settings(qet1_scale=4))
    assert not fmt.validate(path, _settings(qet1_scale=2))
    path.write_bytes(path.read_bytes()[:20])
    assert not fmt.validate(path)
    with pytest.raises(FormatError):
        fmt.decode(path)


@pytest.mark.skipif(not REF_CODEC.is_file(), reason="reference qet1_codec.py not present")
def test_qet1_matches_reference_codec(tmp_path):
    import importlib.util as iu

    spec = iu.spec_from_file_location("ref_qet1_codec", REF_CODEC)
    ref = iu.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(ref)

    rng = np.random.default_rng(7)
    elev = rng.uniform(-200.0, 900.0, size=(256, 256))
    nodata = rng.random((256, 256)) < 0.1
    path = tmp_path / "ref.qet1"
    Qet1Format().encode(elev, nodata, path, _settings(qet1_scale=4))
    dec, has_nd, count, mask, res, scale = ref.decode_qet1_full(path, expected_scale=4)
    assert has_nd and count == int(nodata.sum()) and res == 256 and scale == 4
    assert np.array_equal(mask.reshape(256, 256), nodata)
    valid = ~nodata
    assert np.max(np.abs(dec[valid] - np.floor(elev[valid] * 4) / 4)) == 0
