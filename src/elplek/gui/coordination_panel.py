"""The panel for the coordination of two relays, in the order in which one thinks of it."""

from __future__ import annotations

from html import escape

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from ..sld import SldDiagram
from .coordination import (
    COMPARED,
    Coordination,
    drawn_line,
    lines,
    named,
    settings_of,
    transformers,
)
from .language import tr
from .phasors import measuring_places
from .settings import number
from .study import FAULT_NAMES, Study, StudyResult

_BETWEEN = "between"  # in place of a line


class CoordinationPanel(QWidget):
    """The choice of the relays and of the place of the fault, and the result in words."""

    wanted = Signal(bool)  # to calculate, with a larger fault impedance or without
    curves_wanted = Signal()
    picking_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__(objectName="panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.diagram: SldDiagram | None = None
        self.picking: QComboBox | None = None
        self.taken = ""  # what was clicked the last time
        self._area: QScrollArea | None = None
        self._pickers: dict[QToolButton, QComboBox] = {}
        self._at: dict[str, tuple[str, ...]] = {}
        self.downstream, self.upstream = QComboBox(), QComboBox()
        self.setting = QComboBox(editable=True)
        self.setting.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.setting.lineEdit().setPlaceholderText("A")
        self.fault, self.current = QComboBox(), QComboBox()
        for key, name in FAULT_NAMES.items():
            self.fault.addItem(tr(name), key)
        for key, name in COMPARED.items():
            self.current.addItem(tr(name), key)
        self.line, self.start, self.end = QComboBox(), QComboBox(), QComboBox()
        self.avoid = QToolButton(objectName="fill")
        self.avoid.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.avoid.setMenu(QMenu(self.avoid))
        self._avoided: list[QCheckBox] = []
        self.calculate = QToolButton(text=tr("Calculate"), objectName="fill")
        self.increase = QToolButton(text=tr("Increase the fault impedance"), objectName="fill")
        self.curves = QToolButton(text=tr("Curves of both relays"), objectName="fill")
        self.answer = QLabel(wordWrap=True)
        self.answer.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        self.hint = QLabel(tr(
            "The fault moves away from the first relay until this one is just about to act. "
            "The second relay is set with the current that it has then."
        ), wordWrap=True)  # fmt: skip
        layout.addWidget(self.hint)
        form = self._form(layout, "Relay that is set already (downstream)")
        self._add(form, "Relay", self.downstream,
                  "The current transformer of the relay near the fault")  # fmt: skip
        form.addRow(tr("Setting (A)"), self.setting)
        self.setting.setToolTip(
            tr("The primary current at which it acts. The list has those of its settings.")
        )
        form = self._form(layout, "Relay to be set (upstream)")
        self._add(form, "Relay", self.upstream,
                  "The current transformer of the relay nearer to the source")  # fmt: skip
        self._where = form = self._form(layout, "Fault")
        form.addRow(tr("Type"), self.fault)
        form.addRow(tr("Compare"), self.current)
        self.current.setToolTip(tr("The current that is compared with the setting"))
        self._line_row = self._add(form, "Place", self.line, "The line where the fault may be")
        self._bus_rows = [
            self._add(form, "From", self.start, "The bus on the side of the relay that is set"),
            self._add(form, "To", self.end, "The bus at the far end"),
        ]
        form.addRow(tr("Avoid"), self.avoid)
        self.avoid.setToolTip(tr("Buses that the way does not touch, if there are several ways"))
        layout.addSpacing(4)
        layout.addWidget(self.calculate)
        layout.addWidget(self.answer)
        layout.addWidget(self.increase)
        layout.addWidget(self.curves)
        layout.addStretch()

        self.downstream.activated.connect(lambda _: self._fill_settings())
        self.setting.activated.connect(self._setting_chosen)
        self.setting.lineEdit().returnPressed.connect(lambda: self.wanted.emit(False))
        self.fault.activated.connect(lambda _: self._show_rows())
        self.line.activated.connect(lambda _: self._show_rows())
        self.calculate.clicked.connect(lambda: self.wanted.emit(False))
        self.increase.clicked.connect(lambda: self.wanted.emit(True))
        self.curves.clicked.connect(lambda: self.curves_wanted.emit())
        self.show_result(None)
        self._show_rows()

    def scrolled(self) -> QScrollArea:
        area = self._area = QScrollArea(widgetResizable=True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setWidget(self)
        return area

    def _form(self, layout: QVBoxLayout, title: str) -> QFormLayout:
        layout.addSpacing(6)
        layout.addWidget(QLabel(tr(title).upper(), objectName="section", wordWrap=True))
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        layout.addLayout(form)
        return form

    def _add(self, form: QFormLayout, name: str, box: QComboBox, tip: str) -> QWidget:
        """A list with a button to choose in the diagram instead."""
        box.setToolTip(tr(tip))
        box.setMinimumContentsLength(8)
        box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        box.setPlaceholderText(tr("Choose"))
        pick = QToolButton(text="◎", checkable=True)
        pick.setToolTip(tr("Press here and click it in the diagram"))
        pick.clicked.connect(lambda on: self._pick(box if on else None))
        self._pickers[pick] = box
        row = QWidget()
        inside = QHBoxLayout(row)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(4)
        inside.addWidget(box, 1)
        inside.addWidget(pick)
        form.addRow(tr(name), row)
        return row

    # -- the diagram

    def show_diagram(self, diagram: SldDiagram | None) -> None:
        """Its relays, lines and buses. What was chosen stays, if it is still there."""
        if diagram is self.diagram:
            return
        self.diagram = diagram
        self._at = transformers(diagram) if diagram is not None else {}
        buses = []
        if diagram is not None:
            labels = [c.label for c in diagram.components]
            buses = [
                c.label for c in diagram.components
                if c.kind == "bus" and c.in_use and labels.count(c.label) == 1
            ]  # fmt: skip
        found = lines(diagram) if diagram is not None else {}
        names = [(named(label, relays), label) for label, relays in self._at.items()]
        # those with a relay first
        names.sort(key=lambda one: not self._at[one[1]])
        before = self.downstream.currentData()
        for box in (self.downstream, self.upstream):
            self._refill(box, names)
        self._refill(self.line, [*((tr(name), at) for at, name in found.items()),
                                 (tr("Between two buses"), _BETWEEN)])  # fmt: skip
        if self.line.currentIndex() < 0 and diagram is not None:
            drawn = drawn_line(diagram)
            self.line.setCurrentIndex(list(found).index(drawn) if drawn in found else -1)
        for box in (self.start, self.end):
            self._refill(box, [(label, label) for label in buses])
        self._fill_avoid(buses)
        if self.downstream.currentData() != before or before is None:
            self._fill_settings()
        self._show_rows()

    @staticmethod
    def _refill(box: QComboBox, items) -> None:
        kept = box.currentText() if box.currentIndex() >= 0 else None
        box.clear()
        for text, data in items:
            box.addItem(text, data)
        box.setCurrentIndex(box.findText(kept) if kept is not None else -1)

    def _fill_avoid(self, buses: list[str], chosen: tuple[str, ...] | None = None) -> None:
        kept = self._to_avoid() if chosen is None else chosen
        menu = self.avoid.menu()
        menu.clear()
        self._avoided = []
        for label in buses:
            # a box in the menu, which stays open while several are chosen
            check = QCheckBox(label, checked=label in kept)
            check.toggled.connect(lambda _: self._name_avoid())
            action = QWidgetAction(menu)
            action.setDefaultWidget(check)
            menu.addAction(action)
            self._avoided.append(check)
        self._name_avoid()

    def _to_avoid(self) -> tuple[str, ...]:
        return tuple(check.text() for check in self._avoided if check.isChecked())

    def _name_avoid(self) -> None:
        # room for the arrow of the menu
        self.avoid.setText((", ".join(self._to_avoid()) or tr("No bus")) + "    ")

    def _fill_settings(self) -> None:
        """What the first relay is set to, the largest current first: the fast stage, which
        ends its zone."""
        self.setting.clear()
        label = self.downstream.currentData()
        if label is None or self.diagram is None:
            return
        for current, name in settings_of(self.diagram, label):
            self.setting.addItem(f"{current:g}   ({name})", f"{current:g}")
        self._setting_chosen(self.setting.currentIndex())

    def _setting_chosen(self, row: int) -> None:
        self.setting.setEditText(self.setting.itemData(row) or "" if row >= 0 else "")

    def _show_rows(self) -> None:
        between = self.line.currentData() == _BETWEEN
        self._where.setRowVisible(self.current, self.fault.currentData() != "3ph")
        for row in (*self._bus_rows, self.avoid):
            self._where.setRowVisible(row, between)

    # -- choosing in the diagram

    def _pick(self, box: QComboBox | None) -> None:
        self.picking = box
        for button, its_box in self._pickers.items():
            button.setChecked(its_box is box and box is not None)
        self.picking_changed.emit(box is not None)

    def stop_picking(self) -> None:
        if self.picking is not None:
            self._pick(None)

    def take(self, place: int) -> bool:
        """What was clicked in the diagram. A relay stands for its current transformer."""
        box, component = self.picking, self.diagram.components[place]
        if box in (self.downstream, self.upstream):
            place = measuring_places(self.diagram).get(place, place)
            row = box.findData(self.diagram.components[place].label)
        elif box is self.line:
            row = next((i for i in range(box.count()) if box.itemData(i) != _BETWEEN
                        and box.itemData(i)[0] == place), -1)  # fmt: skip
        else:
            row = box.findData(component.label) if component.kind == "bus" else -1
        if row < 0:
            return False
        box.setCurrentIndex(row)
        self.taken = box.currentText()
        if box is self.downstream:
            self._fill_settings()
        self._show_rows()
        self._pick(None)
        return True

    # -- the calculation

    def study(self, more_impedance: bool = False) -> Study:
        """What is chosen. An error tells what is missing."""
        if self.downstream.currentData() is None or self.upstream.currentData() is None:
            raise ValueError("Choose both relays first.")
        between = self.line.currentData() == _BETWEEN
        if self.line.currentIndex() < 0:
            raise ValueError("Choose the line where the fault is.")
        if between and None in (self.start.currentData(), self.end.currentData()):
            raise ValueError("Choose both buses first.")
        try:
            setting = number(self.setting.currentText())
        except ValueError:
            setting = 0.0  # refused with the reason
        return Study(
            "coordination",
            self.fault.currentData(),
            coordination=Coordination(
                self.downstream.currentData(),
                self.upstream.currentData(),
                setting,
                None if between else self.line.currentData(),
                (self.start.currentData(), self.end.currentData()) if between else None,
                self._to_avoid() if between else (),
                self.current.currentData(),
                more_impedance,
            ),
        )

    def choose(self, study: Study) -> None:
        """Show what a study calculates, such as one of the terminal."""
        wanted = study.coordination
        for box, label in ((self.downstream, wanted.downstream), (self.upstream, wanted.upstream)):
            box.setCurrentIndex(box.findData(label))
        self._fill_settings()
        self.setting.setEditText(f"{wanted.setting:g}")
        self.fault.setCurrentIndex(self.fault.findData(study.fault))
        self.current.setCurrentIndex(self.current.findData(wanted.current))
        line = _BETWEEN if wanted.between else wanted.line or drawn_line(self.diagram)
        places = [self.line.itemData(row) for row in range(self.line.count())]
        self.line.setCurrentIndex(places.index(line) if line in places else -1)
        for box, label in zip((self.start, self.end), wanted.between or ()):
            box.setCurrentIndex(box.findData(label))
        self._fill_avoid([check.text() for check in self._avoided], wanted.avoid)
        self._show_rows()

    def state(self) -> tuple:
        """The choices, for `restore` when the diagram is shown again."""
        boxes = (self.downstream, self.upstream, self.line, self.start, self.end)
        return (
            tuple(box.currentText() if box.currentIndex() >= 0 else None for box in boxes),
            self.setting.currentText(), self.fault.currentIndex(), self.current.currentIndex(),
            self._to_avoid(),
        )  # fmt: skip

    def restore(self, diagram: SldDiagram | None, state: tuple | None) -> None:
        """Another diagram, with its own choices."""
        self.stop_picking()
        boxes = (self.downstream, self.upstream, self.line, self.start, self.end)
        for box in boxes:
            box.setCurrentIndex(-1)
        self._avoided = []
        self.diagram = None
        self.show_diagram(diagram)
        if state is None:
            self.fault.setCurrentIndex(0)
            self.current.setCurrentIndex(0)
        else:
            texts, setting, fault, current, avoid = state
            for box, text in zip(boxes, texts):
                box.setCurrentIndex(box.findText(text) if text is not None else -1)
            self._fill_settings()
            self.setting.setEditText(setting)
            self.fault.setCurrentIndex(fault)
            self.current.setCurrentIndex(current)
            self._fill_avoid([check.text() for check in self._avoided], avoid)
        self._show_rows()

    def show_result(self, result: StudyResult | None, problem: str = "") -> None:
        """The result in words, with the current that was looked for in bold letters."""
        texts = [tr(problem)] if problem else []
        if result is not None:
            texts = [tr(text) for text in result.summary]
        found = result is not None and any(frame.notes for frame in result.frames)
        parts = [f"<div>{escape(text)}</div>" for text in texts]
        if found:
            parts[-1] = f"<div style='margin-top: 4px'><b>{escape(texts[-1])}</b></div>"
        if result is not None:
            parts += [f"<div style='margin-top: 4px'>{escape(tr(text))}</div>"
                      for text in result.messages[len(result.summary):]]  # fmt: skip
        self.answer.setText("".join(parts))
        self.answer.setVisible(bool(parts))
        self.increase.setVisible(result is not None and result.can_increase)
        self.curves.setVisible(found and any(
            settings_of(self.diagram, box.currentData()) for box in (self.downstream, self.upstream)
        ))  # fmt: skip
        if parts and self._area is not None:
            # once it has its size
            QTimer.singleShot(0, self, self._show_end)

    def _show_end(self) -> None:
        """Scroll to the result, if the panel is too low for all of it."""
        bar = self._area.verticalScrollBar()
        bar.setValue(bar.maximum())
