"""Widget policy helpers shared by the GUI pages and dialogs."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QScrollArea, QSizePolicy, QWidget


def apply_wrapping_label_policy(root: QWidget) -> None:
    """Stop word-wrapped labels from forcing a large minimum width.

    QLabel's minimum width can equal its longest unbroken line (e.g. a long
    Windows path), which would widen scroll-area pages past their viewport.
    An Ignored horizontal size policy keeps the label wrapping inside the
    available width instead.
    """
    for label in root.findChildren(QLabel):
        if label.wordWrap():
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)


def relayout(widget: QWidget) -> None:
    """Force wrapped multi-line labels inside `widget` to claim their new height."""
    for target in (widget, *widget.findChildren(QWidget)):
        target.updateGeometry()
        layout = target.layout()
        if layout is not None:
            layout.activate()
    parent = widget.parentWidget()
    if parent is not None and parent.layout() is not None:
        parent.updateGeometry()
        parent.layout().activate()


def scroll_into_view(widget: QWidget, margin: int = 16) -> None:
    """Scroll the surrounding QScrollArea (if any) so widget is visible."""
    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, QScrollArea):
            parent.ensureWidgetVisible(widget, 0, margin)
            return
        parent = parent.parentWidget()
