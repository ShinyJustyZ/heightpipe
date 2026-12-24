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
    ]
    for snippet in expected:
        assert snippet in qss, f"stylesheet is missing: {snippet}"
