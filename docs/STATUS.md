# STATUS — live project snapshot

> Update this file whenever a task/stage completes or a decision is made.
> A fresh agent should be able to read `AGENTS.md` + this file and start.

## Current snapshot

- **Phase:** **Stages 0–8 complete.** Stage 5, Stage 6 and Stage 7 are
  user-reviewed and signed off. **Stage 8:** batch 1 (KI-1 … KI-8) and
  batch 2 (KI-9 … KI-18 — pre-run source footprint map, basemap, zoomable map,
  profile hover readout + map sync, sortable OK tiles, re-verify freeze fix,
  real-LiDAR check/synthetic coverage, group-box title fix, zstd hint,
  verification modes) plus README/docs, robustness, performance pass, packaging
  notes and real-data PNG + QET1 QA / resume-after-kill are **user-verified**
  on screen in Windows light and dark mode ("everything looks right to my
  eyes"). All KI-1…KI-26 boxes are verified/closed (old entries compacted in
  `docs/KNOWN-ISSUES.md`); open follow-ups are KI-27…KI-29 (implemented,
  awaiting user on-screen verification in Windows light and dark mode). The
  user accepted the app without walking `docs/gui-smoke.md` item by item.
  **KI-27 … KI-29 implementation (this session, unticked pending verification):**
  - **KI-27 (combo popup phantom row/margin):** `gui/theme.py` `build_style()`
    wraps Fusion in a `QProxyStyle` overriding `SH_ComboBox_Popup → 0`, so
    QComboBox popups are plain list popups sized from real rows; Fusion/QSS
    can no longer leave phantom scroller widgets that clipped rows/added an
    empty bottom entry. Works for popups in plain dialogs and scroll areas;
    long lists (>10) still scroll. Tests in `test_gui_theme_widgets.py`.
  - **KI-28 (spin-box arrow boxes vs blue focus border):** spin boxes split
    from line edits/combos in QSS; 34 px height in normal/focus/disabled,
    arrow buttons inset 1 px (2 px focus) with only up top-right/down
    bottom-right rounded; blue focus border wraps the whole field. QSS checks
    in `test_gui_theme.py`, height tests in `test_gui_theme_widgets.py`.
  - **KI-29 (QET1 advanced/hidden by default):** new persisted
    `Settings.show_advanced_qet1=False` + `effective_output_format()` fallback;
    `gui/format_choices.py` data-driven format catalog; Settings opt-in with
    Shiny/custom-loader explanation hides QET1 combo item, scale/zstd rows and
    notes when off; Step 3 shows only Terrarium PNG ("Works with standard
    T+-") unless opted in, then shows QET1 badged "Advanced · Custom loader
    required" + controls only when selected; no QET1 relics in wizard
    title/status/About/Run fast hint/Verify precision column/output paths;
    old qet1 settings fall back to PNG; CLI `--format qet1` unchanged;
    README/REFERENCE/AGENTS updated; tests in `test_gui_advanced_qet1.py` +
    updated settings/theme/dialog tests. Format cards keep full height inside
    the scroll area (`_refresh_layout` + deferred update on resize).
  - **Tests:** 422 passed, 1 skipped; `ruff check` + `ruff format --check`
    clean. Real-data core pipeline was not changed; GUI QA was offscreen /
    geometry-based (awaiting the user's on-screen light + dark check).
- **Follow-up feedback (KI-19 … KI-23) — verified by the user on screen and
  ticked:** the two-pane map-on-the-side layout (KI-23, covering KI-19),
  Verify-report tile map with row↔tile selection (KI-22), stronger tile-grid
  contrast + basemap opacity slider (KI-20), and the huge-plan Step 3
  performance fix (KI-21). User feedback: map on the side "looks really
  good", zoom is fine, "everything else looks fine". **Follow-up feedback
  KI-24 … KI-26** in `docs/KNOWN-ISSUES.md` (tile overlay opacity slider,
  Run-step tile map + wording, Verify "Open output folder" button) was
  **verified by the user on screen (light and dark mode) and ticked** —
  KI-1…KI-26 are closed.
  **GUI polish batch (style & clarity) — user-verified on screen**
  ("Everything else looks fine"): tinted `#F3F6FA` canvas + white `#E2E8F0`
  8px cards, accent-blue primary /
  subtle-border secondary buttons, 34px rounded inputs with blue focus border,
  slim blue-fill opacity sliders, custom splitter grip handle, top pill stepper
  replacing the bottom-left `Step X of 6` text, stat chips on Steps 2/3/4/6,
  soft green/amber/red status pills and banners (`✓ Ready`, `✓ Verified OK`),
  plain-English source takeaway + rounded elevations, clickable PNG/QET1
  format cards, inline "Copied!" bounds confirmation + highlighted bounds card,
  Run-step "Open output folder", light-ice-blue attribution links, soft slate
  empty-map placeholder with grid/pin art, slate rounded tile preview + Low↔High
  elevation legend, tighter Preview spacing with verified scrollable profile
  chart, Settings short hints, and the Verify map caption skipped-empty double
  count fixed (1594 → 797). Offscreen screenshots reviewed at 1000×900 and
  860×700 on the real `out/SampleProvider` output; user verified the rest on
  screen and supplied three follow-ups (saved as **KI-27 … KI-29**; now
  implemented in `7667640`, awaiting user on-screen verification in light and
  dark mode). Still optional/unverified: LiDAR on a real `.las`/`.laz`
  dataset (none on this machine), real runs of the optional CloudCompare/PDAL
  engines, XYZ/ASC/TIN inputs (future scope).
- **Last commit:** `KI-27..KI-29: popup sizing, spin boxes, advanced QET1
  opt-in` (code + tests + docs). Previous commits: `docs: close GUI polish
  batch, add KI-27..KI-29, trim known issues`, `GUI polish: tinted cards,
  stepper, stat chips, format cards, pills`, `KI-24..KI-26: tile opacity, run
  map, open output folder` and `GUI: basemap cache revalidation, clickable
  attribution, provider settings`.
- **Code state:** Stage 0 core/config/util + Stage 1 `geo/` + Stage 2
  `formats/` + `tiling/` + Stage 3 `pipeline/` + Stage 4 `lidar/` + Stage 5
  GUI foundation + Stage 6 preview (`preview/colormap.py`, `hillshade.py`,
  `tiles.py`, `profile.py`, `gui/widgets/tile_view.py`, `map_view.py`,
  `profile_chart.py`, `gui/pages/preview_page.py`, `pipeline/preview_stage.py`)
  + Stage 7 (`pipeline/tuning_stage.py`, `tuning_presets.py`, `verify_tiles.py`,
  `verify_stage.py`, `gui/controllers/`, tuning widgets/pages, `verify_page.py`,
  dynamic 6/7-step wizard) + **Stage 8 batch 1** (theme/palette/assets, optional
  fixes summary, verify progress/logging, debug log toggle, Start/Resume) +
  **Stage 8 batch 2**: `pipeline/source_footprint.py`, `gui/basemap.py`,
  `gui/widgets/basemap_store.py`, `map_canvas.py`, rewritten `map_view.py`
  (interactive `MapView` + `FootprintView`), `source_footprint_panel.py`,
  `profile_chart.py` hover, `tile_view.py` hover marker, `tuning_result_panel.py`
  hover sync, sortable `verify_page.py` + controller sort/filter helpers,
  `Settings.verify_mode`/`basemap_enabled`, `verify_dataset(check_source=...)`,
  orchestrator verify modes + output-root guard, CLI `--verify-mode`/`--no-verify`,
  `gui/widgets/wrapping.py` height-for-width fix, Settings dialog scrollable
  rewrite, `docs/PACKAGING.md`, rewritten `README.md`. **Follow-up batch
  (KI-19 … KI-23):** `gui/widgets/map_pane.py` (persistent right-hand pane +
  splitter + shared basemap/opacity toolbar + empty placeholders),
  `gui/widgets/footprint_view.py` (split out of `map_view.py`; no height
  caps), `MapView` visible-only / sub-pixel bucketed painting +
  `PlannedGridModel`, `gui/controllers/verify_map.py` (verify map model and
  caption), `VerifyPage` row↔tile map selection, `Settings.basemap_opacity`,
  persisted settings from the map toolbar. **Follow-up batch 2 (KI-24 …
  KI-26):** tile overlay opacity slider (`Settings.tile_opacity`,
  `MapView.set_tile_opacity`), Run-page post-run tile map (`RunPage.map_view`
  / `_sync_map`), Verify-page "Open output folder" button
  (`QDesktopServices`). Tests green (**364 passed, 1 skipped** — the skipped
  test is the non-Windows read-only folder check; includes offscreen
  `tests/unit/test_gui_map_pane.py`), `ruff check` + `ruff format --check`
  clean. Offscreen GUI screenshot review of every page at 1000×900 and
  860×700 in the forced light palette; scripts in temp dir, not committed.
  Real-data PNG smoke rerun (`--resume`, existing output): 0 written, 4703
  existing, 797 empty, 0 failed, independent verify OK.
- **Real-data smoke test (Stage 8 batch 2, fresh outputs):**
  - **PNG** `out/SampleProvider/` — zoom 16, 5500 planned, **4703 written**,
    **797 skipped empty**, **0 failed**; independent verify **OK**
    (missing=0, corrupt=0, unexpected=0, bounds_ok=True, NoData 3.2%),
    output **128,887,905 B tiles** (129 MB; 4704 files incl. bounds),
    bounds `minX: 10.2727822, minZ: 58.9683846, maxX: 10.5699216,
    maxZ: 59.2462658`; fresh `run` 44.4 s with 8 workers (prepare 3.94 s,
    tiling 10.64 s / 517 tiles·s⁻¹, full verify ≈29 s).
  - **QET1** `out/SampleProviderQ/` (`--format qet1 --scale 4`) — same
    5500 / 4703 / 797 / 0 accounting; independent verify **OK** (same checks),
    QET1 max round-trip error **0.250000 m** (= 1/scale, ≤ 0.25 m limit),
    grid residual 0.000000 m; output **39,538,099 B tiles** (39.5 MB; 3.3×
    smaller than PNG); fresh `run` 42.7 s with 8 workers; same bounds.
  - **Resume:** deleted 50 PNG tiles → `run --resume` wrote exactly 50,
    skipped 4653 existing + 797 empty, 0 failed, verify OK. Hard-kill test on a
    fresh name: killed at 11 s with 3253 PNGs written and no `bounds.txt`;
    `--resume` wrote the remaining 1450, kept 3253 existing, skipped 797 empty,
    wrote bounds, verify OK.
  - **Repeated verify (KI-14):** offscreen `MainWindow`/VerifyPage on
    `out/SampleProvider`: 4 consecutive no-source rounds (≈6 s each) and 2
    consecutive full rounds with source sampling (≈22 s each, 4703 tiles) all
    finished OK; max GUI-thread heartbeat gap **0.19 s**; 5500-row table refresh
    ≈0.1 s.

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

### OSM basemap hardening (implemented; local-server + offscreen tests green)

- **Caching/revalidation:** `gui/basemap_cache.py` parses Cache-Control
  (max-age, no-cache, no-store, Age) and Expires; persisted sidecar JSON stores
  `expires_at`, `fetched_at`, `etag`, `last_modified` per tile. Missing usable
  headers default to 7 days; legacy tile files without metadata use their mtime
  + 7 days. Expired tiles send `If-None-Match` and/or `If-Modified-Since`;
  304 keeps bytes and updates expiry/validators; 200 replaces both. Cache is
  per provider host (`basemap_cache/<host>/<z>/<x>/<y>.png|.json`), with old
  root cache readable as legacy OSM only. 304/no-freshness responses do not
  emit repaint signals, and the attribution overlay caches placement, avoiding
  repaint/revalidation loops.
- **Attribution:** `gui/widgets/map_attribution.py` is a rich-text QLabel child
  of `MapCanvas` (all five map views inherit it), bottom-right, word-wrapped
  inside the viewport; OSM credit links to
  `https://www.openstreetmap.org/copyright` and "Report a map issue" to
  `https://www.openstreetmap.org/fixthemap`; link activation goes through
  `QDesktopServices.openUrl`. Settings add `basemap_tile_url`,
  `basemap_attribution`, `basemap_attribution_url`, `basemap_issue_url`
  (validated; settings dialog fields). `MainWindow` builds the store from the
  configured URL and replaces it when the URL changes.
- **User-Agent / HTTP:** User-Agent version comes from installed package
  metadata (`importlib.metadata.version("heightpipe")`, currently 0.1.0).
  `QNetworkRequest.Http2AllowedAttribute` is set true; verified on a real OSM
  map view (`http2_used=True`). Contact URL/email for the User-Agent is still
  an open issue until the future GitHub repo URL exists.
- **Verification:** full suite green (**392 passed, 1 skipped**), ruff clean;
  local-server tests cover fresh/expired/304/updated-200/missing headers/
  Expires/persistence/repaint-loop; offscreen attribution tests cover links,
  geometry and no-repaint; full MainWindow GUI run on Windows verified the
  clickable credit and both link URLs with an intercepted
  `QDesktopServices.openUrl` (real browser launch not automated). Real OSM
  normal-view run cached 12 tiles at zoom 11 over HTTP/2; second run served 10
  fresh from disk and revalidated 2 expired tiles with 304. No prefetch/bulk
  download added.

## Next task (start here)

**KI-27, KI-28 and KI-29 are implemented and tested, waiting for the user's
on-screen verification in Windows light + dark mode** (boxes intentionally
stay `[ ]` until confirmed; tick them and record the result in this file after
the user confirms). Verification checklist for the user:
- **KI-27:** open Settings → Output format, Post-run verification, Tile
  resampling and Step 4/Verify filter combos: popup lists size snugly to their
  real entries (no cut-off rows, empty bottom entry, or scroll arrows for short
  lists). File/Tools/Help menus stay normal.
- **KI-28:** check every integer field (zoom, QET1 scale, zstd, workers,
  Settings, Step 3): 34 px tall; arrow boxes sit cleanly inside the blue focus
  border with only their outer right corners rounded (up = top-right, down =
  bottom-right); hover/disabled look clean.
- **KI-29:** default Settings shows only Terrarium PNG in Output format and
  QET1 scale/zstd rows are absent; Step 3 shows only the PNG card ("Works with
  standard T+-") with no QET1 hints/paths; enable "Show advanced QET1 format"
  in Settings → QET1 card appears badged advanced/custom loader (Shiny custom
  T+- builds, not official) with controls only when QET1 is selected; an old
  settings file with QET1 but opt-in off falls back to PNG safely.

`docs/KNOWN-ISSUES.md` keeps KI-1 … KI-26 in a compact archive list above the
open items; KI-27 … KI-29 include implementation notes pending verification.

Optional / out-of-scope items that remain open:
- No real `.las`/`.laz` dataset exists on this machine: ask the user for one
  to verify the LiDAR path on real data (synthetic LAS/LAZ coverage is green;
  CloudCompare/PDAL are still not installed — external tuning is covered by
  fake-backend tests and shows a readable "not installed" error in the GUI).
- OSM basemap User-Agent contact URL/email: still open until a GitHub repo URL
  exists (version is read from package metadata, currently 0.1.0).
- XYZ/ASC/TIN inputs remain unimplemented future scope.
- A hard-killed run may leave `.hp_tmp_*.tmp` temp files next to outputs
  (ignored by resume).
- `verify_page.py`/`inspect_page.py` exceed the soft ~300-line guideline.

### GUI polish batch (style & clarity — verified by user)

Requested in one batch after KI-26; user allowed hex codes to be interpreted
loosely and asked for judgement where component names were approximate.
**User verification:** "Everything else looks fine" — the batch is accepted
and closed. Three follow-ups from the review were logged in
`docs/KNOWN-ISSUES.md` as KI-27 (combo/menu popup empty entry/bottom margin,
Settings output format worst), KI-28 (spin-box arrow boxes vs blue focus
border; square right side + outer-corner-only rounded arrow boxes) and KI-29
(QET1 hidden-by-default advanced option + PNG-native vs custom-loader wording
+ no QET1 relics in PNG-only mode). They were **not** worked on in the
verification session by explicit request; `docs/KNOWN-ISSUES.md` old closed
entries KI-1 … KI-26 were trimmed to a compact archive list.

- **Look & feel:** QSS rewritten (`gui/theme.py`): `#F3F6FA` canvas, white cards
  (`#E2E8F0` border, 8px radius), `#1D63B8` primary / subtle-border secondary
  buttons with hover/pressed states, 32–34px rounded inputs with `#2563EB`
  focus border, slim 4px blue-fill sliders with round thumbs, styleable table
  headers with more padding. `StyledSplitter`/`GripHandle` draws a 1px divider
  with a centered pill on hover. `WizardStepper` sits right under the header
  (✓ done, active pill; 6 steps for rasters, 7 with LiDAR) and the old
  bottom-left `Step X of 6 — …` label was removed.
- **Clarity:** `StatChips` head-line tiles on Step 2 Prepared DEM, Step 3 Plan
  estimate, Step 4 Result and Step 6 Report; secondary details stay muted
  (`detailLabel`). `StatusBanner` + `StatusPillDelegate` render `✓ OK`/warning/
  error pills in the Files and Verify tables without per-cell widgets (5500-row
  refill stays fast). Step 2 leads with a plain takeaway ("2 terrain files
  covering ~15 × 30 km, 1 m detail, ready to tile"), elevations rounded to
  0.1 m, technical file details muted. Step 3 uses clickable `FormatCard`s and
  softened copy ("Elevation step: 0.25 m · Max height range: ±8,191 m", "1.23 m
  per pixel (near your 1.0 m source)"). Step 6 bounds card renamed "Copy bounds
  for Terra++ / TerraPlusMinus" + highlighted + inline "✓ Copied!" and
  "Empty / NoData area: 3.2%". Step 4 Result gained "Open output folder".
- **Visual fixes:** attribution links `#93C5FD` (palette + inline) on the dark
  bar; Source/LiDAR empty map state is a soft `#EEF2F6` card with grid + pin
  art and friendlier text; Step 5 tile preview `#111827` rounded with a
  Low↔High `ElevationLegend`, tighter vertical spacing and verified scrollable
  profile chart; Verify map caption no longer double-counts skipped-empty tiles
  (`verify_map.py`); Settings `zstd`/post-run verification hints trimmed to one
  short sentence with full details in tooltips.
- **Tests:** new `tests/unit/test_gui_polish_widgets.py` plus updated
  formatting/controller/theme/attribution/widget tests (**402 passed,
  1 skipped**; `ruff check` + `ruff format --check` clean). Offscreen
  screenshots at 1000×900 and 860×700 using the real `out/SampleProvider`
  output verified all pages (stepper, chips, pills, cards, preview
  legend/chart, settings). User verified the batch on screen ("Everything else
  looks fine") — closed; follow-ups KI-27 … KI-29 saved, not worked on.

### Follow-up feedback implementation log (KI-24 … KI-26, verified by user)

**User verification:** the user verified KI-24 (tile opacity slider), KI-25
(Run-step tile map after completion + wording) and KI-26 (Verify "Open output
folder" button) on screen in Windows light and dark mode and asked for them to
be closed; all three boxes are ticked in `docs/KNOWN-ISSUES.md`.

- **KI-24 (tile overlay opacity):** the map-pane toolbar keeps the working
  "Basemap opacity" slider and adds a second "Tile opacity" slider (0–100%,
  default 75%). `MapView.set_tile_opacity()` scales the alpha of every tile
  status fill (planned/ready/empty/overflow/failed/missing and verify
  statuses); the basemap, attribution, bounds outline and grid lines are not
  faded. Persisted as `Settings.tile_opacity` (0..1, validated) with the same
  debounced settings save.
- **KI-25 (Run-step map):** `RunPage` now registers its own `MapView` in the
  shared map pane ("Tile map after run"). Before/during a run it shows the
  caption "Tile map appears here after the run finishes."; after completion
  `_sync_map()` builds the dataset preview model from `state.last_run`
  (ready/empty/overflow/failed cells + source footprints) with a "Run
  complete — tile map …" caption. Cancelled/failed runs clear it.
- **KI-26 (Open output folder):** the Verify report page has an "Open output
  folder" button next to "Run verification again"; it opens the dataset folder
  (bounds.txt + zoom folders) with `QDesktopServices.openUrl`, is disabled
  until that folder exists, and shows a readable warning if opening fails.

### Follow-up feedback implementation log (KI-19 … KI-23, verified by user)

- **KI-23 (approved to try) / KI-19:** `gui/widgets/map_pane.py` adds a
  persistent right-hand map pane beside the wizard controls in a draggable
  `QSplitter` (default ~60/40 = 600/400 px at 1000×900; min pane width 300).
  The pane is always visible: Step 2 source footprint, Step 4 planned map,
  Step 6 dataset map and Step 7 verify tile map swap in the same stack;
  Source, LiDAR tuning and Run show a short placeholder. Per-page map views
  moved into the pane (pages no longer contain map boxes); `MapView` and
  `FootprintView` lost their 200–300 px / 170–200 px height caps and fill the
  pane (≈575–630 px tall at 1000×900, ≈360–430 px at 860×700), fixing the
  squished maps. The pane toolbar carries the basemap toggle, opacity slider
  and Reset view for every map; pages stay in their QScrollAreas and the
  dynamic 6/7-step wizard is unchanged.
- **KI-22:** `VerifyPage` gets a `MapView` in the same side pane showing the
  verify report statuses (OK green, corrupt red, missing yellow, unexpected
  purple, skipped-empty slate) with basemap support and pan/zoom. Selecting a
  table row highlights the tile and centers the view if needed; clicking a
  tile selects/scrolls to its row (switching the filter to All if needed).
  Pure model/caption helpers live in `gui/controllers/verify_map.py`.
- **KI-20:** status fills darkened/saturated (`CELL_ALPHA = 190`, 1 px dark
  grid outline), planned cells use a darker blue; `MapCanvas` gains
  `set_basemap_opacity()` (attribution stays full opacity). Map-pane toolbar
  has a "Basemap opacity" slider (0–100%, default 65%), persisted in
  `Settings.basemap_opacity` (0..1) and saved via a debounced settings write.
- **KI-21:** Step 3 no longer builds a per-tile `DatasetPreviewModel`:
  `build_planned_map_model()` returns a uniform `PlannedGridModel` with no
  entry enumeration (never calls `iter_tiles`; O(1) for millions of tiles).
  `MapView` paints only visible cells computed from tile-range math, uses a
  single rectangle for the uniform planned grid, and aggregates sub-pixel
  cells into buckets; `DatasetPreviewModel.entry()` is now O(1). Regression
  tests in `tests/unit/test_gui_map_pane.py` cover a >1M-tile zoom-22 plan and
  thousands of entries zoomed out.

### Stage 8 review feedback log

**Follow-up batch (KI-19 … KI-23) user verification:** confirmed on screen —
map on the side "looks really good", zoom is fine, "everything else looks
fine". KI-19 (with KI-23), KI-20, KI-21, KI-22 and KI-23 ticked in
`docs/KNOWN-ISSUES.md`. Follow-up feedback logged as KI-24 … KI-26:
- **KI-24:** basemap opacity was not the intended control; user wants to
  reduce the opacity of the tile squares so locations on the basemap show
  through (basemap opacity slider itself works and stays).
- **KI-25:** after finishing a run on Step 4 no map appeared; wording is
  unclear whether the map appears on this step or the next steps — show the
  tile map on the Run step after completion and clarify the caption.
- **KI-26:** Step 6 (Verify report): add a button that opens the output folder.

**Stage 8 batch 2 user verification:** confirmed on screen in Windows light and
dark mode — "everything looks right to my eyes". The user did not walk
`docs/gui-smoke.md` item by item. KI-9 … KI-18 ticked in
`docs/KNOWN-ISSUES.md`; Stage 8 closed and the Stages 5–7 checkboxes in
`PLAN.md` (plus the `Completed` list below) tidied — they had been signed off
earlier but left unticked.

**Follow-up feedback (after batch 2 verification, logged as KI-19 … KI-23):**
- **KI-19:** Step 2 map is really squished vertically; the same map-size issue
  applies to all dataset maps.
- **KI-20:** light tile squares on a light OSM basemap have horrible contrast
  (squares look darker in other steps, presumably because they are tiled); want
  an opacity slider so the basemap isn't completely hidden.
- **KI-21:** Step 3 — high zoom levels create so many tiles in the preview that
  the app becomes extremely laggy or freezes entirely.
- **KI-22:** Step 6 (Verify report) — maybe add a tile map there too; clicking a
  row should highlight the tile on the map.
- **KI-23:** idea for the whole-app layout — map on one side, controls on the
  other.
- **Layout decision (follow-up):** the user agreed to try the map-on-the-side
  idea ("let's try that map on the side idea") and asked that the squished-map
  problem (KI-19) be handled by this broader layout change instead of a
  separate map-height fix. KI-23 is therefore the approved approach covering
  KI-19; concrete details (map pane on which pages, default width/splitter,
  relation to KI-22's Verify map) are still to confirm with the user.

**Batch 2 implementation log (user-verified, see entry above):**

- **KI-9 pre-run footprint map:** `pipeline/source_footprint.py` (per-file WGS84
  footprints; `RasterInfo.extent` now stored during inspection); Step 2
  "Source footprint map (WGS84)" panel; Step 3 "Planned map (before run)";
  Preview map overlays footprints + bounds label.
- **KI-10 basemap:** `gui/basemap.py` (pure slippy-map math, `ViewTransform`),
  `BasemapTileStore` async OSM fetch + disk cache (`<config_dir>/basemap_cache`)
  + offline fallback grid + attribution; per-page toggle and
  `Settings.basemap_enabled`; `HEIGHTPIPE_BASEMAP=off`. No network in tests.
- **KI-11 zoomable map:** `MapCanvas` base gives `MapView`/`FootprintView` wheel
  zoom around cursor, drag pan, click-select, R/reset; tile preview stays
  side-by-side below the map.
- **KI-12 profile hover:** `sample_at_distance` in `preview/profile.py`;
  `ProfileChart` hover guide + readout box + `hovered` signal;
  `TileView.set_hover_point` synced marker; Preview page and LiDAR tuning
  before/after panel both wired.
- **KI-13 sortable OK tiles:** clickable headers on the verify browser table,
  stable pure `sort_browser_rows` (status ascending = OK first, missing numeric
  values last), "OK tiles only" filter, `OK N` in the summary.
- **KI-14 re-verify freeze:** root cause was `QHeaderView.ResizeToContents` on
  the 4700+ row verify table (quadratic size-hint recalculation freezing the
  GUI thread at 100%, not a deadlock). Fixed with fixed column widths + blocked
  signals during refill; `TaskController` cleanup no longer blocks the GUI
  (`wait()` only on shutdown), stale queued progress is ignored. 5500-row
  refresh 0.1 s; real-data repeated verify max heartbeat gap 0.19 s.
- **KI-15 real LiDAR:** no `.las`/`.laz` files exist on this machine (searched
  the repo parent, Desktop, Documents, Downloads) — **no real-data LiDAR result
  is claimed**; added a synthetic compressed classified `.laz` CLI end-to-end
  integration test (laspy ground raster → PNG tiles + bounds + fast verify).
- **KI-16 group-box titles:** QSS title placed inside the box header
  (`padding-top: 26px`, `subcontrol-origin: border`, `top: 7px`); fixed
  `apply_wrapping_label_policy` to keep `heightForWidth` (the missing flag
  caused overlapping hint rows in the Settings dialog); Settings dialog made
  scrollable with a sensible default size. Screenshots inspected at 1000×900
  and 860×700 (light palette via offscreen).
- **KI-17 zstd hint:** `defaults.DEFAULT_ZSTD_HINT` shown in Settings dialog
  (wrapped label + tooltip), Step 3 QET1 controls (tooltip) and CLI help.
- **KI-18 verification modes:** `Settings.verify_mode` full/fast/skip,
  `verify_dataset(check_source=)`, orchestrator modes (`RunResult.verify_mode`,
  `verify_skipped`), Step 4 combo + explanation, Settings combo, CLI
  `--verify-mode`/`--no-verify`, Verify page skip message. Real dataset:
  full verify 29.4 s vs fast 5.4 s for 4703 tiles.
- **Stage 8 remaining items:** README rewritten (quickstart, PNG vs QET1,
  verification modes, status/limitations); `docs/PACKAGING.md` (env/conda/
  PyInstaller notes, assets package data, release checklist); robustness
  (`validate_dataset_name` max 120 chars, `ensure_output_root`, `reset_dem_dir`
  OSError wrapping, short atomic temp prefix, CLI catches OSError, tests in
  `test_robustness.py`); performance pass on the real dataset (below); final
  QA PNG + QET1 + independent verifies + resume + kill/resume (numbers in the
  snapshot above).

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

- [x] Stage 6 Preview & maps **user-reviewed and signed off**:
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
- [x] Stage 7 GUI verify & LiDAR tuning **user-reviewed and signed off**:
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

- [x] Stage 5 GUI foundation **user-reviewed and signed off** (review round 1
  fixes applied; later polish tracked as KI-1 … KI-18 and closed in Stage 8):
  `gui/app.py`, `main_window.py`, `workers.py`, `settings_dialog.py`, `state.py`,
  `formatting.py`, `widgets/wrapping.py`, `pages/*`, `__main__.py` GUI entry;
  `pipeline/planning.py`; pure unit tests (`test_gui_workers.py`,
  `test_gui_formatting.py`, `test_pipeline_planning.py`); manual checklist
  `docs/gui-smoke.md`. Round 1 fixes (see review feedback log above) resolved
  header/footer contrast, menu hover, duplicate titles, page clipping (scroll
  areas + wrapping-label policy), files-table sizing, stray progress bar,
  CRS prose, size-estimate mismatch, tile-coordinate wording, full Result/Log
  content with timestamps, and settings-dialog hints/arrows/contrast.
  Offscreen screenshots at 1000×900 inspected; smoke scripts green.
  Later signed off by the user during the Stage 6–8 review rounds.

- [x] Stage 8 batch 1 (KI-1 … KI-8) **user-verified and ticked** (theme/palette
  forced light, SVG arrows/checks/radio dots, inspecting indicator, optional
  fixes summary, Start vs Resume, verify progress/logs + debug toggle).
- [x] Stage 8 batch 2 (KI-9 … KI-18 + docs/robustness/performance/packaging/QA)
  **user-verified** in light and dark mode — see the batch 2 implementation
  log above; KI-9 … KI-18 are ticked in `docs/KNOWN-ISSUES.md` (the user
  accepted on screen without walking `docs/gui-smoke.md` item by item).
  **Stage 8 is complete.**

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

- **D33 (Stage 8 batch 2, maps/basemap):** all map views derive from
  `MapCanvas` and use normalised Web-Mercator world coordinates `[0,1]²`
  (`gui/basemap.py`: `lonlat_to_world`, `tile_world_rect`, `ViewTransform`).
  `MapView` keeps the tile-grid semantics and gains wheel-zoom/drag-pan/click;
  the tile preview stays a separate `TileView` (side-by-side comparison kept).
  The basemap is optional OSM raster tiles (`https://tile.openstreetmap.org/{z}/
  {x}/{y}.png`, attribution "© OpenStreetMap contributors"), enabled by
  `Settings.basemap_enabled` (default True, toggleable per page), fetched
  asynchronously through `QNetworkAccessManager`, cached under
  `<config_dir>/basemap_cache`, and switched to an offline plain-grid fallback
  after 3 network failures; `HEIGHTPIPE_BASEMAP=off` disables fetching. Unit
  tests never touch the network (pure math + disk cache + widget paint only).
- **D34 (Stage 8 batch 2, source footprint):** footprints come from
  `RasterInfo.extent` (captured in the same GDAL open as the other metadata)
  and `LidarInfo.extent`, reprojected to EPSG:4326 with `geo.crs.transform_bounds`
  (EPSG:4326 passed through, missing CRS skipped). `compute_source_footprints`
  falls back to the prepared DEM bounds (kind `prepared`) when nothing can be
  reprojected.
- **D35 (Stage 8 batch 2, verify modes):** `Settings.verify_mode` ∈
  `full` (default, unchanged), `fast` (`verify_dataset(check_source=False)`: no
  per-tile source resampling), `skip` (no automatic verification;
  `RunResult.verify=None`, `verify_mode="skip"`, `ok` = tiling + bounds only, a
  message explains how to verify later). `verify_dataset(..., check_source=True)`
  is the core switch; manual verification from the Verify page / `verify` CLI
  always runs in full mode. CLI: `run --verify-mode {full,fast,skip}` and
  `--no-verify` (alias for skip, wins if both given). `RunResult.to_dict()`
  includes `verify_mode`.
- **D36 (Stage 8 batch 2, KI-14 root cause):** the re-verify freeze was the
  verify browser table's `QHeaderView.ResizeToContents` (O(rows²) size hints on
  each refill of ~5500 rows), not a thread deadlock. Tables with many rows must
  use fixed/interactive column widths (see `TABLE_COLUMN_WIDTHS`). Independent
  hardening: `TaskController` never blocks the GUI thread in `_on_finished`
  (quit + `deleteLater`, thread cleanup via `_on_thread_finished`; `wait()`
  only for shutdown), ignores stale queued progress from previous workers, and
  `run_tiling`/`verify_dataset` progress stays throttled.
- **D37 (Stage 8 batch 2, verify sorting):** browser sorting is done in pure
  Python (`sort_browser_rows`) instead of `QTableWidget.setSortingEnabled`
  so numeric columns sort numerically, missing numeric values stay last, equal
  keys keep their order (stable), and status ascending ranks OK first then
  skipped_empty then issues. Headers are clickable with a sort indicator;
  `_displayed_rows` remembers the visible order for row selection/details.
- **D38 (Stage 8 batch 2, GUI theming/wrapping):** group boxes put the title
  inside the box header (`QGroupBox { margin-top: 0; padding: 26px 10px 10px;
  }` + `::title { subcontrol-origin: border; subcontrol-position: top left;
  left: 12px; top: 7px; }`). Wrapped labels keep `heightForWidth` set when
  `apply_wrapping_label_policy` switches them to `Ignored` horizontal policy;
  without the flag, form rows only reserved one line and long hints overlapped.
  The Settings dialog content lives in a frameless `QScrollArea` with a
  computed default size so short screens scroll instead of clipping.
- **D39 (Stage 8 batch 2, robustness/performance):** dataset names are limited
  to 120 characters (Windows path budget); `atomic_write_bytes` uses the short
  `.hp_tmp_*.tmp` temp prefix; `run_pipeline` checks/creates the output root
  (`ensure_output_root`) before tiling with a readable `TilingError`, and
  `reset_dem_dir` wraps OSError into `GeoError`; `cli.main` prints `error: ...`
  (exit 1) for OSError too. Performance on the real dataset (12 logical CPUs,
  8–12 workers): prepare 3.94 s, tiling 10.64 s @8 workers (517 tiles/s),
  9.88 s @12, 15.33 s @4, 128.9 MB PNG; QET1 39.5 MB (~3.3× smaller); full
  verify 29.4 s vs fast 5.4 s (4703 tiles); resume of 100 deleted tiles 5.94 s.
  Defaults kept (`workers=None` = all CPUs was fastest; GDAL cache 512 MB;
  no speculative batching changes).
- **D40 (KI-23 layout):** the app uses a right-hand persistent `MapPane` in a
  `QSplitter` (left controls 3 : right map 2, default 600/400 px). The pane is
  shown on every wizard step: Inspect/Zoom/Preview/Verify each register a map
  view and swap it into the pane stack; Source/LiDAR/Run show a short
  placeholder. Map views are owned by their pages (`page.map_view` /
  `inspect_page.footprint_view`) for signal/test compatibility; `MainWindow`
  registers them in `MapPane` and keeps the basemap toggle/opacity applied to
  all views. Pages update the pane caption via `WizardPage.map_caption_changed`.
  `MapView`/`FootprintView` have no maximum height (min 240 px); the pane
  fills the window height.
- **D41 (KI-22 verify map):** the Verify map lives in the same right pane and
  uses the same `MapView`/`MapCanvas` pan/zoom/basemap plumbing with verify
  statuses added to `STATUS_COLORS`. Map rows and tiles are linked both ways:
  row selection → `set_selected` + `ensure_tile_visible`; tile click → select
  and scroll the matching row (filter switches to All if hidden). Legacy
  reports without x/y coordinates simply leave the map empty.
- **D42 (KI-20 contrast/opacity):** `Settings.basemap_opacity` (float 0..1,
  default 0.65) is edited by the map-pane slider (0–100%), applied to every
  `MapCanvas`, and persisted with a 400 ms debounce; the attribution stays at
  full opacity. Status fills use darker colours, `CELL_ALPHA = 190` and a 1 px
  `#0b1220` outline (README/gui checklist colours now match).
- **D43 (KI-21 huge plans):** planned maps use `PlannedGridModel` (uniform
  planned colour, `entries == ()`, `total_tiles == plan.tile_count`, no
  filesystem scan or `iter_tiles`) instead of `build_preview_model`.
  `MapView.paint_overlay` computes visible tile columns/rows from the view
  transform and paints only those; uniform planned grids fill one rectangle;
  sub-pixel preview/verify cells aggregate into pixel buckets. `DatasetPreviewModel`
  builds an O(1) `_by_tile` lookup on construction and needs no per-tile loop
  in `entry()`.
- **D44 (KI-24 tile opacity):** status fills use `MapView._tile_opacity`
  (default `DEFAULT_TILE_OPACITY = 0.75`) instead of the old `CELL_ALPHA`
  constant; `MapView.set_tile_opacity(0..1)` updates only the fill alpha.
  `MapPane` has separate "Basemap opacity" and "Tile opacity" sliders, both
  persisted in `Settings` (`basemap_opacity`, `tile_opacity`) and applied to
  all registered views via duck-typed setters (`set_basemap_opacity`,
  `set_tile_opacity`).
- **D45 (KI-25 Run map):** `RunPage.map_view` is a fifth pane view registered
  as `"run"` / titled "Tile map after run"; `_sync_map()` is called from
  `refresh()`, `_start()` and `_on_outcome()` and builds the preview model
  from `state.last_run` (same statuses as Preview). It is intentionally a
  separate view from `PreviewPage.map_view` so each page owns its model.
- **D46 (KI-26 open folder):** `VerifyPage._output_folder()` resolves the
  report `dataset_dir` (or current verify job dir); the button is enabled only
  when that directory exists and opens it with `QDesktopServices.openUrl`.
  External-open calls are never made in tests (monkeypatched).
- **D47 (GUI polish batch):** new small widgets — `gui/widgets/stat_chips.py`
  (bold value + muted label tiles), `status_pill.py` (`StatusPillDelegate`
  paints pills via item text; no cell widgets; `StatusBanner` tone property),
  `stepper.py` (top pill stepper; `MainWindow._page_short_titles`), `format_card.py`
  (clickable QFrame wrapping the existing `png_radio`/`qet1_radio` so
  `QButtonGroup` semantics and tests stay intact), `elevation_legend.py`,
  `splitter_handle.py` (`StyledSplitter`). Pure text changes live in
  `gui/formatting.py` (`inspection_takeaway`, `prepared_stats`,
  `run_result_stats`, `plan_estimate_stats`, `format_pixel_resolution`) and
  `verify_controller.report_stats`. Verify map caption counts derive from
  per-tile rows when present, falling back to report-level counts only for
  legacy reports (fixes doubled skipped-empty). Theme keeps the KI-16 group-box
  title rules intact (test_gui_theme) and adds QSS for all new object names.
  Run page's `open_folder_button` mirrors VerifyPage's open-folder behavior.

## Known gotchas / hints

- The persistent map pane is assembled in `MainWindow.__init__`: register any
  new page map view with `map_pane.register_view(key, view)` and map the page
  to that key in `_page_map_key`; pages update the caption through
  `WizardPage._set_map_caption(...)`. Do not put map widgets back inside page
  layouts (the old `source_footprint_panel.py` was removed for KI-23). The
  Run step registers its own `"run"` view (KI-25); Source/LiDAR still use the
  placeholder.
- `MapView._cell_color()` derives alpha from `tile_opacity` (no `CELL_ALPHA`
  constant anymore). If you add another view with coloured tiles, implement
  `set_tile_opacity(opacity)` so the map-pane slider reaches it; views
  without it (e.g. `FootprintView`) are simply skipped by `MapPane`.
- Never build a `DatasetPreviewModel` for the Step 3 planned map at high zoom
  (KI-21): use `build_planned_map_model()` / `PlannedGridModel`; the planned
  map must not enumerate per-tile entries or call `iter_tiles()`.
- `MapCanvas.set_basemap_opacity()` is applied only to the basemap pixmap
  layer; attribution and fallback grid stay at full opacity. `MapPane` keeps
  the opacity slider and all views in sync; `MainWindow` persists changes in
  `Settings.basemap_opacity` (default 0.65).
- The verify browser table must never use `QHeaderView.ResizeToContents` (or
  call `setItem` in a loop with it enabled): 5500 rows × 7 columns makes every
  refill quadratic and freezes the GUI thread at 100% (KI-14). Use fixed widths
  + `setUpdatesEnabled(False)` + `blockSignals(True)`; `test_gui_qt_widgets.py`
  guards the refill time (< 3 s; currently ~0.1 s).
- `apply_wrapping_label_policy` must preserve `heightForWidth` on wrapped
  labels (`policy.setHeightForWidth(True)`); `setSizePolicy(Ignored, Preferred)`
  silently drops it and QFormLayout then overlaps multi-line hints.
- Basemap fetching is intentionally best-effort: `BasemapTileStore` only does
  work when `MapView`/`FootprintView` actually paints and the layer is enabled;
  tile errors are swallowed and the store goes offline after 3 network failures.
  Unit/offscreen tests pass `online=False`/`set_basemap(False)` or only use a
  disk-cached tile — never hit the network.
- `HEIGHTPIPE_BASEMAP=off` (or `0/false/no/none`) disables online basemap
  fetching without touching settings. The disk cache lives under the config dir
  (`%APPDATA%/heightpipe/basemap_cache/<z>/<x>/<y>.png`).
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
