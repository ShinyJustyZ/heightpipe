# KNOWN-ISSUES — deferred GUI / pipeline polish

Issues reported during Stage 5 interactive review (round 2, Windows 11 dark
mode) that were **intentionally not fixed immediately** — the user asked for
them to be recorded and handled later in the polishing stage (Stage 8, or
earlier if the user asks). Keep this file updated as items are fixed; tick a
box only after the fix is verified in both Windows light and dark mode (and add
a regression note to `docs/STATUS.md`).

Status legend: `[ ]` open · `[x]` fixed and verified.

> **Stage 8 batch 1 status (KI-1 … KI-8):** fixed and verified by the user
> ("they all work nicely"). **Batch 2 (KI-9 … KI-18)** is the remaining open
> work; items are ticked only after user verification.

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

### [ ] KI-9 — Map: show the bounding box of the read source tiles before processing
- **Area:** dataset/preview map widgets (before a run starts; also check the
  Step 6 maps).
- **Reported:** it would be great if a map displayed the bounding box before
  processing somewhere, so the user knows the tiles were read correctly.
- **Expected:** draw the source dataset footprint/bounding box (and per-tile
  extents if available) on the preview map before processing, clearly labelled
  with the bounds, so a wrong/missing tile is obvious up front.

### [ ] KI-10 — All maps should have some kind of basemap
- **Area:** every map view in the GUI (dataset preview map, Step 6 maps,
  cross-section/profile map).
- **Reported:** it would be amazing for all the maps to have some kind of
  basemap.
- **Expected:** an optional/toggleable basemap layer (OSM/topo-style or an
  offline-friendly alternative) with proper attribution, zoom/pan support, and
  a graceful no-network fallback (plain grid/background) when offline.

### [ ] KI-11 — Top dataset map: allow zooming or combine the maps
- **Area:** Step 6 maps (top dataset map + the second/comparison map).
- **Reported:** it would be very nice to be able to zoom into the top dataset
  map as well — or, if possible, combine both maps somehow.
- **Expected:** enable pan/zoom on the top dataset map, or offer a single
  combined map view with both datasets (overlay/toggle/layer switch) while
  keeping the side-by-side comparison usable.

### [ ] KI-12 — Cross-section profile: hover readout on chart and map
- **Area:** cross-section profile chart and its linked map view.
- **Reported:** when hovering in the cross-section profile, it should display
  the point on the map and also the height at that hover point.
- **Expected:** hover over the profile shows a marker/vertical guide, a
  synchronised point marker on the map, and a tooltip/readout with the
  elevation (and distance/coordinate if available).

### [ ] KI-13 — Step 6: allow sorting by "OK" tiles
- **Area:** Step 6 results table/list (verify/summary view).
- **Reported:** in Step 6 it would be nice to be able to sort by "ok" tiles as
  well.
- **Expected:** make the OK tile count column sortable like the existing
  columns (and keep the sort stable/ascending-descending consistent).

### [ ] KI-14 - Step 6: pressing Verify again freezes the app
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

### [ ] KI-15 — LiDAR data has not been tested yet on real datasets
- **Area:** LiDAR pipeline (`lidar/` discovery, classification, CloudCompare/
  PDAL hooks, rasterisation, tuning; CLI and GUI).
- **Reported:** LiDAR data has not been tested yet on real datasets.
- **Expected:** run the LiDAR path end-to-end on at least one real LAS/LAZ
  dataset (both classified and, if available, unclassified with
  CloudCompare/PDAL), verify the rasterised DEM, tiling output and bounds
  against a known-good reference, and record the results/limitations in
  `docs/STATUS.md`.

## Deferred issues (Stage 8 batch 1 verification)

### [ ] KI-16 — Group-box header names clip into the box border
- **Area:** every `QGroupBox` heading (e.g. Step 3 "Zoom", "Plan estimate",
  "Output format", "Output layout", and the other wizard pages/dialogs).
- **Reported:** group-box titles sit partly over/clipped by the top border line
  instead of fitting cleanly.
- **Expected:** group-box title text fully legible and visually placed either
  inside the box header area or cleanly above the border (adjust
  `margin-top` / `QGroupBox::title` `subcontrol-position` / background so the
  text does not collide with the border), verified in light and dark mode.

### [ ] KI-17 — Explain "zstd level" and recommended values
- **Area:** Settings dialog (`QET1 zstd compression level`) and Step 3 zoom
  page (QET1 `zstd level` spin box); optionally CLI help.
- **Reported:** it is unclear what "zstd level" means or which values are
  recommended.
- **Expected:** an inline hint/tooltip explaining what the zstd level controls
  (compression ratio vs speed; tile precision/elevation accuracy is unchanged),
  the allowed range, the default, and rough recommendations (e.g. lower =
  faster / larger files, default balanced; higher = slower / smaller files).

### [ ] KI-18 — Verification in Step 4: explain and allow faster/skip mode
- **Area:** Step 4 run/verify behaviour, Settings/CLI options, docs.
- **Reported:** it needs to be verified how the automatic verification in
  Step 4 works; add an option to reduce or skip it.
- **Expected:** document what post-run verification does (bounds, layout,
  tile decode/NoData, optional per-tile source-error sampling) and add a
  clear user option (default unchanged/full) to run a lighter/faster
  verification or skip the automatic post-run verification entirely, with
  the Verify page still able to verify later. Update tests/CLI/GUI docs.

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
