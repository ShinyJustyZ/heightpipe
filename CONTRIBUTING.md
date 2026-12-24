# Contributing to HeightPipe

Thanks for taking the time to improve HeightPipe. Bug reports, documentation
fixes, tests and feature contributions are all welcome.

## Development setup

Python 3.11+ is required (3.12 recommended). GDAL's Python bindings (`osgeo`)
must be installed separately from `pyproject.toml`. Standard `venv` + `pip`
works everywhere; [uv](https://docs.astral.sh/uv/) is optional but faster.

```powershell
# standard Python
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[qet1,gui,lidar,dev]" gdal
.venv\Scripts\python.exe -m pytest -q

# or with uv
uv venv --python 3.12
uv pip install -e ".[qet1,gui,lidar,dev]" gdal
uv run pytest -q
```

If `gdal` has no wheel for your platform, install it from conda-forge or use a
matching prebuilt wheel — see [`docs/PACKAGING.md`](docs/PACKAGING.md). QGIS and
conda are not required when a wheel is available.

Optional dependencies are imported lazily, and tests that need a missing
optional package or external binary are skipped automatically:

- `zstandard` for QET1 tiles
- `PySide6` for the desktop GUI
- `laspy` + `lazrs` + `requests` for LiDAR inputs
- CloudCompare / PDAL only for optional unclassified-LiDAR cloth filtering

## Checks before submitting

```powershell
uv run pytest -q
uv run ruff check src tests
uv run ruff format --check src tests
```

Keep all tests green. New behaviour should come with focused tests; bug fixes
should include a regression test where practical.

## Project layout

```
src/heightpipe/
  config/     settings dataclass, defaults, JSON persistence
  core/       shared models, errors, events, path helpers, logging
  geo/        GDAL inspection, CRS handling, NoData, flip fix, VRT/warp, zoom maths
  lidar/      LAS/LAZ discovery, classification, optional CloudCompare/PDAL, rasterisation, tuning
  formats/    TileFormat protocol, Terrarium PNG, QET1, format registry
  tiling/     tile grid planning, DEM sampling, atomic writer, resume state, worker runner
  pipeline/   inspect/prepare/orchestrator/verify stages and bounds writer
  preview/    hillshade, colormap, tile decoding and cross-section profiles
  gui/        PySide6 app, wizard pages, widgets, controllers and background workers
  util/       atomic file IO, JSON helpers, human-readable formatting
tests/
  unit/           pure logic and offscreen widget tests with synthetic fixtures
  integration/    small end-to-end runs on generated rasters/LAS files
docs/             technical reference and packaging notes
```

### Architecture rules

- `config/`, `core/`, `geo/`, `lidar/`, `formats/`, `tiling/`, `pipeline/`,
  `preview/` and `util/` are headless and must never import Qt or GUI code.
- `gui/` calls the core/pipeline API and consumes progress events; it keeps
  heavy work off the GUI thread in worker threads/processes.
- Layering runs `core`/`util`/`config` → `formats`/`geo`/`lidar`/`preview` →
  `tiling`/`pipeline` → `cli`/`gui`. Avoid import cycles.
- Data crossing layers is passed in dataclasses; closed choices are enums;
  swappable interfaces use `Protocol`.
- Settings, paths, callbacks and cancellation tokens are passed explicitly — no
  hidden globals or singletons.

### Key invariants

- Never mutate the user's source rasters or point clouds; metadata fixes go to
  working copies in a work directory.
- Output is `<out>/<DatasetName>/bounds.txt` plus tiles in
  `<zoom>/<x>/<y>.<ext>`; never mix `.png` and `.qet1` in one dataset folder.
- Write every output file atomically (temp file in the destination directory,
  then `os.replace`), so interrupted runs never leave partial tiles.
- Skip all-NoData tiles; PNG uses `alpha == 0` for NoData, QET1 uses its NoData
  bitmask and `-32768` sentinel.
- Resume skips an existing tile only after validating it with the chosen
  format, never merely because the file exists.
- `bounds.txt` is written only after tiling succeeds.

## Coding style

The full rules live in [`docs/STYLE.md`](docs/STYLE.md) (used by human
contributors and AI coding assistants alike); the key points are summarized
here.

- UTF-8, LF line endings, 4-space indentation, final newline, no trailing
  whitespace (`.editorconfig` enforces this). Python line length ≤ 100.
- Double quotes; single quotes only to avoid escaping.
- `snake_case.py` module names that describe their responsibility; avoid
  generic dumping-ground modules.
- Every module starts with a short docstring. Public functions and methods have
  type hints and explicit return types.
- Imports are grouped stdlib → third-party → first-party and sorted (ruff `I`).
  No wildcard imports.
- Optional dependencies are imported lazily in the module that needs them and
  raise a specific error with an install hint when missing.
- Core packages log with `logging.getLogger(__name__)` and `%`-style arguments;
  no `print` in core code. User-facing CLI output is fine in `cli*.py`.
- Raise specific exceptions from `core/errors.py`; no bare `except` or
  `except: pass`, and chain re-raises with `raise ... from exc`. Error messages
  should say what failed, which path, and what to do next.
- Use `pathlib.Path` everywhere; keep machine-specific paths and secrets out of
  the code.
- All file writes go through `util/atomic.py`; JSON reads use
  `util/jsonio.read_json` (UTF-8 with optional BOM).

## Testing guidelines

- Mirror the source tree: `src/heightpipe/formats/qet1.py` →
  `tests/unit/test_qet1.py`. Integration tests live in `tests/integration/`.
- Generate synthetic fixtures in pytest's `tmp_path` (helpers live in
  `tests/conftest.py`). Never commit binary test data or real datasets.
- Unit tests must not use the network, launch external subprocesses, or run a
  blocking GUI event loop. Offscreen Qt widget tests are fine when `PySide6` is
  installed.
- Mark tests that need optional dependencies or external binaries with
  `pytest.mark.skipif(...)`.
- Assert on values and user-visible messages, not private implementation
  details.
- Keep integration tests small and fast (a few tiles, a handful of generated
  points).

## Commit and pull request guidelines

- Keep one logical change per commit. Use an imperative subject line (≤ 72
  characters), optionally scoped, e.g. `formats: reject QET1 overflow on encode`.
- Update README or `docs/` when you change user-visible behaviour, CLI flags,
  output layout or formats.
- Describe what changed and how you tested it in the pull request. Screenshots
  are helpful for GUI changes.
- Do not commit generated outputs, rasters, point clouds, caches, virtual
  environments or build artefacts.
