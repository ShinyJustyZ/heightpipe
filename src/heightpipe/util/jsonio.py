"""JSON reading (BOM-tolerant) and atomic JSON writing helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from heightpipe.core.errors import HeightPipeError
from heightpipe.util.atomic import atomic_write_text


def read_json(path: Path | str) -> Any:
    """Read JSON from path, tolerating a UTF-8 BOM (utf-8-sig)."""
    source = Path(path)
    try:
        raw = source.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise HeightPipeError(f"cannot read JSON file {source}: {exc}") from exc
    if not raw.strip():
        raise HeightPipeError(f"JSON file is empty: {source}")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HeightPipeError(
            f"invalid JSON in {source} at line {exc.lineno}, column {exc.colno}: {exc.msg}"
        ) from exc


def write_json_atomic(path: Path | str, data: Any) -> Path:
    """Serialize data as pretty JSON (indent=2, UTF-8, no escaping) and write atomically."""
    try:
        text = json.dumps(data, indent=2, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise HeightPipeError(f"cannot serialize JSON for {path}: {exc}") from exc
    return atomic_write_text(path, text + "\n")
