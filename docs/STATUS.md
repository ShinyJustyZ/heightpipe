# STATUS — live project snapshot

> Update this file whenever a task/stage completes or a decision is made.
> A fresh agent should be able to read `AGENTS.md` + this file and start.

## Current snapshot

- **Phase:** Stage 0 complete; Stage 1 next (not started).
- **Last commit:** `Stage 0: foundations`.
- **Code state:** `core/` (models, errors, events, logging_setup, paths),
  `config/` (defaults, settings), `util/` (atomic, jsonio, humanize),
  `cli.py` + `__main__.py` (inspect/prepare stubs, tile/run/verify stubs).
  74 unit tests green, ruff clean.

## Local environment (verified)

- Windows + PowerShell; repo at `C:\Users\stopi\Desktop\qet1\heightpipe`.
- Available: Git 2.45, uv 0.10.7, uv-managed Python 3.12.12 / 3.13.12 / 3.14.0,
  ruff 0.17, pytest 9.1. System Python 3.10.6 is too old — do not use.
- Verified via uv dry-run on Windows: Python 3.12 resolves `gdal==3.13.4`,
  `PySide6==6.12.1`, `laspy==2.7.0`, `zstandard`, `numpy`, `Pillow` from PyPI.
- Setup (once): `uv venv --python 3.12` then
  `uv pip install -e ".[qet1,gui,lidar,dev]" gdal`; run all commands via
  `uv run ...`.
- Not installed / not needed: conda, QGIS, CloudCompare, PDAL.

## Next task (start here)

Stage 1 — Raster inspection & preparation (headless), see `PLAN.md` Stage 1:

1. `geo/gdal_env.py`, `geo/inspect.py`, `geo/crs.py`, `geo/nodata.py`,
   `geo/fix_flip.py`, `geo/vrt.py`, `geo/warp.py`, `geo/stats.py`,
   `geo/zoom.py`, `geo/footprint.py`.
2. `pipeline/prepare_stage.py` — runs the above on a source folder into a
   clean `dem/` working set + `dataset.json`.
3. CLI `inspect` and `prepare` subcommands (JSON output + human summary).
4. Unit tests (zoom / tile-range math, synthetic GDAL raster round-trips) +
   integration test on a synthetic GeoTIFF (flipped/NoData/missing-CRS cases
   handled on copies; no source file mutated).

## Completed

- [x] Stage 0 scaffold: repo layout, `pyproject.toml`, `.gitignore`,
  `README.md`, `AGENTS.md`, `PLAN.md`, `docs/`, package skeleton.
- [x] Stage 0 foundations: `core/models.py` (OutputFormat, Bounds, TileRange,
  DatasetSpec, TileStats, StageResult, ProgressEvent), `core/errors.py`,
  `core/events.py` (CancelToken, emit_progress), `core/logging_setup.py`,
  `core/paths.py`, `config/defaults.py`, `config/settings.py`,
  `util/atomic.py`, `util/jsonio.py`, `util/humanize.py`, `cli.py` +
  `__main__.py` stubs, unit tests.

## Decisions log

- **D1 (scaffold):** GUI = PySide6; core is Qt-free. Headless CLI shares the
  same core so stages 1–4 are testable before the GUI exists.
- **D2 (scaffold):** Output = tiles + `bounds.txt` only; no `heights.json`
  reading/writing ever. Layout mirrors the Pterodactyl processor input:
  `<out>/<DatasetName>/<zoom>/<x>/<y>.<ext>` + `bounds.txt`.
- **D3 (scaffold):** PNG default, QET1 opt-in. QET1 capability = `zstandard`
  importable (plus numpy, which is a base dependency).
- **D4 (scaffold):** Tile encoding is done directly from the float elevation
  array with numpy (no GDAL color-relief LUT, avoiding the huge-LUT and
  alpha-LUT bugs described in `create_dataset.py`).
- **D5 (scaffold):** Settings stored as JSON in a per-user config dir
  (simplest cross-platform, no extra dependency).
- **D6 (scaffold, confirmed in plan):** QET1 codec — implement from the spec
  in `formats/qet1.py` (self-contained, no imports from outside the repo) and
  cross-check against `../proprietary/qet1_processor/qet1_codec.py` in tests
  when that file is available (skip the cross-check test if it is not).
- **D7 (style):** ruff (config in `pyproject.toml`: py311, line length 100,
  rules `E,F,W,I,UP,B,SIM`) + `.editorconfig`; full conventions in
  `docs/STYLE.md`. `dev` extra = pytest + ruff.
- **D8 (process):** agents must ask the user when unsure and must request
  user review/feedback for every GUI page/dialog/widget before marking it done
  (see `AGENTS.md` → "Asking the user & checkpoints"). Record feedback and
  agreed decisions in this file.
- **D9 (Stage 0):** `ProgressEvent` is defined once in `core/models.py`
  (frozen dataclass with `fraction`) and re-exported from `core/events.py`
  together with `CancelToken`, `ProgressCallback`, `emit_progress`.
- **D10 (Stage 0):** settings JSON tolerates unknown keys (logged warning) and
  fills missing keys with defaults; invalid types/values raise `ConfigError`.
  Config dir is `%APPDATA%/heightpipe` (Windows) or `~/.config/heightpipe`
  (other), overridable with `HEIGHTPIPE_CONFIG_DIR` for tests.
- **D11 (Stage 0):** `qet1_available()` lives in `config/settings.py` (lazy
  `zstandard` + `numpy` import probe); the real registry arrives in Stage 2.
- **D12 (Stage 0, env):** PyPI `gdal` has **no Windows wheels** (only sdist,
  needs MSVC). Installed `gdal-3.13.3-cp312-cp312-win_amd64.whl` from
  cgohlke/geospatial-wheels release v2026.11.14 into `.venv` instead (same
  source as the system Python's GDAL 3.9.2). All other deps from `.[qet1,lidar,dev]`.

## Known gotchas / hints

- `heights.json` in `../test_run/` has a UTF-8 BOM; that's why `jsonio` reads
  with `utf-8-sig`. (We never write heights configs anyway.)
- `process_pterodactyl_qet1.py` expects each source folder to contain a `.txt`
  bounds file and one numeric zoom directory (`16/` etc.) with `x/y.png`
  (or `.qet1` after its own conversion). Our output must match that.
- Reference tiler constants: web-mercator half-circumference
  `20037508.3427892439067364`; tile span = `2 * that / 2**zoom`; default
  resampling `near`; tiles are 256×256 read via a 1024×1024 query then
  downscaled; all-transparent tiles are skipped.
- QET1 scale 4 covers ±8191.75 m; overflow tiles must be reported (with the
  tile's min/max elevation) and skipped, never silently corrupted.
- `osgeo` (GDAL) is installed into the project venv explicitly — do not add it
  to `pyproject.toml` dependencies. On Windows, `uv pip install gdal` tries to
  build from sdist and fails (no MSVC / no PyPI wheels); download the cp312
  wheel from `github.com/cgohlke/geospatial-wheels/releases` and install that
  file with `uv pip install --python .venv\Scripts\python.exe <wheel>`.
  Fallback: conda-forge/OSGeo4W. Guard geo tests so pure unit tests can run
  without GDAL.
- Setup on this machine: system Python is 3.10 (too old for `>=3.11`); use
  `uv venv --python 3.12` + `uv pip install -e ".[qet1,gui,lidar,dev]" gdal`
  and run tools via `uv run ...`. QGIS is never needed; CloudCompare/PDAL are
  optional and not installed (classified LiDAR uses `laspy`).
- Repo root is `C:\Users\stopi\Desktop\qet1\heightpipe` on this machine;
  reference material is one level up (`../Heightdata docs official/`,
  `../terra-qet1-implementation/`, `../proprietary/`, `../test_input/`,
  `../test_run/`).
