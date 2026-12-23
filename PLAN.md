# HeightPipe — Staged Build Plan

Build order is strict: each stage ends with runnable code, tests, and a commit.
No stage depends on code from a later stage. GUI work starts only after the
headless core is proven on real data.

Legend: **Deliverables** / **Acceptance** / **Tests**.

---

## Stage 0 — Scaffold & foundations

**Deliverables**
- Repo layout (`src/heightpipe/...`, `tests/...`), `pyproject.toml`, `.gitignore`.
- `core/models.py`: `Bounds`, `TileRange`, `DatasetSpec`, `StageResult`,
  `TileStats`, `OutputFormat` enum (`PNG`, `QET1`).
- `core/errors.py`, `core/paths.py`, `core/events.py` (progress event +
  cancel token), `core/logging_setup.py`.
- `config/settings.py`: typed settings with `output_format: "png"` default,
  `qet1_scale=4`, `zstd_level=3`, `resampling="near"`, `workers`;
  load/save to a user config file (TOML/JSON).
- `util/atomic.py` (temp file + `os.replace`), `util/humanize.py`.
- Minimal `cli.py` argument parser stub.

**Acceptance:** `python -m pytest -q` passes; `python -m heightpipe.cli --help`
works; settings round-trip in a temp dir; no Qt imports in core modules.

**Tests:** settings defaults/round-trip; atomic write; event/cancel semantics.

---

## Stage 1 — Raster inspection & preparation (headless)

**Deliverables**
- `geo/gdal_env.py`: GDAL config (cache, exceptions, thread safety).
- `geo/inspect.py`: discover `.tif/.tiff/.img` recursively; per-file summary
  (CRS present?, EPSG, pixel size, N-S sign, nodata, size, bands); dataset
  aggregate summary (common CRS, bounds, resolution, min/max).
- `geo/crs.py`: set/read projection on a working copy; transform bounds to
  WGS84; reject/handle missing CRS with a clear error.
- `geo/nodata.py`: set NoData on a working copy; detect "no nodata defined".
- `geo/fix_flip.py`: detect positive N-S pixel size and rewrite a corrected
  copy (never overwrite the user's source in place by default).
- `geo/vrt.py`: build source VRT (highest resolution, bilinear, VRT NoData
  from manual value or first source, `nan` fallback) and warp to EPSG:3857.
- `geo/stats.py`: min/max elevation (floor/ceil), resolution, feet conversion.
- `geo/zoom.py`: zoom suggestion `156543.03392 * cos(lat) / 2^z`, tile range
  for a zoom, WGS84 bounds of the warped dataset.
- CLI: `inspect`, `prepare` subcommands producing a clean `dem/` working set
  and a `dataset.json` describing it.

**Acceptance:** on a synthetic GeoTIFF, `prepare` yields a 3857 VRT with
correct bounds/zoom suggestion; flipped/nodata/missing-CRS cases are handled
on copies; no source file is mutated.

**Tests:** synthetic raster fixtures (tmp_path, written with GDAL); zoom math
unit tests; flip/nodata/projection round-trips.

---

## Stage 2 — Formats & tiling core

**Deliverables**
- `formats/base.py`: `TileFormat` protocol (`ext`, `encode(elev, nodata, path,
  settings)`, `decode(path)`, `validate(path)`).
- `formats/terrarium.py`: Terrarium RGBA PNG encode/decode (default).
- `formats/qet1_adapter.py`: full QET1 encode/decode/validate (port or wrap
  the reference codec; overflow guard; atomic write). Only importable/usable
  when `zstandard` is available.
- `formats/registry.py`: resolve format by name + capability detection.
- `tiling/plan.py`: tile grid from bounds + zoom; empty-range detection.
- `tiling/sampler.py`: read a 256×256 tile window from the warped source with
  resampling (`near` default), return elevation float array + nodata mask.
- `tiling/writer.py`: skip all-NoData tiles, atomic write, resume validity
  check, per-tile stats collection.
- `tiling/state.py`: resumable state file per dataset (JSON).
- `tiling/runner.py`: `ProcessPoolExecutor` runner, progress callbacks, cancel.
- CLI: `tile` subcommand.

**Acceptance:** a small synthetic DEM tiles correctly in both PNG and QET1;
PNG decodes back to the source elevation within 1/256 m; QET1 within
`1/scale`; empty tiles skipped; interrupt + rerun resumes and produces the
same tile set; extension matches chosen format.

**Tests:** encode/decode round-trip both formats (incl. nodata, negative
elevations, overflow rejection); tile range math; resume behavior; parallel
runner on tiny fixture.

---

## Stage 3 — Output layout, bounds file, verification

**Deliverables**
- `pipeline/bounds_out.py`: write `<out>/<Name>/bounds.txt` in the
  Pterodactyl-compatible single-line format (EPSG:4326), only after success.
- `pipeline/verify_stage.py`: expected vs actual tile count, missing tiles,
  NoData %, format decode check, QET1 round-trip max error report.
- `pipeline/orchestrator.py`: run prepare → tile → verify; emits events.
- `cli.py`: `run` end-to-end command with `--format png|qet1`, `--zoom`,
  `--scale`, `--workers`, `--resume`, `--dry-run`.
- Output folder layout validated against `../test_input` expectations
  (folder containing `bounds.txt` + numeric zoom dir + `x/y.<ext>`).

**Acceptance:** CLI `run` on a synthetic source produces a dataset folder that
a mock of `process_pterodactyl`'s folder/bounds/zoom discovery accepts; works
for PNG and QET1; verification report is clean; no `heights.json` touched.

**Tests:** bounds.txt parse compatibility; verify catches missing/corrupt
tiles; end-to-end integration test for both formats.

---

## Stage 4 — LiDAR preparation (classified-first)

**Deliverables**
- `lidar/discover.py`: scan `.las/.laz` recursively; file metadata (point
  count, bounds, CRS if present).
- `lidar/classification.py`: with `laspy`, histogram of classification codes
  with counts; select ground codes/range; fast point filter.
- `lidar/cloudcompare.py`: headless CLI wrapper (rasterize, optional CSF,
  classified `-FILTER_SF`), path/parameter validation, error capture.
- `lidar/pdal_ground.py`: optional PDAL CSF backend for unclassified data
  (capability detection; graceful "not installed").
- `lidar/rasterize.py`: cloud → GeoTIFF (grid step, nodata default −32768),
  feeding the Stage 1 pipeline.
- `lidar/tuning.py`: pure API for sample-tile selection and running filter
  variants on a subsample (used later by the GUI tuning panel).

**Acceptance:** on a tiny synthetic LAS (written with laspy), classified path
extracts ground points and produces a DEM; CloudCompare/PDAL wrappers fail
with clear messages when binaries are absent; unclassified path is optional.

**Tests:** classification histogram/filter; LAS fixture end-to-end; wrapper
argument construction (no subprocess needed); missing-binary handling.

---

## Stage 5 — GUI foundation

**Deliverables**
- `gui/app.py` + `__main__.py`: QApplication bootstrap, single main window.
- `gui/main_window.py`: wizard shell (pages stack), menu, settings dialog.
- `gui/workers.py`: bridge between Qt and core runners (progress signals,
  cancel, error dialog) — no core logic in GUI.
- `gui/pages/`: `source_page` (pick folder(s), dataset name), `inspect_page`
  (summary + one-click fixes), `zoom_page` (auto zoom, tile count, est. size,
  format selector default PNG with QET1 opt-in), `run_page` (progress, ETA,
  failures list, log pane, cancel/resume).
- Settings dialog: output format (PNG default / QET1 toggle disabled if
  zstandard missing), QET1 scale + zstd level, workers.

**Acceptance:** GUI runs end-to-end on the synthetic fixture in both formats;
UI stays responsive; cancel stops workers; errors shown as readable dialogs.

**Tests:** non-GUI tests for worker bridge payloads; manual smoke checklist in
`docs/gui-smoke.md`.

---

## Stage 6 — Preview & maps

**Deliverables**
- `preview/hillshade.py`, `preview/colormap.py`: elevation array → RGBA preview.
- `preview/tiles.py`: decode a PNG or QET1 tile into elevation + nodata for
  preview; stats per tile.
- `preview/profile.py`: cross-section profile along a drawn line.
- GUI: `widgets/tile_view.py` (tile preview, zoom/pan, nodata + overflow
  highlighting), `widgets/map_view.py` (tile grid over bounds rectangle, click
  tile), `pages/preview_page.py` (sample tiles, profile, bounds overlay).

**Acceptance:** preview works for both formats and matches source DEM
visually; nodata/void tiles highlighted; overflow tiles flagged with min/max.

**Tests:** hillshade/colormap pure functions; QET1 vs PNG decode consistency;
profile interpolation.

---

## Stage 7 — GUI verify & LiDAR tuning panel

**Deliverables**
- `gui/pages/verify_page.py`: verification report, per-tile error browser,
  bounds display + copy button.
- `gui/pages/lidar_page.py`: classification code picker (histogram), ground
  filter params (scene, cloth resolution, threshold), sample tile selector,
  run-on-sample with before/after hillshade + profile preview, accept → config.
- Wire LiDAR stage into wizard (skipped automatically for pure raster inputs).

**Acceptance:** classified dataset flows through GUI from LAS to tiles + bounds
with preview; unclassified tuning panel shows a visible improvement and
persists params.

**Tests:** tuning job API with fake backend; params serialization; GUI logic
separated into testable controller functions.

---

## Stage 8 — Polish, docs, packaging

**Deliverables**
- User docs (`README.md`, quickstart, format notes: PNG vs QET1).
- Robust error messages and edge cases (long paths, read-only output,
  interrupted writes, corrupt sources, huge elevation ranges).
- Performance pass (worker count defaults, GDAL cache, batching) measured on
  a real dataset.
- Packaging decision (conda env / PyInstaller notes) and release checklist.
- Final QA on at least one real country dataset in both formats.

**Acceptance:** fresh environment can install/run from README; real dataset
tiles + bounds accepted by downstream processor; resume after kill works.

---

## Risk register (carry through stages)

- **GDAL install friction** → document conda-forge/OSGeo4W; fail early with a
  clear message at startup.
- **Huge elevation range / LUT-less encoder** → we encode directly with numpy;
  no giant LUT.
- **QET1 overflow** → reject tile, report elevation range, suggest lower scale.
- **Windows paths/long paths** → use `pathlib`, avoid deep temp paths.
- **Resume correctness** → validate existing tile with the chosen format before
  skipping; never trust file existence alone.
- **Memory on large rasters** → per-tile window reads; avoid loading full DEM.
