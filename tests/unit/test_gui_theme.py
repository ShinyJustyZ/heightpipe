"""Theme regression tests: stylesheet assets exist and popup/indicator rules are present."""

import re
from pathlib import Path

from heightpipe.gui.theme import ASSET_DIR, build_stylesheet


def test_stylesheet_resolves_existing_svg_assets():
    qss = build_stylesheet()
    assert "@ASSETS@" not in qss
    urls = re.findall(r'url\("([^"]+)"\)', qss)
    assert urls
    for url in urls:
        assert Path(url).is_file(), f"missing stylesheet asset: {url}"
        assert Path(url).parent == ASSET_DIR


def test_stylesheet_covers_theme_regressions():
    qss = build_stylesheet()
    expected = [
        "QComboBox QAbstractItemView",
        "QComboBox QAbstractItemView::item:selected",
        "QCheckBox::indicator:checked",
        "QCheckBox::indicator:disabled",
        "QRadioButton::indicator:checked",
        "QRadioButton::indicator:disabled",
        "QSpinBox::up-arrow",
        "QSpinBox::down-arrow:disabled",
        "QScrollBar::handle:vertical",
        "QMessageBox",
        'QLabel#statusBanner[tone="ok"]',
        "QFrame#statChip",
        'QLabel#stepPill[state="active"]',
        'QFrame#formatCard[selected="true"]',
        "QSlider::handle:horizontal",
        "QGroupBox#boundsCard",
        "QSpinBox:focus::up-button",
        "QSpinBox:focus::down-button",
    ]
    for snippet in expected:
        assert snippet in qss, f"stylesheet is missing: {snippet}"


def test_spin_box_arrow_boxes_and_focus_border_rules():
    """KI-28: square field right side, outer-corner-only rounded arrow boxes."""
    qss = build_stylesheet()
    spin_rule = qss.split("QSpinBox, QDoubleSpinBox {", 1)[1].split("}", 1)[0]
    assert "max-height: 20px" in spin_rule
    assert "padding: 5px 28px 5px 8px" in spin_rule
    up_rule = qss.split("QSpinBox::up-button, QDoubleSpinBox::up-button {", 1)[1].split("}", 1)[0]
    down_rule = qss.split("QSpinBox::down-button, QDoubleSpinBox::down-button {", 1)[1].split(
        "}", 1
    )[0]
    assert "border-top-right-radius: 5px" in up_rule
    assert "border-bottom-right-radius: 5px" not in up_rule
    assert "margin: 1px 1px 0px 0px" in up_rule
    assert "border-bottom-right-radius: 5px" in down_rule
    assert "border-top-right-radius: 5px" not in down_rule
    assert "margin: 0px 1px 1px 0px" in down_rule
    focus_up = qss.split("QSpinBox:focus::up-button", 1)[1].split("}", 1)[0]
    focus_down = qss.split("QSpinBox:focus::down-button", 1)[1].split("}", 1)[0]
    assert "margin: 2px 2px 0px 0px" in focus_up and "border-top-right-radius: 4px" in focus_up
    assert (
        "margin: 0px 2px 2px 0px" in focus_down and "border-bottom-right-radius: 4px" in focus_down
    )
    # Spin boxes are styled separately from plain line edits / combos.
    assert "QLineEdit, QComboBox, QPlainTextEdit {" in qss
    assert "QLineEdit, QSpinBox" not in qss


def test_group_box_titles_live_inside_the_box_header():
    """KI-16: titles must not straddle/clip on the top border (no negative offsets)."""
    qss = build_stylesheet()
    group_rule = qss.split("QGroupBox {", 1)[1].split("}", 1)[0]
    title_rule = qss.split("QGroupBox::title {", 1)[1].split("}", 1)[0]
    assert "margin-top: 0px" in group_rule
    assert "padding: 26px 10px 10px 10px" in group_rule
    assert "subcontrol-origin: border" in title_rule
    assert "subcontrol-position: top left" in title_rule
    assert "top: 7px" in title_rule
    # Group box labels stay transparent so the white box background shows through.
    assert "QGroupBox QLabel { background-color: transparent; }" in qss
