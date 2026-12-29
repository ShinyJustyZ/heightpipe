"""Tests for atomic writes, JSON IO helpers and humanized formatting."""

import json
import os

import pytest

from heightpipe.core.errors import HeightPipeError
from heightpipe.util import atomic
from heightpipe.util.atomic import atomic_write_bytes, atomic_write_text
from heightpipe.util.humanize import format_bytes, format_duration, format_eta
from heightpipe.util.jsonio import read_json, write_json_atomic


def test_atomic_write_bytes_creates_parents_and_leaves_no_temp_files(tmp_path):
    target = tmp_path / "nested" / "dir" / "tile.bin"
    result = atomic_write_bytes(target, b"\x00\x01\x02")
    assert result == target
    assert target.read_bytes() == b"\x00\x01\x02"
    assert [p.name for p in target.parent.iterdir()] == ["tile.bin"]


def test_atomic_write_text_overwrites_existing_file(tmp_path):
    target = tmp_path / "bounds.txt"
    atomic_write_text(target, "old\n")
    atomic_write_text(target, "new\n")
    assert target.read_text(encoding="utf-8") == "new\n"
    assert [p.name for p in tmp_path.iterdir()] == ["bounds.txt"]


def test_atomic_write_keeps_old_file_and_cleans_temp_on_replace_failure(tmp_path, monkeypatch):
    target = tmp_path / "keep.txt"
    atomic_write_text(target, "original")

    def boom(_src, _dst):
        raise OSError("replace failed")

    monkeypatch.setattr(atomic.os, "replace", boom)
    with pytest.raises(OSError, match="replace failed"):
        atomic_write_text(target, "replacement")
    assert target.read_text(encoding="utf-8") == "original"
    assert [p.name for p in tmp_path.iterdir()] == ["keep.txt"]


def test_read_json_tolerates_utf8_bom(tmp_path):
    path = tmp_path / "bom.json"
    path.write_bytes(b"\xef\xbb\xbf" + b'{"a": 1}')
    assert read_json(path) == {"a": 1}


def test_read_json_reports_invalid_json_with_path(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(HeightPipeError, match="bad.json"):
        read_json(path)


def test_read_json_rejects_empty_file(tmp_path):
    path = tmp_path / "empty.json"
    path.write_text("   ", encoding="utf-8")
    with pytest.raises(HeightPipeError, match="empty"):
        read_json(path)


def test_read_json_missing_file_raises(tmp_path):
    with pytest.raises(HeightPipeError, match="cannot read"):
        read_json(tmp_path / "missing.json")


def test_write_json_atomic_pretty_utf8_and_roundtrip(tmp_path):
    path = tmp_path / "data.json"
    write_json_atomic(path, {"name": "Kupío", "values": [1, 2, 3]})
    text = path.read_text(encoding="utf-8")
    assert "Kupío" in text
    assert "\n  " in text
    assert text.endswith("\n")
    assert json.loads(text) == {"name": "Kupío", "values": [1, 2, 3]}
    assert [p.name for p in tmp_path.iterdir()] == ["data.json"]


def test_write_json_atomic_rejects_unserializable(tmp_path):
    with pytest.raises(HeightPipeError, match="cannot serialize"):
        write_json_atomic(tmp_path / "x.json", {"bad": object()})


def test_format_bytes_units():
    assert format_bytes(0) == "0 B"
    assert format_bytes(1023) == "1023 B"
    assert format_bytes(1024) == "1.00 KB"
    assert format_bytes(1536 * 1024) == "1.50 MB"
    assert format_bytes(-2048) == "-2.00 KB"


def test_format_duration_ranges():
    assert format_duration(0.25) == "0.25s"
    assert format_duration(12.34) == "12.3s"
    assert format_duration(64) == "1m 04s"
    assert format_duration(3723) == "1h 02m 03s"
    assert format_duration(-5) == "0.00s"


def test_format_eta():
    assert format_eta(0, 100, 10.0) == "--"
    assert format_eta(10, 0, 10.0) == "--"
    assert format_eta(50, 100, 10.0) == "10.0s"
    assert format_eta(100, 100, 10.0) == "0s"
    assert format_eta(10, 100, 1.0) == "9.0s"
    assert format_eta(1, 91, 1.0) == "1m 30s"


def test_atomic_nondurable_write_skips_fsync(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(os, "fsync", lambda fd: calls.append(fd))
    target = tmp_path / "tile.bin"
    atomic_write_bytes(target, b"tile", durable=False)
    assert calls == [] and target.read_bytes() == b"tile"
    atomic_write_text(target, "durable text")
    assert len(calls) == 1 and target.read_text(encoding="utf-8") == "durable text"
