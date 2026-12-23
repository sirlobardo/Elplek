"""The main window: opens a diagram, runs the studies and shows their results."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..sld import SldComponent, SldDiagram, read_sld
from ..sld_symbols import SLD_PARAMETERS
from .scene import DiagramScene, DiagramView
from .study import FAULT_NAMES, Study, StudyResult, run_study

_AT_SYMBOL = "Short circuit of the diagram"
_METHODS = {"Dynamic": "dynamic", "IEC 60909": "iec"}
STYLE = """
* { font-family: "Segoe UI", "Inter", "Noto Sans", sans-serif; font-size: 13px; }
QMainWindow, QToolBar, QMenuBar, QStatusBar, QDockWidget, QTabWidget > QWidget, QWidget#panel {
    background: #EEF1F5; color: #1E293B; }
QLabel, QCheckBox { color: #1E293B; }
QToolBar { border: 0; border-bottom: 1px solid #CBD5E1; padding: 3px; spacing: 2px; }
QToolBar::separator { background: #CBD5E1; width: 1px; margin: 5px 6px; }
QToolButton { border: 0; border-radius: 4px; padding: 5px 8px; color: #1E293B; }
QToolButton:hover { background: #DDE3EB; }
QToolButton:checked { background: #DBE7FE; color: #1D4ED8; }
QToolButton:disabled { color: #94A3B8; }
QLabel#section { color: #64748B; font-size: 11px; font-weight: 600; }
QLabel#heading { font-size: 15px; font-weight: 600; }
QTabWidget::pane { border: 0; border-top: 1px solid #CBD5E1; }
QTabBar::tab { background: transparent; color: #475569; padding: 6px 12px; border: 0;
    border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: #1D4ED8; border-bottom-color: #2563EB; }
QTableWidget { background: white; alternate-background-color: #F5F7FA; color: #1E293B; border: 0;
    selection-background-color: #DBE7FE; selection-color: #1E293B; }
QTableWidget::item { padding: 0 10px; }
QHeaderView { background: #EEF1F5; }
QHeaderView::section { background: #EEF1F5; color: #64748B; border: 0; font-weight: 600;
    border-bottom: 1px solid #CBD5E1; padding: 5px 10px; }
QPlainTextEdit { background: white; color: #1E293B; border: 0; }
"""


_INK, _RED, _BLUE, _AMBER, _GRAY = "#1E293B", "#DC2626", "#2563EB", "#EAB308", "#94A3B8"
# points in a square of 24 x 24, color, and width or 0 to fill
_Stroke = tuple[tuple[tuple[float, float], ...], str, float]


def _icon(*strokes: _Stroke) -> QIcon:
    pixmap = QPixmap(96, 96)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(4, 4)
    for points, color, width in strokes:
        polygon = QPolygonF([QPointF(x, y) for x, y in points])
        if width:
            pen = QPen(QColor(color), width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPolyline(polygon)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color))
            painter.drawPolygon(polygon)
            painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.end()
    return QIcon(pixmap)


def _fault_icon(fault: str) -> QIcon:
    """The flash between conductors of Elplek's buttons, with an earth where there is one."""
    flash = ((22, 3), (9.5, 7.6), (13, 10.6), (2, 20.5), (16.5, 13.6), (12.6, 10.4))
    strokes = [(((1, 2.5), (23, 2.5)), _AMBER, 2.0), (((1, 21.5), (23, 21.5)), _GRAY, 2.0)]
    if fault in ("ll", "lle"):
        strokes += [(((1, y), (5.5, y)), _BLUE, 2.0) for y in (8.5, 14)]
    if fault == "ll":
        strokes += [(((18.5, y), (23, y)), _BLUE, 2.0) for y in (8.5, 14)]
    strokes.append((flash, _RED, 0))
    if fault in ("le", "lle"):
        earth = (((20.2, 8), (20.2, 13.5)), ((17.6, 13.5), (22.8, 13.5)),
                 ((18.6, 15.8), (21.8, 15.8)), ((19.6, 18.1), (20.8, 18.1)))  # fmt: skip
        strokes += [(line, _INK, 1.4) for line in earth]
    return _icon(*strokes)


def _load_flow_icon() -> QIcon:
    """A bus that supplies three loads, as on Elplek's button."""
    strokes = [(((12, 2), (12, 8)), _INK, 1.8), (((8.5, 2), (15.5, 2)), _INK, 2.4),
               (((2, 8.5), (22, 8.5)), _INK, 3.0)]  # fmt: skip
    for x in (5, 12, 19):
        strokes += [(((x, 11), (x, 20)), _RED, 1.5),
                    (((x - 2.2, 17.5), (x, 20.5), (x + 2.2, 17.5)), _RED, 1.5)]  # fmt: skip
    return _icon(*strokes)


def _line_icon(*lines: tuple[tuple[float, float], ...]) -> QIcon:
    return _icon(*((line, _INK, 1.6) for line in lines))


class _Dock(QDockWidget):
    """A dock that remembers that the user closed it."""

    closed_by_user = False

    def closeEvent(self, event) -> None:  # noqa: N802
        self.closed_by_user = True
        super().closeEvent(event)


def _table(*headers: str) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().hide()
    table.setShowGrid(False)
    table.setAlternatingRowColors(True)
    table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.horizontalHeader().setHighlightSections(False)
    table.verticalHeader().setDefaultSectionSize(25)
    return table


_NAMES = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
_VALUES = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def _fill(table: QTableWidget, columns: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
    """Names on the left and values on the right, in columns as wide as they need."""
    table.setColumnCount(len(columns))
    table.setRowCount(len(rows))
    for column, name in enumerate(columns):
        header = QTableWidgetItem(name)
        header.setTextAlignment(_VALUES if column else _NAMES)
        table.setHorizontalHeaderItem(column, header)
    for number, row in enumerate(rows):
        for column, text in enumerate(row):
            item = QTableWidgetItem(text)
            item.setTextAlignment(_VALUES if column else _NAMES)
            table.setItem(number, column, item)
    table.resizeColumnsToContents()
    for column in range(len(columns)):
        table.setColumnWidth(column, max(table.columnWidth(column) + 12, 120))


def _section(text: str) -> QLabel:
    return QLabel(text.upper(), objectName="section")


class MainWindow(QMainWindow):
    """Shows a diagram. It neither changes nor saves the file."""

    def __init__(self) -> None:
        super().__init__()
        self.diagram: SldDiagram | None = None
        self.path: Path | None = None
        self.result: StudyResult | None = None
        self.study: Study | None = None
        self.setWindowTitle("pyplek")
        self.resize(1280, 800)
        self.setStyleSheet(STYLE)
        self.view = DiagramView()
        self.setCentralWidget(self.view)
        self._make_study_panel()
        self._make_results()
        self._make_actions()
        self.where = QLabel()
        self.statusBar().addPermanentWidget(self.where)
        self.statusBar().showMessage("Open a diagram to begin")
        self._set_enabled(False)
        self.form.setRowVisible(self.time, False)

    # -- the parts of the window

    def _dock(self, title: str, widget: QTabWidget, area: Qt.DockWidgetArea) -> _Dock:
        dock = _Dock(title, self)
        dock.setTitleBarWidget(QWidget())  # the tabs say what it has
        close = QToolButton(text="✕", toolTip="Hide (see the View menu)")
        close.clicked.connect(dock.close)
        widget.setCornerWidget(close)
        dock.setObjectName(title)
        dock.setWidget(widget)
        self.addDockWidget(area, dock)
        return dock

    def _make_study_panel(self) -> None:
        self.place = QComboBox()
        self.place.activated.connect(lambda _: self._recalculate_fault())
        self.time = QComboBox()
        self.time.currentIndexChanged.connect(self._show_frame)
        self.tap_changers = QCheckBox("With tap changers")
        self.tap_changers.clicked.connect(lambda _: self._recalculate_load_flow())
        self.single_negative = QCheckBox("Use I2 (not 3·I2) in relays")  # as Elplek has it
        self.single_negative.clicked.connect(lambda _: self._recalculate_fault())
        self.form = form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow("Place", self.place)
        form.addRow("Time", self.time)
        study = QWidget(objectName="panel")
        layout = QVBoxLayout(study)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.addWidget(_section("Short circuit"))
        layout.addLayout(form)
        layout.addWidget(self.single_negative)
        layout.addSpacing(16)
        layout.addWidget(_section("Load flow"))
        layout.addWidget(self.tap_changers)
        layout.addStretch()

        self.properties = _table("Parameter", "Value")
        self.heading = QLabel("Select a component", objectName="heading")
        self.heading.setWordWrap(True)
        properties = QWidget(objectName="panel")
        layout = QVBoxLayout(properties)
        layout.setContentsMargins(0, 14, 0, 0)
        layout.setSpacing(12)
        self.heading.setContentsMargins(16, 0, 16, 0)
        layout.addWidget(self.heading)
        layout.addWidget(self.properties)
        self.side = QTabWidget()
        self.side.addTab(study, "Study")
        self.side.addTab(properties, "Properties")
        self.side.setMinimumWidth(270)
        self.side_dock = self._dock("Panel", self.side, Qt.DockWidgetArea.RightDockWidgetArea)

    def _make_results(self) -> None:
        self.table = _table("Component")
        self.table.itemSelectionChanged.connect(self._select_from_table)
        self.messages = QPlainTextEdit(readOnly=True)
        self.bottom = QTabWidget()
        self.bottom.addTab(self.table, "Results")
        self.bottom.addTab(self.messages, "Messages")
        self.bottom_dock = self._dock("Output", self.bottom, Qt.DockWidgetArea.BottomDockWidgetArea)
        self.bottom_dock.hide()
        action = self.bottom_dock.toggleViewAction()
        action.triggered.connect(self._output_toggled)

    def _action(self, text: str, slot, shortcut=None, icon: QIcon | None = None) -> QAction:
        action = QAction(text, self)
        action.triggered.connect(lambda checked=False: slot())
        if shortcut is not None:
            action.setShortcut(shortcut)
        if icon is not None:
            action.setIcon(icon)
        return action

    def _make_actions(self) -> None:
        keys = QKeySequence.StandardKey
        folder = ((3, 19), (3, 5), (9, 5), (11, 8), (20, 8), (20, 19), (3, 19))
        lens = ((10, 4), (14, 6), (16, 10), (14, 14), (10, 16), (6, 14), (4, 10), (6, 6), (10, 4))
        handle, minus = ((14.5, 14.5), (20, 20)), ((7, 10), (13, 10))
        corners = (((4, 9), (4, 4), (9, 4)), ((15, 4), (20, 4), (20, 9)),
                   ((20, 15), (20, 20), (15, 20)), ((9, 20), (4, 20), (4, 15)))  # fmt: skip
        self.open_action = self._action("&Open...", self.choose_file, keys.Open,
                                        _icon((folder, _AMBER, 0), (folder, _INK, 1.5)))
        quit_action = self._action("&Quit", self.close, keys.Quit)
        zoom_in = self._action("Zoom &in", lambda: self.view.zoom(1.25), keys.ZoomIn,
                               _line_icon(lens, handle, minus, ((10, 7), (10, 13))))  # fmt: skip
        zoom_out = self._action("Zoom &out", lambda: self.view.zoom(0.8), keys.ZoomOut,
                                _line_icon(lens, handle, minus))  # fmt: skip
        fit = self._action("&Fit to window", self.view.fit, "Ctrl+0", _line_icon(*corners))
        clear = self._action("&Clear results", self.clear_results, "Esc")
        flow = self._action("&Load flow", self.run_load_flow, "F9", _load_flow_icon())
        flow.setCheckable(True)
        flow.setToolTip("Load flow (F9)")

        self.method_actions = QActionGroup(self)
        methods = []
        for name, short in (("Dynamic", "DYN"), ("IEC 60909", "IEC")):
            action = QAction(short, self, checkable=True, checked=name == "Dynamic")
            action.setData(_METHODS[name])
            action.setToolTip(f"{name} short circuits")
            action.triggered.connect(lambda _=False: self._recalculate_fault())
            self.method_actions.addAction(action)
            methods.append(action)
        faults = []
        for number, key in enumerate(FAULT_NAMES):
            action = self._action(f"{FAULT_NAMES[key]} fault", lambda k=key: self.run_fault(k),
                                  f"F{number + 5}", _fault_icon(key))  # fmt: skip
            action.setCheckable(True)
            action.setData(key)
            action.setToolTip(f"{FAULT_NAMES[key]} fault (F{number + 5})")
            faults.append(action)
        self.study_actions = [flow, clear, *faults]
        self.flow_action, self.fault_actions = flow, faults

        menu = self.menuBar().addMenu("&File")
        menu.addActions([self.open_action, quit_action])
        menu = self.menuBar().addMenu("&View")
        menu.addActions([zoom_in, zoom_out, fit])
        menu.addSeparator()
        menu.addActions([self.side_dock.toggleViewAction(), self.bottom_dock.toggleViewAction()])
        menu = self.menuBar().addMenu("&Study")
        menu.addActions([*methods, *faults, flow, clear])
        self.menuBar().addMenu("&Help").addAction(self._action("&About", self._about))

        bar = QToolBar("Tools", movable=False)
        bar.setObjectName("Tools")
        bar.setIconSize(QSize(26, 26))
        self.addToolBar(bar)
        for group in ([self.open_action], [zoom_in, zoom_out, fit], methods, faults, [flow]):
            bar.addActions(group)
            bar.addSeparator()

    def _about(self) -> None:
        QMessageBox.about(
            self, "About pyplek",
            "pyplek, a Python port of Elplek 0.995.\n\n"
            "This interface shows diagrams and their results. It does not change files.",
        )  # fmt: skip

    def _set_enabled(self, enabled: bool) -> None:
        for widget in (self.place, self.single_negative, self.tap_changers):
            widget.setEnabled(enabled)
        for action in self.study_actions:
            action.setEnabled(enabled)

    # -- the diagram

    def choose_file(self) -> None:
        folder = str(self.path.parent) if self.path else ""
        name, _ = QFileDialog.getOpenFileName(
            self, "Open a diagram", folder, "Elplek diagrams (*.sld);;All files (*)"
        )
        if name:
            self.open_file(name)

    def open_file(self, name: str | Path) -> bool:
        """Show the diagram of a file; the present one stays if it cannot be read."""
        path = Path(name)
        try:
            diagram = read_sld(path)
            if not diagram.components:  # as any other text, whose lines are ignored
                raise ValueError("The file has no components.")
            scene = DiagramScene(diagram)
        except (OSError, ValueError, NotImplementedError) as error:
            QMessageBox.warning(self, "The diagram cannot be opened", f"{path.name}\n\n{error}")
            return False
        self.diagram, self.path = diagram, path
        self.view.show_scene(scene)
        scene.selectionChanged.connect(self._show_selected)
        self._fill_places(diagram)
        self.single_negative.setChecked(diagram.three_times_negative is False)
        self._show_component(None)
        self.clear_results()
        self._set_enabled(True)
        self.view.fit_legible()
        self.setWindowTitle(f"{path.name} — pyplek")
        self.where.setText(f"{len(diagram.components)} components    {diagram.frequency:g} Hz")
        self.statusBar().showMessage(diagram.title or str(path))
        return True

    def _fill_places(self, diagram: SldDiagram) -> None:
        """The diagram's fault, if it has one, and the buses, whose label must be unique."""
        self.place.clear()
        faults = [c for c in diagram.components if c.kind == "Short Circuit" and c.in_use]
        if len(faults) == 1:
            self.place.addItem(_AT_SYMBOL, None)
        labels = [c.label for c in diagram.components if c.label]
        for component in diagram.components:
            if component.kind == "bus" and labels.count(component.label) == 1:
                self.place.addItem(f"Bus {component.label}", component.label)

    def _show_selected(self) -> None:
        selected = self.view.scene().selectedItems()
        self._show_component(selected[0].component if selected else None)
        if selected:
            self.side.setCurrentIndex(1)

    def _show_component(self, component: SldComponent | None) -> None:
        if component is None:
            self.heading.setText("Select a component")
            self.properties.setRowCount(0)
            return
        state = "" if component.in_use else " (not in use)"
        self.heading.setText(f"{component.kind} {component.label}{state}")
        names = SLD_PARAMETERS[component.kind][0]
        _fill(
            self.properties,
            ("Parameter", "Value"),
            [
                (name, value if isinstance(value, str) else f"{value:g}")
                for name, value in zip(names, component.parameters)
            ],
        )

    # -- the studies

    def run_fault(self, fault: str = "3ph") -> None:
        if self.place.count() == 0:
            self._show_error("The diagram has no short circuit in use and no bus with a label.")
            return
        method = self.method_actions.checkedAction().data()
        triple = not self.single_negative.isChecked()
        self._run(
            Study(method, fault, self.place.currentData(), three_times_negative=triple)
        )

    def run_load_flow(self) -> None:
        self._run(Study("load-flow", tap_changers=self.tap_changers.isChecked()))

    def _recalculate_fault(self) -> None:
        """After another method or place, when a fault is shown."""
        if self.study is not None and self.study.method != "load-flow":
            self.run_fault(self.study.fault)

    def _recalculate_load_flow(self) -> None:
        if self.study is not None and self.study.method == "load-flow":
            self.run_load_flow()

    def _run(self, study: Study) -> None:
        if self.diagram is None or self.path is None:
            return
        self._reset()
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = run_study(self.diagram, study)
        except (ArithmeticError, LookupError, ValueError, RuntimeError) as error:
            # the port refuses what Elplek does not calculate either, or what is not ported
            self._show_error(str(error))
            return
        finally:
            QGuiApplication.restoreOverrideCursor()
        self.result, self.study = result, study
        for action in self.fault_actions:
            action.setChecked(study.method != "load-flow" and action.data() == study.fault)
        self.flow_action.setChecked(study.method == "load-flow")
        self.messages.setPlainText("\n".join(result.messages))
        self.bottom.setTabText(1, f"Messages ({len(result.messages)})" if result.messages
                               else "Messages")  # fmt: skip
        self.time.blockSignals(True)
        self.time.addItems([f"{f.time:g} s" for f in result.frames if f.time is not None])
        self.time.blockSignals(False)
        self.form.setRowVisible(self.time, self.time.count() > 0)
        self.bottom.setCurrentIndex(0)
        if not self.bottom_dock.closed_by_user:
            self._show_output()
        self._show_frame()

    def _show_frame(self) -> None:
        if self.result is None:
            return
        frame = self.result.frames[max(self.time.currentIndex(), 0)]
        self.view.scene().show_notes(frame.notes, self.result.place, frame.pieces)
        self.table.blockSignals(True)
        _fill(self.table, frame.columns, frame.rows)
        self.table.blockSignals(False)
        time = "" if frame.time is None else f", t = {frame.time:g} s"
        self.statusBar().showMessage(self.result.title + time)

    def _show_error(self, text: str) -> None:
        self._reset()
        self._show_output()
        self.messages.setPlainText(text)
        self.bottom.setCurrentIndex(1)
        self.statusBar().showMessage("Not calculated: see the messages")

    def clear_results(self) -> None:
        self._reset()
        self.bottom_dock.hide()

    def _output_toggled(self, shown: bool) -> None:
        self.bottom_dock.closed_by_user = not shown

    def _show_output(self) -> None:
        if self.bottom_dock.isHidden():
            self.bottom_dock.show()
            self.resizeDocks([self.bottom_dock], [170], Qt.Orientation.Vertical)

    def _reset(self) -> None:
        self.result = None
        self.study = None
        for action in (self.flow_action, *self.fault_actions):
            action.setChecked(False)
        self.view.scene().show_notes({})
        self.table.setRowCount(0)
        self.messages.clear()
        self.bottom.setTabText(1, "Messages")
        self.time.blockSignals(True)
        self.time.clear()
        self.time.blockSignals(False)
        self.form.setRowVisible(self.time, False)

    def _select_from_table(self) -> None:
        """Show in the diagram the component of the selected result."""
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        # a component with several terminals has a line for each, such as "T1 (2)"
        label = self.table.item(rows[0].row(), 0).text()
        name = label.rpartition(" (")[0] or label
        fault = self.result.place if self.result is not None and label == "Fault" else None
        for item in self.view.scene().items_by_index:
            if item.index == fault or fault is None and item.component.label in (label, name):
                scene = self.view.scene()
                scene.blockSignals(True)
                scene.clearSelection()
                item.setSelected(True)
                scene.blockSignals(False)
                self._show_component(item.component)
                self.view.ensureVisible(item)
                self.view.viewport().update()
                return


def make_application(arguments: list[str]) -> QApplication:
    application = QApplication.instance() or QApplication(["pyplek", *arguments])
    application.setApplicationName("pyplek")
    application.setStyle("Fusion")
    # the colors of the window are light; those that a dark system adds do not go with them
    application.styleHints().setColorScheme(Qt.ColorScheme.Light)
    return application


def run(arguments: list[str]) -> int:
    """Start the interface, with the diagram of the first argument if there is one."""
    application = make_application(arguments)
    window = MainWindow()
    window.show()
    if arguments:
        window.open_file(arguments[0])
    return application.exec()
