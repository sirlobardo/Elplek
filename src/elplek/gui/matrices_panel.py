"""The bus matrices of the diagram, Ybus and Zbus, as a tab beside the results."""

from __future__ import annotations

import csv
import io
import warnings

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..sld import SldDiagram, SldError
from ..sld_bus_matrices import SEQUENCES, SldBusMatrices, rectangular, sld_bus_matrices
from .language import tr
from .settings import number

_NAMES = {"zbus": "Bus impedance matrix (Zbus)", "ybus": "Bus admittance matrix (Ybus)"}
_SEQUENCES = ("Positive sequence", "Negative sequence", "Zero sequence")
LARGEST = 200  # buses: a table of more elements than their square is slow and nobody reads it


class MatricesPanel(QWidget):
    """The matrices follow the diagram, but are only calculated while they can be seen."""

    chosen = Signal(int)  # the place of the component at the row that was clicked

    def __init__(self) -> None:
        super().__init__()
        self.found: SldBusMatrices | None = None
        self._diagram: SldDiagram | None = None
        self._scenario: str | None = None
        self._old = False
        self.matrix, self.sequence, self.units = QComboBox(), QComboBox(), QComboBox()
        for key, name in _NAMES.items():
            self.matrix.addItem(tr(name), key)
        for key, name in zip(SEQUENCES, _SEQUENCES):
            self.sequence.addItem(tr(name), key)
        self.units.addItem(tr("ohm and S"), False)
        self.units.addItem(tr("Per unit"), True)
        self.base = QLineEdit("100")
        self.base.setFixedWidth(80)
        self.base_name = QLabel(tr("Base power (MVA)"))
        self.note = QLabel(wordWrap=True)
        self.table = QTableWidget(0, 0)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.verticalHeader().setDefaultSectionSize(25)
        choices = QHBoxLayout()
        choices.setContentsMargins(8, 6, 8, 0)
        choices.setSpacing(8)
        for part in (self.matrix, self.sequence, self.units, self.base_name, self.base):
            choices.addWidget(part)
        choices.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addLayout(choices)
        self.note.setContentsMargins(8, 0, 8, 0)
        layout.addWidget(self.note)
        layout.addWidget(self.table, 1)
        for box in (self.matrix, self.sequence, self.units):
            box.activated.connect(lambda _: self._fill())
        self.base.editingFinished.connect(self._fill)
        self.table.cellClicked.connect(lambda row, _: self._choose(row))
        self.table.verticalHeader().sectionClicked.connect(self._choose)

    def show_diagram(self, diagram: SldDiagram | None, scenario: str | None = None) -> None:
        self._diagram, self._scenario, self._old = diagram, scenario, True
        if self.isVisible():
            self._calculate()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._old:
            self._calculate()

    def _calculate(self) -> None:
        self._old, self.found = False, None
        problem = ""
        if self._diagram is None or not self._diagram.components:
            problem = tr("The diagram is empty")
        else:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")  # the studies tell of them
                    self.found = sld_bus_matrices(self._diagram, scenario=self._scenario)
            except (ArithmeticError, LookupError, ValueError, RuntimeError) as error:
                problem = tr(str(error))
        self._fill(problem)

    def _shown(self) -> np.ndarray | None:
        """The matrix that is chosen, in its units."""
        if self.found is None:
            return None
        found = self.found
        if self.units.currentData():
            power = number(self.base.text())
            if power <= 0:
                raise ValueError("The base power must be above 0")
            found = found.per_unit(power * 1e6)
        matrices = found.impedance if self.matrix.currentData() == "zbus" else found.admittance
        return matrices[self.sequence.currentData()]

    def _fill(self, problem: str = "") -> None:
        in_per_unit = bool(self.units.currentData())
        self.base_name.setVisible(in_per_unit)
        self.base.setVisible(in_per_unit)
        matrix, notes = None, [problem] if problem else []
        try:
            matrix = self._shown()
        except (SldError, ValueError) as error:
            notes.append(tr(str(error)))
        if matrix is not None and len(matrix) > LARGEST:
            notes.append(tr(f"The network has {len(matrix)} buses. The command pyplek matrices "
                            "writes matrices of this size"))  # fmt: skip
            matrix = None
        names = self.found.names if matrix is not None else ()
        self.table.setRowCount(len(names))
        self.table.setColumnCount(len(names))
        self.table.setHorizontalHeaderLabels(names)
        self.table.setVerticalHeaderLabels(names)
        if matrix is not None:
            notes += self._notes(matrix)
            bold = self.table.font()
            bold.setBold(True)
            for row, line in enumerate(matrix):
                for column, value in enumerate(line):
                    item = QTableWidgetItem("∞" if not np.isfinite(value) else rectangular(value))
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                    if row == column:
                        item.setFont(bold)
                    self.table.setItem(row, column, item)
            self.table.resizeColumnsToContents()
            for column in range(len(names)):
                self.table.setColumnWidth(column, max(self.table.columnWidth(column) + 12, 90))
        self.note.setText("\n".join(notes))
        self.note.setVisible(bool(notes))

    def _notes(self, matrix: np.ndarray) -> list[str]:
        notes = []
        rows = self.found.infinite[self.sequence.currentData()]
        if rows and self.matrix.currentData() == "ybus":
            labels = ", ".join(self.found.names[row] for row in rows)
            notes.append(tr(f"The source at {labels} has no impedance and is not in this matrix"))
        if not np.isfinite(matrix).all():
            notes.append(tr("∞: this part of the network has no way to earth"))
        return notes

    def _choose(self, row: int) -> None:
        if self.found is not None and self.found.places[row]:
            self.chosen.emit(self.found.places[row][0])

    def spreadsheet(self, separator: str, decimal: str) -> str:
        """The matrix for a spreadsheet, with a column for each part of a number."""
        try:
            matrix = self._shown()
        except (SldError, ValueError):
            matrix = None
        if matrix is None:
            return ""
        file = io.StringIO()
        writer = csv.writer(file, delimiter=separator)
        names = self.found.names
        writer.writerow(["", *(f"{name} ({part})" for name in names for part in ("re", "im"))])
        for name, line in zip(names, matrix):
            cells = []
            for value in line:
                finite = np.isfinite(value)
                cells += [f"{value.real:.10g}" if finite else "∞",
                          f"{value.imag:.10g}" if finite else ""]  # fmt: skip
            writer.writerow([name, *(cell.replace(".", decimal) for cell in cells)])
        return file.getvalue()
