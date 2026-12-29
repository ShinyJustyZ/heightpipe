"""Release metadata stays consistent with the installed package version."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from heightpipe.gui.basemap_request import package_version


def test_package_version_matches_pyproject() -> None:
    root = Path(__file__).resolve().parents[2]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert re.fullmatch(r"\d+\.\d+\.\d+", project["version"])
    assert package_version() == project["version"]
