"""Release archive validator catches leaks and stray data without binary false positives."""

from __future__ import annotations

import importlib.util
import zipfile
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_release_artifact.py"
_SPEC = importlib.util.spec_from_file_location("check_release_artifact", _SCRIPT)
assert _SPEC is not None and _SPEC.loader is not None
artifact_check = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(artifact_check)


def _write_zip(path: Path, entries: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return path


def _valid_entries() -> dict[str, bytes]:
    return {
        "HeightPipe/HeightPipe.exe": b"MZ\x00fake executable",
        "HeightPipe/_internal/heightpipe-0.2.0.dist-info/METADATA": (
            b"Metadata-Version: 2.4\nName: heightpipe\nVersion: 0.2.0\n"
        ),
        "HeightPipe/_internal/osgeo/gdal.dll": b"MZ\x00-----BEGIN PRIVATE KEY-----",
    }


def test_valid_archive_passes(tmp_path: Path) -> None:
    archive = _write_zip(tmp_path / "ok.zip", _valid_entries())
    assert artifact_check.validate(archive, version="0.2.0", username="alice") == []


def test_stray_run_output_and_local_path_are_rejected(tmp_path: Path) -> None:
    entries = _valid_entries()
    entries["HeightPipe/out/demo/bounds.txt"] = b"minX: 1"
    entries["HeightPipe/_internal/config.json"] = b'{"path": "C:\\\\Users\\\\alice\\\\Desktop"}'
    archive = _write_zip(tmp_path / "bad.zip", entries)
    errors = artifact_check.validate(archive, version="0.2.0", username="alice")
    assert any("stray output directory" in error for error in errors)
    assert any("local username path" in error for error in errors)


def test_secret_in_text_is_rejected(tmp_path: Path) -> None:
    entries = _valid_entries()
    entries["HeightPipe/_internal/notes.txt"] = b"token = ghp_" + b"A" * 24
    archive = _write_zip(tmp_path / "secret.zip", entries)
    errors = artifact_check.validate(archive, version="0.2.0")
    assert any("possible GitHub token" in error for error in errors)


def test_missing_matching_metadata_is_rejected(tmp_path: Path) -> None:
    entries = _valid_entries()
    entries["HeightPipe/_internal/heightpipe-0.1.0.dist-info/METADATA"] = entries.pop(
        "HeightPipe/_internal/heightpipe-0.2.0.dist-info/METADATA"
    )
    archive = _write_zip(tmp_path / "old.zip", entries)
    errors = artifact_check.validate(archive, version="0.2.0")
    assert any("required entry missing" in error for error in errors)
