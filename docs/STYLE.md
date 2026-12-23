# STYLE — file style & coding conventions

Follow this for every file in the repo. `AGENTS.md` has the short version.
These rules exist so separate agent sessions produce code that looks like one
author wrote it.

## 1. File style (non-GUI)

- **Encoding/line endings:** UTF-8, LF (`.editorconfig` enforces it). Final
  newline, no trailing whitespace, 4-space indentation, no tabs.
- **Line length:** 100 characters max (ruff enforces).
- **Quotes:** double quotes for strings; single quotes only to avoid escaping.
- **File naming:** `snake_case.py`, short and specific (`terrarium.py`,
  `fix_flip.py`, `bounds_out.py`). No `utils.py`/`helpers.py` dumping grounds;
  name the responsibility.
- **Size:** aim ≤ 200 lines, hard ceiling ~300. Split by responsibility when a
  file grows. One module = one job.
- **Module docstring:** every module starts with a 1–3 line docstring saying
  what it does (and "why" if non-obvious). No license headers, no author tags.
- **Public API:** type hints on all public functions/methods; return types
  explicit. Private helpers start with `_`.
- **Imports:** stdlib → third-party → first-party (`heightpipe.*`), separated
  by blank lines, sorted (ruff `I`). No wildcard imports. No unused imports.
- **Optional dependencies:** import lazily inside the function/module that
  needs them (`zstandard` in `formats/qet1.py`, `laspy` in `lidar/*`,
  `PySide6` only under `gui/`), so the rest of the package imports cleanly.
  Raise `FormatUnavailableError` / `LidarError` with an install hint when
  missing.
- **No `print` in core packages** (`core/`, `geo/`, `formats/`, `tiling/`,
  `lidar/`, `pipeline/`, `preview/`, `config/`, `util/`). Use
  `logging.getLogger(__name__)`. `cli.py` may print user-facing output.
- **No machine-specific paths, no secrets, no commented-out code.** TODOs are
  `# TODO(stage-N): <what>`.
- **Constants:** UPPER_SNAKE_CASE; shared numbers (e.g. half circumference,
  default scale) live in `config/defaults.py`, not scattered in modules.

## 2. Coding conventions

### Layering (dependency direction, no cycles)

```
core, util, config        (no GDAL, no Qt, no heavy deps)
        ↓
formats, geo, lidar, preview   (GDAL/numpy/Pillow; no Qt)
        ↓
tiling, pipeline          (orchestration; no Qt)
        ↓
cli.py / gui              (entry points; GUI imports only pipeline/core/config)
```

- `gui/` may import `pipeline`, `core`, `config`, `preview`, and `formats`
  only for display. It never reaches into tiling internals.
- `pipeline/` calls stages; stages call `geo/`/`formats/`/`tiling/`/`lidar/`.
- `formats/` must not import `tiling/` or `geo/`.
- `core/models.py` is the shared vocabulary (dataclasses/enums) — no imports
  from any other package except `core/errors.py`.

### Data & functions

- **Dataclasses** for data crossing layers (`Bounds`, `TileRange`,
  `DatasetSpec`, `Settings`, `ProgressEvent`, ...). Use `frozen=True` for
  value objects like `Bounds`.
- **Enums** for closed choices (`OutputFormat`). Settings store the string
  value (`"png"`), not the enum member.
- **Protocols** for swappable interfaces (`TileFormat` in `formats/base.py`).
- **Dependency injection:** pass `settings`, paths, callbacks and `CancelToken`
  as arguments. No module-level mutable globals, no hidden singletons.
- **Pure functions where possible.** File IO, subprocess, and GDAL calls live
  in small wrappers; the logic around them stays testable without those
  resources.
- **Functions stay short** (≤ ~50 lines) and take ≤ ~5 parameters; bundle more
  into a dataclass.
- **Mutability:** never mutate caller-owned inputs or the user's source files.
  Fixes (CRS/NoData/flip) are written to working copies in a work dir.
- **Paths:** `pathlib.Path` everywhere (`os.path` only inside GDAL/VRT XML
  strings where a string is required). Functions accept `Path | str` and
  normalize with `Path(...)`.
- **No bare `except`**, no `except: pass`. Catch only what you can handle;
  wrap and re-raise with `raise NewError("...") from exc`.
- **Error messages** are written for the user: say what failed, which
  file/path, and what to do next (e.g. "no CRS found in X.tif — set the EPSG
  in the inspect step or with set_projection").

### Errors & logging

- All custom exceptions derive from `HeightPipeError` (`core/errors.py`).
  Add specific classes there rather than raising bare `ValueError` across
  layers. `ValueError` is fine for programmer errors inside a module.
- Catch errors at boundaries only: worker entry points, pipeline stage
  wrappers, CLI `main`, GUI slots. Convert to `StageResult`/`ProgressEvent`
  or a user dialog; never let a worker exception crash the GUI.
- Log with `logger = logging.getLogger(__name__)`; `%`-style lazy args
  (`logger.info("tile %s done", path)`). No f-strings in log calls.

### File writes

- All output files (tiles, bounds, state, settings) use `util/atomic.py`
  (`atomic_write_bytes` / `atomic_write_text` / temp file + `os.replace`).
- Temp files live in the destination directory, never in a system temp dir
  (same-volume `os.replace` is atomic). Remove temp files on failure.
- JSON read via `util/jsonio.read_json` (`utf-8-sig` tolerant); JSON written
  with `indent=2`, `ensure_ascii=False`, sorted or stable key order.

### Testing conventions

- Mirror the source tree: `src/heightpipe/formats/qet1.py` →
  `tests/unit/test_qet1.py`. Integration tests in `tests/integration/`.
- Test names: `test_<behavior>_<expectation>`; one behavior per test.
- Use `tmp_path` for all files; generate synthetic fixtures with helper
  factories in `tests/conftest.py`. **Never commit binary test data.**
- Mark tests needing optional deps: `@pytest.mark.skipif(...)` for missing
  `osgeo`, `zstandard`, `laspy`, or PySide6, and for missing external binaries.
- Unit tests: no network, no subprocess, no GUI event loop. Integration tests:
  tiny end-to-end runs (a few tiles), fast (< 10 s each).
- Assert on values/messages, not on private implementation details. Include a
  short assertion message when it aids debugging.
- Definition of done: `python -m pytest -q` green and
  `ruff check src tests` clean (once ruff is installed).
- **Real-data smoke test (manual, never a committed unit test):** after any
  change to `prepare`, tiling, bounds or verification, run the CLI on
  `../sample_provider_dataset_tiff` (see `AGENTS.md` → "Real-data smoke
  test") in addition to pytest/ruff. Keep outputs in git-ignored `out/`, use
  a separate `--name` for QET1 vs PNG, and record changed results in
  `docs/STATUS.md`. Synthetic `tmp_path` fixtures remain the only test data
  committed to the repo.

### Git conventions

- One logical change per commit; message: `Stage N: <summary>` or
  `Stage N: <area>: <summary>` (imperative, ≤ 72 chars subject).
- Docs-only change: `docs: <summary>`.
- Update `PLAN.md` checkboxes + `docs/STATUS.md` in the same commit as the
  work (or immediately after).
- Never commit outputs, rasters, `__pycache__`, `.venv`, real user data.

## 3. Tooling config

- Ruff settings live in `pyproject.toml` (`[tool.ruff]`): target py311,
  line length 100, rules `E,F,W,I,UP,B,SIM`.
- `.editorconfig` handles indentation/EOL/final newline for editors.
- Run `ruff format src tests` before committing once ruff is installed; if
  ruff is not installed, follow the rules manually.
