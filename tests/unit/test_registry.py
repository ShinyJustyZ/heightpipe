"""Format registry tests."""

import pytest

from heightpipe.core.errors import FormatError
from heightpipe.core.models import OutputFormat
from heightpipe.formats.registry import get_format, qet1_available
from heightpipe.formats.terrarium import TerrariumFormat


def test_registry_returns_png_and_rejects_unknown():
    assert isinstance(get_format("png"), TerrariumFormat)
    assert isinstance(get_format(OutputFormat.PNG), TerrariumFormat)
    with pytest.raises(FormatError, match="unknown output format"):
        get_format("jpeg")


def test_registry_qet1_availability_matches_probe():
    if qet1_available():
        assert get_format("qet1").name == "qet1"
    else:
        with pytest.raises(FormatError, match="unavailable"):
            get_format("qet1")
