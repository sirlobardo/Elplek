"""The button with the graphs that are saved in the diagram."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..sld_saved_graphs import SavedGraph
from .language import tr


class SaveGraphDialog(QDialog):
    """The name of a graph; that of a saved one replaces it, and the button tells so."""

    def __init__(self, saved: Sequence[SavedGraph], name: str, parent: QWidget | None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Save this graph"))
        self._saved = {graph.title.casefold(): graph for graph in reversed(saved)}
        self.name = QLineEdit(name)
        self.name.setMinimumWidth(260)
        self.name.selectAll()
        form = QFormLayout()
        form.addRow(tr("Name"), self.name)
        self.note = QLabel(
            tr("The relays that are shown are kept in the diagram under this name, "
               "to show them together again."), wordWrap=True,
        )  # fmt: skip
        standard = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(standard.Ok | standard.Cancel)
        self.button = buttons.button(standard.Ok)
        buttons.button(standard.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.note)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.name.textChanged.connect(self._name_changed)
        self._name_changed()

    def replaced(self) -> SavedGraph | None:
        return self._saved.get(self.name.text().strip().casefold())

    def _name_changed(self, *_) -> None:
        self.button.setText(tr("Save" if self.replaced() is None else "Replace"))
        self.button.setEnabled(bool(self.name.text().strip()))


class SavedGraphsButton(QToolButton):
    """Its menu shows a saved graph, saves the one that is shown and removes others."""

    chosen = Signal(object)  # the graph to show
    saved = Signal(str, object)  # the name, and the graph to replace or None
    removed = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.setText(tr("Saved graphs"))
        self.setToolTip(tr("Relays to show together again, which are saved with the diagram"))
        self._menu = QMenu(self)
        self._menu.aboutToShow.connect(self.fill)
        self.setMenu(self._menu)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.graphs: tuple[SavedGraph, ...] = ()
        self.can_save = False
        self._last = ""  # the name of the graph that was shown or saved last

    def show_graphs(self, graphs: Sequence[SavedGraph], can_save: bool) -> None:
        self.graphs, self.can_save = tuple(graphs), can_save
        if self._last not in [graph.title for graph in graphs]:
            self._last = ""

    def fill(self) -> QMenu:
        self._menu.clear()
        for graph in self.graphs:
            action = self._menu.addAction(self._text(graph))
            action.setEnabled(bool(graph.relays))
            action.triggered.connect(lambda _=False, graph=graph: self._show_graph(graph))
        if self.graphs:
            self._menu.addSeparator()
        save = self._menu.addAction(tr("Save this graph..."))
        save.setEnabled(self.can_save)
        save.triggered.connect(lambda: self._save())
        if self.graphs:
            remove = self._menu.addMenu(tr("Remove"))
            for graph in self.graphs:
                remove.addAction(self._text(graph)).triggered.connect(
                    lambda _=False, graph=graph: self.removed.emit(graph)
                )
        return self._menu

    @staticmethod
    def _text(graph: SavedGraph) -> str:
        name = graph.title.replace("&", "&&") or tr("(no name)")
        if graph.missing == 1:
            return tr(f"{name} (1 relay is no longer in the diagram)")
        if graph.missing:
            return tr(f"{name} ({graph.missing} relays are no longer in the diagram)")
        return name

    def _show_graph(self, graph: SavedGraph) -> None:
        self._last = graph.title
        self.chosen.emit(graph)

    def _save(self) -> None:
        dialog = SaveGraphDialog(self.graphs, self._last, self)
        if dialog.exec():
            self._last = dialog.name.text().strip()
            self.saved.emit(self._last, dialog.replaced())
