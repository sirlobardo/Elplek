"""The field that finds a component, at the corner of the diagram."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QToolButton, QWidget

from ..sld import SldComponent
from .language import tr

_BESIDE = 10  # from the edges of the diagram


def places(components: Sequence[SldComponent], text: str) -> list[int]:
    """The components with this text in their labels or, without any, in their kinds.

    The label that is this text goes first, and then those that begin with it.
    """
    text = text.strip().casefold()
    if not text:
        return []
    labels = [component.label.casefold() for component in components]
    found = [place for place, label in enumerate(labels) if text in label]
    if found:
        return sorted(
            found, key=lambda place: (labels[place] != text, not labels[place].startswith(text))
        )
    return [
        place for place, one in enumerate(components)
        if text in one.kind.casefold() or text in tr(one.kind).casefold()
    ]  # fmt: skip


class _Field(QLineEdit):
    stepped = Signal(int)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        keys = Qt.Key
        back = event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        if event.key() in (keys.Key_Return, keys.Key_Enter):
            self.stepped.emit(-1 if back else 1)
        elif event.key() in (keys.Key_Up, keys.Key_Down):
            self.stepped.emit(-1 if event.key() == keys.Key_Up else 1)
        else:
            super().keyPressEvent(event)


class FindBar(QFrame):
    """Asks for the first component (0), the next (1) or the previous one (-1) with a text."""

    wanted = Signal(str, int)

    def __init__(self, view: QWidget) -> None:
        super().__init__(view, objectName="find")
        self.field = _Field(placeholderText=tr("Find a component"))
        self.field.setFixedWidth(190)
        self.field.textChanged.connect(lambda text: self.wanted.emit(text, 0))
        self.field.stepped.connect(self._step)
        self.count = QLabel()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 6, 6)
        layout.setSpacing(4)
        layout.addWidget(self.field)
        layout.addWidget(self.count)
        self.buttons = []
        for text, tip, slot in (
            ("▲", "Previous (Shift+Enter)", lambda: self._step(-1)),
            ("▼", "Next (Enter)", lambda: self._step(1)),
            ("✕", "Close (Esc)", self.leave),
        ):
            button = QToolButton(text=text, toolTip=tr(tip))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(slot)
            layout.addWidget(button)
            self.buttons.append(button)
        view.installEventFilter(self)
        self.hide()

    def _step(self, step: int) -> None:
        self.wanted.emit(self.field.text(), step)

    def begin(self) -> None:
        self.show()
        self.raise_()
        self.show_count(0, 0)
        self.field.setFocus()
        self.field.selectAll()

    def leave(self) -> None:
        self.hide()
        self.parentWidget().setFocus()

    def show_count(self, number: int, total: int) -> None:
        none = tr("none") if self.field.text().strip() and not number else ""
        self.count.setText(tr(f"{number} of {total}") if total else none)
        self._settle()

    def _settle(self) -> None:
        self.adjustSize()
        self.move(self.parentWidget().width() - self.width() - _BESIDE, _BESIDE)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Resize:
            self._settle()
        return False
