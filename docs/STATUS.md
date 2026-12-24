# STATUS — live project snapshot

> Update this file whenever a task/stage completes or a decision is made.
> A fresh agent should be able to read `AGENTS.md` + this file and start.

## Current snapshot

- **Phase:** Stages 0–4 complete; Stage 5 GUI foundation round 1 fixes applied;
  Stages 6–7 built and mostly signed off (user: "They work" — remaining review
  items are logged in `docs/KNOWN-ISSUES.md`). **Stage 8 in progress:** batch 1
  (KI-1 … KI-8) is **user-verified and ticked**; the user added KI-16 (group-box
  title clipping), KI-17 (zstd level explanation) and KI-18 (verification
  reduce/skip option) and reported that repeated verification freezes at 100%
  (added to KI-14). Batch 2 covers KI-9 … KI-18 + the remaining Stage 8
  deliverables (docs/packaging/robustness/performance/QA), delegated to a
  subagent, then user verification.
- **Last commit:** `Stage 6-7: preview/map pages, verify browser and LiDAR tuning`.
- **Code state:** Stage 0 core/config/util + Stage 1 `geo/` + Stage 2
  `formats/` + `tiling/` + Stage 3 `pipeline/` + Stage 4 `lidar/` + Stage 5
  GUI foundation + **Stage 6 preview**: `preview/colormap.py`,
  `preview/hillshade.py`, `preview/tiles.py`, `preview/profile.py`,
  `gui/widgets/tile_view.py`, `map_view.py`, `profile_chart.py`,
  `gui/pages/preview_page.py`, `pipeline/preview_stage.py`; **Stage 7**:
  `pipeline/tuning_stage.py`, `tuning_presets.py`, `pipeline/verify_tiles.py`,
  `pipeline/verify_stage.py` per-tile records, `gui/controllers/` (`preview`,
  `verify`, `lidar`), `gui/widgets/tuning_filter_form.py`,
  `sample_area_selector.py`, `classification_picker.py`,
  `tuning_result_panel.py`, `gui/pages/lidar_page.py`, `verify_page.py`,
  dynamic 6/7-step wizard in `main_window.py` (LiDAR page auto-skipped for pure
  rasters), persisted `Settings.lidar_config`. Tests green (**305 tests**,
  unit + integration), `ruff check` + `ruff format` clean. Offscreen GUI smoke
  flows passed for raster PNG (source→inspect→prepare→run→preview/profile→
  verify/copy bounds), classified LAS (inspect→prepare→LiDAR sample before/
  after + profile→Accept saved config→run→preview→verify), and QET1 overflow
  (failed run exposes red overflow cell + min/max in preview); scripts in temp
  dir, not committed.
- **Real-data smoke test:** verified on `../sample_provider_dataset_tiff`
  (PNG, zoom 16, 5500 planned / 4703 written / 797 empty / 0 failed, verify
  OK, bounds `minX: 10.2727822, minZ: 58.9683846, maxX: 10.5699216,
  maxZ: 59.2462658`, output `out/SampleProvider/`). Re-run after Stage 6–7
  verify changes (with `--resume`): 5500 expected / 0 written / 797 empty /
  4703 existing / 0 failed, verify OK, nodata 3.2%; standalone verify also
  OK (missing=0 corrupt=0 unexpected=0 bounds_ok=True).

## Local environment (verified)

- Windows + PowerShell; repo at `C:\Users\stopi\Desktop\qet1\heightpipe`.
- Available: Git 2.45, uv 0.10.7, uv-managed Python 3.12.12 / 3.13.12 / 3.14.0,
  ruff 0.17, pytest 9.1. System Python 3.10.6 is too old — do not use.
- Verified via uv dry-run on Windows: Python 3.12 resolves `gdal==3.13.4`,
  `PySide6==6.12.1`, `laspy==2.7.0`, `zstandard`, `numpy`, `Pillow` from PyPI.
- Setup (done for this machine's `.venv`): `uv venv --python 3.12`, then
  `uv pip install -e ".[qet1,lidar,dev]"` + GDAL wheel from
  cgohlke/geospatial-wheels (`gdal-3.13.3-cp312-cp312-win_amd64.whl`); run
  all commands via `.venv\Scripts\python.exe` or `uv run ...`.
  Stage 4 added `lazrs==0.9.0` (LAZ backend for laspy) and Stage 5 added
  `PySide6==6.12.1` (with addons/essentials/webengine/pdf) to `.venv`.
- Not installed / not needed: conda, QGIS, CloudCompare, PDAL (external
  engines give clear "not installed" errors).

## Next task (start here)

**Stage 8 batch 1 is user-verified (KI-1 … KI-8 ticked). Batch 2 has been
delegated to a subagent** (KI-9 … KI-15 + newly reported KI-16 … KI-18 plus
the remaining Stage 8 deliverables: README quickstart / PNG-vs-QET1 notes,
robust error/edge cases, real-dataset performance pass, packaging notes +
release checklist, real-country QA and PNG + QET1 smoke). After the subagent
returns its recap:

1. Ask the user to verify KI-9 … KI-18 in both light and dark mode (extend
   `docs/gui-smoke.md` with a batch 2 checklist if the subagent has not yet).
2. Apply feedback, tick the corresponding `docs/KNOWN-ISSUES.md` boxes only
   after user verification, then finish the remaining Stage 8 doc/QA items.
3. Note: external CloudCompare/PDAL CSF engines are still not installed on
   this machine; real classified LiDAR tuning works via `laspy` (verified in
   offscreen smoke), while external tuning is covered by fake-backend tests
   and shows a readable "not installed" error in the GUI.

### Stage 8 review feedback log

**Batch 1 user verification:** all KI-1 … KI-8 fixes confirmed working
("they all work nicely"); KI-1 … KI-8 ticked in `docs/KNOWN-ISSUES.md`. New
requests added to that file: KI-16 (group-box titles clipping into the border),
KI-17 (explain zstd level + recommended values), KI-18 (explain Step 4
verification and add option to reduce/skip it); KI-14 updated with the
"freezes completely after repeated verification reaches 100%" report.

### Stage 5 review feedback log

**Round 1 (user + screenshot review)** — all items addressed in commit
`Stage 5: address GUI review round 1 feedback`:

- Header: `HeightPipe` title and subtitle were white-on-white boxes because a
  global `QWidget { background: … }` QSS rule painted QLabel backgrounds.
  Removed generic QWidget backgrounds, set page/dialog/window backgrounds
  explicitly, header labels transparent; subtitle no longer clipped.
- Footer: step label white box removed (transparent QLabel background); size
  grip disabled + status bar styled so the bottom-right white artifact is
  gone; status bar readout (`Default format: PNG · Workers: auto · Resampling:
  near`) is now visible.
- Menus: added `QMenu` / `QMenu::item` styling so dropdown entries highlight
  on hover with white text on blue; dropdowns no longer blend into the header.
- Window titles: removed `setApplicationDisplayName` so Qt no longer appends
  ` - HeightPipe` (main + Settings dialog titles clean).
- Step 1: Browse results normalized with `Path` (consistent backslashes);
  `editingFinished` normalizes typed paths too; Browse buttons fixed width and
  dataset-name row padded so all three inputs align on the right.
- Step 2/3/4 clipping: every page is wrapped in a `QScrollArea` (widgetResizable,
  transparent viewport, AsNeeded scrollbars); layout margins/spacing compacted;
  default window size now 1000×900 (min 840×620). Group boxes, inputs,
  buttons and labels no longer get squeezed. Wrapping labels use an Ignored
  horizontal size policy so long paths cannot widen pages past the viewport.
- Step 2: files table gets dynamic height (fits 1–2 rows, scrolls beyond),
  fixed columns (name 180 px, details stretch, issues resize-to-contents),
  styled header/corner; `Prepare` progress bar is hidden except during
  preparation (no pre-run 100% bar); prepared DEM auto-scrolls into view;
  summary uses prose CRS text (`EPSG:25833 (consistent across all files)` /
  `missing — enter the EPSG code…`) and clean extent coordinates; LiDAR group
  unchanged; checkbox/radio labels shortened to reduce minimum widths.
- Step 3/4 estimate mismatch: both pages now use `format_bytes` (27.34 KB in
  the test fixture), so the sizes match.
- Step 4: tile status renders as `tile x=34647, y=19360` instead of a
  fraction-looking `tile 34647/19360`; Result panel is fully visible (all
  lines: written/empty/existing/failed, bytes, elapsed, bounds path, verify,
  NoData %, QET1 max error) and auto-scrolls into view; Result format label
  is upper-case (`PNG`/`QET1`); Failures and Log boxes have fixed sensible
  heights so the Log shows several full lines with no clipped text; log lines
  carry timestamps (`%(asctime)s %(levelname)s: …` in `core.logging_setup`
  SinkHandler; GUI lines timestamped too).
- Settings dialog: hint labels wrap (`scale_hint`), disabled spin/combo text
  contrast improved, spin/combo arrows styled with CSS triangles instead of
  boxy defaults, title no longer duplicated.
- Verified offscreen at 1000×900 with `QT_QPA_FONTDIR=C:\Windows\Fonts`
  (readable screenshots) that all four pages, prepared/run-complete states and
  both Settings-dialog states render without clipping; primary buttons blue,
  secondary white, status bar visible. Re-ran unit/integration tests, ruff,
  and the three GUI smoke scripts (raster PNG+QET1, LiDAR + missing CRS,
  settings dialog). Interactive on-screen review by the user is still needed.

**Round 2 (user interactive review, Windows dark mode)** — reported and
**deferred by the user to the polishing stage** (do not implement during
Stages 4/5 unless asked; tracked as KI-1 … KI-8 in `docs/KNOWN-ISSUES.md`):

- KI-1 Windows dark mode: combo-box popup entries in the Settings dialog
  (tile resampling, output format) are black background with black text —
  GUI must work well in both Windows light and dark mode.
- KI-2 integer spin boxes show black squares instead of up/down arrows.
- KI-3 Step 2: inspecting state needs a more noticeable text/progress
  indicator that the dataset is currently being inspected.
- KI-4 Step 2: "Heights are in feet" checkbox is invisible unless checked.
- KI-5 Step 2: "One-click fixes" is confusing — unclear what the user is
  supposed to do there.
- KI-6 Step 3: PNG/QET1 radio dots are invisible except for the checked one.
- KI-7 Step 4: unclear difference between "Start" and "Resume".
- KI-8 Step 4: want more debug logs/detail in the log pane, especially while
  verification runs (partly core verify progress/logging, not only GUI).

Stage 5 implementation summary:
- `gui/app.py`: `create_app()` (Fusion style, `STYLESHEET`) + `main()` (lazy
  PySide6 check with install hint, loads settings, shows MainWindow, can show a
  readable settings-load warning).
- `gui/main_window.py`: header + `QStackedWidget` wizard (Source → Inspect &
  fixes → Zoom & format → Run), Back/Next nav, step label, menu bar (File:
  Choose source folder…/Exit; Tools: Settings… Ctrl+,; Help: About), status
  bar, close-confirmation while a task runs, log-line signal to the run page.
- `gui/workers.py`: pure `PrepareRequest`/`RunRequest` payloads (+
  `to_payload`/`from_payload`, `prepare_request()`, `with_resume()`),
  `WorkerOutcome`, progress/ETA helpers (`stage_label`, `progress_percent`,
  `overall_percent`, `format_progress`, `eta_text`), task functions
  `inspect_task`/`prepare_task`/`run_task` (convert `HeightPipeError`/
  `CancelledError` into outcomes), and the Qt `TaskController` + `_TaskWorker`
  (QThread, progress/finished signals, cooperative `CancelToken`, `wait()`).
- `gui/state.py`: Qt-free `WizardState` (settings, source, output root, name,
  inspection, fixes, LiDAR fields, zoom, prepared) building prepare/run
  requests.
- `gui/formatting.py`: pure text summaries (inspection, file rows, prepared
  DEM, run result).
- `gui/settings_dialog.py`: output format (QET1 item disabled + tooltip when
  `zstandard` unavailable; falls back to PNG), QET1 scale (live precision/range
  hint) + zstd level, workers (0 = Auto), tile resampling; validates, saves via
  `config.settings.save` (per-user settings.json), shows readable error on
  failure.
- `gui/pages/`: `source_page.py` (source folder, dataset name auto-fill,
  output folder, inline status), `inspect_page.py` (summary, files table with
  flags/histogram, EPSG/NoData/-32768/feet fixes, LiDAR group with ground
  classes, engine, cell size/stat/fill, background inspect + prepare with
  progress, prepared-DEM result panel), `zoom_page.py` (suggested zoom + spin,
  Use suggested, tile grid count, resolution, tile span, rough size estimate,
  PNG/QET1 radio with QET1 controls disabled without zstandard, precision
  hint, output layout preview), `run_page.py` (plan line, progress bar,
  elapsed/ETA/tile counter, Start / Resume / Cancel, result panel, failures
  pane, log pane; Ticker `QTimer` 500 ms; uses prepared DEM when zoom is
  unchanged and re-prepares when the zoom was changed on the zoom page).
- `__main__.py`: now launches the GUI; headless CLI stays
  `python -m heightpipe.cli ...`.
- `pipeline/planning.py`: `estimate_plan(bounds, zoom, format, bytes_per_tile?)`
  → `PlanEstimate` (tile count, columns/rows, ground resolution, tile span,
  estimated bytes from `defaults.ESTIMATED_TILE_BYTES`).

Working CLI now:
- `inspect --source DIR [--json]` (rasters and/or LiDAR)
- `prepare --source DIR --work DIR [--name N --epsg E --nodata V --feet --zoom Z]`
  plus LiDAR flags (`--lidar-engine`, `--lidar-codes`, `--lidar-range`,
  `--lidar-grid-step`, `--lidar-stat`, `--lidar-fill`, `--lidar-fill-iterations`,
  `--lidar-scene`, `--lidar-cloth-resolution`, `--lidar-class-threshold`,
  `--cloudcompare`, `--cloudcompare-sf-index`, `--cloudcompare-filter-min/max`)
- `tile --work WORK --out ROOT [--name N --format png|qet1 --scale 4
  --workers W --resume --zoom Z]` (writes bounds.txt after successful tiling)
- `run --source DIR --out ROOT [--work DIR --name N --format png|qet1
  --zoom Z --scale 4 --workers W --resume --dry-run --json]` + LiDAR flags
  (prepare -> tile -> bounds.txt -> verify; default work is
  `<out>/.heightpipe/<name>`)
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
- [x] Stage 4 LiDAR preparation: `lidar/discover.py` (`LidarInfo`,
  `LidarDiscovery`, recursive `.las/.laz` discovery, header metadata, WKT /
  GeoTIFF-key CRS -> EPSG), `lidar/classification.py` (histogram, ASPRS
  names, `ClassSelection` codes/range parsing + `matches`, re-exports point
  filters), `lidar/points.py` (chunked x/y/z/classification reading, boolean
  mask filter), `lidar/options.py` (`RasterizeParams`, `CsfParams`,
  `LidarOptions`, engines `laspy` / `cloudcompare-csf` /
  `cloudcompare-classified` / `pdal-csf`), `lidar/grid.py` + `lidar/geotiff.py`
  + `lidar/rasterize.py` (north-up grid snapping, streaming per-cell
  min/avg accumulator, optional nearest fill, crop to valid extent, atomic
  float32 GeoTIFF with NoData −32768 + EPSG), `lidar/cloudcompare.py`
  (argument construction matching reference flags, discovery via arg/env/PATH,
  subprocess error capture, output move + NoData/projection stamp),
  `lidar/pdal_ground.py` (CSF pipeline JSON, `pdal pipeline` wrapper),
  `lidar/sample.py` + `lidar/variants.py` + `lidar/tuning.py` (sample area,
  deterministic subsample, classified + external variants, fake-backend
  injection). `prepare`/`run`/`inspect` accept LiDAR inputs and flags;
  `prepare_dataset` rasterizes LiDAR into `work/dem/lidar/` before Stage 1;
  `pipeline/inspect_stage.py` combines raster + LiDAR inspection; tests cover
  discover/classification/rasterize/cloudcompare/pdal/tuning and an
  end-to-end LAS -> DEM -> PNG/QET1 tiles + bounds + verify flow.

- [ ] Stage 6 Preview & maps **built, awaiting user review/sign-off**:
  `preview/colormap.py` (terrain ramp, normalization, NoData colors, shade
  blend), `preview/hillshade.py` (illumination, grayscale RGBA, combined
  terrain preview), `preview/tiles.py` (PNG/QET1 decode, per-tile stats and
  QET1 precision metadata), `preview/profile.py` (bilinear/nearest
  cross-section, NoData gaps, default line), `pipeline/preview_stage.py`
  (ready/empty/overflow/failed/missing map model, bounds-fraction overlay),
  `gui/widgets/tile_view.py` (zoom/pan, drag profile, magenta NoData highlight,
  overflow/error message), `map_view.py` (clickable status grid + gold bounds
  rectangle), `profile_chart.py`, `gui/pages/preview_page.py`; tests
  `test_colormap.py`, `test_hillshade.py`, `test_preview_tiles.py`,
  `test_profile.py`, `test_preview_stage.py`, controller tests.
- [ ] Stage 7 GUI verify & LiDAR tuning **built, awaiting user review/sign-off**:
  `pipeline/verify_stage.py` + `verify_tiles.py` per-tile records (status,
  NoData, elevation range, source error, QET1 grid error) and tiling failure
  min/max; `pipeline/tuning_stage.py` + `tuning_presets.py` before/after job
  API with fake-backend injection and serializable params;
  `gui/controllers/` (`preview_controller.py`, `verify_controller.py`,
  `lidar_controller.py`) Qt-free logic; `gui/pages/verify_page.py` (summary,
  per-tile browser/filters, copy bounds, background re-verify);
  `gui/pages/lidar_page.py` + `classification_picker.py`,
  `tuning_filter_form.py`, `sample_area_selector.py`,
  `tuning_result_panel.py` (histogram picker, CSF params, sample presets,
  before/after hillshade + shared profile, Accept → `Settings.lidar_config`);
  dynamic wizard wiring in `main_window.py` (LiDAR step auto-skipped for pure
  rasters); tests `test_tuning_stage.py`, controller/state/config tests,
  updated verify/settings/stage3 integration assertions.

- [ ] Stage 5 GUI foundation **built; review round 1 fixes applied, awaiting
  user sign-off** (do not tick until re-reviewed): `gui/app.py`,
  `main_window.py`, `workers.py`, `settings_dialog.py`, `state.py`,
  `formatting.py`, `widgets/wrapping.py`, `pages/*`, `__main__.py` GUI entry;
  `pipeline/planning.py`; pure unit tests (`test_gui_workers.py`,
  `test_gui_formatting.py`, `test_pipeline_planning.py`); manual checklist
  `docs/gui-smoke.md`. Round 1 fixes (see review feedback log above) resolved
  header/footer contrast, menu hover, duplicate titles, page clipping (scroll
  areas + wrapping-label policy), files-table sizing, stray progress bar,
  CRS prose, size-estimate mismatch, tile-coordinate wording, full Result/Log
  content with timestamps, and settings-dialog hints/arrows/contrast.
  Offscreen screenshots at 1000×900 inspected; smoke scripts green.
  Interactive on-screen re-review by the user is the remaining step.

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

- **D20 (Stage 4):** LiDAR preparation is classified-first via `laspy`
  (`engine="laspy"`, default ground code 2 = ASPRS ground). `prepare_dataset`
  discovers `.las/.laz` alongside rasters, rasterizes each file to
  `<work>/dem/lidar/NNNN_<stem>.tif` (north-up grid snapped outward to
  `grid_step`, default 1.0; per-cell `min` default or `avg`; NoData `-32768`;
  optional `empty_fill="nearest"` with 2 iterations; cropped to valid extent)
  and feeds those GeoTIFFs into the existing Stage 1 VRT/warp pipeline. LAS
  CRS comes from `LASF_Projection` WKT (record 2112) or GeoTIFF GeoKeys
  (record 34735); missing CRS requires `--epsg` exactly like rasters.
  Selection flags: `--lidar-codes` (e.g. `2` or `2,5`) or `--lidar-range`
  (inclusive `MIN-MAX`; mutually exclusive with codes). No matching points ->
  `LidarError` listing available classes/counts.
- **D21 (Stage 4):** External engines are optional and only used when chosen:
  `cloudcompare-csf` / `cloudcompare-classified` (reference CLI flags:
  `-SILENT -O -GLOBAL_SHIFT AUTO <file> [-CSF ... | -AUTO_SAVE OFF
  -SET_ACTIVE_SF i -FILTER_SF min max] -RASTERIZE -GRID_STEP s -VERT_DIR 2
  -PROJ MIN|AVG -SF_PROJ AVG -EMPTY_FILL INTERP -OUTPUT_RASTER_Z`) and
  `pdal-csf` (`readers.las -> filters.csf -> filters.range
  Classification[2:2] -> writers.gdal`). Executables are found via explicit
  option, `HEIGHTPIPE_CLOUDCOMPARE` / `HEIGHTPIPE_PDAL`, then PATH; missing
  binaries raise `ExternalToolError` with install hints before any output is
  written. CloudCompare/PDAL are not installed on this machine, so only
  argument construction, discovery and failure capture are tested (no real
  engine run verified).
- **D22 (Stage 4):** `laspy` is imported lazily in `lidar/discover.py`;
  `lazrs` added to the `lidar` optional extra and installed in `.venv` so
  `.laz` files work. `lidar/` also adds small helper modules beyond the PLAN
  list (`options.py`, `points.py`, `grid.py`, `geotiff.py`, `sample.py`,
  `variants.py`) to keep every `.py` file under ~300 lines while preserving
  imports from the PLAN-named modules (`classification`/`rasterize`/`tuning`
  re-export moved names). `LidarOptions` / `ClassSelection` / `RasterizeParams`
  / `CsfParams` / `TuningVariant` support `to_dict`/`from_dict` for Stage 7
  persistence.

- **D23 (Stage 5):** GUI architecture — PySide6 only under `gui/`; pages are
  Qt widgets driven by a Qt-free `WizardState`; all heavy work runs in a
  `TaskController` (QThread + `_TaskWorker`) calling pure task functions in
  `gui/workers.py` that wrap `prepare_dataset` / `run_pipeline` /
  `inspect_inputs`; progress arrives via Qt signals from a `ProgressCallback`;
  cancel uses the core `CancelToken`; logging uses `configure_logging(sink=...)`
  forwarded through a queued `MainWindow.log_line` signal. Core never imports
  Qt. `gui/` imports only `pipeline`/`core`/`config`/`formats`-adjacent public
  helpers (plus its own modules), never `geo/`/`tiling/`/`lidar/` internals
  directly, except `config.settings.qet1_available` for display and
  `config.settings.load/save`.
- **D24 (Stage 5):** Wizard flow and defaults — step 1 collects source folder,
  dataset name (auto-filled from folder until edited) and output root
  (default `Path.cwd()/"out"`); work dir is `<out>/.heightpipe/<name>`. Step 2
  inspects in a background thread with classification histograms, applies
  fixes via `PrepareRequest` (EPSG only required when missing/inconsistent,
  NoData override, feet→metres, LiDAR ground classes `2` default, engine
  `laspy` default and only `laspy`/`cloudcompare-csf`/`pdal-csf` exposed in
  the Stage 5 combo, cell size 1.0, cell value min/avg, empty fill
  nodata/nearest) and builds the DEM before Next is allowed. Step 3 defaults
  to the suggested zoom, recalculates tile count/resolution/rough size
  (PNG 28 KB/tile, QET1 9 KB/tile heuristics), PNG first with QET1 opt-in
  (disabled with tooltip/hint when `zstandard` is missing), and writes the
  chosen format/scale/zstd into `state.settings` for the run. Step 4 runs
  with the prepared DEM when the chosen zoom equals the prepared zoom, else
  re-prepares through `run_pipeline(zoom=...)`; Start = resume off, Resume =
  resume on; Cancel cancels the token and keeps valid tiles. Settings dialog
  saves through `config.settings.save` (errors shown, never crashes).
- **D25 (Stage 5):** `python -m heightpipe` now launches the GUI; the
  headless CLI remains `python -m heightpipe.cli`. `python -m heightpipe.cli`
  tests unaffected. `pyproject.toml` `lidar` extra now also lists `lazrs`.

- **D26 (Stage 5 review round 1):** Global QSS must not set background on
  `QWidget` (it paints every QLabel/QCheckBox and causes white boxes on the
  dark header/footer). Pages live in frameless `QScrollArea`s with transparent
  viewport styled via the app stylesheet (never `viewport().setStyleSheet`,
  which cascades to and breaks child button backgrounds). Word-wrapped labels
  get `QSizePolicy.Ignored` horizontally so long paths do not force page width.
  Default window is 1000×900 (min 840×620). The `prepare` progress bar is
  only shown while preparing; log sink lines are timestamped in
  `core/logging_setup.py`; tile progress messages are rendered as
  `tile x=…, y=…` by `gui/workers.format_progress`.

- **D27 (Stage 5 review round 2, deferred):** the user asked to **not**
  implement the round 2 polish issues now; they belong to the polishing stage
  (Stage 8) or later. All eight items are logged in `docs/KNOWN-ISSUES.md`
  (KI-1 dark-mode popups/palette for both Windows modes, KI-2 real spin-box
  arrow glyphs, KI-3 clearer Step 2 inspecting indicator, KI-4 visible
  unchecked "feet" checkbox, KI-5 clearer "One-click fixes" purpose/guidance,
  KI-6 visible unchecked PNG/QET1 radio indicators, KI-7 explain Start vs
  Resume, KI-8 more Step 4/verify debug progress & logs). Likely shared root
  causes: hard-coded light QSS colors vs Windows dark palette on unstyled
  subcontrols/popups. Stage 5 code was not changed for these.

- **D28 (Stage 6):** Preview is pure `numpy`/Pillow (no matplotlib/Qt in
  `preview/`): `render_preview` combines a terrain hypsometric ramp with a
  northwest-lit hillshade; NoData is transparent by default or magenta
  highlight `(230,45,160,190)` for tile views. `load_tile` infers PNG/QET1
  from suffix, computes per-tile stats, and reports QET1 scale/error limit/grid
  residual. Profiles use pixel-center `(col,row)` coordinates with bilinear
  interpolation (NoData contributes a gap) and distance = pixel distance ×
  cell size. Preview map model lives in `pipeline/preview_stage.py` (reads
  tiling state + filesystem) and classifies planned tiles as ready/empty/
  overflow/failed/missing; `TileOutcome.to_failure_dict()` now stores
  `min_elevation`/`max_elevation` so overflow tiles show their range.
- **D29 (Stage 6-7 wizard):** Wizard is dynamic: Source → Inspect & fixes →
  LiDAR tuning (only when `WizardState.has_lidar()`, auto-skipped for pure
  rasters) → Zoom & format → Run → Preview & map → Verify report. Page
  headings/numbering are updated from `MainWindow` (`set_step_heading`), and
  RunPage.validate requires a non-dry `state.last_run` before Preview/Verify.
  After a run, `state.last_run` / `state.verify_report` feed Preview and
  Verify; Run can still be re-run later.
- **D30 (Stage 7 tuning):** `pipeline/tuning_stage.py` adds a before/after job
  API: baseline grid from all sample points + one candidate filter (laspy
  selected classes, CloudCompare QCSF, or PDAL CSF) with optional injected
  `external_runner` for tests; external failures return a readable
  `after.error` instead of crashing. Sample presets are center + four clamped
  corners. GUI-controller logic is Qt-free under `gui/controllers/`. Accept
  persists only parameter values (no source paths) in
  `Settings.lidar_config` (validated dict, atomic JSON) and applies engine/
  selection/CSF/raster fields to `WizardState` for the run/inspect pages.
- **D31 (Stage 6-7 verify):** `VerifyReport.tiles` stores a `TileVerifyResult`
  per expected/actual tile (`ok`, `corrupt`, `missing`, `unexpected`,
  `skipped_empty`) with per-tile NoData/elevation/error stats; `to_dict()`
  includes them. Verify page defaults its filter to "Issues only" when issues
  exist, otherwise "All tile records"; bounds copy uses the on-disk
  `bounds.txt` text when available.
- **D32 (Stage 8 batch 1):** theme fix forces one complete light `QPalette` +
  Fusion + stylesheet for the whole app (including popups, `QMessageBox`,
  menus, scrollbars) so Windows light/dark mode render identically; SVG arrow
  / check / radio-dot glyphs live in `gui/assets/` (package-data in
  `pyproject.toml`). Step 2 presents an "Optional fixes" summary computed by
  pure `gui.formatting.fixes_overview()` and hides irrelevant EPSG/NoData/flip
  rows; the inspect page shows an indeterminate "Inspecting files…" bar;
  Start = fresh run, Resume is enabled when tiles already exist in the output
  folder (`formatting.dataset_has_tiles`). Verification emits throttled
  `verify` progress events (`pipeline/verify_progress.py`, mapped to 93–100%
  in `overall_percent`), INFO milestone logs and DEBUG per-tile logs
  (`pipeline/verify_checks.py`, split from `verify_stage.py`); the Run page
  Log group has a "Debug log" checkbox that reconfigures the GUI sink between
  INFO and DEBUG. Automated tests added: `test_gui_theme.py`, fixes-overview /
  dataset-has-tiles, verify progress/cancel/log tests; real-data PNG smoke
  rerun OK (existing 4703 tiles, 0 failed, verify OK). KI boxes remain open
  until the user verifies light + dark mode.

## Known gotchas / hints

- Qt `QLabel` word-wrap + scroll areas: changing a multi-line label after the
  page is shown can leave the group height stale (text clipped/overlapped) even
  after `activate()` on the page layout. Use `gui/widgets/wrapping.relayout`
  (recursively activates descendant layouts) and process events; Verify/Preview
  and LiDAR result panels call it after dynamic text/result updates.
- Offscreen GUI smoke scripts that trigger a failed run must suppress
  `QMessageBox.warning` (modal dialogs block the script); the overflow preview
  flow does this in its temporary driver. `QTimer.singleShot(0, scroll_into_view)`
  brings the LiDAR tuning result panel into view after a sample run.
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
- LiDAR grid convention: `col = floor((x - origin_x) / step)`,
  `row = floor((origin_y - y) / step)` (north-up), max-edge indices clipped to
  the last cell, then the grid is cropped to the valid bounding box. Points
  exactly on a grid line therefore land in the right/upper cell; synthetic
  fixtures use cell-centre coordinates (`+0.5`).
- `python -m heightpipe` starts the GUI from Stage 5 on; the headless CLI is
  `python -m heightpipe.cli ...`. PySide6 is installed in `.venv`
  (`PySide6==6.12.1`); `QT_QPA_PLATFORM=offscreen` works for smoke scripts.
- GUI + Windows multiprocessing: the GUI calls `run_pipeline` from a worker
  thread, and tiling with `workers=None`/auto uses `ProcessPoolExecutor`
  (spawn). Any script that drives the GUI/`run_task` on Windows MUST guard its
  entry point with `if __name__ == "__main__":` (the real entry
  `heightpipe/__main__.py` does), otherwise spawned children re-run the
  script and hang. For fast GUI smoke runs set `workers: 1` in settings or
  keep the guard in the driver script.
- GUI log pane uses `configure_logging(level=INFO, stream=False, sink=...)`
  installed by `MainWindow`; calling `configure_logging` elsewhere (CLI/tests)
  replaces those owned handlers.
- Tile-range math takes the max_x / min_y edges as exclusive-ish by stepping
  one ULP back in tile-index space, so an extent ending exactly on a tile
  boundary does not include the neighbouring tile.
