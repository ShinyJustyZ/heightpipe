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
> **Open (saved for a future session — do not start mid-session unless asked):**
> **KI-27, KI-28, KI-29** below.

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
- **Not started.** Do this in a fresh session; re-check screenshots on screen
  (the bug does not show in the offscreen `grab()` screenshots used for the
  polish batch).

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
- **Not started.**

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
- **Not started.**
