"""The notes that the user writes about the diagram and about a relay."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..sld import SldComponent
from ..sld_notes import relay_note, unwritable, with_relay_note
from .language import tr

_PAUSE = 700  # ms without a key, after which what was typed is a change of the diagram


class DiagramNotes(QWidget):
    """The page with the notes of the diagram. They are taken while they are typed."""

    changed = Signal(tuple)  # the lines

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.addWidget(QLabel(tr("Notes about the diagram").upper(), objectName="section"))
        self.field = QPlainTextEdit(placeholderText=tr("Write anything here. It is saved in the "
                                                      "file of the diagram"))  # fmt: skip
        self.field.setTabChangesFocus(True)
        layout.addWidget(self.field, 1)
        self.problem = QLabel(objectName="problem", wordWrap=True)
        self.problem.hide()
        layout.addWidget(self.problem)
        self._lines: tuple[str, ...] = ()
        self._timer = QTimer(self, interval=_PAUSE, singleShot=True)
        self._timer.timeout.connect(self.take)
        self.field.textChanged.connect(self._timer.start)

    def show_notes(self, lines: tuple[str, ...]) -> None:
        """Those of the diagram; the cursor stays where it is when they are what was typed."""
        self._lines = tuple(lines)
        if self._typed() != self._lines:
            self.field.blockSignals(True)
            self.field.setPlainText("\n".join(lines))
            self.field.blockSignals(False)
        self._timer.stop()
        self.problem.hide()

    def _typed(self) -> tuple[str, ...]:
        text = self.field.toPlainText().rstrip()
        return tuple(text.split("\n")) if text else ()

    def take(self) -> None:
        """Make what was typed a change of the diagram, if a file can hold it."""
        self._timer.stop()
        lines = self._typed()
        refused = unwritable("".join(lines))
        self.problem.setVisible(bool(refused))
        if refused:
            text = f"Elplek's file format cannot hold these characters: {refused}"
            self.problem.setText(tr(text))
        elif lines != self._lines:
            self._lines = lines
            self.changed.emit(lines)


class RelayNoteDialog(QDialog):
    """Writes the notes of a relay, which its box at the pointer shows."""

    def __init__(self, relay: SldComponent, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._relay = relay
        self.setWindowTitle(tr(f"Notes about {relay.label}"))
        self.field = QPlainTextEdit(relay_note(relay))
        self.problem = QLabel(objectName="problem", wordWrap=True)
        self.problem.hide()
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(
            QLabel(tr("They are shown when the mouse rests on the relay"), wordWrap=True)
        )
        layout.addWidget(self.field, 1)
        layout.addWidget(self.problem)
        layout.addWidget(buttons)
        self.resize(420, 280)
        self.field.setFocus()

    def relay(self) -> SldComponent:
        return with_relay_note(self._relay, self.field.toPlainText())

    def accept(self) -> None:
        try:
            self.relay()
        except ValueError as error:  # what was typed is not lost
            self.problem.setText(f"{tr(str(error))}")
            self.problem.show()
            return
        super().accept()
