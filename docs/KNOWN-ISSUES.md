# KNOWN-ISSUES — open feedback and polish backlog

Tracked user feedback that is **not yet fixed**. Tick/close and archive an
entry only after the fix is verified on screen in Windows light and dark mode,
and record the result in `docs/STATUS.md`.

Status legend: `[ ]` open · `[x]` fixed and verified.

> **Closed:** KI-1 … KI-29 are all fixed and user-verified on screen in Windows
> light + dark mode (see compact archive below; implementation logs and
> decisions live in `docs/STATUS.md`). The GUI polish batch (style & clarity —
> tinted canvas, top stepper, stat chips, format cards, status pills,
> attribution contrast, preview legend, etc.) is also user-verified
> ("Everything else looks fine"). Full entries for closed items were trimmed
> from this file on purpose.
>
> **Open:** none.

## Closed archive (KI-1 … KI-29)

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
- [x] **KI-27 — Combo/menu popups show a weird empty entry / large bottom
  margin.** Fixed with a `QProxyStyle` (`gui/theme.py` `build_style()`) that
  forces `SH_ComboBox_Popup = 0`; popups now size to real item rows with no
  phantom scroller/empty bottom entry (long lists still scroll). Verified on
  screen by the user.
- [x] **KI-28 — Integer spin-box arrow boxes clash with the blue focus border.**
  Spin boxes are 34 px and styled separately from line edits/combos; arrow
  boxes sit inside the border with only outer right corners rounded (up =
  top-right, down = bottom-right) and the blue focus border wraps the whole
  field. Verified on screen by the user.
- [x] **KI-29 — Make QET1 an advanced, hidden-by-default format; clarify PNG vs
  QET1.** Added persisted `Settings.show_advanced_qet1` opt-in (default off,
  PNG fallback), data-driven `gui/format_choices.py`, Settings opt-in with
  Shiny/custom-loader explanation, Step 3 PNG-only by default with QET1 badged
  "Advanced · Custom loader required" only when enabled, and no QET1 relics in
  PNG-only mode (wizard title/status/About, Run hint, Verify precision column,
  output paths); CLI `--format qet1` unchanged; docs/tests updated. Verified on
  screen by the user.
