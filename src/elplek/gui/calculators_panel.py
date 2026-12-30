"""The panel of the calculators: the sum of impedances, k0, a capacitor bank and per unit."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from html import escape

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..capacitor_bank import capacitor_bank_parameters
from ..k0_calculator import CalculatorNumber, calculate, line_k0
from ..sld import SldDiagram
from . import calculators
from .calculators import CHOICES, CONNECTIONS, OPERATIONS, QUANTITIES, Rows
from .language import tr
from .settings import number
from .tabs import PanelTabs

SUM, K0, CAPACITORS, PER_UNIT = range(4)
_ADD, _PUT, _LINE, _CAPACITOR = "add", "put", "line", "capacitor"  # what a click is for


def _table(rows: Rows) -> str:
    return "<table cellspacing='0'>" + "".join(
        f"<tr><td style='padding: 2px 14px 2px 0'>{escape(tr(name))}</td>"
        f"<td style='padding: 2px 0'><b>{escape(text)}</b></td></tr>"
        for name, text in rows
    ) + "</table>"  # fmt: skip


class _Results(QLabel):
    """A table that is always as high as it needs, or its last line could be cut."""

    def __init__(self) -> None:
        super().__init__(wordWrap=True)

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        self._fit()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        self.setMinimumHeight(max(self.heightForWidth(self.width()), 0))


def _result() -> QLabel:
    label = _Results()
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def _short(text: float) -> str:
    return f"{text:.6g}"


class CalculatorsPanel(PanelTabs):
    """Each calculator has a page, and calculates while one types."""

    picking_changed = Signal(str)  # what to click in the diagram, or nothing
    added_changed = Signal()  # the components of the sum
    put_wanted = Signal(int)  # the sum into the line at this place
    place_wanted = Signal(int)  # to show it

    def __init__(self) -> None:
        super().__init__()
        self.diagram: SldDiagram | None = None
        self.picking = ""
        self.chosen: dict[str, str] = {}  # the labels of the sum, and how each is added
        self.sum: calculators.ImpedanceSum | None = None
        self.found: calculators.ImpedanceFraction | None = None
        self._buttons: dict[str, QToolButton] = {}
        self._names: dict[str, str] = {}
        for page, name in ((self._sum_page(), "Impedance sum"), (self._k0_page(), "k0"),
                           (self._capacitor_page(), "Capacitors"),
                           (self._per_unit_page(), "p.u.")):  # fmt: skip
            area = QScrollArea(widgetResizable=True)
            area.setFrameShape(QScrollArea.Shape.NoFrame)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            area.setWidget(page)
            self.addTab(area, tr(name))
        self.currentChanged.connect(lambda _: self.stop_picking())
        self._show_sum()
        self._show_k0()
        self._show_capacitors()
        self._show_per_unit()

    # -- the parts of a page

    def _page(self, hint: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget(objectName="panel")
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.addWidget(QLabel(tr(hint), wordWrap=True))
        return page, layout

    @staticmethod
    def _section(layout: QVBoxLayout, title: str) -> QLabel:
        layout.addSpacing(6)
        label = QLabel(tr(title).upper(), objectName="section", wordWrap=True)
        layout.addWidget(label)
        return label

    @staticmethod
    def _form(layout: QVBoxLayout) -> QFormLayout:
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        layout.addLayout(form)
        return form

    @staticmethod
    def _box(items: dict[str, str], changed: Callable[[], None]) -> QComboBox:
        box = QComboBox()
        box.setMinimumContentsLength(8)
        box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for key, name in items.items():
            box.addItem(tr(name), key)
        box.activated.connect(lambda _: changed())
        return box

    @staticmethod
    def _field(text: str, changed: Callable[[], None]) -> QLineEdit:
        field = QLineEdit(text)
        field.textEdited.connect(lambda _: changed())
        return field

    def _pick_button(self, what: str, name: str, tip: str) -> QToolButton:
        button = QToolButton(text=tr(name), checkable=True, objectName="fill")
        button.setToolTip(tr(tip))
        button.clicked.connect(lambda on: self._pick(what if on else ""))
        self._buttons[what], self._names[what] = button, name
        return button

    # -- the sum of impedances

    def _sum_page(self) -> QWidget:
        page, layout = self._page(
            "Lines and transformers in series as one impedance. Begin at the source: the sum is "
            "referred to the voltage of the first one."
        )
        layout.addWidget(self._pick_button(
            _ADD, "Add from the diagram", "Click them one after another. A second click takes "
            "one out again",
        ))  # fmt: skip
        self.parts = QTableWidget(0, 3)
        self.parts.horizontalHeader().hide()
        self.parts.verticalHeader().hide()
        self.parts.setShowGrid(False)
        self.parts.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.parts.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.parts.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        header = self.parts.horizontalHeader()
        header.setMinimumSectionSize(24)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.parts.setColumnWidth(2, 32)
        layout.addWidget(self.parts)
        self.sum_text = _result()
        layout.addWidget(self.sum_text)
        self.put_button = self._pick_button(
            _PUT, "Put the sum into a line",
            "Click the line that shall have the length and the impedances of all of them",
        )  # fmt: skip
        self.clear_button = QToolButton(text=tr("Start again"))
        self.clear_button.clicked.connect(self.clear)
        row = QHBoxLayout()
        row.addWidget(self.put_button)
        row.addWidget(self.clear_button)
        row.addStretch()
        layout.addLayout(row)
        self.fraction_part = QWidget()
        part = QVBoxLayout(self.fraction_part)
        part.setContentsMargins(0, 0, 0, 0)
        part.setSpacing(8)
        self._section(part, "A point on the way")
        form = self._form(part)
        self.fraction = self._field("0.5", self._show_fraction)
        self.fraction.setToolTip(tr("From 0, at the first line, to 1"))
        self.quantity = self._box(QUANTITIES, self._show_fraction)
        form.addRow(tr("Fraction"), self.fraction)
        form.addRow(tr("Of"), self.quantity)
        self.fraction_text = _result()
        part.addWidget(self.fraction_text)
        self.show_button = QToolButton(text=tr("Show that line"), objectName="fill")
        self.show_button.setToolTip(
            tr("The parameter s1 of a line is the place of a fault that is connected to it")
        )
        self.show_button.clicked.connect(self._show_line)
        part.addWidget(self.show_button)
        layout.addWidget(self.fraction_part)
        layout.addStretch()
        return page

    def show_sum(self, chosen: Mapping[str, str]) -> None:
        """The sum of these labels, each with one of its `CHOICES`."""
        self.chosen = dict(chosen)
        self._show_sum()

    def clear(self) -> None:
        self.chosen = {}
        if self.picking == _PUT:
            self.stop_picking()
        self._show_sum()

    def _choose(self, label: str, choice: str) -> None:
        self.chosen[label] = choice
        self._show_total()

    def _take_out(self, label: str) -> None:
        del self.chosen[label]
        self._show_sum()

    def _show_sum(self) -> None:
        """The list of what is added, and the sum."""
        self.parts.setRowCount(0)
        self.parts.setRowCount(len(self.chosen))
        for row, (label, choice) in enumerate(self.chosen.items()):
            component = self.diagram.find(label)
            self.parts.setItem(row, 0, QTableWidgetItem(label))
            if component.kind in CHOICES:
                box = self._box(CHOICES[component.kind], lambda: None)
                box.setCurrentIndex(max(box.findData(choice), 0))
                box.activated.connect(
                    lambda _, box=box, label=label: self._choose(label, box.currentData())
                )
                self.parts.setCellWidget(row, 1, box)
            else:
                text = f"{component['len']:g} km" if calculators.is_line(component) else ""
                self.parts.setItem(row, 1, QTableWidgetItem(text))
            out = QToolButton(text="✕", objectName="close", toolTip=tr("Take it out of the sum"))
            out.setStyleSheet("padding: 0; font-size: 13px;")  # a cell is smaller than a bar
            out.clicked.connect(lambda _=False, label=label: self._take_out(label))
            self.parts.setCellWidget(row, 2, out)
        self.parts.resizeRowsToContents()
        rows = min(len(self.chosen), 8)
        self.parts.setFixedHeight(sum(self.parts.rowHeight(row) for row in range(rows)) + 2)
        self.parts.setVisible(rows > 0)
        self.clear_button.setVisible(rows > 0)
        self._show_total()
        self.added_changed.emit()

    def _show_total(self) -> None:
        self.sum, text = None, ""
        if self.chosen:
            try:
                self.sum = calculators.sum_of(self.diagram, self.chosen)
                rows = calculators.sum_rows(self.sum)
                if self.sum.length is None:  # there is a transformer
                    rows.append(("Referred to the voltage of", next(iter(self.chosen))))
                text = _table(rows)
            except (ArithmeticError, LookupError, ValueError) as error:
                text = escape(tr(str(error)))
        self.sum_text.setText(text)
        self.sum_text.setVisible(bool(text))
        lines = self.sum is not None and bool(self.sum.length)
        self.put_button.setVisible(lines)
        self.fraction_part.setVisible(lines)
        self._show_fraction()

    def _show_fraction(self) -> None:
        self.found = None
        if self.sum is not None and self.sum.length:
            try:
                self.found = calculators.fraction_of(
                    self.diagram, self.chosen, self.quantity.currentData(),
                    number(self.fraction.text()),
                )  # fmt: skip
                self.fraction_text.setText(_table(calculators.fraction_rows(self.found)))
            except ValueError as error:
                self.fraction_text.setText(escape(tr(str(error))))
        self.show_button.setVisible(self.found is not None)

    def _show_line(self) -> None:
        self.place_wanted.emit(self.places([self.found.label])[0])

    def places(self, labels=None) -> tuple[int, ...]:
        """Where the components of the sum are in the diagram."""
        labels = self.chosen if labels is None else labels
        if self.diagram is None or not labels:
            return ()
        return tuple(i for i, c in enumerate(self.diagram.components) if c.label in labels)

    # -- k0

    def _k0_page(self) -> QWidget:
        page, layout = self._page(
            "The zero-sequence compensation factor of a line, for its distance relays."
        )
        layout.addWidget(self._pick_button(
            _LINE, "Take from a line", "Click a transmission line in the diagram"
        ))  # fmt: skip
        self.k0_source = QLabel(wordWrap=True)
        layout.addWidget(self.k0_source)
        form = self._form(layout)
        self.form_box = self._box({"": "R + jX", "polar": "Magnitude and angle"}, self._convert)
        form.addRow(tr("Written as"), self.form_box)
        self.z1 = [self._field(text, self._typed_k0) for text in ("0.1", "0.4")]
        self.z0 = [self._field(text, self._typed_k0) for text in ("0.3", "1.2")]
        self._marks, self._polar = [], False
        for name, fields in (("Z1 (Ω/km)", self.z1), ("Z0 (Ω/km)", self.z0)):
            row = QHBoxLayout()
            mark = QLabel("+ j")
            self._marks.append(mark)
            for part in (fields[0], mark, fields[1]):
                row.addWidget(part, 0 if part is mark else 1)
            form.addRow(tr(name), row)
        self.operation = self._box(OPERATIONS, self._show_k0)
        self.operation.setToolTip(tr("Elplek's k0 calculator is one of complex numbers too"))
        form.addRow(tr("Result"), self.operation)
        self.k0_text = _result()
        layout.addWidget(self.k0_text)
        layout.addStretch()
        return page

    def _numbers(self, polar: bool) -> list[CalculatorNumber]:
        make = CalculatorNumber.polar if polar else CalculatorNumber.rectangular
        return [make(*(number(field.text()) for field in fields)) for fields in (self.z1, self.z0)]

    def _convert(self) -> None:
        """Write the same impedances in the other form."""
        polar = bool(self.form_box.currentData())
        for mark in self._marks:
            mark.setText("∠" if polar else "+ j")
        try:
            found = self._numbers(not polar)
        except ValueError:
            found = []
        if self._polar != polar:
            for fields, one in zip((self.z1, self.z0), found):
                texts = (one.magnitude, one.angle) if polar else (one.real, one.imaginary)
                for field, text in zip(fields, texts):
                    field.setText(_short(float(text)))
                    field.setCursorPosition(0)
        self._polar = polar
        self._show_k0()

    def _typed_k0(self) -> None:
        self.k0_source.clear()
        self._show_k0()

    def _show_k0(self) -> None:
        self.k0_source.setVisible(bool(self.k0_source.text()))
        operation = self.operation.currentData()
        try:
            one, other = self._numbers(bool(self.form_box.currentData()))
            if operation in ("k0", ":") and not (one if operation == "k0" else other).value:
                raise ValueError("Nothing can be divided by zero")
            found = calculate(operation, one, other).value
        except ValueError as error:
            self.k0_text.setText(escape(tr(str(error))))
            return
        name = "k0" if operation == "k0" else "Result"
        self.k0_text.setText(_table([(name, calculators.polar(found, "")),
                                     ("", calculators.rectangular(found, ""))]))  # fmt: skip

    def take_line(self, label: str) -> None:
        found = line_k0(self.diagram, label)
        self.form_box.setCurrentIndex(0)
        self._convert()
        for fields, one in ((self.z1, found.a), (self.z0, found.b)):
            for field, text in zip(fields, (one.real, one.imaginary)):
                field.setText(_short(float(text)))
        self.operation.setCurrentIndex(0)
        self.k0_source.setText(tr(f"The values of {label}, per km"))
        self._show_k0()

    # -- a capacitor bank

    def _capacitor_page(self) -> QWidget:
        page, layout = self._page("The currents, voltages and power of a shunt capacitor bank.")
        layout.addWidget(self._pick_button(
            _CAPACITOR, "Take from a capacitor", "Click a capacitor in the diagram"
        ))  # fmt: skip
        self._section(layout, "One unit")
        self.bank: dict[str, QLineEdit] = {}
        form = self._form(layout)

        def add(key: str, name: str, text: str) -> None:
            self.bank[key] = self._field(text, self._show_capacitors)
            form.addRow(tr(name), self.bank[key])

        add("voltage", "Nominal voltage (V)", "7620")
        add("reactive_power", "Reactive power (var)", "200000")
        self._section(layout, "The bank")
        self._bank_form = form = self._form(layout)
        self.connection = self._box(CONNECTIONS, self._show_capacitors)
        self.connection.setCurrentIndex(1)
        form.addRow(tr("Connection"), self.connection)
        add("line_voltage", "Line voltage (V)", "44000")
        add("parallel", "Units in parallel", "2")
        add("series", "Groups in series", "4")
        add("steps", "Steps", "1")
        self.bank_frequency = self._box({"50": "50 Hz", "60": "60 Hz"}, self._show_capacitors)
        form.addRow(tr("Frequency"), self.bank_frequency)
        add("faulted", "Faulted units", "0")
        self.bank["faulted"].setToolTip(tr("In one group of one branch"))
        self.bank_text = _result()
        layout.addWidget(self.bank_text)
        layout.addStretch()
        return page

    def show_bank(self, options: Mapping[str, object]) -> None:
        """The bank of the command ``capacitor``."""
        for key, field in self.bank.items():
            field.setText(_short(options[key]))
        self.bank_frequency.setCurrentIndex(
            self.bank_frequency.findData(f"{options['frequency']:g}")
        )
        self.connection.setCurrentIndex(self.connection.findData(options["connection"]))
        self._show_capacitors()

    def _show_capacitors(self) -> None:
        connection = self.connection.currentData()
        faults = connection == "two_wyes"
        self._bank_form.setRowVisible(self.bank["faulted"], faults)
        try:
            given = {key: number(field.text()) for key, field in self.bank.items()
                     if faults or key != "faulted"}  # fmt: skip
            text = _table(calculators.capacitor_rows(
                connection=connection, frequency=float(self.bank_frequency.currentData()), **given
            ))  # fmt: skip
        except ValueError as error:
            text = escape(tr(str(error)))
        self.bank_text.setText(text)

    def _take_capacitor(self, label: str) -> None:
        found = capacitor_bank_parameters(self.diagram, label)
        for key, field in self.bank.items():
            if key in found:
                field.setText(_short(found[key]))
        row = self.bank_frequency.findData(f"{found['frequency']:g}")
        self.bank_frequency.setCurrentIndex(max(row, 0))
        self._show_capacitors()

    # -- per unit

    def _per_unit_page(self) -> QWidget:
        page, layout = self._page("Impedances in percent of a base, in ohm.")
        form = self._form(layout)
        self.bases = [self._field(text, self._show_per_unit) for text in ("20", "100")]
        self.percents = [self._field(text, self._show_per_unit) for text in ("10", "1")]
        names = "Base voltage (kV)", "Base power (MVA)", "Za (%)", "Zb (%)"
        for name, field in zip(names, (*self.bases, *self.percents)):
            form.addRow(tr(name), field)
        self.per_unit_text = _result()
        layout.addWidget(self.per_unit_text)
        layout.addStretch()
        return page

    def set_base(self, kv: str, mva: str) -> None:
        """That of a component, in kV and MVA."""
        for field, text in zip(self.bases, (kv, mva)):
            field.setText(text)
        self._show_per_unit()

    def show_percents(self, kv: float, mva: float, *percents: float) -> None:
        for field, one in zip(self.percents, percents):
            field.setText(_short(one))
        self.set_base(_short(kv), _short(mva))

    def _show_per_unit(self) -> None:
        try:
            kv, mva, *percents = (number(f.text()) for f in (*self.bases, *self.percents))
            text = _table(calculators.per_unit_rows(kv, mva, percents))
        except ValueError as error:
            text = escape(tr(str(error)))
        self.per_unit_text.setText(text)

    # -- choosing in the diagram

    def _pick(self, what: str) -> None:
        self.picking = what
        for one, button in self._buttons.items():
            button.setChecked(one == what)
        # several can be clicked for the sum, until one has enough
        self._buttons[_ADD].setText(tr("Done" if what == _ADD else self._names[_ADD]))
        self.picking_changed.emit({
            "": "",
            _ADD: "Click the lines and transformers one after another",
            _PUT: "Click the line that shall have the sum",
            _LINE: "Click a transmission line in the diagram",
            _CAPACITOR: "Click a capacitor in the diagram",
        }[what])  # fmt: skip

    def stop_picking(self) -> None:
        if self.picking:
            self._pick("")

    def take(self, place: int) -> str:
        """Use what was clicked in the diagram, and tell what happened with it."""
        component = self.diagram.components[place]
        label, what = component.label, self.picking
        kind = "Capacitor" if what == _CAPACITOR else calculators.LINE
        if what == _ADD:
            if label in self.chosen and place in self.places():
                self._take_out(label)
                return f"{label} was taken out of the sum"
            if problem := calculators.why_not(self.diagram, place):
                return problem
            self.chosen[label] = next(iter(CHOICES.get(component.kind, {"": ""})))
            self._show_sum()
            return f"{label} was added to the sum"
        if component.kind != kind:
            return ("This is not a capacitor. Click another one" if what == _CAPACITOR
                    else "This is not a transmission line. Click another one")  # fmt: skip
        if what == _PUT:
            if label in self.chosen:
                return "This line is a part of the sum. Click another one"
            self._pick("")
            self.put_wanted.emit(place)
            text = f"{label} has the sum now. Ctrl+Z takes it back"
            if component["parall"] > 1:
                times = f"{component['parall']:g}"
                text = f"{label} has the sum now, but it counts as {times} in parallel"
            return text
        try:
            (self._take_capacitor if what == _CAPACITOR else self.take_line)(label)
        except KeyError:
            return "It needs a label that no other component has"
        self._pick("")
        return f"{label} was chosen"

    # -- the diagram

    def show_diagram(
        self, diagram: SldDiagram | None, chosen: dict[str, str] | None = None
    ) -> None:
        """Another diagram, with the components of its sum, or the same one after a change."""
        if chosen is None and diagram is self.diagram:
            return
        self.diagram = diagram
        for button in self._buttons.values():
            button.setEnabled(diagram is not None)
        kept = self.chosen if chosen is None else chosen
        places = {} if diagram is None else {c.label: i for i, c in enumerate(diagram.components)}
        self.chosen = {
            label: choice for label, choice in kept.items()
            if label in places and not calculators.why_not(diagram, places[label])
        }  # fmt: skip
        self._show_sum()
