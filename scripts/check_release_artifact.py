#!/usr/bin/env python3
"""Validate a packaged HeightPipe release archive before it is published."""

from __future__ import annotations

import argparse
import getpass
import re
import sys
import zipfile
from pathlib import Path

TOP_LEVEL = "HeightPipe"
MAX_UNCOMPRESSED_BYTES = 1_000_000_000
FORBIDDEN_PATHS = (
    ("stray output directory", re.compile(r"^HeightPipe/out(?:/|$)", re.IGNORECASE)),
    ("work directory", re.compile(r"(?:^|/)\.heightpipe(?:/|$)", re.IGNORECASE)),
    ("git metadata", re.compile(r"(?:^|/)\.git(?:/|$)", re.IGNORECASE)),
    ("virtual environment", re.compile(r"(?:^|/)\.venv(?:/|$)", re.IGNORECASE)),
    ("environment file", re.compile(r"(?:^|/)\.env(?:\.[^/]*)?$", re.IGNORECASE)),
    ("bytecode cache", re.compile(r"(?:^|/)__pycache__(?:/|$)", re.IGNORECASE)),
    (
        "run output file",
        re.compile(
            r"(?:^|/)(?:bounds\.txt|dataset\.json|heights\.json5?|tiling_state\.json|"
            r"elevation_stats\.json|tiling_failures\.log)$",
            re.IGNORECASE,
        ),
    ),
    (
        "run output or local note",
        re.compile(r"\.(?:qet1|bak|log|local\.md)$|\.hp_tmp_.*\.tmp$", re.IGNORECASE),
    ),
)
SECRET_PATTERNS = (
    ("private key", re.compile(rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    (
        "GitHub token",
        re.compile(
            rb"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|"
            rb"\bgithub_pat_[A-Za-z0-9_]{20,}\b"
        ),
    ),
    (
        "cloud/API key",
        re.compile(
            rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|"
            rb"\bAIza[0-9A-Za-z_-]{20,}\b|"
            rb"\bsk-[A-Za-z0-9_-]{20,}\b"
        ),
    ),
    ("Slack token", re.compile(rb"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("credential URL", re.compile(rb"https?://[^\s/:@]+:[^\s/@]+@")),
)
BINARY_SUFFIXES = (
    ".dll",
    ".pyd",
    ".exe",
    ".zip",
    ".so",
    ".dylib",
    ".pdb",
    ".pyc",
    ".png",
    ".jpg",
    ".jpeg",
    ".ico",
    ".ttf",
    ".qm",
)


def _normalized(name: str) -> str:
    return name.replace("\\", "/")


def _is_probably_text(name: str, data: bytes) -> bool:
    """Only scan generic secret patterns in text; binaries contain parser constants."""
    if name.lower().endswith(BINARY_SUFFIXES):
        return False
    return b"\x00" not in data[:8192]


def _identity_patterns(username: str, forbidden: list[str]) -> list[tuple[str, re.Pattern[bytes]]]:
    patterns: list[tuple[str, re.Pattern[bytes]]] = []
    if username:
        escaped = re.escape(username.encode("utf-8"))
        patterns.append(("local username path", re.compile(rb"users[\\/]+" + escaped, re.I)))
        patterns.append(("local username address", re.compile(escaped + rb"@", re.I)))
        escaped_wide = re.escape(username.encode("utf-16-le"))
        patterns.append(
            (
                "local username path (UTF-16)",
                re.compile(rb"u\x00s\x00e\x00r\x00s\x00[\\/]\x00" + escaped_wide, re.I),
            )
        )
    for index, value in enumerate(forbidden, start=1):
        if not value:
            continue
        label = f"forbidden local value #{index}"
        for suffix, encoding in (("", "utf-8"), (" (UTF-16)", "utf-16-le")):
            patterns.append(
                (label + suffix, re.compile(re.escape(value.encode(encoding)), re.IGNORECASE))
            )
    return patterns


def _check_path(name: str) -> str | None:
    if not name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        return "absolute or empty path"
    if ".." in name.split("/"):
        return "parent-directory traversal"
    if name == TOP_LEVEL or name.startswith(TOP_LEVEL + "/"):
        return None
    return "unexpected top-level entry"


def validate(
    zip_path: Path,
    *,
    version: str,
    username: str = "",
    forbidden: list[str] | None = None,
) -> list[str]:
    """Return a list of release-blocking problems for the archive."""
    errors: list[str] = []
    if not zip_path.is_file():
        return [f"archive not found: {zip_path}"]
    identity_patterns = _identity_patterns(username, forbidden or [])
    expected_metadata = f"{TOP_LEVEL}/_internal/heightpipe-{version}.dist-info/METADATA"
    total_uncompressed = 0
    try:
        with zipfile.ZipFile(zip_path) as archive:
            entries = archive.infolist()
            if not entries:
                return ["archive is empty"]
            for info in entries:
                name = _normalized(info.filename)
                total_uncompressed += info.file_size
                path_error = _check_path(name)
                if path_error:
                    errors.append(f"{path_error}: {name}")
                for label, pattern in FORBIDDEN_PATHS:
                    if pattern.search(name):
                        errors.append(f"{label}: {name}")
                if total_uncompressed > MAX_UNCOMPRESSED_BYTES:
                    errors.append("archive expands beyond the validation size limit")
                    return errors
                if info.is_dir():
                    continue
                try:
                    data = archive.read(info)
                except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                    errors.append(f"unreadable entry {name}: {exc}")
                    continue
                if _is_probably_text(name, data):
                    for label, pattern in SECRET_PATTERNS:
                        if pattern.search(data):
                            errors.append(f"possible {label} in {name}")
                for label, pattern in identity_patterns:
                    if pattern.search(data):
                        errors.append(f"{label} in {name}")
                if name == expected_metadata:
                    text = data.decode("utf-8", errors="replace")
                    if f"Version: {version}" not in text.splitlines():
                        errors.append(f"metadata version does not match {version}: {name}")
    except (OSError, zipfile.BadZipFile) as exc:
        return [f"cannot read archive: {exc}"]
    names = {_normalized(info.filename) for info in entries}
    required = (f"{TOP_LEVEL}/HeightPipe.exe", expected_metadata)
    for name in required:
        if name not in names:
            errors.append(f"required entry missing: {name}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip_path", type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--username", default=getpass.getuser())
    parser.add_argument("--skip-builder-identity", action="store_true")
    parser.add_argument("--forbid", action="append", default=[], metavar="VALUE")
    args = parser.parse_args(argv)
    errors = validate(
        args.zip_path,
        version=args.version,
        username="" if args.skip_builder_identity else args.username,
        forbidden=args.forbid,
    )
    if errors:
        print(f"Release archive check FAILED: {args.zip_path}")
        for error in errors:
            print(f"  - {error}")
        return 1
    print(
        f"Release archive OK: {args.zip_path} "
        f"(HeightPipe {args.version}, {len(args.forbid)} local checks)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
