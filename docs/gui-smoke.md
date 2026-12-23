# GUI manual smoke checklist (Stage 5)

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
verification) are intentionally deferred to the polishing stage and tracked in
[`KNOWN-ISSUES.md`](KNOWN-ISSUES.md) (KI-1 … KI-8).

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

## 6. General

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
- **Still to verify interactively by the user:** actual on-screen look & feel,
  mouse hover behavior in menus, interactive cancel during a long real-data
  run, and QET1-disabled UI with `zstandard` uninstalled in a real dialog.
