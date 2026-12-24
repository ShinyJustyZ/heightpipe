# HeightPipe — Staged Build Plan

> **How to use this plan:** take the first unchecked task in the current stage
> (see `docs/STATUS.md` for the live "next task"), implement it in small
> modules, add tests, run `pytest`, commit `Stage N: <summary>`, then tick the
> box here and update `docs/STATUS.md`. Do not start the next stage until the
> current stage's acceptance criteria pass.
>
> **Ask the user** whenever unsure (requirements, UX, output contract,
> destructive actions, environment problems) and **always ask for GUI feedback
> before marking a GUI task done** (Stages 5–7). Details: `AGENTS.md` →
> "Asking the user & checkpoints". GUI acceptance requires user sign-off.

Build order is strict: every stage ends with runnable code, tests, and a
commit. No stage depends on code from a later stage. GUI work starts only
after the headless core is proven on real data.

---

## Stage 0 — Scaffold & foundations

**Deliverables**
- [x] Repo layout (`src/heightpipe/...`, `tests/...`), `pyproject.toml`,
  `.gitignore`, `README.md`, `AGENTS.md`, `PLAN.md`, `docs/`.
- [x] `core/models.py`: `OutputFormat` (`PNG="png"`, `QET1="qet1"`), `Bounds`
  (WGS84 + `format_bounds_txt()` + validation), `TileRange` (with
  `tile_count`), `DatasetSpec`, `TileStats`, `StageResult`, `ProgressEvent`.
- [x] `core/errors.py`: `HeightPipeError` + specific subclasses.
- [x] `core/events.py`: `ProgressEvent`, `CancelToken`, progress callback type.
- [x] `core/logging_setup.py`: logger config + optional GUI sink callback.
- [x] `core/paths.py`: dataset/tile/bounds path helpers.
- [x] `config/settings.py`: typed settings — `output_format="png"` default,
  `qet1_scale=4`, `zstd_level=3`, `resampling="near"`, `resolution=256`,
  `workers=None`; load/save JSON in per-user config dir.
- [x] `config/defaults.py`: constants (`HALF_CIRCUMFERENCE`, defaults).
- [x] `util/atomic.py`: temp-file + `os.replace` text/bytes writers.
- [x] `util/humanize.py`: bytes/duration/ETA formatting.
- [x] `util/jsonio.py`: `read_json` (BOM-tolerant `utf-8-sig`), atomic write.
- [x] `cli.py`: argparse `--help` + subcommand stubs (exit 2, "not implemented").
- [x] `__main__.py`: calls `cli.main()` until Stage 5.
- [x] Tests: `tests/unit/test_models.py`, `test_settings.py`, `test_atomic.py`,
  `test_events.py`, `test_bounds_format.py`.

**Acceptance:** `python -m pytest -q` passes; `python -m heightpipe.cli --help`
works; settings round-trip in a temp dir; bounds formatting matches the
reference sample; no Qt imports outside `gui/`.

---

## Stage 1 — Raster inspection & preparation (headless)

**Files:** `geo/gdal_env.py`, `geo/inspect.py`, `geo/crs.py`, `geo/nodata.py`,
`geo/fix_flip.py`, `geo/vrt.py`, `geo/warp.py`, `geo/stats.py`, `geo/zoom.py`,
`geo/footprint.py` (tile grid math), `pipeline/prepare_stage.py`, CLI
`inspect`/`prepare`.

**Deliverables**
- [x] `geo/gdal_env.py`: GDAL config (exceptions on, cache, thread safety).
- [x] `geo/inspect.py`: discover `.tif/.tiff/.img` recursively; per-file
  summary (CRS present?, EPSG, pixel size, N-S sign, NoData, bands, size);
  dataset aggregate (common CRS, extent, resolution, min/max).
- [x] `geo/crs.py`: read/set projection on a working copy; transform bounds to
  WGS84; clear error when CRS is missing.
- [x] `geo/nodata.py`: detect missing/incorrect NoData; set on a working copy.
- [x] `geo/fix_flip.py`: detect positive N-S pixel size; rewrite corrected copy
  (never mutate the source by default).
- [x] `geo/vrt.py`: build source VRT (`resolution="highest"`, bilinear,
  VRTNodata = manual value → first source NoData → `nan`).
- [x] `geo/warp.py`: warp VRT to EPSG:3857 (VRT or GTiff at target res).
- [x] `geo/stats.py`: min/max elevation (floor/ceil), feet→metres option.
- [x] `geo/zoom.py`: zoom suggestion `156543.03392 * cos(lat) / 2^z`;
  resolution at zoom.
- [x] `geo/footprint.py`: tile range for a zoom from mercator bounds; tile
  bounds; WGS84 bounds from warped raster.
- [x] `pipeline/prepare_stage.py`: runs the above on a source folder into a
  clean `dem/` working set + `dataset.json` (inputs, CRS, bounds, zoom, stats).
- [x] CLI `inspect` and `prepare` subcommands (JSON output + human summary).

**Acceptance:** on a synthetic GeoTIFF, `prepare` yields a 3857 VRT with correct
bounds/zoom suggestion; flipped/NoData/missing-CRS cases handled on copies; no
source file is mutated.

**Tests:** synthetic raster fixtures in `tmp_path` (written with GDAL); zoom
and tile-range math unit tests; flip/nodata/projection round-trips.

---

## Stage 2 — Formats & tiling core

**Files:** `formats/base.py`, `formats/terrarium.py`, `formats/qet1.py`,
`formats/registry.py`, `tiling/plan.py`, `tiling/sampler.py`,
`tiling/writer.py`, `tiling/state.py`, `tiling/runner.py`, CLI `tile`.

**Deliverables**
- [x] `formats/base.py`: `TileFormat` protocol — `ext`, `encode(elev, nodata,
  path, settings)`, `decode(path) -> (elev, nodata_mask)`, `validate(path)`.
- [x] `formats/terrarium.py`: Terrarium RGBA PNG encode/decode (default).
- [x] `formats/qet1.py`: QET1 encode/decode/header check per `docs/REFERENCE.md`
  (overflow guard; atomic write; scale/level args). Decision D6: self-contained
  implementation from spec; cross-check against the reference codec in tests
  when available.
- [x] `formats/registry.py`: `get_format(name)`; `qet1_available()` probe
  (`zstandard` import); readable error if unavailable.
- [x] `tiling/plan.py`: tile grid from bounds + zoom; empty-range detection.
- [x] `tiling/sampler.py`: 256×256 window read from warped source with
  resampling (`near` default); returns float elevation + nodata mask; empty
  tile detection.
- [x] `tiling/writer.py`: skip all-NoData tiles, atomic write via format,
  resume validity check, per-tile stats.
- [x] `tiling/state.py`: resumable per-dataset state JSON.
- [x] `tiling/runner.py`: `ProcessPoolExecutor` runner, progress events,
  cancel, worker count.
- [x] CLI `tile` subcommand (`--format png|qet1`, `--scale`, `--workers`,
  `--resume`).

**Acceptance:** synthetic DEM tiles correctly in both PNG and QET1; PNG
decodes to source elevation within 1/256 m; QET1 within `1/scale`; empty tiles
skipped; interrupt + rerun resumes to the same tile set; extension matches the
chosen format; QET1 unavailable → clear error, PNG unaffected.

**Tests:** encode/decode round-trip both formats (nodata, negative elevations,
overflow rejection); tile range math; resume behavior; parallel runner on a
tiny fixture; cross-check QET1 against reference codec if present.

---

## Stage 3 — Output layout, bounds file, verification

**Files:** `pipeline/bounds_out.py`, `pipeline/verify_stage.py`,
`pipeline/orchestrator.py`, CLI `run`.

**Deliverables**
- [x] `pipeline/bounds_out.py`: write `<out>/<Name>/bounds.txt` (single line,
  Pterodactyl-compatible, EPSG:4326), only after tiling succeeds.
- [x] `pipeline/verify_stage.py`: expected vs actual tile count, missing tiles,
  NoData %, per-format decode check, QET1 round-trip max error report.
- [x] `pipeline/orchestrator.py`: run prepare → tile → verify; emits events.
- [x] CLI `run` end-to-end: `--source`, `--out`, `--name`, `--format png|qet1`,
  `--zoom`, `--scale`, `--workers`, `--resume`, `--dry-run`.
- [x] Layout compatibility check against `../test_input` expectations (folder
  with bounds txt + numeric zoom dir + `x/y.<ext>`).

**Acceptance:** CLI `run` on a synthetic source produces a dataset folder
accepted by a mock of the processor's folder/bounds/zoom discovery; works for
PNG and QET1; verification report clean; `heights.json` never touched.

**Tests:** bounds.txt parse compatibility; verify catches missing/corrupt
tiles; end-to-end integration test for both formats.

---

## Stage 4 — LiDAR preparation (classified-first)

**Files:** `lidar/discover.py`, `lidar/classification.py`,
`lidar/cloudcompare.py`, `lidar/pdal_ground.py`, `lidar/rasterize.py`,
`lidar/tuning.py`.

**Deliverables**
- [x] `lidar/discover.py`: scan `.las/.laz` recursively; metadata (point
  count, bounds, CRS if present).
- [x] `lidar/classification.py`: `laspy` histogram of classification codes +
  counts; select ground codes/range; fast point filter.
- [x] `lidar/rasterize.py`: ground points → GeoTIFF (grid step, cell min/avg z,
  NoData default −32768) feeding Stage 1.
- [x] `lidar/cloudcompare.py`: headless CLI wrapper (rasterize, optional CSF,
  classified filter), argument validation, error capture.
- [x] `lidar/pdal_ground.py`: optional PDAL CSF backend; graceful "not
  installed" capability check.
- [x] `lidar/tuning.py`: sample-tile selection + run filter variants on a
  subsample (pure API used by the GUI tuning panel later).

**Acceptance:** tiny synthetic LAS (written with `laspy`) classified path
extracts ground points and produces a DEM; wrappers give clear errors when
binaries are absent; unclassified path optional.

**Tests:** classification histogram/filter; LAS fixture end-to-end; wrapper
argument construction (no subprocess); missing-binary handling.

---

## Stage 5 — GUI foundation

> **Status (built, awaiting user review):** implementation + automated
> pre-checks are done; boxes stay unchecked until the user reviews the pages
> and dialogs (launch `.venv\Scripts\python.exe -m heightpipe`, checklist in
> `docs/gui-smoke.md`).

**Files:** `gui/app.py`, `gui/main_window.py`, `gui/workers.py`,
`gui/settings_dialog.py`, `gui/pages/source_page.py`, `inspect_page.py`,
`zoom_page.py`, `run_page.py`, `__main__.py`.

**Deliverables**
- [ ] `gui/app.py` + `__main__.py`: QApplication bootstrap, main window.
- [ ] `gui/main_window.py`: wizard shell (page stack), menu, settings dialog.
- [ ] `gui/workers.py`: Qt ↔ core bridge (progress signals, cancel, error
  dialog); no core logic in GUI.
- [ ] Pages: source (folder(s), dataset name), inspect (summary + one-click
  fixes), zoom (auto zoom, tile count, estimated size, format selector default
  PNG / QET1 opt-in), run (progress, ETA, failures, log pane, cancel/resume).
- [ ] Settings dialog: output format (QET1 disabled if `zstandard` missing),
  QET1 scale + zstd level, workers.

**Acceptance:** GUI runs end-to-end on the synthetic fixture in both formats;
UI stays responsive; cancel stops workers; errors are readable dialogs;
**user has reviewed the pages/dialogs and their feedback is addressed**
(launch instructions + checklist given to the user).

**Tests:** non-GUI tests for worker bridge payloads; manual smoke checklist in
`docs/gui-smoke.md`.

---

## Stage 6 — Preview & maps

> **Status (built, awaiting user review):** preview core, map/tile widgets and
> preview page are implemented and pass automated/offscreen checks; boxes stay
> unchecked until the user reviews the preview/map views and feedback is
> addressed (see `docs/gui-smoke.md`).

**Files:** `preview/hillshade.py`, `preview/colormap.py`, `preview/tiles.py`,
`preview/profile.py`, `gui/widgets/tile_view.py`, `gui/widgets/map_view.py`,
`gui/pages/preview_page.py`.

**Deliverables**
- [ ] `preview/hillshade.py`, `preview/colormap.py`: elevation → RGBA preview.
- [ ] `preview/tiles.py`: decode PNG or QET1 tile into elevation + nodata for
  preview; per-tile stats.
- [ ] `preview/profile.py`: cross-section along a drawn line.
- [ ] `gui/widgets/tile_view.py`: tile preview, zoom/pan, NoData/overflow
  highlighting.
- [ ] `gui/widgets/map_view.py`: tile grid over bounds rectangle, click tile.
- [ ] `gui/pages/preview_page.py`: sample tiles, profile, bounds overlay.

**Acceptance:** preview works for both formats and matches the source DEM
visually; void tiles highlighted; overflow tiles flagged with min/max;
**user has reviewed the preview/map views and their feedback is addressed**.

**Tests:** hillshade/colormap pure functions; QET1 vs PNG decode consistency;
profile interpolation.

---

## Stage 7 — GUI verify & LiDAR tuning panel

> **Status (built, awaiting user review):** verify report/browser, LiDAR tuning
> stage (auto-skipped for raster-only inputs), controllers and offscreen checks
> are implemented; boxes stay unchecked until user review/sign-off.

**Files:** `gui/pages/verify_page.py`, `gui/pages/lidar_page.py`,
`gui/controllers/` (testable controller functions).

**Deliverables**
- [ ] `verify_page.py`: verification report, per-tile error browser, bounds
  display + copy button.
- [ ] `lidar_page.py`: classification code picker (histogram), ground filter
  params (scene, cloth resolution, threshold), sample tile selector,
  run-on-sample with before/after hillshade + profile preview, accept → config.
- [ ] Wire LiDAR stage into the wizard (auto-skipped for pure raster inputs).

**Acceptance:** classified LAS flows through GUI from LAS to tiles + bounds
with preview; unclassified tuning panel shows visible improvement and persists
params; **user has reviewed the verify and LiDAR tuning pages and their
feedback is addressed**.

**Tests:** tuning job API with fake backend; params serialization; controller
logic separated from widgets and tested.

---

## Stage 8 — Polish, docs, packaging

> **Status:** batch 1 (KI-1 … KI-8) fixed and **user-verified** (boxes ticked
> in `docs/KNOWN-ISSUES.md`). Batch 2 (KI-9 … KI-18) and the remaining
> deliverables below are implemented and automated/offscreen-verified; **user
> verification of KI-9 … KI-18 in light + dark mode is pending** (checklist:
> `docs/gui-smoke.md`), so those KNOWN-ISSUES boxes stay open until confirmed.

**Deliverables**
- [x] GUI polish pass: fix deferred issues KI-1 … KI-8 from
  `docs/KNOWN-ISSUES.md` (Windows light + dark mode palettes/popups, proper
  spin-box arrows, inspect-busy indicator, visible checkbox/radio indicators,
  clearer "One-click fixes" guidance, clarify Start vs Resume, more debug
  logs/progress during verification). Verify each in both OS modes; tick the
  boxes in `docs/KNOWN-ISSUES.md`.
- [x] User docs (`README.md` quickstart, PNG vs QET1 notes).
- [x] Robust errors/edge cases: long paths, read-only output, interrupted
  writes, corrupt sources, huge elevation ranges, missing GDAL.
- [x] Performance pass measured on a real dataset (worker defaults, GDAL
  cache, batching, per-tile reads).
- [x] Packaging notes (conda env / PyInstaller) + release checklist.
- [x] Final QA on one real country dataset in both formats.
- [x] Rerun the real-data smoke test (`../sample_provider_dataset_tiff`) and
  record results in `docs/STATUS.md`.
- [ ] Stage 8 batch 2 user verification (KI-9 … KI-18 on screen in light and
  dark mode) — pending; tick `docs/KNOWN-ISSUES.md` KI-9 … KI-18 afterwards.

**Acceptance:** fresh environment installs/runs from README; real dataset
tiles + bounds accepted by the downstream processor; resume after kill works.

---

## Real-data smoke test (carry through Stages 0–8)

Run after any change to `prepare`, tiling, bounds writing or verification, in
addition to `pytest` + ruff. Input (read-only): `../sample_provider_dataset_tiff`
(two EPSG:25833 1 m Float32 GeoTIFFs, 15010×15010 each, NoData `-32767`).
Output goes to git-ignored `out/`.

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m heightpipe.cli run --source "..\sample_provider_dataset_tiff" --out out --name SampleProvider --format png --workers 8 --resume
.venv\Scripts\python.exe -m heightpipe.cli verify --dataset out\SampleProvider --format png --zoom 16
```

Expected/verified (Dec 2026): zoom 16, 5500 planned tiles, 4703 PNG written,
797 all-NoData tiles skipped, 0 failed, verify **OK** (missing=0, corrupt=0,
unexpected=0, bounds_ok=True, nodata≈3.2%), output ≈129 MB, bounds
`minX: 10.2727822, minZ: 58.9683846, maxX: 10.5699216, maxZ: 59.2462658`.
QET1 real-data smoke: rerun with `--format qet1 --scale 4` and a different
`--name` (e.g. `SampleProviderQ`) so formats are never mixed; expect the same
tile accounting, verify OK, and QET1 error ≤ 0.25 m. Details/checklist:
`AGENTS.md` → "Real-data smoke test"; live results: `docs/STATUS.md`.

---

## Risk register (carry through stages)

- **GDAL install friction** → document conda-forge/OSGeo4W; fail early with a
  clear message at startup.
- **Huge elevation range** → direct numpy encoding; no giant LUT.
- **QET1 overflow** → reject tile, report elevation range, suggest lower scale.
- **Windows paths/long paths** → `pathlib`, avoid deep temp paths.
- **Resume correctness** → validate existing tile with the chosen format before
  skipping; never trust existence alone.
- **Memory on large rasters** → per-tile window reads; never load the full DEM.
