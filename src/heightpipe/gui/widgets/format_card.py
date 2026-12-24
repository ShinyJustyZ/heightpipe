"""Clickable format card wrapping a radio button with a tag and short description."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QRadioButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class FormatCard(QFrame):
    """Whole-card click target; the embedded radio button keeps normal button-group semantics."""

    def __init__(
        self,
        radio: QRadioButton,
        tag: str,
        description: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("formatCard")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.radio = radio
        self.radio.setObjectName("formatRadio")
        self.setProperty("selected", "false")
        self.setProperty("disabled", "false")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(self.radio, 1)
        self.tag_label = QLabel(tag)
        self.tag_label.setObjectName("formatTag")
        self.tag_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        top.addWidget(self.tag_label, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(top)
        self.description_label = QLabel(description)
        self.description_label.setObjectName("formatDesc")
        self.description_label.setWordWrap(True)
        self.description_label.setContentsMargins(24, 0, 0, 0)
        self.description_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.description_label)

        self.radio.toggled.connect(self.sync_state)
        self.radio.installEventFilter(self)
        self.sync_state()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        """Keep wrapped descriptions at their real height so parent layouts never clip them."""
        super().resizeEvent(event)
        layout = self.layout()
        if layout is not None and layout.hasHeightForWidth():
            needed = max(1, int(layout.totalHeightForWidth(max(self.width(), 1))))
            if self.minimumHeight() != needed:
                self.setMinimumHeight(needed)

    def sync_state(self, *_args: object) -> None:
        self._apply_property("selected", "true" if self.radio.isChecked() else "false")
        enabled = self.radio.isEnabled()
        self._apply_property("disabled", "false" if enabled else "true")
        self.setCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor)

    def _apply_property(self, name: str, value: str) -> None:
        if self.property(name) == value:
            return
        self.setProperty(name, value)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt override
        if watched is self.radio and event.type() in (
            QEvent.Type.EnabledChange,
            QEvent.Type.Show,
        ):
            self.sync_state()
        return super().eventFilter(watched, event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton and self.radio.isEnabled():
            if not self.radio.geometry().contains(event.position().toPoint()):
                self.radio.click()
            event.accept()
            return
        super().mouseReleaseEvent(event)


__all__ = ["FormatCard"]
