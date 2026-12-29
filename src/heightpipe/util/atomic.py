"""Atomic file writers: temp file in the destination directory + os.replace."""

from __future__ import annotations

import contextlib
import os
import tempfile
from pathlib import Path


def atomic_write_bytes(
    path: Path | str, data: bytes | bytearray | memoryview, *, durable: bool = True
) -> Path:
    """Write bytes to path atomically; parent directories are created as needed.

    durable=False skips the per-file fsync for regenerable files (tiles): the temp file is
    still flushed and atomically replaced, but a power loss may lose the newest tile.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        # Short temp prefix so long target names never push the temp name over the
        # 255-character per-component limit on Windows.
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=target.parent,
            prefix=".hp_tmp_",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(bytes(data))
            handle.flush()
            if durable:
                os.fsync(handle.fileno())
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None:
            with contextlib.suppress(OSError):
                tmp_path.unlink(missing_ok=True)
    return target


def atomic_write_text(
    path: Path | str,
    text: str,
    encoding: str = "utf-8",
    newline: str | None = None,
    *,
    durable: bool = True,
) -> Path:
    """Write text to path atomically (UTF-8 by default)."""
    target = Path(path)
    target_data = text if newline is None else text.replace("\r\n", "\n").replace("\n", newline)
    return atomic_write_bytes(target, target_data.encode(encoding), durable=durable)
