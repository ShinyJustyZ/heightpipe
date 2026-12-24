"""bounds.txt writer/parser tests including a Terra++ / TerraPlusMinus sample text."""

import pytest

from heightpipe.core.errors import HeightPipeError
from heightpipe.core.models import Bounds
from heightpipe.pipeline.bounds_out import (
    bounds_match,
    parse_bounds_txt,
    write_bounds,
)

SAMPLE = "minX: 11.8034369, minZ: 57.7019627, maxX: 12.1464922, maxZ: 57.7996757"


def test_write_bounds_single_line_and_parse_roundtrip(tmp_path):
    bounds = Bounds(11.8034369, 57.7019627, 12.1464922, 57.7996757)
    path = write_bounds(tmp_path / "DS", bounds)
    text = path.read_text(encoding="utf-8")
    assert text == SAMPLE
    assert "\n" not in text
    parsed = parse_bounds_txt(path)
    assert parsed == bounds and bounds_match(parsed, bounds)


def test_parse_bounds_accepts_bom_newlines_and_matches_reference_text(tmp_path):
    path = tmp_path / "b.txt"
    path.write_text(SAMPLE + "\r\n", encoding="utf-8-sig")
    parsed = parse_bounds_txt(path)
    assert (parsed.min_x, parsed.min_z, parsed.max_x, parsed.max_z) == pytest.approx(
        (11.8034369, 57.7019627, 12.1464922, 57.7996757)
    )
    with pytest.raises(HeightPipeError, match="cannot read bounds file"):
        parse_bounds_txt(tmp_path / "missing.txt")
    bad = tmp_path / "bad.txt"
    bad.write_text("minX: 1, minZ: 2, maxX: 3", encoding="utf-8")
    with pytest.raises(HeightPipeError, match="missing bounds key"):
        parse_bounds_txt(bad)
    bad.write_text("minX: abc, minZ: 2, maxX: 3, maxZ: 4", encoding="utf-8")
    with pytest.raises(HeightPipeError, match="invalid number"):
        parse_bounds_txt(bad)
    bad.write_text("minX: 5, minZ: 2, maxX: 3, maxZ: 4", encoding="utf-8")
    with pytest.raises(HeightPipeError, match="invalid bounds"):
        parse_bounds_txt(bad)
