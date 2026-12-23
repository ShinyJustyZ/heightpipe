# KNOWN-ISSUES — deferred GUI / pipeline polish

Issues reported during Stage 5 interactive review (round 2, Windows 11 dark
mode) that were **intentionally not fixed immediately** — the user asked for
them to be recorded and handled later in the polishing stage (Stage 8, or
earlier if the user asks). Keep this file updated as items are fixed; tick a
box only after the fix is verified in both Windows light and dark mode (and add
a regression note to `docs/STATUS.md`).

Status legend: `[ ]` open · `[x]` fixed and verified.

## Deferred issues (Stage 5 review round 2)

### KI-1 — Windows dark mode: combo-box popups are black-on-black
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

### KI-2 — Spin-box up/down arrows render as black squares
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

### KI-3 — Step 2: inspecting state is not noticeable enough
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

### KI-4 — Step 2: "Heights are in feet" checkbox is invisible unless checked
- **Area:** Step 2 · One-click fixes · `QCheckBox` "Heights are in feet →
  metres (× 0.3048)".
- **Reported:** the checkbox indicator is completely invisible in the
  unchecked state (only visible when checked).
- **Expected:** visible unchecked indicator with clear border/contrast in
  light and dark mode (style `QCheckBox::indicator` explicitly or fix the
  palette/stylesheet interaction with Fusion).

### KI-5 — Step 2: "One-click fixes" is confusing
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

### KI-6 — Step 3: PNG/QET1 radio dots invisible when unchecked
- **Area:** `gui/pages/zoom_page.py` · `QRadioButton` png_radio/qet1_radio.
- **Reported:** the radio indicator dots for choosing PNG or QET1 are
  invisible except for the checked one.
- **Expected:** visible unchecked radio indicators with clear border/contrast
  in both OS modes (style `QRadioButton::indicator` explicitly or fix the
  style/palette interaction, same root cause likely as KI-4).

### KI-7 — Step 4: unclear difference between "Start" and "Resume"
- **Area:** `gui/pages/run_page.py` buttons/tooltips/copy.
- **Reported:** it is unclear what the difference is between "Start" and
  "Resume (skip valid tiles)".
- **Expected:** clarify semantics in the UI, e.g. primary "Start run" and a
  secondary "Resume interrupted run" with a tooltip/inline explanation
  ("Start writes all tiles fresh; Resume keeps existing valid tiles and only
  renders missing/invalid ones"), show the resume checkbox state or disable
  Resume until a previous run exists for this output. Align wording with the
  CLI (`resume` = skip valid existing tiles, never trust existence alone).

### KI-8 — Step 4: more debug detail/logging, especially during verification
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

## Notes for the polishing pass
- Reproduce with Windows dark mode enabled AND disabled; keep
  `QT_QPA_PLATFORM=offscreen` + `QT_QPA_FONTDIR=C:\Windows\Fonts` screenshot
  checks for light mode, and manually verify dark mode on screen.
- Likely shared root causes: hard-coded light QSS colors vs the Windows dark
  palette on unstyled subcontrols/popups (KI-1, KI-2, KI-4, KI-6).
- After fixing, update `docs/gui-smoke.md` checklist, `docs/STATUS.md`
  (decisions + review log) and commit with a Stage 5/Stage 8 polish message.
