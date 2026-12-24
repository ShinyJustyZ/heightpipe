# KNOWN-ISSUES — open feedback and polish backlog

Tracked user feedback that is **not yet fixed**. Tick/close and archive an
entry only after the fix is verified on screen in Windows light and dark mode,
and record the result in `docs/STATUS.md`.

Status legend: `[ ]` open · `[x]` fixed and verified.

> **Closed:** KI-1 … KI-26 are all fixed and verified (see compact archive
> below; implementation logs and decisions live in `docs/STATUS.md`). The
> GUI polish batch (style & clarity — tinted canvas, top stepper, stat chips,
> format cards, status pills, attribution contrast, preview legend, etc.) is
> also **user-verified** ("Everything else looks fine"). Full entries for the
> old closed items were trimmed from this file on purpose.
>
> **Open — implemented, awaiting user on-screen verification (light + dark):**
> **KI-27, KI-28, KI-29** below. They are unticked until the user confirms the
> fixes on screen; then tick them and record the result in `docs/STATUS.md`.

## Closed archive (KI-1 … KI-26)

Full detail, implementation notes and verification history are in
`docs/STATUS.md` and the git log (`git log --grep KI-`).

- **KI-1 … KI-8** (Stage 8 batch 1): Windows light/dark theme + popups, spin-box
  arrow glyphs, inspect busy indicator, visible checkbox/radio indicators,
  clearer optional-fixes guidance, Start vs Resume wording, more verify logs.
- **KI-9 … KI-18** (Stage 8 batch 2): pre-run source footprint map, OSM basemap
  + offline fallback, zoomable maps, profile hover readout + map sync, sortable
  verify rows / OK filter, repeated re-verify freeze fix, synthetic LAZ
  coverage (no real LiDAR data on this machine), group-box title placement,
  zstd hint, verification modes (full/fast/skip).
- **KI-19 … KI-23** (map-pane batch): persistent map-on-the-side layout
  (resolves KI-19 squished maps), Verify map linked to table rows, darker tile
  contrast + basemap opacity slider, huge-plan Step 3 performance fix.
- **KI-24 … KI-26** (follow-up batch): tile overlay opacity slider, Run-step
  post-run tile map + wording, Verify report "Open output folder" button.

## Open issues (saved for a new session — not worked on in this session)

### [ ] KI-27 — Combo/menu popups show a weird empty entry / large bottom margin

- **Area:** Settings dialog **Output format** `QComboBox` popup (most affected);
  apparently most combo/menu entries, with only a minimal effect on header/menu-bar
  tool entries.
- **Reported (after GUI polish review):** "In the settings, the output format
  menu got ruined. There is a weird empty entry list that is like adding a large
  margin at the bottom. This margin seems to appear in most menu entries with it
  only being minimal in header tool entries."
- **Expected:** popup lists size snugly to their real entries — no blank row,
  stray margin, or oversized empty area at the bottom; check every
  `QComboBox` popup (Output format, Tile resampling, Post-run verification,
  Worker-combo etc.) and `QMenu` dropdowns (File/Tools/Help) in light and dark
  mode. Likely suspects: the GUI-polish QSS rules for `QComboBox QAbstractItemView`,
  `QComboBox QAbstractItemView::item` padding/min-height, combo drop-down width,
  and `QMenu` padding/separators; verify the popup's size hint / item count
  (no phantom item) rather than only styling it away.
- **Implemented (awaiting user on-screen verification):** `gui/theme.py`
  `build_style()` now installs a `QProxyStyle` that forces
  `SH_ComboBox_Popup = 0`, so Fusion/QSS can no longer construct combo popups
  with phantom scroller widgets that stole height and left an empty entry /
  cut-off rows. Popup height now always matches the real item rows in plain
  dialogs and scroll areas; long lists still scroll normally. Regression tests
  in `tests/unit/test_gui_theme_widgets.py` (`test_combo_popup_fits_items_*`,
  `test_theme_disables_fusion_combo_menu_popup_mode`).

### [ ] KI-28 — Integer spin-box arrow boxes clash with the blue focus border

- **Area:** all `QSpinBox` / `QDoubleSpinBox` controls (zoom level, QET1 scale,
  zstd level, workers, DEM cell size, Settings dialog, Step 3, etc.) —
  `gui/theme.py` QSS plus any spin-box subcontrol sizing.
- **Reported:** "On all integer entries, the arrows and their boxes weirdly
  conflict with the blue border on the right. The boxes are just plastered on
  top and look weird."
- **Wanted design:** make the right border side of the integer field **straight**
  (not rounded) and put the arrow boxes to the right of it, non-rounded except
  on their outer right corners:
  - **up arrow box:** rounded **top-right** corner only;
  - **down arrow box:** rounded **bottom-right** corner only;
  - the field's left corners stay rounded, right corners square;
  - the arrow boxes sit flush against the field/border so the blue focus border
    cleanly includes them (no overlap / "plastered on top" look).
- **Expected:** implement cleanly for enabled, hover, focus and disabled states;
  verify the 34px field height, arrow glyphs and focus border in light and dark
  mode. Add/update QSS regression checks if sensible.
- **Implemented (awaiting user on-screen verification):** `gui/theme.py` now
  styles `QSpinBox`/`QDoubleSpinBox` separately from line edits/combos: 34 px
  tall via `min-height`/`max-height: 20px` + padding, arrow buttons anchored to
  the border with 1 px inset (2 px on focus), only the up button's top-right
  and the down button's bottom-right corners rounded (`border-*-radius: 5px`,
  4 px on focus); the 2 px blue focus border now wraps the whole field
  including arrow boxes. Hover/disabled states retained. Regression checks in
  `tests/unit/test_gui_theme.py` and `tests/unit/test_gui_theme_widgets.py`
  (`test_spin_boxes_are_34px_*`).

### [ ] KI-29 — Make QET1 an advanced, hidden-by-default format; clarify PNG vs QET1

- **Area:** GUI format selection (Step 3 `Zoom & format` cards + QET1 scale/
  zstd/precision/copy/output-layout references), Settings dialog (default
  format / QET1 controls), any QET1-specific UI hints/fields elsewhere (Run,
  Preview, Verify), docs/README.

- **User clarification to reflect:**
  - **PNG (Terrarium)** is **natively supported** by TerraPlusMinus,
    TerraPlusPlus and other standard tools — the default, works everywhere.
  - **QET1** is a **custom format that requires a custom loader**. The app
    developer, **Shiny**, provides **custom T+- builds that bundle the loader**.
    QET1 does **not** work on regular/official T+- builds.
  - QET1 should **look like an advanced option**, not something natively
    supported. **Hide QET1 by default**; it should only show up after the user
    **enables it in Settings**.
  - Be careful that **no QET1 relics** (cards, scale/zstd controls, precision
    text, format labels, output-layout `.qet1` paths, hints, etc.) show up when
    working in **PNG-only mode**.
  - **Future intent:** more formats than just QET1/PNG are planned (especially
    when T+- natively supports multiple formats). That is out of scope now, but
    avoid hard-coding the UI around exactly two formats where practical (keep
    the format list/cards extensible). The CLI's explicit `--format qet1` stays
    available; this item is about GUI positioning/visibility and wording.

- **Suggested scope for the future session:**
  - Add a persisted Settings opt-in (e.g. "Show advanced QET1 format", default
    off) with a short explanation mentioning custom T+- builds/loader (Shiny).
  - Step 3 shows only the Terrarium PNG card (with "Works with standard T+-"
    messaging) unless the opt-in is enabled; when enabled show QET1 clearly
    badged as advanced/custom-loader-required, plus its QET1 controls.
  - When off, force/fallback to PNG safely if settings previously had QET1
    selected; hide QET1 controls/hints/output paths everywhere in the wizard.
  - Update README/docs and add tests for visibility/fallback/no-relic behavior.
- **Implemented (awaiting user on-screen verification):**
  - `Settings.show_advanced_qet1` (default `False`, validated, persisted) +
    `Settings.effective_output_format(available=...)` fallback to PNG when the
    opt-in is off or `zstandard` is unavailable.
  - `gui/format_choices.py`: data-driven format catalog (PNG native/standard
    T+-; QET1 advanced/custom loader/Shiny custom builds, not official T+-
    builds) used by Step 3 cards and the Settings combo, so more formats can
    be added later.
  - Settings dialog: "Show advanced QET1 format (custom loader required)"
    opt-in with Shiny/custom-loader explanation; when off the combo lists only
    PNG and QET1 scale/zstd rows, precision text, hints and `.qet1` notes are
    hidden; old `output_format="qet1"` without opt-in falls back to PNG; QET1
    is not offered when `zstandard` is missing.
  - Step 3: shows only the Terrarium PNG card ("Works with standard T+-") by
    default; with opt-in shows the QET1 card badged "Advanced · Custom loader
    required" and its scale/zstd/precision controls only when QET1 is chosen;
    no QET1 size hint/note/output path in PNG-only mode. Layout refreshes so
    wrapped cards do not clip inside the scroll area.
  - Rest of wizard: MainWindow title/status/About, Run fast-mode hint and the
    Verify precision column are QET1-free in PNG-only mode; state/run/verify
    use the effective format. CLI `--format qet1` unchanged.
  - Docs updated (README PNG-vs-QET1 table/compat, `docs/REFERENCE.md`,
    `AGENTS.md` invariant 1). Tests: `tests/unit/test_gui_advanced_qet1.py`,
    `test_gui_theme_widgets.py`, `test_gui_theme.py`, `test_settings.py`,
    updated `test_gui_qt_widgets.py`.
