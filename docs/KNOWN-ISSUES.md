# KNOWN-ISSUES — deferred GUI / pipeline polish

Issues reported during Stage 5 interactive review (round 2, Windows 11 dark
mode) that were **intentionally not fixed immediately** — the user asked for
them to be recorded and handled later in the polishing stage (Stage 8, or
earlier if the user asks). Keep this file updated as items are fixed; tick a
box only after the fix is verified in both Windows light and dark mode (and add
a regression note to `docs/STATUS.md`).

Status legend: `[ ]` open · `[x]` fixed and verified.

> **Stage 8 batch 1 status (KI-1 … KI-8):** fixed and verified by the user
> ("they all work nicely"). **Stage 8 batch 2 (KI-9 … KI-18):** **verified by
> the user on screen** in Windows light and dark mode ("everything looks right
> to my eyes") and the boxes ticked. The user accepted the app as a whole
> without walking `docs/gui-smoke.md` item by item (the checklist stays as a
> reference/regression sheet). **Follow-up batch (KI-19 … KI-23):** verified
> by the user on screen (map pane "looks really good", zoom fine, "everything
> else looks fine") and ticked; **KI-19** was ticked together with **KI-23**.
> New follow-up feedback is logged as **KI-24 … KI-26** at the bottom of this
> file (implemented, awaiting user verification). Note: KI-15's real-`.las`/
> `.laz`-data part is still untested because no real LiDAR dataset exists on
> this machine (synthetic LAS/LAZ coverage is green).

## Deferred issues (Stage 5 review round 2)

### [x] KI-1 — Windows dark mode: combo-box popups are black-on-black
- **Area:** Settings dialog (Output format, Tile resampling), any `QComboBox`
  popup; also re-check `QMenu`, `QToolTip`, `QMessageBox`, scrollbars and
  disabled controls in Windows dark mode.
- **Reported:** Choosing *tile resampling* or *output format* opens a popup
  whose entries are black text on a black background (unreadable) when
  Windows dark mode is active. The app uses a hand-written light stylesheet
  (`gui/app.py` `STYLESHEET`) while Qt/Windows may apply a dark palette to
  native popups.
- **Expected:** GUI looks correct in **both** Windows light and dark mode.
  Options: force a complete light palette + `Fusion` style on the whole app
  (including popups, `QApplication.setPalette`), style `QComboBox QAbstractItemView`
  / `QComboBox::drop-down` in the stylesheet, or add a proper dark theme that
  follows `QStyleHints.colorScheme()` and applies matching palettes to all
  widgets/popups. Verify Settings dialog combos, menus, dialogs, line edits,
  spin boxes and scrollbars in both OS modes.
- **Also reported (Stage 6–7 review):** blacked-out menu entries appear
  throughout the app (seems mostly universal), and the scrollbar is dark too.
  Treat the theme/palette fix as an app-wide pass, not only the Settings
  dialog.

### [x] KI-2 — Spin-box up/down arrows render as black squares
- **Area:** all integer spin boxes (zoom level, QET1 scale, zstd level, worker
  processes, cell size double spin); Step 2/3/Settings.
- **Reported:** the up/down arrows on the side are black squares instead of
  arrow glyphs.
- **Expected:** proper up/down arrow icons. The current CSS-triangle rules for
  `QSpinBox::up-arrow` / `down-arrow` in `gui/app.py` are not rendered as
  triangles in this Qt/Fusion setup. Use small SVG/PNG arrow assets or Qt
  standard icons, or drop the custom subcontrol styling and let the style draw
  its own arrows (with light/dark-aware colors). Check enabled and disabled
  states.

### [x] KI-3 — Step 2: inspecting state is not noticeable enough
- **Area:** `gui/pages/inspect_page.py` (inspection of the source folder).
- **Reported:** while the dataset is being inspected, there should be a more
  noticeable text/progress bar or similar indicator that inspection is
  currently running (currently only a short status line; the progress bar is
  only used for DEM preparation).
- **Expected:** a clear busy indicator during inspection — e.g. an
  indeterminate `QProgressBar` (`range(0, 0)`) or a prominent "Inspecting
  files…" banner/spinner near the top, disabled controls while inspecting,
  and progress text per file if feasible (optionally emit progress events from
  `inspect_task`).

### [x] KI-4 — Step 2: "Heights are in feet" checkbox is invisible unless checked
- **Area:** Step 2 · One-click fixes · `QCheckBox` "Heights are in feet →
  metres (× 0.3048)".
- **Reported:** the checkbox indicator is completely invisible in the
  unchecked state (only visible when checked).
- **Expected:** visible unchecked indicator with clear border/contrast in
  light and dark mode (style `QCheckBox::indicator` explicitly or fix the
  palette/stylesheet interaction with Fusion).

### [x] KI-5 — Step 2: "One-click fixes" is confusing
- **Area:** Step 2 · Inspect & fixes page wording/structure.
- **Reported:** as a user it is unclear what to do in the "One-click fixes
  (applied to working copies)" section — it looks like required input rather
  than optional fixes.
- **Expected:** make the purpose and required user action obvious, e.g.
  title it "Optional fixes (only if something is wrong)" with a one-line
  explanation, show "No fixes needed — detected EPSG:25833, NoData present,
  raster is north-up" when everything is fine, hide/disable irrelevant fields
  by default, and/or present detected issues with explicit suggested actions
  (Apply EPSG / Use -32768) and a clear "Prepare DEM" primary action.

### [x] KI-6 — Step 3: PNG/QET1 radio dots invisible when unchecked
- **Area:** `gui/pages/zoom_page.py` · `QRadioButton` png_radio/qet1_radio.
- **Reported:** the radio indicator dots for choosing PNG or QET1 are
  invisible except for the checked one.
- **Expected:** visible unchecked radio indicators with clear border/contrast
  in both OS modes (style `QRadioButton::indicator` explicitly or fix the
  style/palette interaction, same root cause likely as KI-4).

### [x] KI-7 — Step 4: unclear difference between "Start" and "Resume"
- **Area:** `gui/pages/run_page.py` buttons/tooltips/copy.
- **Reported:** it is unclear what the difference is between "Start" and
  "Resume (skip valid tiles)".
- **Expected:** clarify semantics in the UI, e.g. primary "Start run" and a
  secondary "Resume interrupted run" with a tooltip/inline explanation
  ("Start writes all tiles fresh; Resume keeps existing valid tiles and only
  renders missing/invalid ones"), show the resume checkbox state or disable
  Resume until a previous run exists for this output. Align wording with the
  CLI (`resume` = skip valid existing tiles, never trust existence alone).

### [x] KI-8 — Step 4: more debug detail/logging, especially during verification
- **Area:** `pipeline/verify_stage.py` / orchestrator / `gui/pages/run_page.py`
  log pane (partly core, not only GUI).
- **Reported:** more debug logs would be welcome in Step 4; the verify step
  takes a while and the Log pane does not show what it is actually doing.
- **Expected:** add progress/log events for the slow verification work (e.g.
  per-N-tiles progress, "decoding tile …", "checking bounds", "sampling
  source", summaries at end) emitted from the core verify stage through the
  existing `ProgressCallback`/logging so both GUI log/status and CLI benefit.
  Check whether the progress bar mapping (`overall_percent`) gives reasonable
  feedback during verify and whether debug-level logging should be exposed in
  the GUI (e.g. a "Debug log" toggle or more INFO logs).

## Deferred issues (Stage 6–7 review)

### [x] KI-9 — Map: show the bounding box of the read source tiles before processing
- **Area:** dataset/preview map widgets (before a run starts; also check the
  Step 6 maps).
- **Reported:** it would be great if a map displayed the bounding box before
  processing somewhere, so the user knows the tiles were read correctly.
- **Expected:** draw the source dataset footprint/bounding box (and per-tile
  extents if available) on the preview map before processing, clearly labelled
  with the bounds, so a wrong/missing tile is obvious up front.
- **Implementation note (Stage 8 batch 2 — implemented, awaiting user verification):**
  `pipeline/source_footprint.py` computes per-file WGS84 footprints from the inspected raster
  extents (`RasterInfo.extent`, now captured during inspection) and LiDAR extents (reprojected
  via `geo.crs.transform_bounds`, EPSG:4326 passed through). Step 2 shows a compact "Source
  footprint map (WGS84)" panel (`gui/widgets/source_footprint_panel.py` + `FootprintView`) with
  per-file labelled boxes, the combined bounds caption and hover tooltips. Step 3 adds a
  "Planned map (before run)" group (`MapView` in planned mode) drawing the planned tile grid,
  the dataset bounds (gold), the source footprints (dashed cyan/violet) and a caption with
  zoom, tile count and `Bounds (WGS84): …`. The Preview map draws the same footprints and its
  own labelled bounds line. A file without a usable CRS cannot be reprojected and is skipped;
  when nothing can be drawn the map falls back to the prepared DEM bounds.

### [x] KI-10 — All maps should have some kind of basemap
- **Area:** every map view in the GUI (dataset preview map, Step 6 maps,
  cross-section/profile map).
- **Reported:** it would be amazing for all the maps to have some kind of
  basemap.
- **Expected:** an optional/toggleable basemap layer (OSM/topo-style or an
  offline-friendly alternative) with proper attribution, zoom/pan support, and
  a graceful no-network fallback (plain grid/background) when offline.
- **Implementation note (Stage 8 batch 2 — implemented, awaiting user verification):**
  optional OpenStreetMap raster basemap layer on all map views (`MapCanvas` →
  `MapView`/`FootprintView`): pure slippy-map math in `gui/basemap.py` (Web-Mercator world
  coordinates, tile zoom/URL/cache-path/visible-tile helpers, `ViewTransform`),
  `BasemapTileStore` in `gui/widgets/basemap_store.py` fetches tiles asynchronously via
  `QNetworkAccessManager` (User-Agent header, redirect policy), caches them on disk under
  `<config_dir>/basemap_cache/<z>/<x>/<y>.png` and loads cached tiles synchronously. Tile
  errors are swallowed; after 3 network failures the store switches to offline mode and every
  map keeps working with a plain dark grid fallback (`Basemap offline — plain grid fallback`
  caption). Proper attribution (`© OpenStreetMap contributors`) is painted whenever the layer
  is enabled. Toggleable per map page ("Basemap (OpenStreetMap)" checkbox) and in Settings
  (`Settings.basemap_enabled`, persisted); `HEIGHTPIPE_BASEMAP=off` disables fetching entirely.
  Unit tests cover the pure math and the offline/disk-cache path; no test touches the network.

### [x] KI-11 — Top dataset map: allow zooming or combine the maps
- **Area:** Step 6 maps (top dataset map + the second/comparison map).
- **Reported:** it would be very nice to be able to zoom into the top dataset
  map as well — or, if possible, combine both maps somehow.
- **Expected:** enable pan/zoom on the top dataset map, or offer a single
  combined map view with both datasets (overlay/toggle/layer switch) while
  keeping the side-by-side comparison usable.
- **Implementation note (Stage 8 batch 2 — implemented, awaiting user verification):**
  chose pan/zoom on the dataset map rather than merging it with the tile preview. `MapView`
  now derives from `MapCanvas`: mouse wheel zooms around the cursor, dragging (any button)
  pans, a plain left click still selects a tile, `R` / "Reset map view (R)" fits the plan
  again, and tooltips follow the tile under the cursor. The tile preview panel below stays a
  separate `TileView` so the side-by-side grid-vs-tile comparison keeps working; clicking a
  cell on the map selects/highlights it in both views.

### [x] KI-12 — Cross-section profile: hover readout on chart and map
- **Area:** cross-section profile chart and its linked map view.
- **Reported:** when hovering in the cross-section profile, it should display
  the point on the map and also the height at that hover point.
- **Expected:** hover over the profile shows a marker/vertical guide, a
  synchronised point marker on the map, and a tooltip/readout with the
  elevation (and distance/coordinate if available).
- **Implementation note (Stage 8 batch 2 — implemented, awaiting user verification):**
  `preview/profile.py` adds `sample_at_distance(profile, distance_m)` (interpolates elevation
  and image-space col/row; NoData stays NoData). `ProfileChart` tracks the mouse, emits
  `hovered(distance_m)` / `hovered(None)` on leave, and paints a dashed vertical guide,
  elevation dot(s) and an in-chart readout box (`12.34 m` + each series' elevation/NoData).
  `TileView.set_hover_point((col, row))` draws a synced orange marker on the tile image. The
  Preview page connects the chart to a readout label and the synced `TileView` marker; the
  LiDAR tuning before/after panel (`TuningResultPanel`) reuses the same chart and marks the
  hovered point on both hillshade views with a before/after readout.

### [x] KI-13 — Step 6: allow sorting by "OK" tiles
- **Area:** Step 6 results table/list (verify/summary view).
- **Reported:** in Step 6 it would be nice to be able to sort by "ok" tiles as
  well.
- **Expected:** make the OK tile count column sortable like the existing
  columns (and keep the sort stable/ascending-descending consistent).
- **Implementation note (Stage 8 batch 2 — implemented, awaiting user verification):**
  the Verify report per-tile browser (`gui/pages/verify_page.py`) is now sortable by clicking
  any column header (tile path, status, source error, QET1 grid error, NoData %, elevation
  range, details); clicking the same header again reverses the direction and the sort
  indicator follows. Pure logic in `gui/controllers/verify_controller.py`:
  `sort_browser_rows(rows, column, descending=False)` (stable, missing numeric values always
  last, status rank puts **OK tiles first** on ascending), `status_rank`, `ok_tile_count`,
  plus an "OK tiles only" filter entry and an `OK N` count in the report summary. The status
  column renders `OK` and the table hint explains the sorting/filtering.

### [x] KI-14 - Step 6: pressing Verify again freezes the app
- **Area:** Step 6 "Verify again" action / verification worker + progress
  handling in the GUI.
- **Reported:** pressing verify again seems to start the progress bar, but
  after a minute or two the whole application freezes. No errors; Windows
  reports "not responding". Task manager shows the app at 8.2% CPU, ~130 MB
  memory stable, 0 MB/s disk. Repro: verify once successfully, then press
  Verify again.
- **Also reported (Stage 8 batch 1 verification):** after repeating
  verification reaches **100%**, the application freezes completely (even
  though the progress bar completes). Must be fixed and verified with a
  repeated verification on the real dataset.
- **Expected:** re-running verification must stay off the GUI thread, cleanly
  finish/cancel any previous worker, and not deadlock/queue another worker or
  flood signals. The app must remain responsive with progress and logs
  updating; check for blocking joins/locks or missing thread cleanup on
  re-verify and add a regression test / manual re-verify smoke step.
- **Implementation note (Stage 8 batch 2 — implemented, awaiting user verification):**
  root cause was **not** a thread deadlock: `VerifyPage`'s `QTableWidget` header used
  `QHeaderView.ResizeToContents` on all columns, so refilling the ~5500-row table on a repeated
  verification recomputed size hints for every cell (quadratic), pinning the GUI thread for
  minutes right after the progress bar hit 100% (the first fill looked fine only because of
  deferred layout). Fixed by giving the browser fixed column widths
  (`TABLE_COLUMN_WIDTHS`, interactive resize + stretched details column) and blocking table
  signals during the refill; refilling 5500 rows now takes ~0.1 s. Also hardened
  `TaskController`: `_on_finished` no longer calls `thread.wait()` on the GUI thread (which
  could stall it) — it quits the worker thread, `deleteLater`s the worker, ignores late queued
  progress from stale workers, cleans up the thread when its `finished` fires and only blocks
  in `wait()` from shutdown. Regression tests: `tests/unit/test_gui_qt_widgets.py`
  (repeated 5500-row `_show_report` under 3 s, repeated `TaskController` runs).
  Real-data verification (offscreen, `out/SampleProvider`): 4 consecutive verify rounds
  without source sampling and 2 consecutive full rounds with source sampling (4703 tiles,
  ~22 s each) all finished OK with a max GUI heartbeat gap of 0.19 s.

### [x] KI-15 — LiDAR data has not been tested yet on real datasets
- **Area:** LiDAR pipeline (`lidar/` discovery, classification, CloudCompare/
  PDAL hooks, rasterisation, tuning; CLI and GUI).
- **Reported:** LiDAR data has not been tested yet on real datasets.
- **Expected:** run the LiDAR path end-to-end on at least one real LAS/LAZ
  dataset (both classified and, if available, unclassified with
  CloudCompare/PDAL), verify the rasterised DEM, tiling output and bounds
  against a known-good reference, and record the results/limitations in
  `docs/STATUS.md`.
- **Implementation note (Stage 8 batch 2 — no real LiDAR data available; synthetic coverage strengthened):**
  searched `C:\Users\stopi\Desktop\qet1`, `C:\Users\stopi\Desktop`, `Documents` and
  `Downloads` for `.las`/`.laz` files — **none exist on this machine**, so a real-data LiDAR
  result cannot be recorded. Strengthened synthetic integration coverage instead:
  `tests/integration/test_lidar_pipeline.py` now also runs a **compressed classified `.laz`**
  through CLI `inspect` + `run --verify-mode fast` (LAZ → laspy ground-class raster → DEM →
  PNG tiles → bounds.txt → fast verify, class-5 outliers ignored), in addition to the existing
  LAS → DEM → PNG/QET1 → bounds → verify end-to-end test, ground-code/range selection and
  missing-CRS tests. CloudCompare and PDAL are still not installed (missing-binary errors and
  argument construction are covered by fake-backend tests); external tuning is unverified on
  real data. Verify on real LiDAR data when a `.las`/`.laz` dataset becomes available.

## Deferred issues (Stage 8 batch 1 verification)

### [x] KI-16 — Group-box header names clip into the box border
- **Area:** every `QGroupBox` heading (e.g. Step 3 "Zoom", "Plan estimate",
  "Output format", "Output layout", and the other wizard pages/dialogs).
- **Reported:** group-box titles sit partly over/clipped by the top border line
  instead of fitting cleanly.
- **Expected:** group-box title text fully legible and visually placed either
  inside the box header area or cleanly above the border (adjust
  `margin-top` / `QGroupBox::title` `subcontrol-position` / background so the
  text does not collide with the border), verified in light and dark mode.
- **Implementation note (Stage 8 batch 2 — implemented, awaiting user verification):**
  group-box titles now sit inside the white box header instead of straddling the border
  (`QGroupBox { margin-top: 0; padding: 26px 10px 10px 10px; }`, `QGroupBox::title
  { subcontrol-origin: border; subcontrol-position: top left; left: 12px; top: 7px; }`).
  While verifying with offscreen screenshots, `apply_wrapping_label_policy` was also fixed to
  keep `heightForWidth` set on wrapped labels (dropping it clipped/overlapped hint labels in
  the Settings dialog). Offscreen screenshots at 1000×900 and 860×700 of every page plus the
  Settings dialog were inspected in the (forced) light palette; dark mode uses the same forced
  palette but was not visually inspected on screen. `test_gui_theme.py` asserts the QSS rules.

### [x] KI-17 — Explain "zstd level" and recommended values
- **Area:** Settings dialog (`QET1 zstd compression level`) and Step 3 zoom
  page (QET1 `zstd level` spin box); optionally CLI help.
- **Reported:** it is unclear what "zstd level" means or which values are
  recommended.
- **Expected:** an inline hint/tooltip explaining what the zstd level controls
  (compression ratio vs speed; tile precision/elevation accuracy is unchanged),
  the allowed range, the default, and rough recommendations (e.g. lower =
  faster / larger files, default balanced; higher = slower / smaller files).
- **Implementation note (Stage 8 batch 2 — implemented, awaiting user verification):**
  `config/defaults.py` defines `DEFAULT_ZSTD_HINT` (level 1–22, default 3; only compression
  changes — lower = faster tiling/larger files, higher = smaller files but slower; tile
  precision is unchanged; 1–5 fast, 3 balanced default, 9–12 smaller, 13+ slow). The text is
  shown as a wrapped inline hint (and tooltip) in the Settings dialog and on the Step 3 QET1
  controls (tooltip on the spin box; the precision/range hint sits directly below the row),
  and the CLI `--zstd-level` help for `tile`/`run` repeats the range, default and guidance.

### [x] KI-18 — Verification in Step 4: explain and allow faster/skip mode
- **Area:** Step 4 run/verify behaviour, Settings/CLI options, docs.
- **Reported:** it needs to be verified how the automatic verification in
  Step 4 works; add an option to reduce or skip it.
- **Expected:** document what post-run verification does (bounds, layout,
  tile decode/NoData, optional per-tile source-error sampling) and add a
  clear user option (default unchanged/full) to run a lighter/faster
  verification or skip the automatic post-run verification entirely, with
  the Verify page still able to verify later. Update tests/CLI/GUI docs.
- **Implementation note (Stage 8 batch 2 — implemented, awaiting user verification):**
  added `Settings.verify_mode` (`full` default / `fast` / `skip`, validated, persisted) and
  `verify_dataset(..., check_source=True)` (fast skips per-tile source resampling while still
  checking bounds/layout/decode/NoData/QET1 grid); `run_pipeline` honours the mode:
  `full` = unchanged, `fast` = same checks without source sampling (adds a note),
  `skip` = no automatic verification, `RunResult.verify=None`, `RunResult.verify_mode="skip"`,
  `verify_skipped=True`, `ok` = tiling + bounds success, plus an explanatory message.
  Exposed in Step 4 ("Post-run verification" combo + inline explanation), Settings dialog and
  CLI (`run --verify-mode full|fast|skip`, `--no-verify` alias); run-page status/summary and
  Verify page handle the skipped case and the Verify page / `verify` command still run a full
  verification later. Real dataset: full verify 29.4 s vs fast 5.4 s for 4703 tiles. Tests
  cover settings validation/round-trip, orchestrator modes, CLI flags, `check_source=False`,
  formatters and verify-page skip text.

## Feedback after Stage 8 batch 2 verification (KI-19 … KI-23 — verified)

Reported by the user after verifying Stage 8 batch 2 on screen (light + dark
mode). Implemented with tests and verified by the user on screen afterwards
(map pane "looks really good", zoom fine, "everything else looks fine");
boxes ticked. Numbers continue from KI-18.

### [x] KI-19 — Dataset maps are too small (squished vertically) — resolved by KI-23
- **Area:** every dataset map view — Step 2 "Source footprint map (WGS84)"
  (`gui/widgets/source_footprint_panel.py` → `FootprintView`), Step 3
  "Planned map (before run)" and the Preview page dataset map (`MapView` in
  `gui/widgets/map_view.py`).
- **Reported:** the Step 2 map is "really squished vertically"; the same size
  problem applies to all things that show the dataset map.
- **Resolution plan (agreed with the user):** do **not** fix this with a
  separate height-cap tweak. The user wants the squished-map problem tackled
  by the broader map-beside-controls layout change in **KI-23** (persistent,
  tall map pane on every page that has a map). Implement and verify together
  with KI-23, then tick both boxes after the user confirms on screen.
- **Expected:** larger, taller map views (a comfortable height for inspecting
  footprints/tiles without feeling squeezed), applied consistently across every
  page that shows a dataset map.
- **Starting point (not investigated yet):** `MapView` hard-caps its height at
  200–300 px (`setMinimumHeight(200)` / `setMaximumHeight(300)`) and
  `FootprintView` at 170–200 px (`setMinimumHeight(170)` / `setMaximumHeight(200)`)
  in `gui/widgets/map_view.py`; `zoom_page.py` also sets a 220 px minimum (the
  `MapView` maximum still wins). Consider a larger minimum/preferred height
  (stretch factor, height-for-width or splitter) instead of a hard 300 px cap.
- **Implementation note (verified by user together with KI-23 — "map on the
  side looks really good"):** fixed as
  part of the KI-23 map-pane layout: `MapView` and `FootprintView` (split to
  `gui/widgets/footprint_view.py`) have only a 240 px minimum and no maximum
  height; they fill the persistent pane (≈575–630 px tall at 1000×900,
  ≈360–430 px at 860×700). Offscreen screenshots confirm the squished map is
  gone on Steps 2/4/6/7; please verify on screen in light and dark mode.

### [x] KI-20 — Tile grid contrast on the light OSM basemap + basemap opacity slider
- **Area:** basemap + tile-grid painting (`gui/widgets/map_canvas.py`,
  `gui/widgets/map_view.py`), map controls on Step 2/3/Preview, possibly
  Settings.
- **Reported:** light status squares on a light OpenStreetMap background have
  "horrible contrast". In other steps the squares turn darker (the user
  presumed because those tiles are actually tiled/written). Also wanted: some
  kind of **opacity slider** so the basemap isn't completely hidden.
- **Expected:** tile/status colours and outlines stay clearly readable over
  the light OSM raster (e.g. darker/more opaque fills, stronger cell outlines
  or a translucent scrim under the grid) while keeping the basemap visible;
  add a user-adjustable basemap opacity (and/or tile-overlay opacity) slider
  on the map views or in Settings, persisted like `Settings.basemap_enabled`.
  Attribution must remain visible.
- **Starting point (not investigated yet):** basemap tiles are drawn first in
  `MapCanvas._paint_basemap` with no opacity applied; `MapView.paint_overlay`
  fills cells with `CELL_ALPHA = 205` over `STATUS_COLORS` (ready `#2f7fc1`,
  planned `#3b6f9c`, empty `#94a3b8`, overflow/failed/missing) and uses a thin
  dark `#0f172a` outline only when cells are ≥ 3 px. Opacity could be applied
  via `painter.setOpacity(...)` while painting the basemap and/or the overlay.
- **Implementation note (verified by user; tile-opacity follow-up is KI-24):**
  `MapCanvas` now has
  `set_basemap_opacity()` (applied only to the basemap pixmap layer; the
  attribution stays fully readable). The persistent map pane has a "Basemap
  opacity" slider (0–100%, default 65%) next to the basemap checkbox / Reset
  view; the value is persisted in `Settings.basemap_opacity` (0..1, validated)
  with a debounced settings save. Tile colours were darkened/saturated
  (`CELL_ALPHA = 190`, ready `#1565b8`, planned `#1b5f97`, empty `#5b6b7f`,
  missing `#ca8a04`, verify statuses too) and the grid outline is a 1 px
  `#0b1220` line whenever cells are ≥ 3 px. Offscreen render over a synthetic
  light basemap looked readable at 65% and 100%; please verify on screen.

### [x] KI-21 — Step 3: high zoom levels make the preview laggy or freeze the app
- **Area:** Step 3 "Zoom & format" (`gui/pages/zoom_page.py`), planned-map
  model (`pipeline/preview_stage.py`), `MapView` painting
  (`gui/widgets/map_view.py`).
- **Reported:** high levels of zoom create so many tiles in the preview that
  the program becomes extremely laggy or freezes entirely.
- **Expected:** changing zoom and panning/hovering the planned map stays
  smooth at any zoom, even when the plan contains a huge number of tiles (no
  freeze/stall). Options: avoid building one model entry per planned tile,
  paint only visible cells from the tile-range math, aggregate/downsample when
  cells are sub-pixel, and/or debounce or cheapen the Step 3 recompute.
- **Starting point (not investigated yet):** `ZoomPage` rebuilds the planned
  `DatasetPreviewModel` on every zoom change, and `MapView.paint_overlay`
  loops over every `model.entries` item (one per planned tile), computing
  `_tile_screen_rect` for each before the visibility test. `draw_grid` is
  already disabled below 3 px per cell, but the per-entry loop still runs on
  every repaint.
- **Implementation note (verified by user — "Zoom is fine"):** Step 3 planned
  maps use `build_planned_map_model()` → `PlannedGridModel` (uniform planned
  colour, no per-tile entries, never calls `iter_tiles`; O(1) for millions of
  tiles). `MapView.paint_overlay` paints only the visible tile range computed
  from the transform, fills the uniform planned grid with one rectangle, and
  aggregates sub-pixel preview/verify cells into pixel buckets.
  `DatasetPreviewModel.entry()` uses an O(1) `_by_tile` map. Regression tests
  in `tests/unit/test_gui_map_pane.py` cover a >1M-tile zoom-22 plan and
  thousands of entries zoomed out (render under 1 s). Please try Step 3 at
  high zoom levels on screen.

### [x] KI-22 — Verify report (Step 6): add a tile map and highlight rows on it
- **Area:** `gui/pages/verify_page.py`, `gui/controllers/verify_controller.py`,
  shared `MapView`.
- **Reported:** it could be nice to have some kind of tile map on the Verify
  report page as well; clicking a row in the per-tile browser should highlight
  that tile on the map.
- **Expected:** a dataset/tile map on the Verify page (per-tile status colours
  for OK / corrupt / missing / unexpected / skipped-empty, pan/zoom + optional
  basemap like the other maps) linked to the per-tile browser: selecting a row
  highlights (and ideally brings into view) the matching tile cell on the map,
  and clicking a tile on the map could select the matching row/filter.
- **Implementation note (verified by user):** the Verify tile map
  lives in the shared right-hand map pane (KI-23) using `MapView`/`MapCanvas`
  pan/zoom/basemap plumbing, with per-tile status colours (OK green, corrupt
  red, missing yellow, unexpected purple, skipped-empty slate) and a
  caption/legend with counts. Selecting a table row highlights the matching
  tile (and centers it if off-screen); clicking a tile selects and scrolls to
  its row (switching the filter to All tile records if the row was hidden).
  Pure model/caption helpers are in `gui/controllers/verify_map.py`; tests in
  `tests/unit/test_gui_map_pane.py` cover both directions. Please verify on
  screen with a real verification report.

### [x] KI-23 — Whole-app layout: persistent map beside the controls (two-pane layout)
- **Area:** overall wizard layout (`gui/main_window.py`, pages), `MapCanvas`/
  `MapView`, page scroll areas, responsive behaviour at 1000×900 and 860×700.
- **Reported / idea:** "Maybe it's worth changing the layout of the whole app?
  A map on the side with the controls on the other?"
- **Decision / status:** the user agreed to try the map-on-the-side idea
  ("let's try that map on the side idea") and wants **KI-19** (squished maps)
  handled by this broader layout change rather than by a separate height-cap
  fix. Treat KI-23 as approved in principle to prototype/implement; confirm
  concrete details with the user where ambiguous (which pages show the map
  pane, what the side pane shows on steps without a dataset map, default pane
  width/splitter behaviour, whether the Verify page map from KI-22 lives in
  this same pane).
- **Expected:** a two-pane wizard layout — the current step's controls on one
  side and a tall, persistent dataset map/preview pane on the other — replacing
  the current single vertical scrolling column with its hard-capped 200–300 px
  maps. This should fix KI-19 on every page that shows a dataset map. Keep the
  per-page basemap toggle (and the KI-20 opacity control) usable, keep the
  pages scrollable on short windows, and keep the layout usable when resized
  to 860×700.
- **Notes:** supersedes the standalone KI-19 fix; overlaps KI-22 (Verify-page
  tile map + row↔tile highlighting) — design the pane so that can plug in
  cleanly. Remember AGENTS.md: ask for on-screen review before ticking the box.
- **Implementation note (verified by user — "map on the side looks really
  good"; covers KI-19):**
  confirmed with the user up front: pane always visible on all steps (source
  footprint on Step 2, planned grid on Step 4, dataset map on Step 6, verify
  map on Step 7 via KI-22; Source/LiDAR/Run show a short placeholder), right
  side ~40% width with a draggable splitter (600/400 px default at 1000×900,
  300 px minimum pane width), Verify map in the same pane. Implemented as
  `gui/widgets/map_pane.py` + `MainWindow` splitter; pages kept their
  `map_view`/`footprint_view` references and signals; the pane toolbar holds
  the basemap toggle, opacity slider (KI-20) and Reset view; pages remain in
  QScrollAreas; the dynamic 6/7-step wizard is unchanged. Offscreen screenshots
  at 1000×900 and 860×700 show the tall map with no clipping; please verify on
  screen in light and dark mode and tell us what you would change.

## Feedback after KI-19 … KI-23 verification (open — KI-24 … KI-26)

Reported by the user after verifying the map-pane batch on screen: the map on
the side "looks really good", zoom is fine, and "everything else looks fine";
three follow-ups (numbers continue from KI-23). Implemented with tests,
awaiting user on-screen verification.

### [ ] KI-24 — Tile overlay opacity slider (reduce the squares' opacity, not the basemap)
- **Area:** map-pane toolbar (`gui/widgets/map_pane.py`), tile painting
  (`gui/widgets/map_view.py`), `Settings` (`config/settings.py`/`defaults.py`).
- **Reported:** "Ah, that's not what I meant by basemap opacity. I meant to
  reduce the opacity of the squares, so you can see what tiles are what
  location on the basemap. But the opacity on openstreetmap does work."
- **Expected:** keep the working basemap opacity slider and add a separate
  tile/square opacity control so the user can fade the status-coloured tile
  cells and see the basemap underneath; persisted like the other map settings.
- **Implementation note (awaiting user verification):** added a second
  "Tile opacity" slider (0–100%, default 75%) below "Basemap opacity" in the
  map-pane toolbar. `MapView.set_tile_opacity()` scales the alpha of all
  status fills (planned/ready/empty/overflow/failed/missing and verify
  statuses) without touching the basemap, attribution, bounds outline or
  grid lines. Persisted as `Settings.tile_opacity` (0..1, validated) with the
  same debounced save as `basemap_opacity`. Offscreen widget tests cover the
  slider, view alpha, and persistence; please check on screen (especially over
  a light OSM basemap).

### [ ] KI-25 — Step 4 Run: show the tile map on the Run step after completion + clearer wording
- **Area:** `gui/pages/run_page.py`, `gui/main_window.py` map-pane wiring.
- **Reported:** "In step 4, I finished the run but the map still didn't
  appear. Is that supposed to happen? The wording implies that the tiles will
  appear after the run is done and it's unclear whether it's in this step or
  the other steps."
- **Expected:** show the finished run's tile map on the Run step in the side
  map pane as soon as the run completes, and make the before-run caption
  explicit that the map appears here after the run finishes (it also stays
  available on the Preview/logical next steps).
- **Implementation note (awaiting user verification):** `RunPage` now owns a
  `MapView` registered in the shared map pane as "Tile map after run".
  `RunPage._sync_map()` clears the map and sets the caption "Tile map appears
  here after the run finishes." before/during the run, and after completion
  builds the dataset preview model from `state.last_run` (written/empty/
  overflow/failed cells + source footprints) with a "Run complete — tile map
  at zoom …" caption; cancelled/failed runs clear it. The map pane no longer
  shows the old Run placeholder. Tests cover the before/after map states and
  MainWindow view switching; please verify on screen.

### [ ] KI-26 — Step 6 Verify report: "Open output folder" button
- **Area:** `gui/pages/verify_page.py`.
- **Reported:** "In step 6, can you add a button that just opens the folder
  where the output is?"
- **Expected:** a button on the Verify report page that opens the dataset
  output folder (the folder with `bounds.txt` and the zoom tile folders) in the
  system file manager; disabled when the folder does not exist yet.
- **Implementation note (awaiting user verification):** added an "Open output
  folder" button next to "Run verification again" (tooltip explains it opens
  the dataset folder). It resolves the report dataset dir (or the current
  verify job output dir), stays disabled until that folder exists, and opens
  it with `QDesktopServices.openUrl(QUrl.fromLocalFile(...))`; if opening
  fails a readable warning is shown. Offscreen test mocks the external open
  call and checks the enabled/disabled behavior; please verify on screen.

## Notes for the polishing pass
- Reproduce with Windows dark mode enabled AND disabled; keep
  `QT_QPA_PLATFORM=offscreen` + `QT_QPA_FONTDIR=C:\Windows\Fonts` screenshot
  checks for light mode, and manually verify dark mode on screen.
- Likely shared root causes: hard-coded light QSS colors vs the Windows dark
  palette on unstyled subcontrols/popups (KI-1, KI-2, KI-4, KI-6).
- KI-10 (basemaps): confirm with the user whether an online tile provider is
  acceptable (attribution + rate limits) or if a bundled offline basemap /
  plain-grid fallback is preferred.
- KI-14 (re-verify freeze): run the real-data PNG smoke (see `AGENTS.md`),
  then press Verify again from the Step 6 page to reproduce and verify the fix.
- After fixing, update `docs/gui-smoke.md` checklist, `docs/STATUS.md`
  (decisions + review log) and commit with a Stage 5/Stage 8 polish message.
