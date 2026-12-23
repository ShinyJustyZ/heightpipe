# STATUS — live project snapshot

> Update this file whenever a task/stage completes or a decision is made.
> A fresh agent should be able to read `AGENTS.md` + this file and start.

## Current snapshot

- **Phase:** Stages 0–3 complete; Stage 4 next (not started).
- **Last commit:** `Stage 3: exclude skipped empty tiles from verify`.
- **Code state:** Stage 0 core/config/util + Stage 1 `geo/` + Stage 2
  `formats/` + `tiling/` + Stage 3 `pipeline/` (bounds_out, verify_stage,
  orchestrator), full CLI `inspect`/`prepare`/`tile`/`run`/`verify` (handlers
  in `cli_commands.py`). 199 tests green, ruff check + format clean.
- **Real-data smoke test:** verified on `../sample_provider_dataset_tiff`
  (PNG, zoom 16, 5500 planned / 4703 written / 797 empty / 0 failed, verify
  OK, bounds `minX: 10.2727822, minZ: 58.9683846, maxX: 10.5699216,
  maxZ: 59.2462658`, output `out/SampleProvider/`). Policy: rerun after any
  prepare/tile/bounds/verify change (see `AGENTS.md` → "Real-data smoke
  test").

## Local environment (verified)

- Windows + PowerShell; repo at `C:\Users\stopi\Desktop\qet1\heightpipe`.
- Available: Git 2.45, uv 0.10.7, uv-managed Python 3.12.12 / 3.13.12 / 3.14.0,
  ruff 0.17, pytest 9.1. System Python 3.10.6 is too old — do not use.
- Verified via uv dry-run on Windows: Python 3.12 resolves `gdal==3.13.4`,
  `PySide6==6.12.1`, `laspy==2.7.0`, `zstandard`, `numpy`, `Pillow` from PyPI.
- Setup (done for this machine's `.venv`): `uv venv --python 3.12`, then
  `uv pip install -e ".[qet1,lidar,dev]"` (`gui` extra not installed yet;
  PySide6 will install when Stage 5 starts) + GDAL wheel from
  cgohlke/geospatial-wheels (`gdal-3.13.3-cp312-cp312-win_amd64.whl`); run
  all commands via `.venv\Scripts\python.exe` or `uv run ...`.
- Not installed / not needed: conda, QGIS, CloudCompare, PDAL.

## Next task (start here)

Stage 4 — LiDAR preparation (classified-first), see `PLAN.md` Stage 4:

1. `lidar/discover.py`, `classification.py`, `rasterize.py`, `cloudcompare.py`,
   `pdal_ground.py`, `tuning.py`.
2. Classified LAS/LAZ -> DEM via `laspy`; optional external engines with
   graceful "not installed" errors.
3. Unit/integration tests with synthetic LAS fixtures; no subprocess/network
   in unit tests.

Working CLI now:
- `prepare --source DIR --work DIR [--name N --epsg E --nodata V --feet --zoom Z]`
- `tile --work WORK --out ROOT [--name N --format png|qet1 --scale 4
  --workers W --resume --zoom Z]` (writes bounds.txt after successful tiling)
- `run --source DIR --out ROOT [--work DIR --name N --format png|qet1
  --zoom Z --scale 4 --workers W --resume --dry-run --json]` (prepare -> tile
  -> bounds.txt -> verify; default work is `<out>/.heightpipe/<name>`)
- `verify --dataset DATASET_DIR [--format png|qet1 --zoom Z --scale 4
  --source warped.vrt --json]`

## Completed

- [x] Stage 0 scaffold: repo layout, `pyproject.toml`, `.gitignore`,
  `README.md`, `AGENTS.md`, `PLAN.md`, `docs/`, package skeleton.
- [x] Stage 0 foundations: `core/models.py` (OutputFormat, Bounds, TileRange,
  DatasetSpec, TileStats, StageResult, ProgressEvent), `core/errors.py`,
  `core/events.py` (CancelToken, emit_progress), `core/logging_setup.py`,
  `core/paths.py`, `config/defaults.py`, `config/settings.py`,
  `util/atomic.py`, `util/jsonio.py`, `util/humanize.py`, `cli.py` +
  `__main__.py` stubs, unit tests.
- [x] Stage 1 geo modules: `gdal_env.py` (lazy GDAL, exceptions, cache, PAM
  off), `inspect.py` (discovery + per-file/dataset summaries),
  `crs.py` (EPSG/WKT, projection copies, coordinate transforms),
  `nodata.py` (issue detection, set on working copy), `fix_flip.py`
  (positive N-S pixel size -> north-up copy), `vrt.py` (highest/bilinear VRT
  with manual -> first-source -> nan NoData), `warp.py` (EPSG:3857 VRT/GTiff),
  `stats.py` (floor/ceil elevation range, feet->metres), `zoom.py`
  (resolution/zoom suggestion), `footprint.py` (tile math + WGS84 bounds).
- [x] Stage 1 `pipeline/prepare_stage.py` + CLI `inspect` / `prepare`
  (`--json` or human summary; `--epsg`, `--nodata`, `--feet`, `--zoom`,
  `--name`) + unit tests + integration test on a synthetic two-raster source.
- [x] Stage 2 formats: `formats/base.py` (`TileFormat` Protocol),
  `formats/terrarium.py`, `formats/qet1.py` (self-contained codec, overflow
  guard, lazy zstandard), `formats/registry.py` (`get_format`,
  `qet1_available`).
- [x] Stage 2 tiling core: `tiling/plan.py`, `sampler.py` (GDAL window reads,
  clipped partial tiles, mask band), `writer.py` (empty skip, resume validate,
  overflow outcome), `state.py`, `runner.py` (sequential + ProcessPool, chunks,
  progress, cancel, hidden state JSON).
- [x] Stage 2 CLI `tile` (`--work`, `--out`, `--name`, `--format png|qet1`,
  `--scale`, `--zstd-level`, `--resampling`, `--zoom`, `--workers`,
  `--resume`, `--json`) + unit/integration tests (round-trips, overflow,
  reference codec cross-check, plan math, resume, parallel runner).
- [x] Stage 3 `pipeline/bounds_out.py` (atomic single-line bounds.txt +
  BOM/newline-tolerant parser), `pipeline/verify_stage.py` (bounds, layout,
  expected/actual/missing/unexpected, corrupt decode, NoData %, source
  round-trip max error, QET1 scale check), `pipeline/orchestrator.py`
  (prepare -> tile -> bounds -> verify with progress; bounds only on success).
- [x] Stage 3 CLI `run` and `verify` + CLI split (`cli.py` parser/entry,
  `cli_commands.py` handlers); end-to-end integration tests for PNG and QET1,
  mock processor discovery, dry-run, failed tiling writes no bounds, CLI
  prepare/tile/resume/verify. `heights.json` never read or written.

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
- **D13 (Stage 1):** `prepare` takes explicit `--source` and `--work`; it
  writes a fresh `<work>/dem/` (marker file `.heightpipe_work`; a non-empty
  `dem/` without the marker is refused, never deleted) containing
  `org_source.vrt`, `source_3857.vrt` and `fixed/` working copies, plus
  `<work>/dataset.json` with resolved paths, CRS, WGS84 bounds, chosen +
  suggested zoom, ground resolution, elevation range, fixes and warnings.
- **D14 (Stage 1):** fixes are only applied on working copies in `dem/fixed/`
  (source rasters are never mutated); files needing no fix are referenced
  in place. Missing CRS requires `--epsg` (else `MissingCRSError`); a
  conflicting `--epsg` raises `GeoError`. Manual `--nodata` is applied to
  working copies and passed to `BuildVRT`; without it, missing NoData warns
  and VRT falls back to `nan`. Bounds/zoom come from the warped 3857 VRT
  (`wgs84Extent`, warped pixel size * cos(center lat) -> `suggest_zoom`).

- **D15 (Stage 2):** QET1 NoData bitmask uses `numpy.packbits` default
  (big-endian bit order), matching `../proprietary/qet1_processor/qet1_codec.py`
  and the production sample tiles in `../test_run/` (verified against
  `KuopioDone` PNG alpha); the spec's "LSB-first" wording is inconsistent with
  that reference. Cross-check test locks this in.
- **D16 (Stage 2):** `TileFormat.validate(path, settings=None)` returns bool;
  with settings QET1 also requires matching resolution/scale. Tiling state
  lives hidden at `<dataset>/.heightpipe/tiling_state.json`; resume validity is
  always decided by re-validating the actual tile file. Runner rejects mixing
  `.png` and `.qet1` in one dataset zoom folder.

- **D17 (Stage 3):** `run` default work dir is `<out>/.heightpipe/<name>`
  (hidden; overridable with `--work`). `dry-run` still prepares the DEM into
  that work dir but writes no dataset folder, tiles, or bounds. Tiling failure
  (e.g. QET1 overflow) leaves no `bounds.txt` and orchestrator returns
  `ok=False`. `verify` with `--source` reports max error vs the warped VRT;
  without `--source` it still checks layout, bounds, decode, NoData % and QET1
  quantization grid. `verify` flags QET1 scale mismatch as corrupt.
- **D18 (Stage 3):** CLI `tile` also writes `bounds.txt` on successful tiling
  (same atomic writer) so intermediate prepare+tile use still satisfies the
  output layout contract.
- **D19 (Stage 3 fix):** Tiling state records skipped all-NoData tile coords in
  `empty_tiles`; `verify` excludes them from missing (by re-sampling the source
  when `--source` is given, else via state) and reports `skipped_empty`.
  Without this, real datasets with empty edge tiles falsely failed verify.
  Verified on `../sample_provider_dataset_tiff`: zoom 16 plan 5500 tiles,
  4703 PNG written, 797 empty skipped, 0 failed, verify OK (nodata 3.2%,
  bounds `minX: 10.2727822, minZ: 58.9683846, maxX: 10.5699216,
  maxZ: 59.2462658`, output `out/SampleProvider/`, git-ignored).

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
  `../test_run/`, `../sample_provider_dataset_tiff/`).
- Real-data smoke test command + expected numbers live in `AGENTS.md`
  ("Real-data smoke test"), `README.md` ("Testing"), `PLAN.md` ("Real-data
  smoke test") and `docs/REFERENCE.md`. Outputs go to git-ignored `out/`;
  use `--name SampleProvider` for PNG and a different name (e.g.
  `SampleProviderQ`) for QET1 so formats never mix. The first real PNG run
  exposed the skipped-empty verify bug fixed in D19 — rerun this smoke test
  after every prepare/tile/bounds/verify change.
- GDAL 3.13 raises `RuntimeError` from `SpatialReference.ImportFromWkt` /
  `ImportFromEPSG` instead of returning an error code — `geo/crs.py` wraps
  both in try/except. `band.ComputeStatistics(False)` also raises
  `RuntimeError` for all-NoData bands; `stats.py` treats that as an empty
  raster (returns `None`).
- `gdal.Warp(..., dstSRS="EPSG:3857")` output bounds can extend slightly past
  the source extent (pixel-grid alignment, e.g. 11.905 vs 11.9 lon); this
  matches the reference (bounds come from the warped raster's wgs84Extent),
  so tests allow ~0.01 deg tolerance. `GDAL_PAM_ENABLED=NO` avoids .aux.xml
  sidecars next to sources.
- Tile-range math takes the max_x / min_y edges as exclusive-ish by stepping
  one ULP back in tile-index space, so an extent ending exactly on a tile
  boundary does not include the neighbouring tile.
