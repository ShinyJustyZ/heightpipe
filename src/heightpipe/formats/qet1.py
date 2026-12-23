"""Self-contained QET1 tile codec: int16 delta grid + zstd, optional NoData bitmask."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from heightpipe.config.defaults import (
    QET1_MAX_ABS,
    QET1_NODATA_SENTINEL,
    ZSTD_LEVEL_MAX,
    ZSTD_LEVEL_MIN,
)
from heightpipe.config.settings import Settings
from heightpipe.core.errors import FormatError, FormatUnavailableError, TileOverflowError
from heightpipe.util.atomic import atomic_write_bytes

MAGIC = b"QET1"
VERSION = 1
FLAG_NODATA = 0x01
VALID_FLAGS = FLAG_NODATA
_INSTALL_HINT = "install QET1 support with `uv pip install -e \".[qet1]\"` (needs zstandard)"


@dataclass(frozen=True)
class Qet1Header:
    """Parsed QET1 header."""

    version: int
    flags: int
    resolution: int
    scale: int
    offset: int
    has_nodata: bool
    nodata_count: int


def _get_zstd():
    try:
        import zstandard
    except ImportError as exc:
        raise FormatUnavailableError(f"QET1 requires zstandard: {_INSTALL_HINT}") from exc
    return zstandard


def _check_settings(scale: int, zstd_level: int) -> None:
    if not isinstance(scale, int) or isinstance(scale, bool) or not 1 <= scale <= 65535:
        raise ValueError(f"QET1 scale must be an integer in 1..65535, got {scale!r}")
    if (
        not isinstance(zstd_level, int)
        or isinstance(zstd_level, bool)
        or not ZSTD_LEVEL_MIN <= zstd_level <= ZSTD_LEVEL_MAX
    ):
        raise ValueError(
            f"zstd_level must be in {ZSTD_LEVEL_MIN}..{ZSTD_LEVEL_MAX}, got {zstd_level!r}"
        )


def parse_header_bytes(data: bytes, source: Path | str) -> Qet1Header:
    """Validate and parse the 10-byte header plus optional NoData section."""
    if len(data) < 10:
        raise FormatError(f"QET1 file too short ({len(data)} bytes): {source}")
    magic, version, flags, resolution, scale = struct.unpack("<4sBBHH", data[:10])
    if magic != MAGIC:
        raise FormatError(f"invalid QET1 magic {magic!r} in {source}")
    if version != VERSION:
        raise FormatError(f"unsupported QET1 version {version} in {source}")
    if flags & ~VALID_FLAGS:
        raise FormatError(f"unsupported QET1 flags 0x{flags:02x} in {source}")
    if resolution < 1:
        raise FormatError(f"invalid QET1 resolution {resolution} in {source}")
    if scale == 0:
        raise FormatError(f"QET1 scale is zero in {source}")
    offset = 10
    has_nodata = bool(flags & FLAG_NODATA)
    count = 0
    if has_nodata:
        if len(data) < offset + 4:
            raise FormatError(f"truncated QET1 NoData count in {source}")
        count = struct.unpack("<I", data[offset : offset + 4])[0]
        offset += 4
        mask_size = (resolution * resolution + 7) // 8
        if len(data) < offset + mask_size:
            raise FormatError(f"truncated QET1 NoData mask in {source}")
        offset += mask_size
    if len(data) <= offset:
        raise FormatError(f"QET1 file has no compressed payload: {source}")
    return Qet1Header(version, flags, resolution, scale, offset, has_nodata, count)


def read_header(path: Path | str) -> Qet1Header:
    """Read and validate a QET1 header from disk."""
    source = Path(path)
    try:
        data = source.read_bytes()
    except OSError as exc:
        raise FormatError(f"cannot read QET1 file {source}: {exc}") from exc
    return parse_header_bytes(data, source)


class Qet1Format:
    """QET1 tile codec (version 1, uint16 resolution/scale, zstd int16 delta grid)."""

    name = "qet1"
    ext = ".qet1"

    def encode(
        self, elev: np.ndarray, nodata: np.ndarray, path: Path | str, settings: Settings
    ) -> None:
        zstd = _get_zstd()
        scale = settings.qet1_scale
        _check_settings(scale, settings.zstd_level)
        arr = np.asarray(elev, dtype=np.float64)
        if arr.ndim != 2 or arr.shape[0] != arr.shape[1]:
            raise ValueError(f"QET1 expects a square 2D array, got shape {arr.shape}")
        resolution = arr.shape[0]
        if resolution != settings.resolution:
            raise ValueError(
                f"tile shape {resolution} does not match settings.resolution {settings.resolution}"
            )
        if resolution > 65535:
            raise ValueError(f"QET1 resolution must be <= 65535, got {resolution}")
        if nodata.shape != arr.shape:
            raise ValueError(f"nodata shape {nodata.shape} does not match elevation {arr.shape}")
        nd = np.asarray(nodata, dtype=bool) | ~np.isfinite(arr)
        valid = ~nd
        q = np.full(arr.shape, QET1_NODATA_SENTINEL, dtype=np.int16)
        if np.any(valid):
            scaled = arr[valid] * float(scale)
            quant = np.floor(scaled)
            bad = ~np.isfinite(quant) | (np.abs(quant) > QET1_MAX_ABS)
            if np.any(bad):
                low = float(np.nanmin(arr[valid]))
                high = float(np.nanmax(arr[valid]))
                raise TileOverflowError(
                    f"QET1 overflow in {path}: elevation {low:.3f}..{high:.3f} m at scale "
                    f"{scale} exceeds +/-{QET1_MAX_ABS / scale:.3f} m; use a lower --scale"
                )
            q[valid] = quant.astype(np.int16)
        deltas = np.empty_like(q)
        deltas[:, 0] = q[:, 0]
        diffs = q[:, 1:].astype(np.int32) - q[:, :-1].astype(np.int32)
        deltas[:, 1:] = diffs.astype(np.int16)
        flags = 0
        header = b""
        if np.any(nd):
            flags = FLAG_NODATA
            flat = nd.reshape(-1).astype(np.uint8)
            # numpy's default (big-endian) bit order matches the reference Python codec
            # and the production tiles in test_run/ (verified by cross-check tests).
            mask_bytes = np.packbits(flat).tobytes()
            header = struct.pack("<I", int(nd.sum())) + mask_bytes
        header = struct.pack("<4sBBHH", MAGIC, VERSION, flags, resolution, scale) + header
        payload = zstd.ZstdCompressor(level=settings.zstd_level).compress(deltas.tobytes())
        atomic_write_bytes(path, header + payload)

    def decode(self, path: Path | str) -> tuple[np.ndarray, np.ndarray]:
        zstd = _get_zstd()
        source = Path(path)
        try:
            data = source.read_bytes()
        except OSError as exc:
            raise FormatError(f"cannot read QET1 file {source}: {exc}") from exc
        header = parse_header_bytes(data, source)
        res = header.resolution
        mask = np.zeros(res * res, dtype=bool)
        if header.has_nodata:
            mask_size = (res * res + 7) // 8
            mask = np.unpackbits(
                np.frombuffer(data[14 : 14 + mask_size], dtype=np.uint8), count=res * res
            ).astype(bool)
            if int(mask.sum()) != header.nodata_count:
                raise FormatError(
                    f"QET1 NoData count mismatch in {source}: header {header.nodata_count}, "
                    f"mask {int(mask.sum())}"
                )
        raw_size = res * res * 2
        try:
            raw = zstd.ZstdDecompressor().decompress(
                data[header.offset :], max_output_size=raw_size
            )
        except zstd.ZstdError as exc:
            raise FormatError(f"zstd decompression failed for {source}: {exc}") from exc
        if len(raw) != raw_size:
            raise FormatError(
                f"QET1 decompressed size mismatch in {source}: {len(raw)} != {raw_size}"
            )
        deltas = np.frombuffer(raw, dtype="<i2").reshape((res, res))
        quant = np.cumsum(deltas.astype(np.int32), axis=1).astype(np.int16)
        elev = quant.astype(np.float64) / float(header.scale)
        mask2d = mask.reshape((res, res))
        if np.any(mask2d):
            elev = elev.copy()
            elev[mask2d] = np.nan
        return elev, mask2d

    def validate(self, path: Path | str, settings: Settings | None = None) -> bool:
        try:
            header = read_header(path)
            if settings is not None:
                if header.resolution != settings.resolution:
                    return False
                if header.scale != settings.qet1_scale:
                    return False
            self.decode(path)
            return True
        except (FormatError, OSError, ValueError):
            return False
