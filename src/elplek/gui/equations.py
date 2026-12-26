"""The window for an equation of one's own as the curve of a relay."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..relay_equations import (
    ELPLEK_EQUATIONS,
    RelayEquation,
    RelayEquationError,
    RelayEquationStop,
    evaluate,
    read_relay_equation,
)
from ..sld import SldDiagram
from ..sld_own_equations import (
    MODULES,
    check_equation,
    equation_names,
    equation_users,
    module_equation,
    own_equations,
    write_relay_equation,
)
from .language import tr
from .settings import number

_NEW = RelayEquation(
    "", "TM*A/(M^P-1)+K", (("TM", 1.0), ("A", 0.14), ("M", 2.0), ("P", 0.02), ("K", 0.0)),
    current=2, multiplier=0, adder=4,
)  # fmt: skip
_ROLES = (
    ("Number", None), ("Current I/Is", "current"), ("Multiplier B of the relay", "multiplier"),
    ("Adder C of the relay", "adder"),
)  # fmt: skip
_CURRENTS = (2, 5, 10)


class EquationDialog(QDialog):
    """The equation, what its names are, and the times that it gives.

    The names in the table are those of the text, which it follows.
    """

    def __init__(self, diagram: SldDiagram, place: int, folder: Path,
                 parent: QWidget | None = None) -> None:  # fmt: skip
        super().__init__(parent)
        self._diagram, self._place, self._folder = diagram, place, folder
        relay = diagram.components[place]
        self.setWindowTitle(tr(f"Equation for {relay.label}"))
        self.module = QComboBox()
        self.module.addItems(MODULES)
        self.module.setToolTip(
            tr("P is the phase, G the earth and Q the negative sequence current")
        )
        self.known = QComboBox()
        self._equations: list[RelayEquation] = []
        self.name = QLineEdit(placeholderText=tr("A name for the equation"))
        self.text = QLineEdit()
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.text.setMinimumWidth(420)
        self.text.setToolTip(
            tr("The time in seconds. Signs: + - * / ^ and parentheses. Functions: ABS, ATAN, COS, "
               "EXP, LN, ROUND, SIN, SQR, SQRT, TRUNC and MOD.")
        )  # fmt: skip
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("Name"), tr("What it is"), tr("Value")])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.setMinimumHeight(190)
        self._kept: dict[str, tuple[str | None, str]] = {}  # of each name, what is in its row
        self.times, self.note = QLabel(wordWrap=True), QLabel(wordWrap=True)
        self.problem = QLabel(objectName="problem", wordWrap=True)
        form = QFormLayout()
        form.addRow(tr("Column of the relay"), self.module)
        form.addRow(tr("Equation"), self.known)
        form.addRow(tr("Name"), self.name)
        form.addRow("t =", self.text)
        self.open_button = QToolButton(text=tr("From a file..."))
        self.open_button.setToolTip(tr("Read an equation file of Elplek (*.equ)"))
        self.open_button.clicked.connect(self._choose_file)
        self.save_button = QToolButton(text=tr("Save to a file..."))
        self.save_button.setToolTip(
            tr("Write an equation file of Elplek (*.equ), to use it in other diagrams")
        )
        self.save_button.clicked.connect(self._save_file)
        files = QHBoxLayout()
        files.addWidget(self.open_button)
        files.addWidget(self.save_button)
        files.addStretch()
        standard = QDialogButtonBox.StandardButton
        self.buttons = QDialogButtonBox(standard.Ok | standard.Cancel)
        self.buttons.button(standard.Ok).setText(tr("Use"))
        self.buttons.button(standard.Cancel).setText(tr("Cancel"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.table, 1)
        for widget in (self.times, self.note, self.problem):
            layout.addWidget(widget)
        layout.addLayout(files)
        layout.addWidget(self.buttons)

        chosen = [m for m in range(len(MODULES)) if module_equation(diagram, place, m)]
        self.module.setCurrentIndex(chosen[0] if chosen else 0)
        self._fill_known(own_equations(diagram))
        self.known.activated.connect(self._show_known)
        self.module.currentIndexChanged.connect(self._module_chosen)
        self.text.textEdited.connect(self._text_changed)
        self.name.textEdited.connect(self._check)
        self.table.itemChanged.connect(self._check)
        self._module_chosen()

    # -- the equations that there are

    def _fill_known(self, equations: Sequence[RelayEquation]) -> None:
        self._equations = list(equations)
        self.known.clear()
        self.known.addItem(tr("New equation"))
        self.known.addItems([equation.name for equation in equations])

    def _module_chosen(self, *_) -> None:
        equation = module_equation(self._diagram, self._place, self.module.currentIndex())
        self.known.setCurrentIndex(
            0 if equation is None else self._equations.index(equation) + 1
        )
        self._show_known()

    def _show_known(self, *_) -> None:
        row = self.known.currentIndex()
        self.show_equation(self._equations[row - 1] if row > 0 else _NEW)

    def show_equation(self, equation: RelayEquation) -> None:
        self.name.setText(equation.name)
        self.text.setText(equation.text)
        roles = {equation.current: "current", equation.multiplier: "multiplier",
                 equation.adder: "adder"}  # fmt: skip
        roles.pop(None, None)
        self._kept = {}
        for place, (name, value) in enumerate(equation.values):
            self._kept.setdefault(name.upper(), (roles.get(place), f"{value:.15g}"))
        self._fill_table()

    # -- the names in the text

    def _keep(self) -> None:
        for row in range(self.table.rowCount()):
            name = self.table.item(row, 0).text().upper()
            role = self.table.cellWidget(row, 1).currentData()
            self._kept[name] = role, self._value(row)

    def _value(self, row: int) -> str:
        """What was typed, also for a name that has its value from the relay."""
        item = self.table.item(row, 2)
        return item.data(Qt.ItemDataRole.UserRole) or item.text()

    def _text_changed(self, *_) -> None:
        self._keep()
        self._fill_table()

    def _fill_table(self) -> None:
        self.table.blockSignals(True)
        names = equation_names(self.text.text())
        self.table.setRowCount(0)
        self.table.setRowCount(len(names))
        for row, name in enumerate(names):
            role, value = self._kept.get(name.upper(), (None, "1"))
            first = QTableWidgetItem(name)
            first.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.table.setItem(row, 0, first)
            box = QComboBox()
            for text, data in _ROLES:
                box.addItem(tr(text), data)
            box.setCurrentIndex(box.findData(role))
            box.activated.connect(lambda _, row=row: self._role_chosen(row))
            self.table.setCellWidget(row, 1, box)
            wide = box.sizeHint().width() + 44  # with the margins and the arrow of the theme
            self.table.setColumnWidth(1, max(self.table.columnWidth(1), wide))
            self.table.setItem(row, 2, QTableWidgetItem(value))
        self.table.blockSignals(False)
        self._show_values()
        self._check()

    def _role_chosen(self, row: int) -> None:
        """Only one name is the current, and so on."""
        role = self.table.cellWidget(row, 1).currentData()
        for other in range(self.table.rowCount()):
            box = self.table.cellWidget(other, 1)
            if other != row and role is not None and box.currentData() == role:
                box.setCurrentIndex(0)
        self._show_values()
        self._check()

    def _show_values(self) -> None:
        """Only numbers have a value here; the relay gives the others."""
        self.table.blockSignals(True)
        for row in range(self.table.rowCount()):
            own = self.table.cellWidget(row, 1).currentData() is None
            item = self.table.item(row, 2)
            enabled, editable = Qt.ItemFlag.ItemIsEnabled, Qt.ItemFlag.ItemIsEditable
            value = self._value(row)
            item.setFlags(enabled | editable if own else Qt.ItemFlag.NoItemFlags)
            item.setData(Qt.ItemDataRole.UserRole, None if own else value)
            item.setText(value if own else "–")
        self.table.blockSignals(False)

    # -- the result

    def equation(self) -> RelayEquation:
        values, places = [], {}
        for row in range(self.table.rowCount()):
            name = self.table.item(row, 0).text()
            role = self.table.cellWidget(row, 1).currentData()
            text = self._value(row)
            try:
                value = number(text)
            except ValueError:
                raise ValueError(f"The value of {name} is not a number") from None
            values.append((name, value))
            if role is not None:
                places[role] = row
        given = RelayEquation(
            self.name.text().strip(), self.text.text().strip(), tuple(values), **places
        )
        # an equation that was only looked at stays as it is, with names that it does not use
        return next((e for e in self._equations if _the_same(e, given)), given)

    def _relay_values(self) -> tuple[float, float]:
        """The multiplier and the adder of the module, or 1 and 0 for one that is not set."""
        relay, module = self._diagram.components[self._place], self.module.currentIndex()
        multiplier, adder = (float(relay[f"p{3 * row + module + 1}"]) for row in (5, 6))
        return (multiplier, adder) if multiplier > 0 else (1.0, 0.0)

    def _check(self, *_) -> None:
        """What the equation gives, or what is wrong with it."""
        problem = times = ""
        try:
            equation = self.equation()
            multiplier, adder = self._relay_values()
            found = [
                f"t({current}·Is) = {self._time(equation, current, multiplier, adder):.4g} s"
                for current in _CURRENTS
            ]
            with_relay = tr(f"with B = {multiplier:g} and C = {adder:g}")
            times = "   ".join([*found, f"({with_relay})"])
            check_equation(equation)
            if equation not in ELPLEK_EQUATIONS and equation.name in [
                one.name for one in ELPLEK_EQUATIONS
            ]:
                raise ValueError(
                    f"{equation.name} is an equation of Elplek; another one needs a new name"
                )
        except (RelayEquationError, RelayEquationStop) as error:
            problem = tr(f"The equation has no value: {tr(str(error))}")
        except ValueError as error:
            problem = tr(str(error))
        self.times.setText(times)
        self.note.setText("" if problem else self._note(equation))
        self.note.setVisible(bool(self.note.text()))
        self.problem.setText(problem and f"{problem}.")
        self.problem.setVisible(bool(problem))
        for button in (self.buttons.button(QDialogButtonBox.StandardButton.Ok), self.save_button):
            button.setEnabled(not problem)

    @staticmethod
    def _time(equation: RelayEquation, current: float, multiplier: float, adder: float) -> float:
        given = {
            equation.current: current, equation.multiplier: multiplier, equation.adder: adder
        }  # fmt: skip
        names: dict[str, float] = {}
        for place, (name, value) in enumerate(equation.values):
            names.setdefault(name.upper(), given.get(place, value))
        return evaluate(equation.text, names)

    def _note(self, equation: RelayEquation) -> str:
        """Which other relays change with this one."""
        same = [one for one in self._equations if one.name == equation.name]
        if equation in same or not same:
            return ""
        others = [
            self._diagram.components[place].label
            for place in equation_users(self._diagram, equation.name) if place != self._place
        ]  # fmt: skip
        if not others:
            return tr(f"This replaces the equation {equation.name} of the diagram.")
        return tr(f"This replaces the equation {equation.name}, also in {', '.join(others)}.")

    # -- files

    def _choose_file(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, tr("Open an equation"), str(self._folder), tr("Equations (*.equ)")
        )
        if name:
            self.open_file(Path(name))

    def open_file(self, path: Path) -> None:
        try:
            equation = read_relay_equation(path)
        except OSError as error:
            self._tell(str(error))
            return
        if not equation.text:
            self._tell(tr(f"{path.name} has no equation"))
            return
        self.known.setCurrentIndex(0)
        self.show_equation(equation)

    def _save_file(self) -> None:
        equation = self.equation()
        name = "".join(c for c in equation.name if c not in '<>:"/\\|?*') + ".equ"
        path, _ = QFileDialog.getSaveFileName(
            self, tr("Save the equation"), str(self._folder / name), tr("Equations (*.equ)")
        )
        if path:
            try:
                write_relay_equation(equation, path)
            except (OSError, ValueError) as error:
                self._tell(tr(str(error)))

    def _tell(self, text: str) -> None:
        self.problem.setText(f"{text}.")
        self.problem.show()


def _the_same(one: RelayEquation, other: RelayEquation) -> bool:
    """Whether they differ only in names that the text does not have, or in values that the
    relay gives."""

    def used(equation: RelayEquation) -> dict[str, float | str]:
        roles = {equation.current: "current", equation.multiplier: "multiplier",
                 equation.adder: "adder"}  # fmt: skip
        roles.pop(None, None)
        found: dict[str, float | str] = {}
        for place, (name, value) in enumerate(equation.values):
            found.setdefault(name.upper(), roles.get(place, value))
        names = {name.upper() for name in equation_names(equation.text)}
        return {name: value for name, value in found.items() if name in names}

    return (one.name, one.text, used(one)) == (other.name, other.text, used(other))
