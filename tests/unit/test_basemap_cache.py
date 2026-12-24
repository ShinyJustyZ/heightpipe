"""Pure basemap cache-policy tests (header parsing, metadata, legacy mtime expiry)."""

from __future__ import annotations

import os
import time
from email.utils import formatdate

import pytest

from heightpipe.config import defaults
from heightpipe.gui import basemap_cache


def test_parse_cache_control_handles_case_quotes_and_bare_directives():
    parsed = basemap_cache.parse_cache_control(
        'public, Max-Age="120", must-revalidate, no-transform'
    )
    assert parsed["public"] == ""
    assert parsed["max-age"] == "120"
    assert "must-revalidate" in parsed and "no-transform" in parsed
    assert basemap_cache.parse_cache_control(None) == {}


def test_freshness_uses_max_age_before_expires_and_defaults_to_seven_days():
    now = 1_700_000_000.0
    fresh = basemap_cache.freshness_from_headers(
        {
            "Cache-Control": "max-age=120",
            "Expires": formatdate(now - 3600, usegmt=True),
            "ETag": '"abc"',
            "Last-Modified": "Wed, 21 Oct 2015 07:28:00 GMT",
        },
        now=now,
    )
    assert fresh.store_disk is True
    assert fresh.meta.expires_at == now + 120
    assert fresh.meta.etag == '"abc"'
    assert fresh.meta.last_modified == "Wed, 21 Oct 2015 07:28:00 GMT"

    defaulted = basemap_cache.freshness_from_headers({}, now=now)
    assert defaulted.meta.expires_at == now + defaults.BASEMAP_DEFAULT_TTL_SECONDS
    assert defaults.BASEMAP_DEFAULT_TTL_SECONDS == 7 * 24 * 60 * 60


def test_freshness_uses_expires_when_max_age_absent_and_subtracts_age():
    now = 1_700_000_000.0
    expires_at = now + 600
    fresh = basemap_cache.freshness_from_headers(
        {"Expires": formatdate(expires_at, usegmt=True), "Age": "100"}, now=now
    )
    assert fresh.meta.expires_at == pytest.approx(expires_at - 100)


def test_no_cache_and_no_store_and_max_age_zero():
    now = 1_700_000_000.0
    no_cache = basemap_cache.freshness_from_headers(
        {"Cache-Control": "no-cache, max-age=999"}, now=now
    )
    assert no_cache.meta.expires_at == now
    assert no_cache.meta.is_fresh(now + 1) is False

    no_store = basemap_cache.freshness_from_headers(
        {"Cache-Control": "no-store", "ETag": '"x"'}, now=now
    )
    assert no_store.store_disk is False
    assert no_store.meta.etag == "" and no_store.meta.expires_at == now

    zero = basemap_cache.freshness_from_headers({"Cache-Control": "max-age=0"}, now=now)
    assert zero.meta.is_fresh(now) is False


def test_invalid_max_age_falls_back_to_expires_or_default():
    now = 1_700_000_000.0
    fallback = basemap_cache.freshness_from_headers(
        {"Cache-Control": "max-age=abc", "Expires": formatdate(now + 50, usegmt=True)}, now=now
    )
    assert fallback.meta.expires_at == pytest.approx(now + 50)
    default = basemap_cache.freshness_from_headers(
        {"Cache-Control": "max-age=-5", "Expires": "not a date"}, now=now
    )
    assert default.meta.expires_at == now + defaults.BASEMAP_DEFAULT_TTL_SECONDS


def test_merge_not_modified_keeps_validators_and_updates_expiry():
    now = 1_700_000_000.0
    previous = basemap_cache.TileMeta(expires_at=now - 10, fetched_at=now - 100, etag='"old"')
    merged = basemap_cache.merge_not_modified_meta(
        previous,
        {"Cache-Control": "max-age=300", "Last-Modified": "Mon, 01 Jan 2024 00:00:00 GMT"},
        now=now,
    )
    assert merged.meta.etag == '"old"'
    assert merged.meta.last_modified == "Mon, 01 Jan 2024 00:00:00 GMT"
    assert merged.meta.expires_at == now + 300


def test_meta_roundtrip_corrupt_returns_none(tmp_path):
    meta = basemap_cache.TileMeta(
        expires_at=123.5, fetched_at=100.0, etag='"e"', last_modified="lm"
    )
    path = tmp_path / "tile.json"
    basemap_cache.save_tile_meta(path, meta)
    assert basemap_cache.load_tile_meta(path) == meta
    assert basemap_cache.load_tile_meta(tmp_path / "missing.json") is None
    (tmp_path / "bad.json").write_text("{broken", encoding="utf-8")
    assert basemap_cache.load_tile_meta(tmp_path / "bad.json") is None


def test_legacy_tile_without_metadata_expires_after_seven_days(tmp_path):
    now = time.time()
    tile = tmp_path / "3" / "5" / "7.png"
    tile.parent.mkdir(parents=True)
    tile.write_bytes(b"x")
    old_mtime = now - 8 * 24 * 3600
    os.utime(tile, (old_mtime, old_mtime))
    legacy = basemap_cache.meta_for_tile(tile, tmp_path / "missing.json")
    assert legacy is not None and legacy.etag == "" and legacy.last_modified == ""
    assert legacy.is_fresh(now) is False

    recent_mtime = now - 1 * 24 * 3600
    os.utime(tile, (recent_mtime, recent_mtime))
    recent = basemap_cache.meta_for_tile(tile, tmp_path / "missing.json")
    assert recent is not None and recent.is_fresh(now) is True
    assert recent.expires_at == pytest.approx(recent_mtime + 7 * 24 * 3600)


def test_meta_file_takes_precedence_over_legacy_mtime(tmp_path):
    tile = tmp_path / "t.png"
    tile.write_bytes(b"x")
    meta = basemap_cache.TileMeta(expires_at=time.time() + 1000, fetched_at=time.time(), etag='"m"')
    meta_path = tile.with_suffix(".json")
    basemap_cache.save_tile_meta(meta_path, meta)
    assert basemap_cache.meta_for_tile(tile, meta_path) == meta
