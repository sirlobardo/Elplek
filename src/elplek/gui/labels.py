"""Which labels the diagram shows."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..sld import SldComponent
from .language import tr

TEXTS = "Text"  # they have no label, so this is about the texts themselves
_CHECKED, _UNCHECKED = Qt.CheckState.Checked, Qt.CheckState.Unchecked


@dataclass(frozen=True)
class Display:
    """What a diagram shows: labels, those of some kinds or components only, and drawings."""

    labels: bool = True
    hidden: frozenset[str] = frozenset()  # kinds of components
    only_marked: bool = False  # those in the report
    drawings: bool = True

    def has_label(self, component: SldComponent) -> bool:
        if component.label in ("", "."):  # a period stands for none
            return False
        if self.only_marked and not component.marked:
            return False
        return self.labels and component.kind not in self.hidden

    def shows(self, component: SldComponent) -> bool:
        """Whether the component itself is there."""
        return component.kind != TEXTS or TEXTS not in self.hidden

    @property
    def is_partial(self) -> bool:
        """Whether some labels or texts are not shown."""
        return not self.labels or bool(self.hidden) or self.only_marked


class LabelsDialog(QDialog):
    """The kinds of components, by group, whose labels are shown. The diagram follows at once."""

    def __init__(
        self,
        groups: Mapping[str, Sequence[str]],
        display: Display,
        show: Callable[[Display], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Labels in the diagram"))
        self._before, self._display, self._show = display, display, show
        self.tree = QTreeWidget(headerHidden=True)
        self.kinds: dict[str, QTreeWidgetItem] = {}
        for group, kinds in groups.items():
            parent_item = QTreeWidgetItem(self.tree, [tr(group)])
            flags = Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate
            parent_item.setFlags(parent_item.flags() | flags)
            for kind in kinds:
                item = QTreeWidgetItem(parent_item, [tr(kind)])
                item.setCheckState(0, _UNCHECKED if kind in display.hidden else _CHECKED)
                self.kinds[kind] = item
        self.tree.expandAll()
        self.marked = QCheckBox(
            tr("Only of the components in the report"), checked=display.only_marked
        )
        every, none = QToolButton(text=tr("Show all")), QToolButton(text=tr("Hide all"))
        for button, state in ((every, _CHECKED), (none, _UNCHECKED)):
            button.setObjectName("fill")
            button.clicked.connect(lambda _, state=state: self._set_all(state))
        self.every, self.none = every, none
        row = QHBoxLayout()
        row.addWidget(every)
        row.addWidget(none)
        row.addStretch()
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(QLabel(tr("Show the labels of")))
        layout.addWidget(self.tree)
        layout.addLayout(row)
        layout.addWidget(self.marked)
        layout.addWidget(buttons)
        self.tree.itemChanged.connect(self._changed)
        self.marked.toggled.connect(self._changed)
        self.resize(380, 560)

    def display(self) -> Display:
        hidden = {kind for kind, item in self.kinds.items() if item.checkState(0) == _UNCHECKED}
        # one that comes here wants to see the labels that are chosen
        return Display(True, frozenset(hidden), self.marked.isChecked(), self._before.drawings)

    def _set_all(self, state: Qt.CheckState) -> None:
        self.tree.blockSignals(True)
        for item in self.kinds.values():
            item.setCheckState(0, state)
        self.tree.blockSignals(False)
        self.tree.viewport().update()
        self._changed()

    def _changed(self, *_) -> None:
        display = self.display()
        if display != self._display:  # a group changes each of its kinds
            self._display = display
            self._show(display)

    def reject(self) -> None:
        if self._display != self._before:
            self._show(self._before)
        super().reject()
