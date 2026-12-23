# STATUS — live project snapshot

> Update this file whenever a task/stage completes or a decision is made.
> A fresh agent should be able to read `AGENTS.md` + this file and start.

## Current snapshot

- **Phase:** Stage 0 (scaffold done, implementation not started).
- **Last commit:** `Stage 0 scaffold: project plan, agent guidelines, package layout`.
- **Code state:** repo skeleton only (`src/heightpipe/*/__init__.py` are empty,
  `cli.py` / `__main__.py` do not exist yet). No tests yet.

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

Implement Stage 0 code, in this order:

1. `core/models.py` — `OutputFormat` enum (`PNG="png"`, `QET1="qet1"`),
   `Bounds(min_x, min_z, max_x, max_z)` (WGS84, with `format_bounds_txt()` and
   validation), `TileRange(zoom, min_x, max_x, min_y, max_y)` with
   `tile_count`, `DatasetSpec`, `TileStats`, `StageResult`, `ProgressEvent`.
2. `core/errors.py` — `HeightPipeError` base + subclasses (`ConfigError`,
   `GeoError`, `MissingCRSError`, `NoDataError`, `FormatError`,
   `FormatUnavailableError`, `TileOverflowError`, `LidarError`,
   `ExternalToolError`, `CancelledError`).
3. `core/events.py` — `ProgressEvent(stage, done, total, message)`,
   `CancelToken` (thread-safe `cancel()`, `is_cancelled`), callback type alias.
4. `core/logging_setup.py` — root logger config + optional sink callback for GUI.
5. `core/paths.py` — dataset output path helpers matching the output layout.
6. `config/settings.py` — typed `Settings` with defaults: `output_format="png"`,
   `qet1_scale=4`, `zstd_level=3`, `resampling="near"`, `workers=None`
   (=cpu count), `resolution=256`; `load(path=None)` / `save(path, settings)`
   using JSON (or TOML via stdlib `tomllib` read-only; JSON is simplest for
   write) in a per-user config dir; unknown keys tolerated or rejected clearly.
7. `config/defaults.py` — constants (default scale, levels, constants like
   `EARTH_HALF_CIRCUMFERENCE = 20037508.3427892439067364`).
8. `util/atomic.py` — `atomic_write_bytes(path, data)` / `atomic_write_text`
   (temp file in same dir, flush, `os.replace`, cleanup on error).
9. `util/humanize.py` — bytes, duration/ETA formatting.
10. `util/jsonio.py` — `read_json` (UTF-8 with BOM tolerance via `utf-8-sig`),
    `write_json_atomic`.
11. `formats/registry.py` capability probe helper is NOT Stage 0; only add a
    tiny `config/settings.py` helper `qet1_available()` if useful (optional).
12. `cli.py` — `argparse` with `--help`, subcommand stubs printing
    "not implemented yet" (exit code 2), and `__main__.py` that calls `cli`
    for now (GUI comes in Stage 5).
13. Tests: `tests/unit/test_models.py`, `test_settings.py`,
    `test_atomic.py`, `test_events.py`, `test_bounds_format.py`.

Definition of done: `python -m pytest -q` green, `python -m heightpipe.cli --help`
works, no Qt imports anywhere in `src/heightpipe` (except `gui/`), commit
`Stage 0: foundations`.

Then proceed to Stage 1 in `PLAN.md`.

## Completed

- [x] Create repo `heightpipe/`, `git init -b main`, `.gitignore`,
  `pyproject.toml`, `README.md`, `AGENTS.md`, `PLAN.md`, `docs/`, package
  skeleton with `__init__.py` files, initial commit.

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
- `osgeo` (GDAL) is installed into the project venv explicitly
  (`uv pip install gdal`; Windows wheels verified) — do not add it to
  `pyproject.toml` dependencies. Fallback: conda-forge/OSGeo4W. Guard geo
  tests so pure unit tests can run without GDAL.
- Setup on this machine: system Python is 3.10 (too old for `>=3.11`); use
  `uv venv --python 3.12` + `uv pip install -e ".[qet1,gui,lidar,dev]" gdal`
  and run tools via `uv run ...`. QGIS is never needed; CloudCompare/PDAL are
  optional and not installed (classified LiDAR uses `laspy`).
- Repo root is `C:\Users\stopi\Desktop\qet1\heightpipe` on this machine;
  reference material is one level up (`../Heightdata docs official/`,
  `../terra-qet1-implementation/`, `../proprietary/`, `../test_input/`,
  `../test_run/`).
