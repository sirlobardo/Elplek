"""The field that changes the label of a component at its place in the diagram."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QLineEdit, QWidget

_LEAST = 13  # pixels of the letters, also when the diagram is small


class LabelField(QLineEdit):
    """Enter, or a click elsewhere, takes the text; Esc leaves the label as it was."""

    entered = Signal(int, str)  # the place of the component
    left = Signal(int)  # before that, and also with Esc

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, objectName="rename")
        self.place: int | None = None
        self.textChanged.connect(self._settle)
        self.returnPressed.connect(self.finish)
        self.hide()

    def begin(self, place: int, text: str, at: QPoint, font: QFont, scale: float) -> None:
        self.place = place
        size = max(_LEAST, round(font.pixelSize() * scale))
        # the style of the window has a size for all fields, which goes before a font
        self.setStyleSheet(f"font-family: '{font.family()}'; font-size: {size}px")
        self.ensurePolished()
        self.setText(text)
        self._settle()
        margins = 5, 3  # those of the frame, so that the letters stay where they are
        self.move(at - QPoint(*margins))
        self.show()
        self.setFocus()
        self.selectAll()

    def _settle(self) -> None:
        metrics = QFontMetrics(self.font())
        width = metrics.horizontalAdvance(self.text()) + 2 * metrics.averageCharWidth()
        self.resize(max(width, 40) + 14, metrics.height() + 6)

    def finish(self, take: bool = True) -> None:
        if self.place is None:
            return
        place, self.place = self.place, None  # hiding it takes the focus away: only once
        text, inside = self.text(), self.hasFocus()
        self.hide()
        if inside:
            self.parentWidget().setFocus()
        self.left.emit(place)
        if take:
            self.entered.emit(place, text)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        if event.reason() != Qt.FocusReason.PopupFocusReason:  # its own menu
            self.finish()

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape:
            event.accept()  # else it would be the shortcut of the window
            return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.finish(take=False)
        else:
            super().keyPressEvent(event)
