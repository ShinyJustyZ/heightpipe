"""Display metadata for GUI output-format choices (kept as a list so formats stay extensible)."""

from __future__ import annotations

from dataclasses import dataclass

QET1_INSTALL_HINT = (
    "QET1 requires the optional 'zstandard' package — install with `uv pip install -e \".[qet1]\"`"
)
QET1_ADVANCED_HINT = (
    "QET1 is an advanced custom format that needs a custom loader. It does not work on "
    "official TerraPlusMinus builds; the app developer Shiny provides custom T+- builds that "
    "bundle the QET1 loader. Terrarium PNG works with standard TerraPlusMinus, TerraPlusPlus "
    "and other tools."
)


@dataclass(frozen=True)
class FormatChoice:
    """One selectable output format in the GUI (Step 3 cards, Settings combo, hints)."""

    key: str
    extension: str
    title: str
    combo_label: str
    tag: str
    description: str
    size_hint: str
    selected_note: str
    advanced: bool = False
    requires_qet1_deps: bool = False


FORMAT_CHOICES: tuple[FormatChoice, ...] = (
    FormatChoice(
        key="png",
        extension="png",
        title="Terrarium PNG",
        combo_label="Terrarium PNG — works with standard T+- (default)",
        tag="Default · Works with standard T+-",
        description=(
            "Standard Terrarium image tiles, natively supported by TerraPlusMinus, "
            "TerraPlusPlus and other tools."
        ),
        size_hint="PNG ≈ 28 KB per tile",
        selected_note=(
            "Default Terrarium format: <zoom>/<x>/<y>.png (alpha 0 = NoData). Works with "
            "standard TerraPlusMinus / TerraPlusPlus."
        ),
    ),
    FormatChoice(
        key="qet1",
        extension="qet1",
        title="QET1",
        combo_label="QET1 — advanced, needs a custom-loader T+- build",
        tag="Advanced · Custom loader required",
        description=(
            "Compact binary for Shiny's custom TerraPlusMinus builds that bundle the QET1 "
            "loader. Does not work on official T+- builds."
        ),
        size_hint="QET1 ≈ 9 KB per tile",
        selected_note=(
            "Advanced QET1: writes <zoom>/<x>/<y>.qet1. Needs a custom loader — use Shiny's "
            "custom T+- builds; official TerraPlusMinus builds cannot read it. One format per "
            "output folder, never mixed with PNG."
        ),
        advanced=True,
        requires_qet1_deps=True,
    ),
)


def choice_for(key: str) -> FormatChoice:
    """Return the display choice for a format key (falls back to PNG for unknown keys)."""
    for choice in FORMAT_CHOICES:
        if choice.key == key:
            return choice
    return FORMAT_CHOICES[0]


def visible_format_choices(
    *, show_advanced: bool, qet1_available: bool
) -> tuple[FormatChoice, ...]:
    """Formats the GUI may offer: standard ones always, advanced ones only when opted in."""
    visible: list[FormatChoice] = []
    for choice in FORMAT_CHOICES:
        if choice.advanced and not show_advanced:
            continue
        if choice.requires_qet1_deps and not qet1_available:
            continue
        visible.append(choice)
    return tuple(visible)


__all__ = [
    "FORMAT_CHOICES",
    "QET1_ADVANCED_HINT",
    "QET1_INSTALL_HINT",
    "FormatChoice",
    "choice_for",
    "visible_format_choices",
]
