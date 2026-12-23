"""Tile format registry and optional-dependency capability probes."""

from __future__ import annotations

from heightpipe.core.errors import FormatError, FormatUnavailableError
from heightpipe.core.models import OutputFormat
from heightpipe.formats.base import TileFormat
from heightpipe.formats.qet1 import Qet1Format
from heightpipe.formats.terrarium import TerrariumFormat

_INSTALL_HINT = "install QET1 support with `uv pip install -e \".[qet1]\"` (needs zstandard)"


def qet1_available() -> bool:
    """Return True when the optional QET1 dependency (zstandard) imports."""
    try:
        import zstandard  # noqa: F401
    except ImportError:
        return False
    return True


def get_format(name: str | OutputFormat) -> TileFormat:
    """Return a TileFormat for 'png'/'qet1'; raise a readable error when unavailable."""
    key = name.value if isinstance(name, OutputFormat) else str(name).lower().lstrip(".")
    if key == OutputFormat.PNG.value:
        return TerrariumFormat()
    if key == OutputFormat.QET1.value:
        if not qet1_available():
            raise FormatUnavailableError(f"QET1 format is unavailable: {_INSTALL_HINT}")
        return Qet1Format()
    raise FormatError(f"unknown output format {name!r}; choose 'png' or 'qet1'")
