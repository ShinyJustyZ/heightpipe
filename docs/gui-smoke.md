# GUI manual smoke checklist (Stages 5–7)

Launch the desktop app from the repo root (PowerShell):

```powershell
.venv\Scripts\python.exe -m heightpipe
```

The headless CLI is unchanged: `.venv\Scripts\python.exe -m heightpipe.cli --help`.
Settings are stored in `%APPDATA%\heightpipe\settings.json` (override the folder
with `HEIGHTPIPE_CONFIG_DIR` for a throwaway test profile).

Test inputs: use any small raster folder (e.g. `..\sample_provider_dataset_tiff`
is large — the first prepare/warp takes a while; a small synthetic GeoTIFF is
faster) and/or a classified `.las`/`.laz` folder.

Layout note: the window opens at 1000×900 (minimum 840×620). Each wizard page
is scrollable; on shorter windows or at step 2 after the Prepared DEM panel
appears, use the page's vertical scrollbar. Menus/dialogs use the same theme.

## Round 1 review fixes (please confirm these are gone)

- Header banner: white readable `HeightPipe` title + subtitle on dark blue (no
  white boxes); no duplicated app name in window/dialog titles.
- Footer: step label sits directly on the grey bar (no white patch), no white
  square in the bottom-right corner, and the status bar shows
  `Default format: … · Workers: … · Resampling: …`.
- Menus: dropdown items highlight on hover; dropdowns do not blend into the
  header.
- No crushed/clipped boxes on steps 2 and 3: all inputs, buttons, radio
  options, plan estimate lines, summaries, files table rows and Prepared DEM
  lines are fully readable (scroll the page if needed).
- Step 1: source/output paths use the same `\` separators and all three text
  fields share the same right edge.
- Step 2: summary reads in prose (`CRS: EPSG:25833 (consistent across all
  files)`); no `100%` progress bar before preparation; Prepared DEM scrolls
  into view after preparing.
- Step 3/4: size estimate matches on both pages; status text shows
  `tile x=…, y=…`; Result shows all lines including tiles/bytes/bounds/verify/
  NoData with upper-case format; Failures and Log are readable with
  timestamped log lines.
- Settings dialog: hints wrap, disabled values are readable, spin/combo
  arrows look clean.

## Deferred polish issues (round 2 — do not re-report)

Known issues reported in round 2 (Windows dark-mode combo popups, spin arrows,
Step 2 inspecting indicator, invisible unchecked checkbox/radio indicators,
confusing "One-click fixes", Start vs Resume wording, more debug logs during
verification) are tracked in [`KNOWN-ISSUES.md`](KNOWN-ISSUES.md) (KI-1 … KI-8)
and were addressed in Stage 8 batch 1. Please verify them using the checklist
below.

## Stage 8 batch 1 verification (KI-1 … KI-8 — please verify in light AND dark mode)

Reproduce with Windows **dark mode enabled and disabled**. Launch with
`.venv\Scripts\python.exe -m heightpipe` and check:

- **KI-1 (theme/popups, light + dark):** open **Tools → Settings…** and open
  both combo-box popups (Output format, Tile resampling) — entries are readable
  (white popup, dark text, blue selected row), not black-on-black. Check
  `File`/`Tools`/`Help` menus, tooltips, message boxes, line edits, spin boxes,
  disabled controls, checkboxes/radios and scrollbars (page + log pane) on
  every step; none are blacked-out or dark-themed.
- **KI-2 (spin arrows):** zoom (Step 3), QET1 scale/zstd level, worker
  processes and DEM cell size spin boxes show proper up/down chevron arrows
  (enabled and disabled), not black squares.
- **KI-3 (Step 2 inspecting):** after **Next →** on a source folder, while the
  summary is still loading, a prominent **"Inspecting files…"** label and
  animated indeterminate progress bar appear under the status line, fixes are
  disabled during inspection, and the indicator disappears when the summary
  arrives.
- **KI-4 (feet checkbox):** on Step 2, the **"Convert heights from feet to
  metres (optional, × 0.3048)"** checkbox has a clearly visible empty square
  when unchecked, and a white check mark on blue when checked (disabled state
  readable too).
- **KI-5 (optional fixes):** Step 2's group is titled **"Optional fixes (only if
  something is wrong)"**, explains fixes apply only to working copies, and
  shows either:
  - `No fixes needed — EPSG:25833 is consistent, NoData is set, rasters are
    north-up.` with the EPSG/NoData/flip rows hidden, or
  - `Action needed: …` with only the relevant rows visible (try a raster with
    missing CRS, missing NoData, or a flipped raster). The primary action
    remains **Prepare DEM with these fixes**.
- **KI-6 (PNG/QET1 radios):** on Step 3, both radio indicators are visible; the
  unchecked one is an empty circle with a clear border (not vanished), and the
  checked one shows a white dot on blue.
- **KI-7 (Start vs Resume):** on Step 4, the buttons read **Start run** and
  **Resume interrupted run**, the hint under them explains the difference, and
  **Resume** is disabled until that output folder contains tiles (cancel a run
  or complete one to see it enable). Tooltips repeat the semantics; CLI
  `--resume` keeps the same meaning.
- **KI-8 (verify logs/progress):** during tiling/verification the Log pane
  shows stage transitions and INFO verify milestones (`verify: checking
  bounds.txt`, `layout …`, `checked N/M tile(s)`, final `verify: OK …`);
  the status line/progress bar advance during verification; the **Debug log
  (verbose, e.g. one line per verified tile)** checkbox in the Log group adds
  DEBUG lines (per-tile decode). On **Verify report**, **Run verification
  again** shows a determinate percent progress bar/status instead of a stalled
  message.

Report anything that still looks wrong (with the OS mode and which screen).

## 1. Source page

- [ ] App opens on **1 · Source data** with the header, step label and menu bar
      (File / Tools / Help) visible.
- [ ] **Browse…** on *Source folder* picks a folder; *Dataset name* auto-fills
      with the folder name until you type your own.
- [ ] *Output folder* defaults to `out` under the current directory; the hint
      under the form shows `<output>/<dataset>`.
- [ ] A missing source folder shows an inline red status message; clicking
      **Next →** stays on the page with a readable dialog.
- [ ] An invalid dataset name (e.g. `bad/name`) is refused with a clear message.
- [ ] Clicking **Next →** with a valid folder moves to step 2 and the status
      shows "Inspecting source folder…".

## 2. Inspect & fixes page

- [ ] Summary shows input type (Raster / LiDAR / mixed), file counts, CRS and
      extent; the files table lists each file with details and issues
      (`no CRS`, `flipped — fixed on working copy`, `missing NoData`, or `OK`).
- [ ] LiDAR sources show point counts and a `classes: 2 ground: N, …`
      histogram in the files table, and the **LiDAR to DEM** group appears
      (ground classification, engine, cell size, cell value, empty cells).
- [ ] Raster sources: **Assign EPSG** is enabled only when CRS is missing or
      inconsistent; a consistent CRS shows `Detected EPSG:…` and a disabled
      field.
- [ ] One-click fixes: **Use -32768** / **Clear** on NoData, feet→metres
      checkbox, flipped-rasters note.
- [ ] Missing CRS with an empty EPSG field: clicking **Prepare DEM with these
      fixes** shows a readable message asking for the EPSG code.
- [ ] Entering an EPSG (e.g. `25833`) lets prepare run; flipped rasters and a
      manual NoData override are applied to working copies only (source files
      unchanged; result panel lists the applied fixes).
- [ ] LiDAR class selection works (e.g. `2` for ground, `5` or `1-2`); a class
      that matches nothing shows the available classes in the error dialog.
- [ ] Progress bar/label updates while inspecting/preparing; the UI stays
      responsive (window can be moved/repainted).
- [ ] **Prepare DEM** result panel shows bounds, suggested zoom, DEM
      resolution, elevation range, fixes, warnings, working folder.
- [ ] **Next →** is refused with a clear message until the DEM is prepared.

## 3. Zoom & format page

- [ ] Zoom spin starts at the auto-suggested zoom; **Use suggested** resets it.
- [ ] Changing zoom immediately updates tile count (grid columns × rows),
      ground resolution, tile span, estimated size and the output layout paths.
- [ ] Format: **Terrarium PNG** is selected by default; **QET1** can be
      selected and enables scale/zstd controls with a precision/range hint
      (±8191.75 m at scale 4).
- [ ] If `zstandard` is not installed, the QET1 radio is disabled with a
      tooltip/hint and PNG still works.
- [ ] Output layout shows `<out>/<name>/bounds.txt` and the
      `<zoom>/<x>/<y>.png|.qet1` pattern.
- [ ] **Next →** advances to the run page.

## 4. Run page

- [ ] Plan line shows source, output folder, format, zoom, planned tiles,
      estimated size, workers.
- [ ] **Start** runs in the background: progress bar advances, status line
      shows the current stage/message, elapsed time ticks, ETA appears during
      tiling, tile counter updates; the window stays responsive.
- [ ] **Cancel** mid-run stops cooperatively ("Cancelling…"), then reports
      cancelled and keeps valid tiles; **Resume (skip valid tiles)** continues
      and finishes.
- [ ] On completion the Result panel shows output, format/zoom/planned tiles,
      written/empty/existing/failed counts, bytes, elapsed, `bounds.txt` path,
      verify OK/FAILED, NoData % and (QET1) max error.
- [ ] Failures box lists failed tiles (if any) with reasons; Log pane shows
      timestamped core log lines.
- [ ] Output folder contains `bounds.txt` plus `<zoom>/<x>/<y>.png` (or
      `.qet1`) and never mixes extensions.
- [ ] Running PNG then QET1 with the same dataset name is refused (choose a
      different dataset name).
- [ ] Changing the zoom after preparing (go Back to step 3, pick another zoom)
      and starting a run re-prepares the DEM at the new zoom.

## 5. Settings dialog (Tools → Settings… or Ctrl+,)

- [ ] Output format, QET1 scale (with live precision/range hint), zstd level,
      worker processes (0 = Auto / all CPUs), tile resampling.
- [ ] QET1 is disabled with an explanation when `zstandard` is missing.
- [ ] OK validates and saves to the per-user settings file; the status bar
      updates (default format/workers/resampling); the zoom page reflects a
      new default format; Cancel discards changes.
- [ ] Invalid values are refused with a readable dialog (never a crash).

## 6. Preview & map (Stage 6 — please review)

- [ ] After a successful run, **Next →** opens **Preview & map** (Step 6 of 6
      for raster input / Step 6 of 7 for LiDAR input). The dataset map shows
      the planned tile grid; the gold rectangle marks the dataset bounds.
- [ ] Tile map colours: blue = written tiles, grey = skipped empty tiles,
      red = overflow rejections, orange = failed, yellow = missing; the legend
      is described in the intro/selected-tile line.
- [ ] Clicking a blue tile loads its preview (PNG and QET1 both work): terrain
      colours + hillshade, magenta NoData pixels when **Highlight NoData** is
      checked, and a stats line with format/zoom/size/elevation range/NoData %
      (QET1 shows scale + quantization limit).
- [ ] Mouse wheel zooms, right/middle-drag pans, **Reset zoom/pan (R)** fits the
      image again; the preview stays sharp.
- [ ] Left-drag on a tile draws a cyan/yellow profile line; the cross-section
      chart and line length/elevation range/NoData % update. Drag across a
      NoData region to confirm the chart breaks the line.
- [ ] For a QET1 overflow run (e.g. elevations above ±8191.75 m at scale 4),
      **Next →** still opens Preview: red cell(s) are visible, clicking one
      shows “overflow (rejected)”, the reason, and **Elevation range:
      min..max m** in the map info and preview message; no misleading image is
      shown.
- [ ] Check look & feel at 1000×900 and resized smaller: map, controls, tile
      view, stats and profile chart are readable; page scrolls vertically when
      needed.
- [ ] **Please try it and tell me what you'd change — layout, wording, colours,
      interaction, anything confusing.**

## 7. Verify report & LiDAR tuning (Stage 7 — please review)

### Verify report

- [ ] After Run, **Next →** opens **Verify report** with a summary line
      (OK/FAILED, dataset path, format/zoom, expected/actual tiles, skipped
      empty, missing/corrupt/unexpected, bounds, NoData %, elevation range,
      source max error, QET1 max error/limit if applicable, issues).
- [ ] **Bounds (EPSG:4326 — bounds.txt)** shows the single-line bounds and
      **Copy bounds** copies it to the clipboard (status line confirms).
- [ ] **Per-tile error browser** lists tile records with status, source max
      error (m), QET1 grid error (m), NoData %, elevation range and details;
      selecting a row shows its full path/reason below.
- [ ] The **Show** filter switches between All tile records, Issues only,
      Corrupt tiles, Missing tiles, Skipped empty tiles and Source error >
      0.01 m; the count label updates. Issues-only is preselected when a
      report has issues.
- [ ] **Run verification again** re-verifies in the background (UI stays
      responsive; status/progress updates); corrupt/missing cases are
      readable and do not crash.

### LiDAR tuning (only when the source contains `.las`/`.laz`)

- [ ] Pure raster inputs skip the LiDAR step automatically (step count 6,
      Zoom is step 3). LiDAR inputs show **3 · LiDAR tuning** (7 steps total).
- [ ] The classification histogram lists every code with ASPRS name, point
      count and share. Ticking rows updates **Selected classes**, and typing
      `2`, `2,5` or `1-2` updates the checkboxes.
- [ ] **Filter engine** switches between `laspy` (class picker enabled) and
      CloudCompare QCSF / PDAL CSF (scene, cloth resolution, threshold
      enabled). With external tools missing, Run on sample shows a readable
      error and still shows the before hillshade.
- [ ] **Sample area selector** lists the LiDAR file(s), sample size, named
      center/corner presets (clamped inside the file bounds) and a Custom
      center X/Y option.
- [ ] **Run on sample** runs in the background (progress/cancel) and shows
      **Before — all points** and **After — selected ground filter**
      hillshades side by side, a shared profile chart plus a summary
      (sample points, before/after point counts and elevation ranges).
- [ ] Dragging left-to-right on either hillshade redraws both profiles;
      before/after max elevations and outlier reduction are shown (for a
      classified test cloud with vegetation outliers the after hillshade is
      visibly smoother/lower).
- [ ] **Accept filter settings** is enabled only after a successful filter
      run; clicking it saves the parameters to settings.json
      (`lidar_config`), shows “Accepted and saved…”, and subsequent Inspect/
      Run steps use the accepted engine/classes/CSF parameters. Reopening the
      app loads them on the LiDAR page.
- [ ] **Please try it and tell me what you'd change — layout, wording, filter
      order, defaults, messages, anything confusing.**

## 8. General

- [ ] File → Choose source folder… jumps to step 1; Help → About shows the
      version/output contract note; closing while a task runs asks before
      quitting.
- [ ] No dialog/console traceback appears for normal errors (missing CRS,
      no matching LiDAR class, bad folder, missing CloudCompare/PDAL).
- [ ] Readable text, spacing, cut-off labels or odd colors at the default
      window size (1000×900) and when resized smaller/larger (pages scroll
      instead of squashing).

## Automated pre-checks already run (offscreen)

- `tests/unit/test_gui_workers.py`, `test_gui_formatting.py`,
  `test_pipeline_planning.py` cover request/outcome payloads, progress/ETA
  helpers, summary formatting and plan estimates.
- Offscreen scripts drove the real widgets end-to-end on synthetic rasters
  (PNG + QET1 via the settings dialog) and a classified LAS (class selection +
  missing-CRS EPSG flow), including cancel. Those scripts are not committed
  (GUI event loops stay out of the automated suite).
- Round 1 review fixes were checked by rendering every page/state (plus both
  Settings dialog states) at 1000×900 with `QT_QPA_PLATFORM=offscreen` and
  `QT_QPA_FONTDIR=C:\Windows\Fonts` and inspecting the images; all pages fit
  with no horizontal clipping and primary/secondary button colors render
  correctly.
- **Stages 6–7 automated pre-checks:** unit tests cover hillshade/colormap,
  PNG/QET1 preview decode/stat consistency, profile interpolation/NoData gaps,
  preview map model statuses/overflow min/max, verify per-tile records +
  browser filters/summary, tuning job API with a fake external backend,
  params serialization (`TuningJobRequest`, `Settings.lidar_config`) and
  Qt-free controller logic. Offscreen smoke drove the real widgets end-to-end:
  raster PNG (inspect → prepare → run → map/tile/profile → verify/copy),
  classified LAS (inspect → prepare → LiDAR histogram/sample before/after →
  Accept saved config → run → preview → verify) and QET1 overflow (failed run
  exposes red overflow cell + min/max in preview). Screenshots at 1000×900
  were inspected for the new pages.
- **Still to verify interactively by the user:** actual on-screen look & feel
  for Stages 5–7, mouse hover behavior in menus, interactive zoom/pan drawing,
  interactive cancel during a long real-data run, QET1-disabled UI with
  `zstandard` uninstalled, and a live CloudCompare/PDAL CSF tuning run (tools
  are not installed on this machine).
