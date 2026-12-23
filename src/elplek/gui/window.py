"""The main window: opens a diagram, runs the studies and shows their results."""

from __future__ import annotations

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
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolBar,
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
QPushButton { background: #2563EB; color: white; border: 0; border-radius: 4px; padding: 7px; }
QPushButton:hover { background: #1D4ED8; }
QPushButton:disabled { background: #B8C0CC; }
QComboBox, QLineEdit { background: white; color: #1E293B; border: 1px solid #CBD5E1;
    border-radius: 4px; padding: 4px; }
QComboBox QAbstractItemView { background: white; color: #1E293B; }
QTabWidget::pane { border: 0; border-top: 1px solid #CBD5E1; }
QTabBar::tab { background: transparent; color: #475569; padding: 6px 12px; border: 0;
    border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: #1D4ED8; border-bottom-color: #2563EB; }
QTableWidget { background: white; color: #1E293B; border: 0; gridline-color: #E2E8F0; }
QHeaderView::section { background: #EEF1F5; color: #475569; border: 0;
    border-bottom: 1px solid #CBD5E1; padding: 4px; }
QPlainTextEdit { background: white; color: #1E293B; border: 0; }
"""


def _icon(*lines: tuple[tuple[float, float], ...], color: str = "#1E293B") -> QIcon:
    """An icon of lines in a square of 24 x 24."""
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(2, 2)
    pen = QPen(QColor(color), 1.7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    for line in lines:
        painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in line]))
    painter.end()
    return QIcon(pixmap)


def _table(*headers: str) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().hide()
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    table.verticalHeader().setDefaultSectionSize(24)
    return table


def _fill(table: QTableWidget, rows) -> None:
    table.setRowCount(len(rows))
    for number, row in enumerate(rows):
        for column, text in enumerate(row):
            table.setItem(number, column, QTableWidgetItem(text))


class MainWindow(QMainWindow):
    """Shows a diagram. It neither changes nor saves the file."""

    def __init__(self) -> None:
        super().__init__()
        self.diagram: SldDiagram | None = None
        self.path: Path | None = None
        self.result: StudyResult | None = None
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

    # -- the parts of the window

    def _dock(self, title: str, widget: QWidget, area: Qt.DockWidgetArea) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(title)
        dock.setWidget(widget)
        self.addDockWidget(area, dock)
        return dock

    def _make_study_panel(self) -> None:
        self.method = QComboBox()
        self.method.addItems(_METHODS)
        self.fault = QComboBox()
        for key, name in FAULT_NAMES.items():
            self.fault.addItem(name, key)
        self.place = QComboBox()
        self.time = QComboBox()
        self.time.currentIndexChanged.connect(self._show_frame)
        self.calculate = QPushButton("Calculate fault")
        self.calculate.clicked.connect(lambda: self.run_fault())
        self.tap_changers = QCheckBox("With tap changers")
        self.load_flow_button = QPushButton("Calculate load flow")
        self.load_flow_button.clicked.connect(lambda: self.run_load_flow())
        self.command = QLineEdit()
        self.command.setReadOnly(True)
        self.command.setToolTip("The command that does the same calculation")
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow("Method", self.method)
        form.addRow("Fault", self.fault)
        form.addRow("Place", self.place)
        form.addRow(self.calculate)
        form.addRow("Time", self.time)
        flow = QFormLayout()
        flow.addRow(self.tap_changers)
        flow.addRow(self.load_flow_button)
        study = QWidget(objectName="panel")
        layout = QVBoxLayout(study)
        layout.addWidget(QLabel("<b>Short circuit</b>"))
        layout.addLayout(form)
        layout.addSpacing(12)
        layout.addWidget(QLabel("<b>Load flow</b>"))
        layout.addLayout(flow)
        layout.addStretch()
        layout.addWidget(QLabel("Equivalent command"))
        layout.addWidget(self.command)

        self.properties = _table("Parameter", "Value")
        self.heading = QLabel("Select a component")
        self.heading.setWordWrap(True)
        properties = QWidget(objectName="panel")
        layout = QVBoxLayout(properties)
        layout.addWidget(self.heading)
        layout.addWidget(self.properties)
        self.side = QTabWidget()
        self.side.addTab(study, "Study")
        self.side.addTab(properties, "Properties")
        self.side.setMinimumWidth(270)
        self.side_dock = self._dock("Panel", self.side, Qt.DockWidgetArea.RightDockWidgetArea)

    def _make_results(self) -> None:
        self.table = _table("Component", "Quantity", "Value")
        self.table.itemSelectionChanged.connect(self._select_from_table)
        self.messages = QPlainTextEdit(readOnly=True)
        self.bottom = QTabWidget()
        self.bottom.addTab(self.table, "Results")
        self.bottom.addTab(self.messages, "Messages")
        self.bottom_dock = self._dock("Output", self.bottom, Qt.DockWidgetArea.BottomDockWidgetArea)
        self.resizeDocks([self.bottom_dock], [190], Qt.Orientation.Vertical)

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
        self.open_action = self._action("&Open...", self.choose_file, keys.Open, _icon(folder))
        quit_action = self._action("&Quit", self.close, keys.Quit)
        zoom_in = self._action("Zoom &in", lambda: self.view.zoom(1.25), keys.ZoomIn,
                               _icon(lens, handle, minus, ((10, 7), (10, 13))))  # fmt: skip
        zoom_out = self._action("Zoom &out", lambda: self.view.zoom(0.8), keys.ZoomOut,
                                _icon(lens, handle, minus))  # fmt: skip
        fit = self._action("&Fit to window", self.view.fit, "Ctrl+0", _icon(*corners))
        clear = self._action("&Clear results", self.clear_results, "Esc")
        flow = self._action("&Load flow", self.run_load_flow, "F9")
        flow.setToolTip("Load flow (F9)")

        self.method_actions = QActionGroup(self)
        methods = []
        for name, short in (("Dynamic", "DYN"), ("IEC 60909", "IEC")):
            action = QAction(short, self, checkable=True, checked=name == "Dynamic")
            action.setToolTip(f"{name} short circuits")
            action.triggered.connect(lambda _=False, n=name: self.method.setCurrentText(n))
            self.method_actions.addAction(action)
            methods.append(action)
        self.method.currentIndexChanged.connect(lambda i: methods[i].setChecked(True))
        faults = []
        for number, (key, short) in enumerate(
            (("3ph", "3ph"), ("ll", "L-L"), ("le", "L-E"), ("lle", "L-L-E"))
        ):
            action = self._action(short, lambda k=key: self.run_fault(k), f"F{number + 5}")
            action.setToolTip(f"{FAULT_NAMES[key]} fault (F{number + 5})")
            faults.append(action)
        self.study_actions = [flow, clear, *faults]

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
        bar.setIconSize(QSize(20, 20))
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
        for widget in (self.calculate, self.load_flow_button, self.place):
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
        self._show_component(None)
        self.clear_results()
        self._set_enabled(True)
        self.view.fit()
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
            [
                (name, value if isinstance(value, str) else f"{value:g}")
                for name, value in zip(names, component.parameters)
            ],
        )

    # -- the studies

    def run_fault(self, fault: str | None = None) -> None:
        if fault is not None:
            self.fault.setCurrentIndex(self.fault.findData(fault))
        if self.place.count() == 0:
            self._show_error("The diagram has no short circuit in use and no bus with a label.")
            return
        method = _METHODS[self.method.currentText()]
        self._run(Study(method, self.fault.currentData(), self.place.currentData()))

    def run_load_flow(self) -> None:
        self._run(Study("load-flow", tap_changers=self.tap_changers.isChecked()))

    def _run(self, study: Study) -> None:
        if self.diagram is None or self.path is None:
            return
        self.clear_results()
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = run_study(self.diagram, study, self.path.name)
        except (ArithmeticError, LookupError, ValueError, RuntimeError) as error:
            # the port refuses what Elplek does not calculate either, or what is not ported
            self._show_error(str(error))
            return
        finally:
            QGuiApplication.restoreOverrideCursor()
        self.result = result
        self.command.setText(result.command)
        self.command.setCursorPosition(0)
        self.messages.setPlainText("\n".join(result.messages))
        self.bottom.setTabText(1, f"Messages ({len(result.messages)})" if result.messages
                               else "Messages")  # fmt: skip
        self.time.blockSignals(True)
        self.time.addItems([f"{f.time:g} s" for f in result.frames if f.time is not None])
        self.time.blockSignals(False)
        self.time.setEnabled(self.time.count() > 0)
        self.bottom.setCurrentIndex(0)
        self._show_frame()

    def _show_frame(self) -> None:
        if self.result is None:
            return
        frame = self.result.frames[max(self.time.currentIndex(), 0)]
        self.view.scene().show_notes(frame.notes)
        self.table.blockSignals(True)
        _fill(self.table, frame.rows)
        self.table.blockSignals(False)
        time = "" if frame.time is None else f", t = {frame.time:g} s"
        self.statusBar().showMessage(self.result.title + time)

    def _show_error(self, text: str) -> None:
        self.clear_results()
        self.messages.setPlainText(text)
        self.bottom.setCurrentIndex(1)
        self.statusBar().showMessage("Not calculated: see the messages")

    def clear_results(self) -> None:
        self.result = None
        self.view.scene().show_notes({})
        self.table.setRowCount(0)
        self.messages.clear()
        self.bottom.setTabText(1, "Messages")
        self.command.clear()
        self.time.blockSignals(True)
        self.time.clear()
        self.time.blockSignals(False)
        self.time.setEnabled(False)

    def _select_from_table(self) -> None:
        """Show in the diagram the component of the selected result."""
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        label = self.table.item(rows[0].row(), 0).text()
        for item in self.view.scene().items_by_index:
            if item.component.label == label:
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
