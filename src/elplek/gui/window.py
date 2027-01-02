"""The main window: opens a diagram, runs the studies and shows their results."""

from __future__ import annotations

import sys
from argparse import Namespace
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import partial
from html import escape
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import (
    QByteArray,
    QEvent,
    QLibraryInfo,
    QLocale,
    QPoint,
    QPointF,
    QRectF,
    QSettings,
    QSize,
    Qt,
    QTemporaryDir,
    QTimer,
    QTranslator,
    QUrl,
)
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QDesktopServices,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QPageLayout,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
    QUndoCommand,
    QUndoGroup,
    QUndoStack,
)
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QApplication,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProxyStyle,
    QPushButton,
    QScrollArea,
    QStyle,
    QTabBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import impedance_forms as forms
from ..sld import SldDiagram, decode_sld, parse_sld
from ..sld_atp import write_atp
from ..sld_emtp import write_emtp
from ..sld_distance_markers import with_distance_markers
from ..sld_drawings import (
    ARROW,
    DIRECTIONS,
    FLAG,
    TEXT,
    TRIANGLE,
    SldDrawing,
    drawing_lines,
    drawings as free_drawings,
    parse_drawings,
    with_drawings,
)
from ..sld_notes import RELAYS_WITH_NOTE, relay_note
from ..version import installed_version
from ..sld_own_equations import RELAY as EQUATION_RELAY
from ..sld_own_equations import with_equation
from ..sld_relay_groups import other_groups, with_relay_conditions
from ..sld_results_export import write_currents_with_time, write_impedances_with_time
from ..sld_saved_graphs import (
    COORDINATION,
    SavedGraph,
    distance_graph_kind,
    with_saved_graph,
    without_saved_graph,
)
from ..sld_symbols import SLD_SYMBOLS
from ..sld_write import format_sld
from . import bases, draw, find, notes, problems, settings, several, sheet, theme
from .calculators import chosen_of, put_sum
from .calculators_panel import CAPACITORS, K0, PER_UNIT, SUM, CalculatorsPanel
from .colors import NAMES as COLOR_NAMES
from .colors import change_color, color_by_voltage
from .conditions import ConditionsDialog
from .coordination_panel import CoordinationPanel
from .curves import CurvePanel
from .distance_chart import DistancePanel
from .document import DocumentWidget
from .drawings import TOOL as DRAWING_TOOL
from .drawings import DrawingsPanel, brought, fitted
from .edit import (
    BREAKERS,
    change_breaker,
    change_marked,
    change_label,
    change_load_multiplier,
    change_title,
    change_use,
    check_change,
    is_closed,
    losses,
    open_breakers,
    save_diagram,
    set_value,
    value_of,
)
from .follow import follow, moved_alone
from .equations import EquationDialog
from .insert import insert, moved_onto
from .labels import Display, LabelsDialog
from .language import LANGUAGES, chosen, tr, use
from .language import current as current_language
from .matrices_panel import MatricesPanel
from .paper import DiagramPaper
from .phasor_chart import PhasorPanel
from .phasors import Phasors, measuring_places
from .recovery import Left, Recovery
from .scene import COLORS, ComponentItem, DiagramScene
from .report_dialog import ReportDialog
from .separate import overlaps, separate
from .fuses import FuseDialog
from .settings import CURRENT_TRANSFORMERS, DISTANCE, SCENARIOS, fill_scenario, loads_without
from .single import first_window
from .study import ALL_BUSES, FAULT_NAMES, NO_LABEL, Study, StudyResult, run_study
from .symbols import drawings
from .tabs import PanelTabs
from .terminal import TerminalPanel
from .theme import tone
from .view import DiagramView
from .written_notes import DiagramNotes, RelayNoteDialog

DOCUMENTATION = "https://sirlobardo.github.io/Elplek/"
_AT_SYMBOL = "Short circuit of the diagram"
_EVERYWHERE = "Every bus"
_KEEP_AFTER = 2000  # ms from a change to its copy, which has those in between too
_SIDE_WIDTH = 300  # of the study and the properties, until it is dragged
_LOW_SCREEN = 940  # pixels, which the window needs with curves and phasors, and its frame
_PANELS = 3  # changes when the panels are other ones, whose old places do not fit
_SHORT_TIME = 4000  # ms that the status bar tells what has been done
_RECENT = 10  # diagrams in the menu
_AT_COMPONENT = "At "  # one that the terminal has named
# the components that can be added, as they are grouped in the panel
_GROUPS = {
    "Connections": ("wire", "bus", "Transmission line/km", "Impedance", "Sequence Impedance",
                    "Isolating impedance", "Mutual impedance", "Capacitor", "Ground",
                    "Grounding Impedance", "Terminating Star"),
    "Sources and loads": ("Feeder", "Generator", "Synch.Motor",
                          "Asynchronous Motor or Generator", "Load", "Unsymmetrical load"),
    "Transformers": ("Transformator", "Transformator Y D", "Transformator D Y",
                     "Transformator D D", "Three-winding transformer", "Autotrafo",
                     "Ideal 1:1 YD transformer"),
    "Switching and protection": (
        "Breaker", "breaker-2", "Current Transformer", "Sum Current Transformer",
        "Summing Current Transformer", "Ground current trafo", "relay",
        "relay (normal inverse)", "relay (very inverse)", "relay (extremely inverse)",
        "relay (long time inverse)", "PGQ Overcurrent relay", "Electromechanical relay",
        "Recloser relay", "User defined relay", "Mho distance relay",
        "Polygonal distance relay", "Voltmeter"),
    "Faults": ("Short Circuit", "Open line fault"),
    "Notes": ("Text",),
}  # fmt: skip
# the keys that take them; one with several components goes to the next each time it is pressed
_KEYS = {
    "W": ("wire",),
    "B": ("bus",),
    "L": ("Transmission line/km",),
    "I": ("Impedance", "Sequence Impedance", "Isolating impedance", "Mutual impedance"),
    "K": ("Capacitor",),
    "E": ("Ground", "Grounding Impedance", "Terminating Star"),
    "F": ("Feeder",),
    "G": ("Generator",),
    "M": ("Asynchronous Motor or Generator", "Synch.Motor"),
    "D": ("Load", "Unsymmetrical load"),
    "T": _GROUPS["Transformers"],
    "S": ("Breaker", "breaker-2"),
    "C": ("Current Transformer", "Sum Current Transformer", "Summing Current Transformer",
          "Ground current trafo"),
    "R": ("relay", "relay (normal inverse)", "relay (very inverse)",
          "relay (extremely inverse)", "relay (long time inverse)"),
    "P": ("PGQ Overcurrent relay", "Electromechanical relay", "Recloser relay",
          "User defined relay"),
    "Z": ("Mho distance relay", "Polygonal distance relay"),
    "U": ("Voltmeter",),
    "X": ("Short Circuit", "Open line fault"),
    "N": ("Text",),
}  # fmt: skip
_KEY_NAMES = {  # of the families
    "I": "impedances", "E": "earthing", "M": "motors", "D": "loads", "T": "transformers",
    "S": "breakers", "C": "current transformers", "R": "overcurrent relays",
    "P": "combined relays", "Z": "distance relays", "X": "faults",
}  # fmt: skip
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
QFrame#find { background: white; border: 1px solid #CBD5E1; border-radius: 6px; }
QLineEdit#rename { padding: 1px 4px; border: 1px solid #2563EB; }
QToolButton#tool { padding: 2px; }
QToolButton#breakers { padding: 0 4px; max-height: 16px; }  /* no more than the text beside it */
QToolButton#fill { background: #DBE7FE; color: #1D4ED8; }
QFrame#offer { background: #FEF3C7; border-bottom: 1px solid #CBD5E1; }
QToolButton#breakers::menu-indicator { image: none; }
QToolButton#close { padding: 1px 4px; font-size: 11px; color: #64748B; }
QLabel#section { color: #64748B; font-size: 11px; font-weight: 600; }
QLabel#heading { font-size: 15px; font-weight: 600; }
QLabel#meaning { color: #475569; }
QLabel#problem { color: #B91C1C; }
QLineEdit { background: white; color: #1E293B; border: 1px solid #CBD5E1; border-radius: 4px;
    padding: 4px 6px; selection-background-color: #DBE7FE;
    selection-color: #1E293B; }
QLineEdit:focus { border-color: #2563EB; }
QTableWidget QLineEdit { border-radius: 0; padding: 0 8px; }
QTabWidget::pane { border: 0; border-top: 1px solid #CBD5E1; }
QListWidget { background: white; color: #1E293B; border: 0; font-size: 12px; }
QTabBar::tab { background: transparent; color: #475569; padding: 6px 12px; border: 0;
    border-bottom: 2px solid transparent; }
QTabBar#diagrams::tab { border-right: 1px solid #CBD5E1; }
QTabBar::tab:selected { color: #1D4ED8; border-bottom-color: #2563EB; }
QTableWidget { background: white; alternate-background-color: #F5F7FA; color: #1E293B; border: 0;
    selection-background-color: #DBE7FE; selection-color: #1E293B; }
QTableWidget::item { padding: 0 10px; }
QHeaderView { background: #EEF1F5; }
QHeaderView::section { background: #EEF1F5; color: #64748B; border: 0; font-weight: 600;
    border-bottom: 1px solid #CBD5E1; padding: 5px 10px; }
QPlainTextEdit, QTextBrowser { background: white; color: #1E293B; border: 0; }
"""


_INK, _RED, _BLUE, _AMBER, _GRAY = "#1E293B", "#DC2626", "#2563EB", "#EAB308", "#94A3B8"
# points in a square of 24 x 24, color, and width or 0 to fill
NEW_WINDOW = "--new-window"
_DIAGRAMS = "Elplek diagrams (*.sld)"
_DRAWINGS = "Elplek drawings (*.grf)"
_GRAPH_FILES = {
    ".png": "Image (*.png)",
    ".svg": "Vector drawing (*.svg)",
    ".pdf": "PDF document (*.pdf)",
    ".html": "Interactive web page (*.html)",
}
# the end of the name of each file with data, and its kind
_DATA_FILES = {
    "atp": (".atp", "ATP input file (*.atp)"),
    "emtp": (".dat", "EMTP input file (*.dat)"),
    "currents": ("-currents.txt", "Text file (*.txt)"),
    "impedances": ("-impedances.txt", "Text file (*.txt)"),
}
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
            pen = QPen(tone(color), width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPolyline(polygon)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tone(color))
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


def _curves_icon() -> QIcon:
    """Two characteristics between the axes of time and current."""
    return _icon((((3, 3), (3, 21), (22, 21)), _INK, 1.7),
                 (((6, 3), (7.5, 9), (11, 13), (16, 15), (16, 18), (22, 18)), _BLUE, 1.8),
                 (((11, 3), (12.5, 7), (16, 10), (22, 11.5)), _RED, 1.8))  # fmt: skip


def _terminal_icon() -> QIcon:
    """The mark after which a command is written."""
    frame = ((2, 4), (22, 4), (22, 20), (2, 20), (2, 4))
    return _icon((frame, _INK, 1.6), (((6, 8.5), (10, 12), (6, 15.5)), _BLUE, 1.8),
                 (((12, 16), (17.5, 16)), _BLUE, 1.8))  # fmt: skip


def _phasors_icon() -> QIcon:
    """Three phasors from one point."""
    def arrow(x: float, y: float, left: tuple, right: tuple, color: str) -> list[_Stroke]:
        return [(((12, 13), (x, y)), color, 1.8), ((left, (x, y), right), color, 1.8)]

    return _icon(*arrow(12, 2, (9, 5.5), (15, 5.5), _BLUE),
                 *arrow(21.5, 19, (17, 19.4), (20.2, 14.8), _RED),
                 *arrow(2.5, 19, (3.8, 14.8), (7, 19.4), _INK))  # fmt: skip


def _line_icon(*lines: tuple[tuple[float, float], ...]) -> QIcon:
    return _icon(*((line, _INK, 1.6) for line in lines))


class _LargeIcons(QProxyStyle):
    """For a menu in which one chooses by the icons."""

    def pixelMetric(self, metric, option=None, widget=None) -> int:  # noqa: N802
        if metric == QStyle.PixelMetric.PM_SmallIconSize:
            return 30
        return super().pixelMetric(metric, option, widget)


def _symbol_icon(symbol: str, number: int | None = None) -> QIcon:
    """The drawing of a component, for its button, or with another of `several.SYMBOLS`."""
    component = draw.at_point(symbol, 160, 160)
    if number is not None:
        status = "wire" if component.kind == "Breaker" else component.status  # closed
        component = replace(component, extra_parameter=number, status=status)
    (shapes,) = drawings([component])
    item = ComponentItem(-1, component, shapes)
    box: QRectF = item.boundingRect()
    pixmap = QPixmap(96, 96)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    scale = min(92 / max(box.width(), box.height()), 2.9)
    painter.translate(48, 48)
    painter.scale(scale, scale)
    painter.translate(-box.center())
    item.paint(painter, None)
    painter.end()
    return QIcon(pixmap)


class _Change(QUndoCommand):
    """The diagram before and after a change, and the components and drawings that it is about.

    Those of a ``kind`` from 0 on, one after the other, are undone together.
    """

    def __init__(
        self,
        window: MainWindow,
        text: str,
        diagram: SldDiagram,
        before: tuple[Sequence[int], Sequence[int]],
        after: tuple[Sequence[int], Sequence[int]],
        kind: int = -1,
    ) -> None:
        super().__init__(text)
        self.window = window
        self.kind = kind
        self.states = (window.diagram, *before), (diagram, *after)

    def id(self) -> int:
        return self.kind

    def mergeWith(self, other: QUndoCommand) -> bool:  # noqa: N802
        """Notes that are typed one after the other are one change."""
        self.states = self.states[0], other.states[1]
        return True

    def undo(self) -> None:
        self.window.show_changed(*self.states[0])

    def redo(self) -> None:
        self.window.show_changed(*self.states[1])


@dataclass(eq=False)
class _Open:
    """An open diagram, with what the window must know to show it again.

    That of the tab which is shown is in the window itself, and here since it was left.
    """

    diagram: SldDiagram
    path: Path | None
    contents: bytes  # of the file, when it was read or saved
    losses: list[str]  # what saving over the file would change besides
    changes: QUndoStack
    scene: DiagramScene
    look: tuple | None = None
    result: StudyResult | None = None
    study: Study | None = None
    problem: str = ""  # why the study was refused
    place: tuple[int, str | None] = (0, None)  # of the fault, in the panel
    scenario: str | None = None  # of the loads
    moment: int = 0
    phasor_places: tuple[int, ...] = ()
    curves: tuple | None = None
    distances: tuple | None = None
    coordination: tuple | None = None  # what is chosen in its panel
    summed: dict[str, str] = field(default_factory=dict)  # in the sum of impedances
    untidy: bool = False  # whether to offer to take overlapping components apart
    name: str = field(default_factory=lambda: uuid4().hex)  # of its copy

    def is_blank(self) -> bool:
        """Whether nothing is lost without it."""
        return self.path is None and self.changes.isClean() and not self.diagram.components


class _Dock(QDockWidget):
    """A dock that remembers that the user closed it."""

    closed_by_user = False

    def closeEvent(self, event) -> None:  # noqa: N802
        self.closed_by_user = True
        super().closeEvent(event)


def _table(*headers: str) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels([tr(header) for header in headers])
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
_UNITS = {
    bases.PHYSICAL: "V, A and ohm",
    bases.PER_UNIT: "Per unit",
    bases.PERCENT: "Percent of the nominal values",
}
_FORMS = {
    forms.RECTANGULAR: "R and X",
    forms.POLAR: "Size and angle",
    forms.FAULT: "Short circuit",
    forms.RATIOS: "Fault and ratios",
    forms.WITH_RATIO: "Z and X/R",
    forms.WITH_RESISTANCE: "Z and R",
    forms.WITH_ANGLE: "Z and angle",
}


def _fill(table: QTableWidget, columns: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
    """Names on the left and values on the right, in columns as wide as they need."""
    table.setColumnCount(len(columns))
    table.setRowCount(len(rows))
    for column, name in enumerate(columns):
        header = QTableWidgetItem(tr(name))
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
    return QLabel(tr(text).upper(), objectName="section")


class MainWindow(QMainWindow):
    """Shows a diagram and changes it. Only saving writes to a file."""

    def __init__(self) -> None:
        super().__init__()
        self.diagram: SldDiagram | None = None
        self.path: Path | None = None
        self.result: StudyResult | None = None
        self.study: Study | None = None
        self._messages: tuple[str, ...] = ()
        self._error = ""
        self.stacks = QUndoGroup(self)
        self.changes = self._no_changes = QUndoStack(self)  # of the diagram that is shown
        self.open: list[_Open] = []  # in the order of the tabs
        self.shown: _Open | None = None
        self.recovery = Recovery()
        self._to_keep: list[_Open] = []  # with changes since their last copy
        self._keep_timer = QTimer(self, interval=_KEEP_AFTER, singleShot=True)
        self._keep_timer.timeout.connect(self._keep_copies)
        self.selected: int | None = None  # the only one
        self._together: tuple[int, ...] = ()  # those whose parameters are shown
        self._chosen_units = bases.PHYSICAL  # also for the components that are selected next
        self._units = bases.PHYSICAL  # of the values that are shown
        # by the kind and whether in percent, for the components that are selected next
        self._chosen_forms: dict[tuple[str, bool], str] = {}
        self._form = ""
        self._copied_parameters: SldComponent | None = None
        self._large_icons = _LargeIcons("Fusion")
        self._large_icons.setParent(self)
        self._shown_places: tuple[int, ...] = ()
        self._pasted = 0  # how often what was copied was added at the same place
        self._pasted_at: QPointF | None = None
        self._contents = b""  # of the file, when it was read or saved
        self._losses: list[str] = []  # what saving over the file would change besides
        self.setWindowTitle("pyplek")
        self.resize(1280, 800)
        self.setStyleSheet(theme.style(STYLE))
        self._icons: list[tuple[QAction | QToolButton, Callable[[], QIcon]]] = []
        self.view = DiagramView()
        self.tabs = QTabBar(movable=True, expanding=False, drawBase=False)
        self.tabs.setObjectName("diagrams")
        self.tabs.setElideMode(Qt.TextElideMode.ElideMiddle)
        self.tabs.currentChanged.connect(self._choose_tab)
        self.tabs.tabMoved.connect(lambda old, new: self.open.insert(new, self.open.pop(old)))
        self.tabs.hide()
        middle = QWidget(objectName="panel")
        layout = QVBoxLayout(middle)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.tabs)
        layout.addWidget(self._make_offer())
        layout.addWidget(self.view)
        self.setCentralWidget(middle)
        self._make_palette()
        self._make_study_panel()
        self._make_results()
        self._make_curves()
        self._make_phasors()
        self._make_coordination()
        self._make_calculators()
        self._place_docks()
        self.view.moved.connect(self._move)
        self.view.stretched.connect(self._stretch)
        self.view.placed.connect(self._add)
        self.view.lined.connect(self._add_line)
        self.view.tool_changed.connect(self._show_tool)
        self.view.opened.connect(self._open_component)
        self.view.label_moved.connect(self._move_label)
        self.view.drawn.connect(self._add_drawing)
        self.view.redrawn.connect(self._redraw)
        self.view.renamed.connect(self._rename)
        self.view.menu_wanted.connect(self._show_menu)
        self.find_bar = find.FindBar(self.view)
        self.find_bar.wanted.connect(self._find)
        self._make_actions()
        self.breaker_button = QToolButton(objectName="breakers", autoRaise=True)
        self.breaker_button.setToolTip(tr("Which breakers are open"))
        self.breaker_button.setMenu(self.breaker_menu)
        self.breaker_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.breaker_button.hide()
        self.label_button = QToolButton(objectName="breakers", autoRaise=True)
        self.label_button.setText(tr("Some labels are hidden"))
        self.label_button.setToolTip(tr("Choose the labels that are shown"))
        self.label_button.clicked.connect(self._choose_labels)
        self.label_button.hide()
        self.statusBar().addPermanentWidget(self.label_button)
        self.statusBar().addPermanentWidget(self.breaker_button)
        self.where = QLabel()
        self.statusBar().addPermanentWidget(self.where)
        self._tell("Open a diagram to begin")
        self._set_enabled(False)
        self.form.setRowVisible(self.time, False)
        self._keeps_place = False
        self._waiting: list[str] = []  # files to open after the dialog that is shown
        self.setAcceptDrops(True)
        # files are for the window, not for its parts
        for part in (self.view, self.view.viewport(), *self.findChildren(QLineEdit)):
            part.setAcceptDrops(False)

    def _tell(self, text: str) -> None:
        self.statusBar().showMessage(tr(text))

    # -- the parts of the window

    def _dock(self, title: str, widget: QTabWidget, area: Qt.DockWidgetArea) -> _Dock:
        dock = _Dock(tr(title), self)
        dock.setTitleBarWidget(QWidget())  # the tabs say what it has
        close = QToolButton(text="✕", toolTip=tr("Hide (see the View menu)"))
        close.clicked.connect(dock.close)
        widget.setCornerWidget(close)
        dock.setObjectName(title)
        dock.setWidget(widget)
        self.addDockWidget(area, dock)
        return dock

    def _make_offer(self) -> QFrame:
        """The bar above a diagram whose file has components on top of each other.

        It asks nothing that has to be answered: one can go on without it.
        """
        self._kept_as_drawn: set[Path] = set()  # the files for which it was refused
        self.offer = QFrame(objectName="offer")
        layout = QHBoxLayout(self.offer)
        layout.setContentsMargins(12, 5, 6, 5)
        layout.setSpacing(6)
        label = QLabel(tr("Some components are drawn on top of each other."), wordWrap=True)
        layout.addWidget(label, 1)
        self.offer_accept = QToolButton(text=tr("Separate"), objectName="fill")
        self.offer_accept.setToolTip(tr("Make room between them. Ctrl+Z takes it back"))
        self.offer_accept.clicked.connect(self._separate)
        self.offer_refuse = QToolButton(text=tr("Not now"))
        self.offer_refuse.setToolTip(tr("Leave the diagram as it is. The Edit menu has it too"))
        close = QToolButton(text="✕", toolTip=tr("Close"))
        for button in (self.offer_refuse, close):
            button.clicked.connect(self._refuse_offer)
        for button in (self.offer_accept, self.offer_refuse, close):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            layout.addWidget(button)
        self.offer.hide()
        return self.offer

    def _refuse_offer(self) -> None:
        if self.path is not None:
            self._kept_as_drawn.add(self.path.resolve())
        self.shown.untidy = False
        self._show_offer()

    def _show_offer(self) -> None:
        """Show the bar while it is of use for the diagram that is shown."""
        one = self.shown
        self.offer.setVisible(one is not None and one.untidy and bool(overlaps(self.diagram)))

    def _make_palette(self) -> None:
        """The components that can be added, by group."""
        self.tools: dict[str, QToolButton] = {}
        keys = {
            kind: key + (f", pressed {turn} times" if turn > 1 else "")
            for key, kinds in _KEYS.items()
            for turn, kind in enumerate(kinds, start=1)
        }
        panel = QWidget(objectName="panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 10, 6, 10)
        layout.setSpacing(4)
        for group, kinds in _GROUPS.items():
            title = _section(group)
            title.setContentsMargins(2, 6, 0, 0)
            layout.addWidget(title)
            grid = QGridLayout()
            grid.setSpacing(2)
            for number, kind in enumerate(kinds):
                line = kind in ("wire", "bus")
                symbol = f"{kind}h_a_img" if line else ""
                symbol = symbol or next(iter(draw.PALETTE[kind][1]))
                button = QToolButton(checkable=True, objectName="tool")
                button.setToolTip(tr(f"{kind} ({keys[kind]})"))
                self._draw_icon(button, partial(_symbol_icon, symbol))
                button.setIconSize(QSize(36, 36))
                button.setFixedSize(44, 42)
                tool = kind if line else symbol
                button.clicked.connect(lambda on, t=tool: self.view.set_tool(t if on else ""))
                self.tools[kind] = button
                grid.addWidget(button, number // 4, number % 4)
            grid.setColumnStretch(4, 1)
            layout.addLayout(grid)
        layout.addStretch()
        area = QScrollArea(widgetResizable=True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(panel)
        self.palette_tabs = PanelTabs(218)
        self.palette_tabs.addTab(area, tr("Components"))
        self.drawings = DrawingsPanel()
        self.drawings.tool_wanted.connect(
            lambda shape: self.view.set_tool(DRAWING_TOOL + shape if shape else "")
        )
        self.drawings.changed.connect(self._change_drawings)
        self.view.next_drawing = self.drawings.drawing
        area = QScrollArea(widgetResizable=True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(self.drawings)
        self.palette_tabs.addTab(area, tr("Drawings"))
        self.palette_tabs.currentChanged.connect(
            lambda number: self.view.take_inside(number == 1)
        )
        self.palette_dock = self._dock(
            "Components", self.palette_tabs, Qt.DockWidgetArea.LeftDockWidgetArea
        )

    def _take(self, key: str) -> None:
        """The first component of a key, or the one after that which is taken already."""
        kinds = _KEYS[key]
        taken = [n for n, kind in enumerate(kinds) if self.tools[kind].isChecked()]
        kind = kinds[(taken[0] + 1) % len(kinds)] if taken else kinds[0]
        if not self.tools[kind].isChecked():
            self.tools[kind].click()

    def _show_tool(self, tool: str) -> None:
        if tool:  # the clicks are for the tool now, not for a panel that waits for one
            self.coordination.stop_picking()
            self.calculators.stop_picking()
        kind = SLD_SYMBOLS[tool].kind if tool in SLD_SYMBOLS else tool
        for name, button in self.tools.items():
            button.setChecked(name == kind)
        self.select_action.setChecked(not tool and not self.view.hand)
        self.hand_action.setChecked(self.view.hand)
        shape = tool.removeprefix(DRAWING_TOOL) if tool.startswith(DRAWING_TOOL) else ""
        self.drawings.show_tool(shape)
        if shape == TEXT:
            self._tell("Click where the text goes; Esc cancels")
            return
        if shape:
            self._tell("Drag from one corner to the other; Shift adds several, Esc cancels")
            return
        texts = {
            "": "",
            "wire": "Click where the wire begins and at each corner; it ends at a connection or "
            "with Esc, and Backspace takes a corner back",
            "bus": "Click where the bus begins and where it ends; Esc leaves",
        }
        text = f"Click to add {kind}; Ctrl+R turns it, Shift adds several, Esc cancels"
        for key, kinds in _KEYS.items():
            if kind in kinds and len(kinds) > 1:
                text += f", {key} takes the next kind"
        self._tell(texts.get(tool, text))

    def _make_choices(self) -> QFormLayout:
        """What the diagram shows: the quantities, and the phase or sequence."""
        # the voltages of the buses are shown after a load flow, and in a fault when wanted
        self._voltages = {True: "between", False: ""}
        self.shown_phase, self.shown_current, self.shown_voltage = (
            QComboBox(), QComboBox(), QComboBox()
        )  # fmt: skip
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for name, box, choices, keys, tip in (
            ("Phase", self.shown_phase, notes.PHASES, "Ctrl+H",
             "Of the currents and the voltages. The worst phase has the largest current "
             "or the lowest voltage."),
            ("CTs", self.shown_current, notes.CURRENTS, "Ctrl+I",
             "At the current transformers. IEC 60909 has currents only."),
            ("Buses", self.shown_voltage, notes.VOLTAGES, "Ctrl+U",
             "The voltage, chosen for faults and for the load flow separately. Per unit is of "
             "the nominal voltage Vn of the bus."),
        ):  # fmt: skip
            for key, text in choices.items():
                box.addItem(tr(text), key)
            box.setToolTip(tr(f"{tip} ({keys} takes the next one)"))
            box.activated.connect(lambda _: self._change_shown())
            form.addRow(tr(name), box)
        return form

    def _change_shown(self) -> None:
        """Show other quantities of the same results."""
        flow = self.study is not None and not self.study.is_fault
        self._voltages[flow] = self.shown_voltage.currentData()
        if self.result is not None:
            self._show_notes()

    def _next_shown(self, box: QComboBox, what: str) -> None:
        box.setCurrentIndex((box.currentIndex() + 1) % box.count())
        self._change_shown()
        self.statusBar().showMessage(f"{tr(what)}: {box.currentText().lower()}")

    def _show_notes(self) -> None:
        """Write the results at the components."""
        step = max(self.time.currentIndex(), 0)
        method = self.study.method
        self.shown_voltage.setCurrentIndex(
            self.shown_voltage.findData(self._voltages[not self.study.is_fault])
        )
        shown = notes.Shown(
            self.shown_phase.currentData(), self.shown_current.currentData(),
            self.shown_voltage.currentData(),
        )  # fmt: skip
        texts, pieces = notes.notes(self.diagram, self.result, step, shown, method)
        self.view.scene().show_notes(texts, self.result.place, pieces)

    def _tip(self, place: int) -> str:
        return notes.tip(self.diagram, place, self.result, max(self.time.currentIndex(), 0))

    def _make_study_panel(self) -> None:
        self.place = QComboBox()
        self.place.activated.connect(lambda _: self._recalculate_fault())
        self.place.setToolTip(
            tr("Where the fault is. At every bus, one after another, each bus shows its current")
        )
        self.time = QComboBox()
        self.time.currentIndexChanged.connect(self._show_frame)
        self.tap_changers = QCheckBox(tr("With tap changers"))
        self.tap_changers.clicked.connect(lambda _: self._recalculate_load_flow())
        self.output_voltages = QCheckBox(tr("Given terminal voltages"))
        self.output_voltages.setToolTip(
            tr("Generators and feeders keep the voltage at their terminals, and loads and motors "
               "are constant impedances: no power is kept")
        )  # fmt: skip
        self.output_voltages.clicked.connect(lambda _: self._recalculate_load_flow())
        self.single_negative = QCheckBox(tr("Use I2 (not 3·I2) in relays"))  # as Elplek has it
        self.single_negative.clicked.connect(self._change_negative)
        self.impedance_correction = QCheckBox(tr("IEC impedance correction"), checked=True)
        self.impedance_correction.setToolTip(
            tr("The factors of IEC 60909 for generators, transformers and power stations. Without "
               "them the impedances are those of the diagram")
        )  # fmt: skip
        self.impedance_correction.clicked.connect(lambda _: self._change_correction())
        self.form = form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow(tr("Place"), self.place)
        form.addRow(tr("Time"), self.time)
        study = QWidget(objectName="panel")
        layout = QVBoxLayout(study)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.addWidget(_section("Short circuit"))
        layout.addLayout(form)
        layout.addWidget(self.single_negative)
        layout.addWidget(self.impedance_correction)
        layout.addSpacing(16)
        layout.addWidget(_section("Load flow"))
        layout.addWidget(self.tap_changers)
        layout.addWidget(self.output_voltages)
        layout.addSpacing(16)
        layout.addWidget(_section("Results in the diagram"))
        layout.addLayout(self._make_choices())
        layout.addSpacing(16)
        layout.addWidget(_section("Diagram"))
        self.title_line = QLineEdit(placeholderText=tr("No title"))
        self.title_line.editingFinished.connect(self._change_title)
        self.multiplier = QLineEdit()
        self.multiplier.setToolTip(
            tr("Multiplies the power of all the loads, in the load flow and before a dynamic fault")
        )
        self.multiplier.editingFinished.connect(self._change_multiplier)
        self.frequency = QComboBox()
        self.frequency.addItem("50 Hz", 50.0)
        self.frequency.addItem("60 Hz", 60.0)
        self.frequency.activated.connect(self._change_frequency)
        network = QFormLayout()
        network.setHorizontalSpacing(14)
        network.setVerticalSpacing(8)
        network.addRow(tr("Title"), self.title_line)
        network.addRow(tr("Frequency"), self.frequency)
        network.addRow(tr("All loads ×"), self.multiplier)
        self.scenario = QComboBox()
        self.scenario.activated.connect(lambda _: self._change_scenario())
        self.scenario.setToolTip(
            tr("The values of the loads in the load flow and before a dynamic fault. Those of a "
               "scenario are in the properties of each load")
        )  # fmt: skip
        self._fill_scenarios()
        network.addRow(tr("Loads"), self.scenario)
        layout.addLayout(network)
        self.fill_button = QToolButton(objectName="fill")
        self.fill_button.setToolTip(
            tr("Without values in a scenario, Elplek takes 1 VA at 1 V: almost no load in the load "
               "flow, and less than 1 ohm before a dynamic fault")
        )  # fmt: skip
        self.fill_button.clicked.connect(self._fill_scenario)
        self.fill_button.hide()
        layout.addWidget(self.fill_button)
        layout.addStretch()

        self._cells = settings.Table((), ())
        self.properties = _table("Parameter", "Value", "Unit")
        header = self.properties.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.properties.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        triggers = QTableWidget.EditTrigger
        self.properties.setEditTriggers(
            triggers.DoubleClicked | triggers.SelectedClicked
            | triggers.EditKeyPressed | triggers.AnyKeyPressed
        )  # fmt: skip
        self.properties.itemChanged.connect(self._change_parameter)
        self.properties.currentCellChanged.connect(self._show_meaning)
        # typing changes the value, whatever part of the line was clicked
        self.properties.cellClicked.connect(self._choose_cell)
        self.name = QLineEdit()
        self.name.editingFinished.connect(self._change_label)
        self.in_use = QCheckBox(tr("In use"))
        self.in_use.clicked.connect(self._change_use)
        self.marked = QCheckBox(tr("Include in the report"))
        self.marked.setToolTip(
            tr("A report can have all the components or only those that are marked here. The file "
               "keeps the marks, as Elplek's filter")
        )  # fmt: skip
        self.marked.clicked.connect(self._change_marked)
        self.closed = QCheckBox(tr("Closed"))
        self.closed.clicked.connect(self._change_breaker)
        self.problem = QLabel(objectName="problem", wordWrap=True)
        self.meaning = QLabel(objectName="meaning", wordWrap=True)
        self.heading = QLabel(tr("Select a component"), objectName="heading")
        self.heading.setWordWrap(True)
        properties = QWidget(objectName="panel")
        layout = QVBoxLayout(properties)
        layout.setContentsMargins(0, 14, 0, 0)
        layout.setSpacing(12)
        self.heading.setContentsMargins(16, 0, 16, 0)
        layout.addWidget(self.heading)
        self.kinds = QLabel(wordWrap=True)  # of several components, to select one of them
        self.kinds.setContentsMargins(16, 0, 16, 0)
        self.kinds.linkActivated.connect(self._select_only)
        layout.addWidget(self.kinds)
        self.identity = QWidget()
        form = QFormLayout(self.identity)
        form.setContentsMargins(16, 0, 16, 0)
        form.setHorizontalSpacing(14)
        form.addRow(tr("Label"), self.name)
        form.addRow("", self.in_use)
        form.addRow("", self.closed)
        form.addRow("", self.marked)
        self.identity_form = form
        layout.addWidget(self.identity)
        self.fuse_button = QToolButton(text=tr("Fuse curve..."), objectName="fill")
        self.fuse_button.setToolTip(
            tr("Give the relay the time-current curve of a fuse, from a list or a file")
        )
        self.fuse_button.clicked.connect(self._choose_fuse)
        self.fuse_button.hide()
        layout.addWidget(self.fuse_button)
        self.equation_button = QToolButton(text=tr("Own equation..."), objectName="fill")
        self.equation_button.setToolTip(
            tr("Give a curve of the relay an equation of your own")
        )
        self.equation_button.clicked.connect(self._choose_equation)
        self.equation_button.hide()
        layout.addWidget(self.equation_button)
        self.group_button = QToolButton(text=tr("Group by breakers..."), objectName="fill")
        self.group_button.setToolTip(
            tr("Let open and closed breakers choose the group of settings of the relay")
        )
        self.group_button.clicked.connect(self._choose_conditions)
        self.group_button.hide()
        layout.addWidget(self.group_button)
        self.note_button = QToolButton(objectName="fill")
        self.note_button.clicked.connect(self._write_relay_note)
        self.note_button.hide()
        layout.addWidget(self.note_button)
        self.group_note = QLabel(wordWrap=True)
        self.group_note.setContentsMargins(16, 0, 16, 0)
        self.group_note.linkActivated.connect(self._show_chosen_group)
        self.group_note.hide()
        layout.addWidget(self.group_note)
        self.problem.setContentsMargins(16, 0, 16, 0)
        layout.addWidget(self.problem)
        layout.addWidget(self._units_row())
        layout.addWidget(self.properties, 1)
        self.meaning.setContentsMargins(16, 0, 16, 12)
        layout.addWidget(self.meaning)
        layout.addStretch()
        self.side = PanelTabs(270)
        area = QScrollArea(widgetResizable=True)  # or a low screen would not hold the window
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(study)
        self.side.addTab(area, tr("Study"))
        self.side.addTab(properties, tr("Properties"))
        self.notes = DiagramNotes()
        self.notes.changed.connect(self._change_notes)
        self.side.addTab(self.notes, tr("Notes"))
        self.side_dock = self._dock("Panel", self.side, Qt.DockWidgetArea.RightDockWidgetArea)

    def _units_row(self) -> QWidget:
        """In which units the parameters are shown and typed."""
        self.units = QComboBox()
        self.units.setToolTip(
            tr("The diagram always keeps V, A and ohm. Values that are typed in per unit or in "
               "percent are converted")
        )  # fmt: skip
        self.units.activated.connect(self._choose_units)
        self.base_kv, self.base_mva = QLineEdit(), QLineEdit()
        self.base_kv.editingFinished.connect(lambda: self._change_base("kv", self.base_kv))
        self.base_mva.editingFinished.connect(lambda: self._change_base("mva", self.base_mva))
        self.keep_per_unit = QCheckBox(tr("A new base keeps the values in pu"))
        self.keep_per_unit.setToolTip(
            tr("The values in V, A and ohm change then, and with them the results")
        )
        self.calculator_button = QPushButton(tr("Calculator..."))
        self.calculator_button.setToolTip(tr("Open the p.u. calculator with this base"))
        self.calculator_button.clicked.connect(self._calculate_per_unit)
        self.base_power = QComboBox()
        self.base_power.activated.connect(self._choose_base_power)
        self.forms = QComboBox()
        self.forms.activated.connect(self._choose_form)
        for box in (self.units, self.base_power, self.forms):  # the panel is narrow
            box.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            box.setMinimumContentsLength(12)
        self.base_note = QLabel(wordWrap=True)
        self.units_row = QWidget()
        form = QFormLayout(self.units_row)
        form.setContentsMargins(16, 0, 16, 0)
        form.setHorizontalSpacing(14)
        form.addRow(tr("Units"), self.units)
        form.addRow(tr("Base voltage (kV)"), self.base_kv)
        form.addRow(tr("Base power (MVA)"), self.base_mva)
        form.addRow(self.keep_per_unit)
        form.addRow("", self.calculator_button)
        form.addRow(tr("Base power"), self.base_power)
        form.addRow(tr("Impedances by"), self.forms)
        form.addRow(self.base_note)
        self.units_form = form
        self.units_row.hide()
        return self.units_row

    def _make_results(self) -> None:
        self.table = _table("Component")
        self.table.itemSelectionChanged.connect(self._select_from_table)
        self.messages = QTextBrowser(openLinks=False)
        self.messages.anchorClicked.connect(self._go_to)
        self.matrices = MatricesPanel()
        self.bottom = QTabWidget()
        self.bottom.addTab(self.table, tr("Results"))
        self.bottom.addTab(self.messages, tr("Messages"))
        self.bottom_dock = self._dock("Output", self.bottom, Qt.DockWidgetArea.BottomDockWidgetArea)
        self.bottom_dock.hide()
        self._make_table_buttons()
        action = self.bottom_dock.toggleViewAction()
        action.triggered.connect(self._output_toggled)
        self._calculated: SldDiagram | None = None  # by the last command
        self._copies = QTemporaryDir()  # of diagrams with changes, for the terminal
        self.terminal = TerminalPanel(self._diagram_file)
        self.terminal.calculated.connect(self._show_study)
        self.terminal.counted.connect(self._show_calculation)
        self.terminal.change_wanted.connect(self._set_values)
        self.bottom.addTab(self.terminal, tr("Terminal"))
        self.matrices.chosen.connect(
            lambda place: self._select_result(self.view.scene().items_by_index[place])
        )
        self.bottom.addTab(self.matrices, tr("Matrices"))
        action = self.terminal_action = self._action(
            "&Terminal", self._toggle_terminal, "F12", _terminal_icon
        )
        action.setCheckable(True)
        action.setToolTip(tr("Terminal for the commands of pyplek"))
        self.bottom.currentChanged.connect(self._show_terminal_action)
        self.bottom_dock.visibilityChanged.connect(self._show_terminal_action)

    def _make_table_buttons(self) -> None:
        """Beside the button that hides the table; the same are in its own menu."""
        close = self.bottom.cornerWidget()
        self.table_copy = QToolButton(text=tr("Copy"))
        self.table_copy.setToolTip(tr("Copy the whole table, for a spreadsheet"))
        self.table_copy.clicked.connect(lambda: self._copy_shown())
        self.table_save = QToolButton(text=tr("Save CSV..."))
        self.table_save.setToolTip(tr("Save the table for a spreadsheet"))
        self.table_save.clicked.connect(lambda: self._save_shown())
        self.table_buttons = QWidget()
        corner = QWidget()
        for widget, parts in (
            (self.table_buttons, (self.table_copy, self.table_save)),
            (corner, (self.table_buttons, close)),
        ):
            layout = QHBoxLayout(widget)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(2)
            for part in parts:
                layout.addWidget(part)
        self.bottom.setCornerWidget(corner)
        corner.show()
        close.show()  # Qt hides the corner that was there
        self.bottom.currentChanged.connect(self._show_table_buttons)
        self._show_table_buttons()
        for text, slot in (("&Copy the selected lines", lambda: self._copy_table(True)),
                           ("Copy the &whole table", self._copy_table),
                           ("&Save as CSV...", self._save_table)):  # fmt: skip
            self.table.addAction(self._action(text, slot))
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)

    def _show_table_buttons(self, *_) -> None:
        matrices = self.bottom.currentWidget() is self.matrices
        self.table_buttons.setVisible(matrices or self.bottom.currentIndex() == 0)
        for button in (self.table_copy, self.table_save):
            button.setEnabled(matrices or self.table.rowCount() > 0)

    def _make_curves(self) -> None:
        self.curves = CurvePanel()
        chart = self.curves.chart
        self.curves.copy_button.clicked.connect(lambda: self._copy_graph(chart))
        self.curves.export_button.clicked.connect(lambda: self._export_graph(chart, "curves"))
        self.distances = DistancePanel()
        zones = self.distances.chart
        self.distances.markers_changed.connect(self._change_markers)
        for panel in (self.curves, self.distances):
            panel.graph_saved.connect(self._save_graph)
            panel.saved_button.removed.connect(self._remove_graph)
        self.distances.copy_button.clicked.connect(lambda: self._copy_graph(zones))
        self.distances.export_button.clicked.connect(lambda: self._export_graph(zones, "R-X"))
        tabs = self.curve_tabs = PanelTabs()
        tabs.addTab(self.curves, tr("Relay curves"))
        tabs.addTab(self.distances, tr("R-X diagram"))
        tabs.setTabToolTip(1, tr("The zones of the distance relays and what they measure"))
        area = Qt.DockWidgetArea.RightDockWidgetArea
        self.curves_dock = self._dock("Relay curves", tabs, area)
        self.curves_dock.hide()
        action = self.curves_action = self.curves_dock.toggleViewAction()
        action.setShortcut("F10")
        self._draw_icon(action, _curves_icon)
        action.setToolTip(tr("Time-current curves of the relays"))
        action.triggered.connect(self._curves_toggled)

    def _place_docks(self) -> None:
        """Those on the right are side by side, and the phasors are below the curves.

        On a low screen the phasors and the curves are tabs of one place.
        """
        beside = (self.curves_dock, self.coordination_dock, self.calculators_dock, self.side_dock)
        for left, right in zip(beside, beside[1:]):
            self.splitDockWidget(left, right, Qt.Orientation.Horizontal)
        if self.screen().availableGeometry().height() < _LOW_SCREEN:  # it has no place for both
            self.tabifyDockWidget(self.curves_dock, self.phasors_dock)
        else:
            self.splitDockWidget(self.curves_dock, self.phasors_dock, Qt.Orientation.Vertical)
        self._side_width = _SIDE_WIDTH
        self._widths_timer = QTimer(self, singleShot=True, interval=0)
        self._widths_timer.timeout.connect(self._keep_side_width)
        for dock in (*beside, self.phasors_dock):
            dock.visibilityChanged.connect(self._panel_changed)

    def _panel_changed(self, shown: bool) -> None:
        if not shown:
            self._widths_timer.start()

    def _keep_side_width(self) -> None:
        """The diagram takes the place of a panel that is closed, not the panel beside it."""
        self.layout().activate()  # Qt gives that place away only then
        others = (self.curves_dock, self.phasors_dock, self.coordination_dock,
                  self.calculators_dock)  # fmt: skip
        self._resize_beside({dock: dock.width() for dock in others if not dock.isHidden()})

    def _resize_beside(self, widths: dict[QDockWidget, int]) -> None:
        """Give these panels their widths, and the one on the right its own."""
        if not self.side_dock.isHidden():
            most = max(self.width() // 3, self.side.minimumSizeHint().width())
            widths = {**widths, self.side_dock: min(self._side_width, most)}
        self.resizeDocks([*widths], [*widths.values()], Qt.Orientation.Horizontal)

    def event(self, event) -> bool:
        done = super().event(event)
        # the lines between the panels belong to the window, so this ends their dragging
        if event.type() == QEvent.Type.MouseButtonRelease and not self.side_dock.isHidden():
            self._side_width = self.side_dock.width()
        return done

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._keep_side_width()  # now, so that the diagram does not move after it is seen

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._widths_timer.start()

    def _make_phasors(self) -> None:
        self.phasors = PhasorPanel()
        self._phasor_places: tuple[int, ...] = ()  # the last ones selected that had any
        chart = self.phasors.chart
        self.phasors.copy_button.clicked.connect(lambda: self._copy_graph(chart))
        self.phasors.export_button.clicked.connect(lambda: self._export_graph(chart, tr("phasors")))
        tabs = PanelTabs()
        tabs.addTab(self.phasors, tr("Phasors"))
        area = Qt.DockWidgetArea.RightDockWidgetArea
        self.phasors_dock = self._dock("Phasors", tabs, area)
        self.phasors_dock.hide()
        action = self.phasors_action = self.phasors_dock.toggleViewAction()
        action.setShortcut("F11")
        self._draw_icon(action, _phasors_icon)
        action.setToolTip(tr("Phasors of the currents and voltages"))
        action.triggered.connect(self._phasors_toggled)

    def _action(
        self, text: str, slot, shortcut=None, icon: Callable[[], QIcon] | None = None
    ) -> QAction:
        action = QAction(tr(text), self)
        action.triggered.connect(lambda checked=False: slot())
        if shortcut is not None:
            action.setShortcut(shortcut)
        if icon is not None:
            self._draw_icon(action, icon)
        return action

    def _draw_icon(self, target: QAction | QToolButton, icon: Callable[[], QIcon]) -> None:
        """Give it an icon, which is drawn again when the theme changes."""
        self._icons.append((target, icon))
        target.setIcon(icon())

    def set_theme(self, name: str) -> None:
        """The colors of the system, or the light or dark ones."""
        schemes = Qt.ColorScheme
        hints = QApplication.styleHints()
        wanted = {"light": schemes.Light, "dark": schemes.Dark}.get(name, schemes.Unknown)
        self.theme = name
        hints.setColorScheme(wanted)  # also for what the system draws, as the title bar
        for action in self.theme_actions.actions():
            action.setChecked(action.data() == name)
        self._change_colors((hints.colorScheme() if name == "system" else wanted) == schemes.Dark)

    def _follow_system(self, scheme: Qt.ColorScheme) -> None:
        if self.theme == "system":
            self._change_colors(scheme == Qt.ColorScheme.Dark)

    def _change_colors(self, dark: bool) -> None:
        if dark == theme.is_dark():
            return
        theme.use(dark)
        QApplication.setPalette(theme.palette())
        self.setStyleSheet(theme.style(STYLE))
        for target, icon in self._icons:
            target.setIcon(icon())
        self.view.scene().change_colors()
        self.view.viewport().update()
        self.curves.change_colors()
        self.distances.change_colors()
        self.drawings.draw_icons()
        self._show_phasors()
        self.phasors.chart.update()
        self._write_messages(self._messages)

    def _make_actions(self) -> None:
        keys = QKeySequence.StandardKey
        folder = ((3, 19), (3, 5), (9, 5), (11, 8), (20, 8), (20, 19), (3, 19))
        lens = ((10, 4), (14, 6), (16, 10), (14, 14), (10, 16), (6, 14), (4, 10), (6, 6), (10, 4))
        handle, minus = ((14.5, 14.5), (20, 20)), ((7, 10), (13, 10))
        corners = (((4, 9), (4, 4), (9, 4)), ((15, 4), (20, 4), (20, 9)),
                   ((20, 15), (20, 20), (15, 20)), ((9, 20), (4, 20), (4, 15)))  # fmt: skip
        page = ((6, 3), (14, 3), (19, 8), (19, 21), (6, 21), (6, 3))
        self.new_action = self._action("&New", self.new_diagram, keys.New,
                                       partial(_line_icon, page, ((14, 3), (14, 8), (19, 8))))
        self.delete_action = self._action("&Delete", self._delete, keys.Delete)
        self.turn_action = self._action("&Turn", self._turn, "Ctrl+R")
        self.all_action = self._action("Select &all", self._select_all, keys.SelectAll)
        cut = self._action("Cu&t", self._cut, keys.Cut)
        copy = self._action("&Copy", self._copy_chosen, keys.Copy)
        paste = self._action("&Paste", self._paste, keys.Paste)
        self.find_action = self._action("&Find...", self._begin_find, keys.Find)
        self.rename_action = self._action("Re&name", self._rename_selected, "F2")
        self.image_action = self._action("Copy as &image", self._copy_diagram, "Ctrl+Shift+C")
        self.export_action = self._action("&Export diagram...", self._export_diagram, "Ctrl+E")
        self.print_action = self._action("&Print...", self._print, keys.Print)
        self.report_action = self._action("&Report...", self._show_report, "Ctrl+Shift+R")
        self.clipboard_actions = [cut, copy, paste]
        self.parameter_actions = [
            self._action("Copy para&meters", self._copy_parameters, "Ctrl+Alt+C"),
            self._action("Paste pa&rameters", self._paste_parameters, "Ctrl+Alt+V"),
        ]
        self.edit_actions = [cut, copy, self.image_action, paste, *self.parameter_actions,
                             self.delete_action,
                             self.turn_action, self.rename_action, self.all_action,
                             self.find_action]  # fmt: skip
        arrow = ((6, 3), (6, 19), (10.2, 15.4), (13, 21.2), (15.6, 20), (12.9, 14.4),
                 (18.4, 14), (6, 3))  # fmt: skip
        hand = ((8, 21), (4.2, 14.6), (3.6, 12.2), (5.4, 11.6), (8, 14.4), (8, 5.4), (9.2, 4.4),
                (10.4, 5.4), (10.7, 10.4), (11.3, 3.6), (12.5, 2.7), (13.6, 3.6), (13.6, 10.4),
                (14.6, 4.6), (15.7, 3.9), (16.7, 4.8), (16.4, 11), (17.8, 7), (19, 6.6),
                (19.9, 7.6), (18.8, 15.4), (17, 21), (8, 21))  # fmt: skip
        self.select_action = self._action("&Select", lambda: self.view.set_tool(""), "V",
                                          partial(_icon, (arrow, "white", 0), (arrow, _INK, 1.5)))
        self.select_action.setToolTip(
            tr("Select and move components; drag the paper around several")
        )
        self.hand_action = self._action("&Hand", lambda: self.view.set_hand(), "H",
                                        partial(_icon, (hand, "white", 0), (hand, _INK, 1.4)))
        self.hand_action.setToolTip(
            tr("Move the diagram, as the middle button or the space bar do")
        )
        self.edit_actions += [self.select_action, self.hand_action]
        self.drawing_actions = [
            self._action("Bring to &front", lambda: self._bring(True)),
            self._action("Send to &back", lambda: self._bring(False)),
        ]
        self.drawing_files = [
            self._action("&Open drawings...", self._open_drawings),
            self._action("&Save drawings...", self._save_drawings),
        ]
        for action in (self.select_action, self.hand_action):
            action.setCheckable(True)
        self.key_actions = [
            self._action(f"Add {kinds[0]}", lambda key=key: self._take(key), key)
            for key, kinds in _KEYS.items()
        ]
        for action in (self.select_action, self.hand_action, *self.key_actions):
            # letters are for the diagram only: elsewhere they are typed
            action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self.view.addAction(action)
        self.open_action = self._action("&Open...", self.choose_file, keys.Open,
                                        partial(_icon, (folder, _AMBER, 0), (folder, _INK, 1.5)))
        disk = ((4, 4), (17, 4), (20, 7), (20, 20), (4, 20), (4, 4))
        self.save_action = self._action(
            "&Save", self.save, keys.Save,
            partial(_icon, (disk, "#DBE7FE", 0), (disk, _INK, 1.5),
                  (((8, 4), (8, 9), (15, 9), (15, 4)), _INK, 1.5),
                  (((7, 20), (7, 13), (17, 13), (17, 20)), _INK, 1.5)))  # fmt: skip
        self.save_as_action = self._action("Save &as...", self.save_as, "Ctrl+Shift+S")
        undo = self.stacks.createUndoAction(self, tr("&Undo"))
        undo.setShortcut(keys.Undo)
        self._draw_icon(undo, partial(_line_icon, ((8, 4), (4, 8), (8, 12)),
                                ((4, 8), (14, 8), (19, 11), (19, 16), (14, 19), (8, 19))))
        redo = self.stacks.createRedoAction(self, tr("&Redo"))
        redo.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        self._draw_icon(redo, partial(_line_icon, ((16, 4), (20, 8), (16, 12)),
                                ((20, 8), (10, 8), (5, 11), (5, 16), (10, 19), (16, 19))))
        self.stacks.cleanChanged.connect(self._show_clean)
        self.close_action = self._action("&Close", self.close_diagram, "Ctrl+W")
        following = self._action("Next diagram", lambda: self._step_tab(1), "Ctrl+Tab")
        previous = self._action("Previous diagram", lambda: self._step_tab(-1), "Ctrl+Shift+Tab")
        self.tab_actions = [following, previous]
        quit_action = self._action("&Quit", self.close, keys.Quit)
        zoom_in = self._action("Zoom &in", lambda: self.view.zoom(1.25), keys.ZoomIn,
                               partial(_line_icon, lens, handle, minus,
                                       ((10, 7), (10, 13))))  # fmt: skip
        zoom_out = self._action("Zoom &out", lambda: self.view.zoom(0.8), keys.ZoomOut,
                                partial(_line_icon, lens, handle, minus))  # fmt: skip
        # on many keyboards the plus is above another sign, which Ctrl gives without Shift
        plus = "Ctrl++", "Ctrl+Shift++", "Ctrl+=", "Ctrl+Shift+="
        zoom_in.setShortcuts([QKeySequence(keys) for keys in plus])
        fit = self.fit_action = self._action("&Fit to window", self.view.fit, "Ctrl+0",
                           partial(_line_icon, *corners))  # fmt: skip
        clear = self._action("&Clear results", self._escape, "Esc")
        flow = self._action("&Load flow", self.run_load_flow, "F9", _load_flow_icon)
        flow.setCheckable(True)
        flow.setToolTip(tr("Load flow"))

        self.method_actions = QActionGroup(self)
        methods = []
        for name, short in (("Dynamic", "DYN"), ("IEC 60909", "IEC")):
            action = QAction(short, self, checkable=True, checked=name == "Dynamic")
            action.setData(_METHODS[name])
            action.setToolTip(tr(f"{name} short circuits"))
            action.setShortcut("F3" if name == "Dynamic" else "F4")
            action.triggered.connect(lambda _=False: self._recalculate_fault())
            self.method_actions.addAction(action)
            methods.append(action)
        faults = []
        for number, key in enumerate(FAULT_NAMES):
            action = self._action(f"{FAULT_NAMES[key]} fault", lambda k=key: self.run_fault(k),
                                  f"F{number + 5}", partial(_fault_icon, key))  # fmt: skip
            action.setCheckable(True)
            action.setData(key)
            action.setToolTip(tr(f"{FAULT_NAMES[key]} fault"))
            faults.append(action)
        self.impedances_action = self._action("&Sequence impedances at the place",
                                              self.run_sequence_impedances)  # fmt: skip
        self.initial_action = self._action("&Network without a fault", self.run_initial_state)
        self.matrices_action = self._action("Bus &matrices (Ybus and Zbus)", self.show_matrices)
        self.open_line_actions = [
            self._action(text, partial(self.run_open_line, phases))
            for phases, text in ((1, "Open phase &c"), (2, "Open phases &b and c"))
        ]
        self.calculator_actions = [
            self._action(text, partial(self.show_calculator, page))
            for text, page in (("&Impedance sum", SUM), ("&k0 of a line", K0),
                               ("&Capacitor bank", CAPACITORS), ("&Per unit", PER_UNIT))
        ]  # fmt: skip
        self.data_actions = [
            self._action(text, partial(self._export_data, kind))
            for text, kind in (("&ATP input file...", "atp"), ("&EMTP input file...", "emtp"),
                               ("&Currents with time...", "currents"),
                               ("&Impedances with time...", "impedances"))
        ]  # fmt: skip
        self.coordination_action = self._action("Relay &coordination", self.show_coordination)
        others = [self.impedances_action, self.initial_action, self.matrices_action,
                  *self.open_line_actions, self.coordination_action]  # fmt: skip
        self.study_actions = [flow, clear, *faults, *others]
        self.flow_action, self.fault_actions = flow, faults

        menu = self.menuBar().addMenu(tr("&File"))
        menu.addActions([self.new_action, self.open_action])
        self.recent_menu = menu.addMenu(tr("Open &recent"))
        self.recent_menu.setToolTipsVisible(True)
        menu.aboutToShow.connect(self._fill_recent)  # another window may have opened some
        self._fill_recent()
        menu.addActions([self.save_action, self.save_as_action])
        menu.addSeparator()
        menu.addActions([self.export_action, self.print_action, self.report_action])
        self.data_menu = menu.addMenu(tr("Export &data"))
        self.data_menu.addActions(self.data_actions[:2])
        self.data_menu.addSeparator()
        self.data_menu.addActions(self.data_actions[2:])
        menu.addSeparator()
        menu.addActions([self.close_action, quit_action])
        menu = self.menuBar().addMenu(tr("&Edit"))
        menu.addActions([undo, redo])
        menu.addSeparator()
        menu.addActions(self.edit_actions)
        menu.addSeparator()
        self.color_menu = menu.addMenu(tr("C&olor"))
        menu.aboutToShow.connect(lambda: self._fill_colors(self.color_menu))
        self.symbol_menu = menu.addMenu(tr("&Symbol"))
        menu.aboutToShow.connect(lambda: self._fill_symbols(self.symbol_menu))
        self.drawing_menu = menu.addMenu(tr("Dra&wings"))
        self.drawing_menu.addActions(self.drawing_actions)
        self.drawing_menu.addSeparator()
        self.drawing_menu.addActions(self.drawing_files)
        self.drawing_menu.aboutToShow.connect(self._show_drawing_actions)
        self.voltage_action = self._action("Color by &voltage", self._color_by_voltage)
        menu.addAction(self.voltage_action)
        self.separate_action = self._action("Se&parate overlapping components", self._separate)
        menu.addAction(self.separate_action)
        menu.addSeparator()
        self.breaker_menu = menu.addMenu(tr("Open &breakers"))
        self.breaker_menu.aboutToShow.connect(self._fill_breakers)
        self.breaker_menu.setEnabled(False)
        menu = view_menu = self.menuBar().addMenu(tr("&View"))
        menu.addActions([zoom_in, zoom_out, fit])
        menu.addSeparator()
        menu.addActions(self.tab_actions)
        menu.addSeparator()
        docks = (self.palette_dock, self.side_dock, self.bottom_dock, self.curves_dock,
                 self.phasors_dock, self.coordination_dock, self.calculators_dock)  # fmt: skip
        menu.addActions([dock.toggleViewAction() for dock in docks])
        menu.addAction(self.terminal_action)
        menu.addSeparator()
        loose = self.loose_action = QAction(tr("Mark &loose ends"), self, checkable=True)
        loose.setChecked(preferences().value("loose ends") != "hidden")
        self.view.show_loose(loose.isChecked())
        self.view.tip = self._tip
        loose.triggered.connect(self._show_loose)
        menu.addAction(loose)
        self.display = Display()
        self.label_action = QAction(tr("Show la&bels"), self, checkable=True, checked=True)
        self.label_action.triggered.connect(
            lambda on: self._show_display(replace(self.display, labels=on))
        )
        self.labels_action = self._action("Labels by &kind...", self._choose_labels)
        self.drawings_action = QAction(tr("Show dra&wings"), self, checkable=True, checked=True)
        self.drawings_action.triggered.connect(
            lambda on: self._show_display(replace(self.display, drawings=on))
        )
        menu.addActions([self.label_action, self.labels_action, self.drawings_action])
        menu.addSeparator()
        menu = menu.addMenu(tr("&Theme"))
        self.theme = "light"
        self.theme_actions = QActionGroup(self)
        names = {"system": "As the &system", "light": "&Light", "dark": "&Dark"}
        for name in theme.THEMES:
            action = QAction(tr(names[name]), self, checkable=True, checked=name == self.theme)
            action.setData(name)
            action.triggered.connect(lambda _=False, name=name: self._choose_theme(name))
            self.theme_actions.addAction(action)
        menu.addActions(self.theme_actions.actions())
        QApplication.styleHints().colorSchemeChanged.connect(self._follow_system)
        menu = view_menu.addMenu(tr("&Language"))
        self.language_actions = QActionGroup(self)
        kept = preferences().value("language")
        for name, text in LANGUAGES.items():
            action = QAction(tr(text), self, checkable=True)
            action.setChecked(name == (kept if kept in LANGUAGES else "system"))
            action.setData(name)
            action.triggered.connect(lambda _=False, name=name: self._choose_language(name))
            self.language_actions.addAction(action)
        menu.addActions(self.language_actions.actions())
        menu = self.menuBar().addMenu(tr("&Study"))
        menu.addActions([*methods, *faults, flow])
        menu.addSeparator()
        menu.addActions([self.impedances_action, self.initial_action, self.matrices_action])
        menu.addMenu(tr("&Open line")).addActions(self.open_line_actions)
        menu.addAction(self.coordination_action)
        menu.addMenu(tr("Calc&ulators")).addActions(self.calculator_actions)
        menu.addSeparator()
        menu.addAction(clear)
        menu.addSeparator()
        for text, what, box, keys in (
            ("Next &phase or sequence", "Phase", self.shown_phase, "Ctrl+H"),
            ("Next &quantity at current transformers", "Current transformers",
             self.shown_current, "Ctrl+I"),
            ("Next &voltage at buses", "Buses", self.shown_voltage, "Ctrl+U"),
        ):  # fmt: skip
            menu.addAction(self._action(text, partial(self._next_shown, box, what), keys))
        menu = self.menuBar().addMenu(tr("&Help"))
        menu.addActions([self._action("&Documentation", self._open_documentation),
                         self._action("&Keyboard shortcuts", self._show_keys, "F1"),
                         self._action("&About", self._about)])  # fmt: skip

        bar = QToolBar("Tools", movable=False)
        bar.setObjectName("Tools")
        bar.setIconSize(QSize(26, 26))
        self.addToolBar(bar)
        files = [self.new_action, self.open_action, self.save_action]
        view = [zoom_in, zoom_out, fit]
        pointers = [self.select_action, self.hand_action]
        for group in (files, [undo, redo], pointers, view, methods, faults, [flow],
                      [self.curves_action, self.phasors_action, self.terminal_action]):
            for action in group:
                key = action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
                tip = action.toolTip()
                if action in (undo, redo):  # their texts change
                    tip = tr("Undo" if action is undo else "Redo")
                action.setToolTip(f"{tip} ({key})")
            bar.addActions(group)
            bar.addSeparator()

    def _show_loose(self, shown: bool) -> None:
        self.view.show_loose(shown)
        preferences().setValue("loose ends", "shown" if shown else "hidden")

    def _choose_theme(self, name: str) -> None:
        self.set_theme(name)
        preferences().setValue("theme", name)

    def _choose_language(self, name: str) -> None:
        """Keep the language, which the window has from its next start on."""
        preferences().setValue("language", name)
        if chosen(name, QLocale.system().uiLanguages()) != current_language():
            box = QMessageBox(self)
            box.setWindowTitle(tr("The language changes"))
            box.setText(tr("The window has this language when pyplek is started again."))
            box.open()

    def _show_keys(self) -> None:
        """What each key does, in two columns."""
        studies = [
            ("F2", "change the label"), ("F3, F4", "dynamic or IEC 60909 faults"),
            *((f"F{n}", f"{FAULT_NAMES[k].lower()} fault") for n, k in enumerate(FAULT_NAMES, 5)),
            ("F9", "load flow"), ("F10", "relay curves"), ("F11", "phasors"), ("F12", "terminal"),
            ("Ctrl H, Ctrl I, Ctrl U", "next phase, next quantity, next bus voltage"),
            ("Esc", "leave the tool, clear the results"),
            ("Ctrl +, Ctrl −, Ctrl 0", "zoom in, zoom out, fit"),
            ("V, H", "select, hand"), ("Space", "hand while it is held"),
            ("Ctrl Tab, Ctrl W", "next diagram, close it"), ("Ctrl R", "turn"),
            ("Ctrl F", "find a component"), ("Ctrl E, Ctrl P", "export the diagram, print it"),
            ("Ctrl Shift C", "copy the diagram as an image"),
            ("Ctrl Alt C, Ctrl Alt V", "copy the parameters, paste them into others"),
            ("Arrows", "move what is selected"),
            ("Double click", "open or close a breaker, change a label, or go to the properties"),
        ]  # fmt: skip
        adds = [
            (key, f"{_KEY_NAMES[key]} ({len(kinds)})" if len(kinds) > 1 else kinds[0])
            for key, kinds in _KEYS.items()
        ]

        def table(title: str, rows: list[tuple[str, str]]) -> str:
            lines = "".join(
                f"<tr><td style='white-space: nowrap'><b>{tr(key)}</b></td>"
                f"<td style='padding-left: 12px; white-space: nowrap'>{tr(text)}</td></tr>"
                for key, text in rows
            )
            title = f"<p><b>{tr(title)}</b></p>"
            return f"<td style='padding-right: 28px'>{title}<table>{lines}</table></td>"

        box = QMessageBox(self)
        box.setWindowTitle(tr("Keyboard shortcuts"))
        box.setTextFormat(Qt.TextFormat.RichText)
        note = tr("A number tells how many kinds a letter has: press it again for the next one."
                  "<br>The letters work when the diagram has the focus.")  # fmt: skip
        tables = table("Studies and view", studies) + table("Add to the diagram", adds)
        box.setText(f"<table><tr>{tables}</tr></table><p>{note}</p>")
        box.open()

    def _open_documentation(self) -> None:
        if not QDesktopServices.openUrl(QUrl(DOCUMENTATION)):
            QMessageBox.information(
                self, "pyplek", tr(f"No browser opened. The documentation is at {DOCUMENTATION}")
            )

    def _about(self) -> None:
        QMessageBox.about(
            self, tr("About pyplek"),
            tr(f"pyplek {installed_version()}\n\nA Python port of Elplek 0.995.\n\n"
            "This interface draws diagrams, calculates them and shows the results. "
            "Files are changed only when you save."),
        )  # fmt: skip

    def _set_enabled(self, enabled: bool) -> None:
        for widget in (self.place, self.single_negative, self.tap_changers,
                       self.impedance_correction,
                       self.output_voltages, self.frequency,
                       self.title_line, self.multiplier, self.scenario, self.drawings,
                       self.notes, *self.tools.values()):  # fmt: skip
            widget.setEnabled(enabled)
        for action in (*self.study_actions, *self.edit_actions, *self.key_actions,
                       *self.data_actions, self.save_as_action, self.close_action,
                       self.curves_action,
                       self.phasors_action, self.export_action, self.print_action,
                       self.report_action, *self.drawing_actions, *self.drawing_files,
                       self.voltage_action):  # fmt: skip
            action.setEnabled(enabled)
        self.find_bar.hide()
        self._show_clean()

    # -- the diagram

    @staticmethod
    def _folder() -> Path:
        """Where the last diagram was opened or saved, also before the window was started."""
        kept = preferences().value("folder")
        return Path(kept) if kept and Path(kept).is_dir() else Path.home()

    def _remember(self, path: Path) -> None:
        """This diagram is the last one that was used, and its folder the last folder."""
        path = path.resolve()
        kept = preferences()
        kept.setValue("folder", str(path.parent))
        others = [name for name in recent() if name != str(path)]
        kept.setValue("recent", [str(path), *others][:_RECENT])
        self._fill_recent()

    def _fill_recent(self) -> None:
        menu: QMenu = self.recent_menu
        menu.clear()
        names = recent()
        for number, name in enumerate(names, start=1):
            path = Path(name)
            shown = f"{path.name}   ({path.parent.name})".replace("&", "&&")
            action = menu.addAction(f"&{number % 10}  {shown}")
            action.setToolTip(name)
            action.triggered.connect(lambda _=False, name=name: self._open_recent(name))
        if names:
            menu.addSeparator()
            menu.addAction(tr("&Clear the list")).triggered.connect(self._forget_recent)
        menu.setEnabled(bool(names))

    def _open_recent(self, name: str) -> None:
        if not self.open_file(name) and not Path(name).exists():
            preferences().setValue("recent", [other for other in recent() if other != name])
            self._fill_recent()

    def _forget_recent(self) -> None:
        preferences().remove("recent")
        self._fill_recent()

    def choose_file(self) -> None:
        names, _ = QFileDialog.getOpenFileNames(
            self, tr("Open diagrams"), str(self._folder()),
            f"{tr(_DIAGRAMS)};;{tr('All files (*)')}",
        )
        for name in names:
            self.open_file(name)

    @staticmethod
    def _dropped(event) -> list[str]:
        """The diagrams among the files that are dragged into the window."""
        names = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        return [name for name in names if name.lower().endswith(".sld")]

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if self._dropped(event):
            # never the move that a folder on the same disk proposes: its file must stay there
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dropEvent(self, event) -> None:  # noqa: N802
        names = self._dropped(event)
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

        def open_them() -> None:
            self.activateWindow()
            for name in names:
                self.open_file(name)

        # after the drop, because a question would keep the other program waiting
        QTimer.singleShot(0, self, open_them)

    def take_files(self, names: Sequence[str]) -> None:
        """Come to the front and open what another start of the program was asked for.

        While a dialog asks something its answer is about the diagram that is shown, so
        the files wait for it.
        """
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()
        self._waiting += names
        self._open_waiting()

    def _open_waiting(self) -> None:
        if QApplication.activeModalWidget() is not None:
            QTimer.singleShot(300, self, self._open_waiting)
            return
        while self._waiting:
            self.open_file(self._waiting.pop(0))

    def open_file(self, name: str | Path) -> bool:
        """Show the diagram of a file in a tab of its own, or in the one that it has."""
        path = Path(name)
        for number, one in enumerate(self.open):
            file = self.path if one is self.shown else one.path
            if file is not None and file.resolve() == path.resolve():
                self.tabs.setCurrentIndex(number)
                self._remember(path)
                self.statusBar().showMessage(tr(f"{path.name} is open already"))
                return True
        try:
            contents = path.read_bytes()
            diagram = parse_sld(decode_sld(contents))
            if not diagram.components:  # as any other text, whose lines are ignored
                raise ValueError("The file has no components.")
            scene = DiagramScene(diagram, self.display)
        except (OSError, ValueError, NotImplementedError) as error:
            text = f"{path.name}\n\n{tr(str(error))}"
            QMessageBox.warning(self, tr("The diagram cannot be opened"), text)
            return False
        self._begin(diagram, path, scene, contents)
        self._remember(path)
        self.view.fit_legible()
        self.statusBar().showMessage(diagram.title or str(path))
        self.shown.untidy = path.resolve() not in self._kept_as_drawn
        self._show_offer()
        return True

    def new_diagram(self) -> None:
        """An empty diagram, which has no file until it is saved."""
        diagram = draw.new_diagram(60.0 if preferences().value("frequency") == "60" else 50.0)
        self._begin(diagram, None, DiagramScene(diagram, self.display))
        self.view.begin_at(-32, -32)
        self._tell("Choose a component on the left and click where it goes")

    def _begin(
        self, diagram: SldDiagram, path: Path | None, scene: DiagramScene, contents: bytes = b""
    ) -> None:
        """Show a diagram in a new tab, or in that of a new diagram where nothing was drawn."""
        self._finish_typing()
        self._keep()
        scene.selectionChanged.connect(self._show_selected)
        one = _Open(diagram, path, contents, losses(diagram), QUndoStack(self), scene)
        self.stacks.addStack(one.changes)
        blank = self.shown if self.shown is not None and self.shown.is_blank() else None
        self.open.append(one)
        self.tabs.blockSignals(True)
        number = self.tabs.addTab("")
        close = QToolButton(text="✕", toolTip=tr("Close (Ctrl+W)"), objectName="close")
        close.clicked.connect(lambda: self.close_diagram(self.open.index(one)))
        self.tabs.setTabButton(number, QTabBar.ButtonPosition.RightSide, close)
        self.tabs.setCurrentIndex(number)
        self.tabs.blockSignals(False)
        self._show_open(one)
        if blank is not None:
            self._remove(blank)

    def _keep(self) -> None:
        """Put what the window knows about the shown diagram with it."""
        one = self.shown
        if one is None:
            return
        self.view.set_tool("")
        one.diagram, one.path = self.diagram, self.path
        one.contents, one.losses = self._contents, self._losses
        one.scene, one.look = self.view.scene(), self.view.look()
        one.result, one.study = self.result, self.study
        one.problem = "" if self.result is not None else self._error
        one.place = self.place.currentIndex(), self.place.currentData()
        one.scenario = self.scenario.currentData()
        one.moment = self.time.currentIndex()
        one.phasor_places, one.curves = self._phasor_places, self.curves.choice()
        one.distances = self.distances.choice(), self.curve_tabs.currentIndex()
        one.coordination = self.coordination.state()
        one.summed = self.calculators.chosen

    def _show_open(self, one: _Open | None) -> None:
        """Show one of the open diagrams as it was left, or none."""
        self.shown = one
        empty = one is None
        self.diagram, self.path = (None, None) if empty else (one.diagram, one.path)
        self._contents, self._losses = (b"", []) if empty else (one.contents, one.losses)
        self.changes = self._no_changes if empty else one.changes
        self.stacks.setActiveStack(None if empty else one.changes)
        self._phasor_places = () if empty else one.phasor_places
        self._pasted_at = None
        self.result = self.study = None
        self.view.set_tool("")
        if not empty and one.scene.display != self.display:
            shown = one.scene.shown
            one.scene.blockSignals(True)  # it loses its selection when it is deleted
            one.scene = DiagramScene(one.diagram, self.display)
            one.scene.selectionChanged.connect(self._show_selected)
            one.scene.show_notes(*shown)
        self.view.show_scene(DiagramScene() if empty else one.scene)
        self.view.scene().change_colors()  # the theme may be another one now
        self.curves.choose(None if empty else one.curves)
        zones, tab = (None, 0) if empty or one.distances is None else one.distances
        self.distances.choose(zones)
        self.curve_tabs.setCurrentIndex(tab)
        self.coordination.restore(self.diagram, None if empty else one.coordination)
        self.calculators.stop_picking()
        self.calculators.show_diagram(self.diagram, {} if empty else one.summed)
        self.matrices.show_diagram(self.diagram, None if empty else one.scenario)
        self.place.clear()
        self._fill_scenarios()
        self.tabs.setVisible(bool(self.open))
        if empty:
            self.clear_results()
            self._show_component(None)
            self.where.clear()
            self.title_line.clear()
            self._show_written(())
            self.multiplier.clear()
            self.fill_button.hide()
            self._show_breakers()
            self.setWindowTitle("pyplek")
        else:
            self._fill_places(one.diagram)
            self._choose_scenario(one.scenario)
            if one.look is not None:
                self.view.look_again(one.look)
                self._choose_place(*one.place)
            self.single_negative.setChecked(one.diagram.three_times_negative is False)
            self._show_selection()
            self._show_study_again(one)
            self._show_size()
        self._set_enabled(not empty)
        self._show_offer()
        self._show_name()
        self.view.setFocus()

    def _show_study_again(self, one: _Open) -> None:
        kept = self.bottom.currentWidget()
        if one.study is None:
            self.clear_results()
            return
        self._reset()
        if one.study.method == "load-flow":
            self.tap_changers.setChecked(one.study.tap_changers)
        elif one.study.is_fault:
            for action in self.method_actions.actions():
                action.setChecked(action.data() == one.study.method)
            if one.study.method == "iec":
                self.impedance_correction.setChecked(one.study.impedance_correction)
        if one.result is None:
            self._show_error(one.problem, one.study)
        else:
            self._show_result(one.result, one.study)
            self.time.setCurrentIndex(max(one.moment, 0) if self.time.count() else -1)
        if kept in (self.terminal, self.matrices):
            self.bottom.setCurrentWidget(kept)

    def _choose_place(self, index: int, label: str | None) -> None:
        """The place of the fault, by its label, or none for an index below zero."""
        places = [self.place.itemData(row) for row in range(self.place.count())]
        if index >= 0 and label is not None and label not in places:  # not a bus
            self.place.addItem(tr(f"{_AT_COMPONENT}{label}"), label)
            places.append(label)
        found = index >= 0 and label in places
        self.place.setCurrentIndex(places.index(label) if found else -1)

    def _choose_tab(self, number: int) -> None:
        if 0 <= number < len(self.open) and self.open[number] is not self.shown:
            self._finish_typing()
            self._keep()
            self._show_open(self.open[number])
            self.statusBar().showMessage(self.diagram.title or str(self.path or ""))

    def _step_tab(self, step: int) -> None:
        if self.open:
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + step) % len(self.open))

    def close_diagram(self, number: int | None = None) -> bool:
        """Close a tab, the one that is shown if there is no number, unless the user stays."""
        if not self.open:
            return True
        self.tabs.setCurrentIndex(self.tabs.currentIndex() if number is None else number)
        if not self._may_leave():
            return False
        self._remove(self.shown)
        return True

    def _remove(self, one: _Open) -> None:
        number = self.open.index(one)
        del self.open[number]
        self.tabs.blockSignals(True)
        self.tabs.tabButton(number, QTabBar.ButtonPosition.RightSide).deleteLater()
        self.tabs.removeTab(number)
        self.tabs.blockSignals(False)
        if one is self.shown:
            one.scene = self.view.scene()
            self._show_open(self.open[self.tabs.currentIndex()] if self.open else None)
        one.scene.blockSignals(True)  # it loses its selection when it is deleted
        self.recovery.forget(one.name)
        if one in self._to_keep:
            self._to_keep.remove(one)
        self.stacks.removeStack(one.changes)
        one.changes.deleteLater()

    def _show_name(self) -> None:
        """The name of the diagram in the title and on its tab, with a mark for changes."""
        if self.shown is None:
            return
        clean = self.changes.isClean()
        self.setWindowTitle(f"{self._file_name()}[*] — pyplek")
        number = self.open.index(self.shown)
        self.tabs.setTabText(number, self._file_name() + ("" if clean else " *"))
        tip = [self.diagram.title, str(self.path or tr("Not saved yet"))]
        self.tabs.setTabToolTip(number, "\n".join(line for line in tip if line))

    def _file_name(self) -> str:
        return self.path.name if self.path else tr("untitled.sld")

    def _show_size(self) -> None:
        """What is about the whole diagram, in the status bar and in the panel."""
        diagram = self.diagram
        many = diagram.load_multiplier
        loads = tr(f"loads × {many:g}    ") if many != 1 else ""
        size = tr(f"{len(diagram.components)} components    {diagram.frequency:g} Hz")
        self.where.setText(loads + size)
        self.frequency.setCurrentIndex(diagram.frequency == 60)
        self.title_line.setText(diagram.title)
        self.title_line.setCursorPosition(0)
        self.title_line.setToolTip(diagram.title)
        self.multiplier.setText(f"{diagram.load_multiplier:g}")
        self._show_written(diagram.notes)
        self._show_missing()
        self._show_breakers()

    def _show_written(self, lines: tuple[str, ...]) -> None:
        """The notes of the diagram, and on their tab whether there are any."""
        self.notes.show_notes(lines)
        self.side.setTabText(self.side.indexOf(self.notes), tr("Notes") + " •" * bool(lines))

    def _show_breakers(self) -> None:
        """How many breakers are open, if any."""
        number = len(open_breakers(self.diagram)) if self.diagram is not None else 0
        self.breaker_button.setText(tr(f"{number} open breaker{'s' if number != 1 else ''}"))
        self.breaker_button.setVisible(number > 0)
        self.breaker_menu.setEnabled(number > 0)

    def _fill_breakers(self) -> None:
        """The open breakers, each of which leads to its place in the diagram."""
        menu = self.breaker_menu
        menu.clear()
        places = open_breakers(self.diagram)
        for place in places:
            component = self.diagram.components[place]
            name = component.label if component.label not in ("", ".") else tr(component.kind)
            action = menu.addAction(name.replace("&", "&&"))
            action.triggered.connect(lambda _=False, place=place: self.view.show_place(place))
        menu.addSeparator()
        action = menu.addAction(tr("Select &all of them"))
        action.triggered.connect(lambda: self.view.select(places))

    def _show_scene(self, scene: DiagramScene) -> None:
        self.view.scene().blockSignals(True)  # the old one, which loses its selection
        self.view.show_scene(scene)
        scene.selectionChanged.connect(self._show_selected)

    # -- saving

    def _show_clean(self, _: bool = True) -> None:
        self._show_name()
        self._note_change()
        self.setWindowModified(not self.changes.isClean())
        self.save_action.setEnabled(not self.changes.isClean())

    # -- the copies for when the program does not end well

    def _note_change(self) -> None:
        """Keep a copy of the shown diagram soon, or none if it is as in its file."""
        one = self.shown
        if one is None:
            return
        if self.changes.isClean():
            self.recovery.forget(one.name)
            if one in self._to_keep:
                self._to_keep.remove(one)
            return
        if one not in self._to_keep:
            self._to_keep.append(one)
        if not self._keep_timer.isActive():
            self._keep_timer.start()

    def _keep_copies(self) -> None:
        for one in self._to_keep:
            shown = one is self.shown
            state = (
                (self.diagram, self.path, self._contents, self._losses) if shown
                else (one.diagram, one.path, one.contents, one.losses)
            )  # fmt: skip
            try:
                self.recovery.keep(one.name, *state)
            except (OSError, ValueError, NotImplementedError) as error:
                self._tell(f"No copy of the changes could be kept: {error}")
        self._to_keep = []

    def recover(self) -> None:
        """Offer the changes that a window had when it did not end well."""
        left = Left()
        if not left.copies:
            return
        lines = [
            f"{copy.path or tr('untitled.sld')}, {datetime.fromtimestamp(copy.time):%Y-%m-%d %H:%M}"
            for copy in left.copies
        ]
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tr("Recover the changes?"))
        box.setText(tr("pyplek did not end well. These diagrams had changes that were not saved:"))
        box.setInformativeText(
            "\n".join(lines) + "\n\n" + tr("Recovered ones open with their changes. "
                                          "The files stay as they are until you save.")
        )
        roles = QMessageBox.ButtonRole
        yes = box.addButton(tr("Recover"), roles.AcceptRole)
        no = box.addButton(tr("Discard the changes"), roles.DestructiveRole)
        later = box.addButton(tr("Ask next time"), roles.RejectRole)
        box.setDefaultButton(yes)
        box.setEscapeButton(later)
        box.exec()
        answer = box.clickedButton()
        if answer is yes:
            for copy in left.copies:
                scene = DiagramScene(copy.diagram, self.display)
                self._begin(copy.diagram, copy.path, scene, copy.contents)
                self._losses = list(copy.losses)
                self.changes.resetClean()  # so that it asks before it is closed
                self.view.fit_legible()
            self._keep_copies()
            if len(self.recovery.written) >= len(left.copies):  # they have new copies
                left.remove()
                return
        elif answer is no:
            left.remove()
            return
        left.leave()

    def _finish_typing(self) -> None:
        """Take a value that is still being typed, as leaving its field does."""
        self.view.field.finish()
        self.view.text_field.finish()
        self.notes.take()
        focus = self.focusWidget()
        if focus is self.name:
            self._change_label()
        elif focus is self.title_line:
            self._change_title()
        elif focus is self.multiplier:
            self._change_multiplier()
        elif isinstance(focus, QLineEdit) and self.properties.isAncestorOf(focus):
            # the editor of a cell
            self.properties.commitData(focus)
            self.properties.closeEditor(focus, QAbstractItemDelegate.EndEditHint.NoHint)

    def _may_leave(self) -> bool:
        """Ask what to do with changes that were not saved."""
        self._finish_typing()
        if self.changes.isClean():
            return True
        buttons = QMessageBox.StandardButton
        answer = QMessageBox.question(
            self, tr("Save the changes?"),
            tr(f"{self._file_name()} has changes that were not saved."),
            buttons.Save | buttons.Discard | buttons.Cancel, buttons.Save,
        )  # fmt: skip
        return answer == buttons.Discard or answer == buttons.Save and self.save()

    def closeEvent(self, event) -> None:  # noqa: N802
        for number in range(len(self.open)):
            one = self.open[number]
            if one is self.shown or not one.changes.isClean():
                self.tabs.setCurrentIndex(number)
                if not self._may_leave():
                    event.ignore()
                    return
        self._keep()
        self._keep_timer.stop()
        if self._keeps_place:
            kept = preferences()
            kept.setValue("window", self.saveGeometry())
            kept.setValue("panels", self.saveState(_PANELS))
            kept.setValue("side", self._side_width)
        self.recovery.close()
        self.terminal.close_process()
        for one in self.open:
            one.scene.blockSignals(True)  # they lose their selection when they are deleted
        self.view.scene().blockSignals(True)
        event.accept()

    def take_place(self) -> None:
        """Have the size, the place and the panels of the last time, and keep them at the end.

        The curves, the phasors and the results are not there before one asks for them.
        """
        self._keeps_place = True
        kept = preferences()
        place, panels = kept.value("window"), kept.value("panels")
        if isinstance(place, QByteArray):
            self.restoreGeometry(place)
        if isinstance(panels, QByteArray) and self.restoreState(panels, _PANELS):
            for dock in (self.bottom_dock, self.curves_dock, self.phasors_dock,
                         self.coordination_dock, self.calculators_dock):  # fmt: skip
                dock.hide()
            self.findChild(QToolBar, "Tools").show()
        try:
            least = self.side.minimumSizeHint().width()
            self._side_width = max(int(kept.value("side", _SIDE_WIDTH)), least)
        except (TypeError, ValueError):
            pass

    def save(self) -> bool:
        """Write the diagram to its file, and ask before anything else in it is lost."""
        if self.path is None:
            return self.save_as()
        self._finish_typing()
        warnings = list(self._losses)
        try:
            if self.path.read_bytes() != self._contents:
                warnings.append("Another program changed the file, and that change will be lost.")
        except FileNotFoundError:
            pass
        except OSError as error:
            QMessageBox.warning(self, tr("The diagram was not saved"), str(error))
            return False
        if warnings:
            buttons = QMessageBox.StandardButton
            answer = QMessageBox.question(
                self, tr("Save over the file?"),
                "\n\n".join(
                    [self.path.name, *map(tr, warnings), tr("Save as... keeps this file.")]
                ),
                buttons.Save | buttons.Cancel, buttons.Cancel,
            )  # fmt: skip
            if answer != buttons.Save:
                return False
        return self._write(self.path)

    def save_as(self) -> bool:
        if self.diagram is None:
            return False
        self._finish_typing()
        name, _ = QFileDialog.getSaveFileName(
            self, tr("Save the diagram as"), str(self.path or self._folder() / tr("untitled.sld")),
            tr("Elplek diagrams (*.sld)"),
        )  # fmt: skip
        return bool(name) and self._write(Path(name))

    def _write(self, path: Path) -> bool:
        diagram = draw.shown_in_elplek(self.diagram)
        try:
            self._contents = save_diagram(diagram, path)
        except (OSError, ValueError, NotImplementedError) as error:
            text = f"{path.name}\n\n{tr(str(error))}"
            QMessageBox.warning(self, tr("The diagram was not saved"), text)
            return False
        self.path = path
        self._remember(path)
        self._losses = []
        self.changes.setClean()
        self._show_name()
        moved = diagram is not self.diagram
        where = ", moved in the file to where Elplek shows it" if moved else ""
        self._tell(f"Saved {path}{where}")
        return True

    # -- changes

    def _change(
        self,
        text: str,
        change: Callable[[SldDiagram], SldDiagram],
        added: bool = False,
        selected: Sequence[int] | None = None,
        drawn: Sequence[int] | None = None,
        kind: int = -1,
        last: bool = False,
    ) -> None:
        """Make a change that can be undone, or tell why it cannot be made.

        The selection stays, unless there are other components after it: new ones are
        selected, and of deleted ones nothing is left. ``selected`` tells which, if their
        places are other ones after the change, and ``drawn`` is the same for the drawings. With
        ``last`` it is the last component, also if others were changed or taken away for it.
        """
        self._explain("")
        before, before_drawn = self.view.selected_places(), self.view.selected_drawings()
        try:
            diagram = change(self.diagram)
            check_change(self.diagram, diagram)
        except (ValueError, NotImplementedError) as error:
            self._show_selection()
            self._explain(f"{tr(str(error))}.")
            self.statusBar().showMessage(f"{tr(str(error))}.")
            return
        if diagram != self.diagram:
            number, now = len(self.diagram.components), len(diagram.components)
            after = range(number, now) if added else before if number == now else ()
            after = after if selected is None else selected
            after = (now - 1,) if last else after
            if drawn is None:  # they stay too, unless there are more or less of them
                same = len(free_drawings(self.diagram)) == len(free_drawings(diagram))
                drawn = before_drawn if same and not added and not last else ()
            states = (before, before_drawn), (after, drawn)
            self.changes.push(_Change(self, tr(text), diagram, *states, kind))
        else:
            self._show_selection()

    def _add(self, symbol: str, x: float, y: float) -> None:
        self._change("adding", lambda d: insert(d, symbol, x, y), last=True)
        if SLD_SYMBOLS[symbol].kind == settings.TEXT:  # the next thing is to write it
            self._show_selection()
            self._type_text()

    def _type_text(self) -> None:
        self.side.setCurrentIndex(1)
        self.properties.setCurrentCell(0, 1)
        self.properties.setFocus()
        self.properties.editItem(self.properties.item(0, 1))

    def _separate(self) -> None:
        """Take the components apart that are drawn on top of each other."""
        if self.diagram is None:
            return
        if not overlaps(self.diagram):
            self._tell("No components are on top of each other")
            return
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            found = separate(self.diagram)
        finally:
            QGuiApplication.restoreOverrideCursor()
        self.shown.untidy = False  # also if it is taken back
        self._show_offer()
        if found.moves:
            self._change("separating components", lambda _: found.diagram, selected=())
        self._tell(
            "Some of them cannot be separated with their wires. Move them with the mouse"
            if found.left else "The components were separated. Ctrl+Z takes it back"
        )

    def _add_line(self, kind: str, points: list[draw.Point]) -> None:
        self._change(f"adding a {kind}", lambda d: draw.add_line(d, kind, points), added=True)

    # -- the free drawings

    def _drawn(self) -> tuple[SldDrawing, ...]:
        return free_drawings(self.diagram)

    def _change_drawn(
        self, text: str, after: Sequence[SldDrawing], drawn: Sequence[int]
    ) -> None:
        if not self.display.drawings:  # what is changed must be seen
            self._show_display(replace(self.display, drawings=True))
        self._change(text, lambda d: with_drawings(d, after), drawn=drawn)

    def _add_drawing(self, drawing: SldDrawing) -> None:
        before = self._drawn()
        self.view.scene().clearSelection()
        self._change_drawn("adding a drawing", (*before, drawing), (len(before),))

    def _redraw(self, place: int, drawing: SldDrawing) -> None:
        """Give a drawing another size or text; without a text there is none left."""
        after = list(self._drawn())
        if drawing.shape == TEXT and not drawing.text:
            del after[place]
            self._change_drawn("deleting", after, ())
            return
        after[place] = drawing
        self._change_drawn("changing a drawing", after, (place,))

    def _change_drawings(self, values: dict) -> None:
        """Another color, width, direction or font for the selected ones."""
        after, places = list(self._drawn()), self.view.selected_drawings()
        for place in places:
            after[place] = fitted(replace(after[place], **values))
        self._change_drawn("changing a drawing", after, places)

    def _bring(self, front: bool) -> None:
        if places := self.view.selected_drawings():
            text = "bringing to the front" if front else "sending to the back"
            self._change_drawn(text, *brought(self._drawn(), places, front))

    def _show_drawing_actions(self) -> None:
        for action in self.drawing_actions:
            action.setEnabled(bool(self.view.selected_drawings()))
        self.drawing_files[0].setEnabled(self.diagram is not None)
        self.drawing_files[1].setEnabled(self.diagram is not None and bool(self._drawn()))

    def _open_drawings(self) -> None:
        """Add the drawings of a file, as Elplek writes them."""
        name, _ = QFileDialog.getOpenFileName(
            self, tr("Open drawings"), str(self._folder()), tr(_DRAWINGS)
        )
        if not name:
            return
        try:
            text = Path(name).read_bytes().decode("latin-1")
        except OSError as error:
            QMessageBox.warning(self, tr("The drawings were not opened"), str(error))
            return
        more = parse_drawings(text.removesuffix("\r\n").split("\r\n"))
        if not more:
            self._tell("There are no drawings in this file")
            return
        before = self._drawn()
        self.view.scene().clearSelection()
        places = range(len(before), len(before) + len(more))
        self._change_drawn("adding drawings", (*before, *more), places)

    def _save_drawings(self) -> None:
        name, _ = QFileDialog.getSaveFileName(
            self, tr("Save the drawings"),
            str(self._folder() / Path(self._file_name()).with_suffix(".grf")), tr(_DRAWINGS),
        )  # fmt: skip
        if not name:
            return
        text = "".join(f"{line}\r\n" for line in drawing_lines(self._drawn()))
        try:
            Path(name).write_bytes(text.encode("latin-1"))
        except OSError as error:
            QMessageBox.warning(self, tr("The drawings were not saved"), str(error))
            return
        self._tell(f"Saved {name}")

    # -- notes and labels

    def _change_notes(self, lines: tuple[str, ...]) -> None:
        self._change("notes", lambda d: replace(d, notes=lines), kind=0)

    def _write_relay_note(self) -> None:
        if self.selected is None:
            return
        dialog = RelayNoteDialog(self.diagram.components[self.selected], self)
        if dialog.exec():
            self._use_relay_note(self.selected, dialog)

    def _use_relay_note(self, place: int, dialog: RelayNoteDialog) -> None:
        def change(diagram: SldDiagram) -> SldDiagram:
            components = list(diagram.components)
            components[place] = dialog.relay()
            return replace(diagram, components=tuple(components))

        self._change(f"notes about {self.diagram.components[place].label}", change)

    def _choose_labels(self) -> None:
        groups = {
            group: [kind for kind in kinds if kind == settings.TEXT or _is_labelled(kind)]
            for group, kinds in _GROUPS.items()
        }
        groups["Sources and loads"].append("Load (current drain)")
        self.labels_dialog = LabelsDialog(
            {group: kinds for group, kinds in groups.items() if kinds},
            self.display, self._show_display, self,
        )  # fmt: skip
        self.labels_dialog.open()

    def _show_display(self, display: Display) -> None:
        """Show other labels, or the free drawings or not."""
        self.display = display
        self.label_action.setChecked(display.labels)
        self.drawings_action.setChecked(display.drawings)
        self.label_button.setVisible(display.is_partial)
        if self.diagram is None:
            return
        old, look = self.view.scene(), self.view.look()
        chosen = self.view.selected_places(), self.view.selected_drawings()
        scene = DiagramScene(self.diagram, display)
        scene.show_notes(*old.shown)
        self._show_scene(scene)
        scene.blockSignals(True)
        self.view.select(chosen[0], chosen[1] if display.drawings else ())
        scene.blockSignals(False)
        self._show_selection()
        self.view.look_again(look)

    # -- finding, the double click and the menu of the right button

    def _begin_find(self) -> None:
        self.view.set_tool("")
        self.find_bar.begin()

    def _find(self, text: str, step: int) -> None:
        """Select the first component with this text, the next one or the previous one."""
        found = find.places(self.diagram.components, text)
        if not found:
            self.find_bar.show_count(0, 0)
            return
        number = 0
        if step and self.selected in found:
            number = (found.index(self.selected) + step) % len(found)
        self.view.show_place(found[number])
        self.find_bar.show_count(number + 1, len(found))

    def _open_component(self, place: int) -> None:
        """A double click opens or closes a breaker, and goes to the properties of others."""
        component = self.diagram.components[place]
        if component.kind in BREAKERS:
            self._change_breaker(not is_closed(component))
        elif component.kind == settings.TEXT:
            self._type_text()
        else:
            self._show_properties()

    def _show_properties(self) -> None:
        self.side_dock.show()
        self.side.setCurrentIndex(1)
        if self.properties.rowCount():
            self.properties.setCurrentCell(0, 1)
            self.properties.setFocus()
        elif self.name.isVisible():
            self.name.setFocus()
            self.name.selectAll()

    def _show_menu(self, place: int | None, point: QPointF, at: QPoint) -> None:
        menu = self.menu_for(place, point)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(at)

    def menu_for(self, place: int | None, point: QPointF) -> QMenu:
        """The menu of the selected components or, without any, of the paper there."""
        menu = QMenu(self)
        if self.diagram is None:
            menu.addActions([self.new_action, self.open_action])
            return menu
        cut, copy, _ = self.clipboard_actions
        paste = QAction(tr("&Paste here"), menu)
        paste.triggered.connect(lambda: self._paste(point))
        if place is None and not self.view.selected_drawings():
            menu.addActions([paste, self.all_action, self.find_action, self.fit_action])
            menu.addSeparator()
            menu.addActions([self.image_action, self.export_action, self.print_action])
            return menu
        if place is None:  # a free drawing
            chosen = self.view.selected_drawings()
            if len(chosen) == 1 and (one := self._drawn()[chosen[0]]).shape == TEXT:
                write = menu.addAction(tr("Edit the &text"))
                write.triggered.connect(lambda: self.view.write_text(chosen[0], one))
                menu.addSeparator()
            for action in self.drawing_actions:
                action.setEnabled(True)
            menu.addActions(self.drawing_actions)
            menu.addSeparator()
            menu.addActions([cut, copy, paste, self.delete_action])
            return menu
        if self.selected is not None:
            self._add_component_items(menu, self.selected)
        else:
            self._add_items_for_several(menu)
        menu.addSeparator()
        menu.addActions([cut, copy, paste])
        menu.addActions(self._possible_parameter_actions())
        if self.selected is not None:
            menu.addAction(self.turn_action)
        self._fill_symbols(menu.addMenu(tr("&Symbol")))
        self._fill_colors(menu.addMenu(tr("C&olor")))
        menu.addAction(self.delete_action)
        return menu

    def _add_component_items(self, menu: QMenu, place: int) -> None:
        component = self.diagram.components[place]
        if component.kind in BREAKERS:
            closed = is_closed(component)
            action = menu.addAction(
                tr("&Open the breaker" if closed else "&Close the breaker")
            )
            action.triggered.connect(lambda: self._change_breaker(not closed))
        labels = [self.place.itemData(i) for i in range(self.place.count())]
        symbol = component.kind == "Short Circuit"
        label = None if symbol else component.label
        if component.kind == "bus" and label not in labels:
            menu.addAction(tr("Fault here: the bus needs a label of its own")).setEnabled(False)
        elif component.kind == "bus" or symbol and None in labels and component.in_use:
            method = self.method_actions.checkedAction().text()
            faults = menu.addMenu(tr(f"&Fault here ({method})"))
            for fault, name in FAULT_NAMES.items():
                action = faults.addAction(_fault_icon(fault), tr(name))
                action.triggered.connect(
                    lambda _=False, fault=fault: self._run_fault_at(labels.index(label), fault)
                )
            action = menu.addAction(tr("&Sequence impedances here"))
            action.triggered.connect(lambda: self._run_impedances_at(labels.index(label)))
        if component.kind == "Open line fault" and component.in_use:
            menu.addActions(self.open_line_actions)
        self._add_use(menu)
        if SLD_SYMBOLS[component.symbol].has_label:
            menu.addAction(self.rename_action)
        menu.addAction(tr("P&roperties")).triggered.connect(self._show_properties)
        alike = several.of_kind(self.diagram, component.kind)
        if len(alike) > 1:
            action = menu.addAction(tr(f"Select &all {len(alike)} of this kind"))
            action.triggered.connect(lambda: self.view.select(alike))

    def _add_use(self, menu: QMenu) -> None:
        components = [self.diagram.components[p] for p in self.view.selected_places()]
        in_use = menu.addAction(tr("&In use"))
        in_use.setCheckable(True)
        in_use.setChecked(all(component.in_use for component in components))
        in_use.triggered.connect(self._change_use)

    def _add_items_for_several(self, menu: QMenu) -> None:
        places = self.view.selected_places()
        breakers = self._selected_breakers()
        if breakers:
            for text, closed in (("&Close the breakers", True), ("&Open the breakers", False)):
                action = menu.addAction(tr(text))
                action.triggered.connect(lambda _=False, c=closed: self._change_breaker(c))
        self._add_use(menu)
        menu.addAction(tr("P&roperties")).triggered.connect(self._show_properties)
        found = several.kinds(self.diagram, places)
        if len(found) > 1:
            only = menu.addMenu(tr("Select &only"))
            for kind, number in found.items():
                action = only.addAction(tr(f"{kind} ({number})"))
                action.triggered.connect(lambda _=False, kind=kind: self._select_only(kind))

    def _select_only(self, kind: str) -> None:
        """Of the selected components those of a kind."""
        self.view.select(several.of_kind(self.diagram, kind, self.view.selected_places()))

    def _selected_breakers(self) -> list[int]:
        components = self.diagram.components
        return [p for p in self.view.selected_places() if components[p].kind in BREAKERS]

    # -- symbols, and parameters for others

    def _fill_symbols(self, menu: QMenu) -> None:
        """The symbols that the selected components can have, if they are of one such kind."""
        menu.clear()
        menu.setStyle(self._large_icons)
        places = self.view.selected_places()
        found = [kind for kind in several.kinds(self.diagram, places) if kind in several.SYMBOLS]
        others = [kind for kind in found if kind != "wire"]
        found = others or found  # a wire is selected with what it connects
        menu.setEnabled(len(found) == 1)
        if len(found) != 1:
            return
        kind = found[0]
        chosen = several.of_kind(self.diagram, kind, places)
        now = {several.symbol_of(self.diagram.components[place]) for place in chosen}
        drawn = "wireh_a_img" if kind == "wire" else next(iter(draw.PALETTE[kind][1]))
        for number, name in several.SYMBOLS[kind].items():
            action = menu.addAction(_symbol_icon(drawn, number), tr(name))
            action.setCheckable(True)
            action.setChecked(now == {number})
            action.triggered.connect(
                lambda _=False, number=number: self._change(
                    "symbol", lambda d: several.change_symbol(d, chosen, number)
                )
            )

    def _possible_parameter_actions(self) -> list[QAction]:
        """To copy, if there are parameters, and to paste into those of the kind of the copy."""
        copy, paste = self.parameter_actions
        copied, components = self._copied_parameters, self.diagram.components
        found = []
        if self.selected is not None and several.can_copy_parameters(components[self.selected]):
            found.append(copy)
        places = self.view.selected_places()
        if copied is not None and any(components[p].kind == copied.kind for p in places):
            found.append(paste)
        return found

    def _copy_parameters(self) -> None:
        if self.selected is None:
            self._tell("Select the one component to copy the parameters of")
            return
        component = self.diagram.components[self.selected]
        if not several.can_copy_parameters(component):
            self._tell(f"A {component.kind} has no parameters to copy")
            return
        self._copied_parameters = component
        self._tell(
            f"Copied the parameters of {component.kind} {component.label}: select others of "
            "this kind and paste them with Ctrl+Alt+V"
        )

    def _paste_parameters(self) -> None:
        source, places = self._copied_parameters, self.view.selected_places()
        if source is None:
            self._tell("Copy the parameters of a component first (Ctrl+Alt+C)")
            return
        number = 0

        def change(diagram: SldDiagram) -> SldDiagram:
            nonlocal number
            diagram, number = several.paste_parameters(diagram, places, source)
            return diagram

        self._change(f"parameters of {source.kind}", change)
        if number:
            to = "1 component" if number == 1 else f"{number} components"
            self._tell(f"The parameters of {source.label} are now those of {to}")

    def _fill_colors(self, menu: QMenu) -> None:
        """Elplek's six colors, for the selected components."""
        menu.clear()
        places = self.view.selected_places()
        menu.setEnabled(bool(places))
        now = {self.diagram.components[place].color for place in places}
        for color, name in COLOR_NAMES.items():
            spot = QPixmap(32, 32)
            spot.fill(tone(COLORS[color]))
            action = menu.addAction(QIcon(spot), tr(name.capitalize()))
            action.setCheckable(True)
            action.setChecked(now == {color})
            action.triggered.connect(lambda _=False, color=color: self._color(color))

    def _color(self, color: int) -> None:
        places = self.view.selected_places()
        self._change("color", lambda d: change_color(d, places, color))
        self.view.select([])  # what is selected is blue, whatever its color

    def _color_by_voltage(self) -> None:
        told = []

        def change(diagram: SldDiagram) -> SldDiagram:
            colored, text = color_by_voltage(diagram)
            told.append(text)
            return colored

        self._change("colors by voltage", change)
        if told:
            self.view.select([])
            self.statusBar().showMessage(told[0])

    def _run_fault_at(self, number: int, fault: str) -> None:
        self.place.setCurrentIndex(number)
        self.run_fault(fault)

    def _run_impedances_at(self, number: int) -> None:
        self.place.setCurrentIndex(number)
        self.run_sequence_impedances()

    def _copy_chosen(self) -> None:
        """Ctrl+C: lines of the table when it has the focus, or else the components."""
        if self.focusWidget() is self.table:
            self._copy_table(True)
        else:
            self._copy()

    def _copy(self) -> bool:
        """Put the selected components on the clipboard, also for another window."""
        places, drawn = self.view.selected_places(), self.view.selected_drawings()
        if not places and not drawn:
            return False
        try:
            text = format_sld(draw.copy(self.diagram, places, drawn))
        except NotImplementedError as error:
            self.statusBar().showMessage(f"{tr(str(error))}.")
            return False
        # as text: PySide6 6.12 crashes at the end when a QMimeData made here is left there
        QGuiApplication.clipboard().setText(text)
        self._pasted, self._pasted_at = 0, None
        self._tell(f"{len(places) + len(drawn)} copied")
        return True

    def _cut(self) -> None:
        if self._copy():
            self._delete()

    def _paste(self, place: QPointF | None = None) -> None:
        """Add what was copied, with its middle at this place or at the pointer.

        It is put beside the original when the pointer is not in the view, as with the menu,
        and a little farther each time that it is pasted at the same place.
        """
        try:
            copied = parse_sld(QGuiApplication.clipboard().text())
        except ValueError:  # it is some other text
            copied = None
        more = free_drawings(copied) if copied is not None else ()
        if not more and (copied is None or not copied.components):
            self._tell("There are no copied components")
            return
        place = self.view.pointed() if place is None else place
        self._pasted = self._pasted + 1 if place == self._pasted_at else 0 if place else 1
        self._pasted_at = place
        dx = dy = 2 * draw.GRID * self._pasted
        if place is not None:
            points = [point for component in copied.components
                      for point in (component.points or [(component.left, component.top)])]
            points += [point for one in more for point in (one.box[:2], one.box[2:])]
            xs, ys = zip(*points)
            dx += draw.nearest(place.x() - (min(xs) + max(xs)) / 2)
            dy += draw.nearest(place.y() - (min(ys) + max(ys)) / 2)
        self.view.set_tool("")
        first = len(self._drawn())
        self._change("pasting", lambda d: draw.paste(d, copied, dx, dy), added=True,
                     drawn=range(first, first + len(more)))  # fmt: skip
        self.view.show_selected()

    def _move(self, dx: int, dy: int, alone: bool = False) -> None:
        """Move the selected components, with their wires unless ``alone``."""
        places, chosen = self.view.selected_places(), self.view.selected_drawings()
        move = moved_alone if alone or not places else follow
        after = move(self.diagram, places, dx, dy)
        diagram, now = after.diagram, after.places
        if len(places) == 1 and move is follow:
            diagram, *now = moved_onto(self.diagram, places[0], after)
        if chosen:
            drawn = list(self._drawn())
            for place in chosen:
                drawn[place] = drawn[place].moved(*after.shift)
            diagram = with_drawings(diagram, drawn)
        self._change("moving", lambda _: diagram, selected=now, drawn=chosen)
        if after.left:
            what = "A connection" if after.left == 1 else f"{after.left} connections"
            text = tr(f"{what} could not follow: connect it again, or undo the move.")
            self._explain(text)
            self.statusBar().showMessage(text)

    def _stretch(self, place: int, last: bool, to: float) -> None:
        self._change("stretching", lambda d: draw.stretch(d, place, last, to))

    def _delete(self) -> None:
        places, drawn = self.view.selected_places(), self.view.selected_drawings()
        if places or drawn:
            self._change("deleting", lambda d: draw.delete(d, places, drawn))

    def _turn(self) -> None:
        if self.view.tool:
            if self.view.tool in SLD_SYMBOLS:
                self.view.turn_tool()
        elif self.selected is not None:
            place = self.selected
            self._change("turning", lambda d: draw.turn(d, place))
        elif len(drawn := self.view.selected_drawings()) == 1:
            one = self._drawn()[drawn[0]]
            if one.shape in (TRIANGLE, ARROW, TEXT):
                after = DIRECTIONS[(DIRECTIONS.index(one.direction) + 1) % len(DIRECTIONS)]
                self._change_drawings({"direction": after})

    def _select_all(self) -> None:
        drawn = range(len(self._drawn())) if self.display.drawings else ()
        self.view.select(range(len(self.diagram.components)), drawn)

    def _escape(self) -> None:
        if self.view.escape():
            return
        if self.coordination.picking is not None:
            self.coordination.stop_picking()
        elif self.calculators.picking:
            self.calculators.stop_picking()
        elif self.find_bar.isVisible():
            self.find_bar.leave()
        else:
            self.clear_results()

    def _change_frequency(self) -> None:
        value = self.frequency.currentData()
        preferences().setValue("frequency", f"{value:g}")  # of the next new diagram
        self._change("frequency", lambda d: replace(d, frequency=value))

    def _change_title(self) -> None:
        text = self.title_line.text()
        if self.diagram is not None and text != self.diagram.title:
            self._change("title", lambda d: change_title(d, text))
            self._show_size()  # what was refused goes away

    def _change_multiplier(self) -> None:
        text = self.multiplier.text()
        if self.diagram is not None and text != f"{self.diagram.load_multiplier:g}":
            self._change("load multiplier", lambda d: change_load_multiplier(d, text))
            self._show_size()

    def _fill_scenarios(self) -> None:
        """The loads' own values and the scenarios, with the descriptions of the file."""
        names = self.diagram.scenarios if self.diagram is not None else ()
        self.scenario.clear()
        self.scenario.addItem(tr("Own values"), None)
        for number, name in enumerate(SCENARIOS, 1):
            text = names[number].strip() if number < len(names) else ""
            text = "" if text == f"description for scenario {name}" else text  # as Elplek writes
            text = f": {text}" if text else ""
            self.scenario.addItem(tr(f"Scenario {name}") + text, name)

    def _choose_scenario(self, name: str | None) -> None:
        self.scenario.setCurrentIndex(self.scenario.findData(name) if name else 0)

    def _change_scenario(self) -> None:
        self._show_missing()
        self._show_selection()
        self.matrices.show_diagram(self.diagram, self.scenario.currentData())
        if self.study is None:
            return
        if self.study.method != "iec":  # which has no loads
            kept = self.bottom.currentWidget()
            self._run_again(self.study)
            if kept is self.matrices:
                self.bottom.setCurrentWidget(kept)

    def _show_missing(self) -> None:
        """A button for the loads without values in the scenario."""
        name = self.scenario.currentData()
        number = len(loads_without(self.diagram, name)) if name else 0
        self.fill_button.setText(tr(
            f"Use the own values in {number} loads" if number != 1
            else "Use the own values in 1 load"
        ))  # fmt: skip
        self.fill_button.setVisible(number > 0)

    def _fill_scenario(self) -> None:
        name = self.scenario.currentData()
        self._change(f"load values of scenario {name}", lambda d: fill_scenario(d, name))

    def _explain(self, problem: str) -> None:
        self.problem.setText(problem)
        self.problem.setVisible(bool(problem))

    def _named(self, text: str) -> str:
        if self.selected is None:
            return f"{text} of {len(self.view.selected_places())} components"
        component = self.diagram.components[self.selected]
        return f"{text} of {component.kind} {component.label}"

    def _choose_cell(self, row: int, column: int) -> None:
        last = self._cells.rows[row].keys
        self.properties.setCurrentCell(row, min(max(column, 1), len(last)))

    def _change_parameter(self, item: QTableWidgetItem) -> None:
        key = item.data(Qt.ItemDataRole.UserRole)
        if not self._together or key is None:
            return
        places, text, units, form = self._together, item.text(), self._units, self._form
        scenario = self.scenario.currentData()
        name = self._cells.rows[item.row()].name
        # not to round it
        if text == bases.value_in(self.diagram, places, key, units, scenario, form):
            self._explain("")
        else:
            self._change(
                self._named(name),
                lambda d: bases.change_in(d, places, key, text, units, scenario, form),
            )

    def _choose_units(self) -> None:
        self._chosen_units = self.units.currentData()
        self._show_components(self._shown_places)

    def _choose_form(self) -> None:
        kind = self.diagram.components[self._together[0]].kind
        self._chosen_forms[kind, self._units == bases.PERCENT] = self.forms.currentData()
        self._show_components(self._shown_places)

    def _choose_base_power(self) -> None:
        places, choice = self._together, self.base_power.currentData()
        self._change(self._named("base power"), lambda d: bases.choose_base(d, places, choice))

    def _calculate_per_unit(self) -> None:
        self.calculators.set_base(self.base_kv.text(), self.base_mva.text())
        self.show_calculator(PER_UNIT)

    def _change_base(self, which: str, field: QLineEdit) -> None:
        places, text = self._together, field.text()
        if not places or self._units != bases.PER_UNIT:
            return
        if text != bases.base_texts(self.diagram, places)[which == "mva"]:
            self._change(
                self._named("base"),
                lambda d: bases.change_base(
                    d, places, keep_per_unit=self.keep_per_unit.isChecked(), **{which: text}
                ),
            )
            self._show_units(places)  # what was there, if it was refused

    def _show_units(self, places: tuple[int, ...]) -> None:
        """The units that these components can have, and the base of the chosen ones."""
        possible = bases.units_for(self.diagram, places) if places else (bases.PHYSICAL,)
        self._units = self._chosen_units if self._chosen_units in possible else bases.PHYSICAL
        self.units_row.setVisible(len(possible) > 1)
        self.units.clear()
        for units in possible:
            self.units.addItem(tr(_UNITS[units]), units)
        self.units.setCurrentIndex(possible.index(self._units))
        per_unit = self._units == bases.PER_UNIT
        for field, text in zip(
            (self.base_kv, self.base_mva), bases.base_texts(self.diagram, places) if places else ()
        ):
            field.setText(text)
            self.units_form.setRowVisible(field, per_unit)
        for one in (self.keep_per_unit, self.calculator_button):
            self.units_form.setRowVisible(one, per_unit)
        components = [self.diagram.components[place] for place in places]
        percent = self._units == bases.PERCENT
        choices = bases.base_choices(components[0].kind) if percent else {}
        self.base_power.clear()
        for number, name in choices.items():
            self.base_power.addItem(tr(name), number)
        if choices:
            chosen = {bases.base_choice(component) for component in components}
            self.base_power.setCurrentIndex(
                self.base_power.findData(chosen.pop()) if len(chosen) == 1 else -1
            )
        self.units_form.setRowVisible(self.base_power, bool(choices))
        kind = components[0].kind if places else ""
        found = forms.forms_for(kind, percent)
        form = self._chosen_forms.get((kind, percent))
        self._form = form if form in found else next(iter(found), "")
        self.forms.clear()
        for form in found:
            self.forms.addItem(tr(_FORMS[form]), form)
        self.forms.setCurrentIndex(self.forms.findData(self._form))
        self.units_form.setRowVisible(self.forms, bool(found))
        note = bases.note(self.diagram, places, self._units, self._form) if places else ""
        self.base_note.setText(note)
        self.units_form.setRowVisible(self.base_note, bool(note))

    def _choose_fuse(self) -> None:
        place = self.selected
        if place is None:
            return
        dialog = FuseDialog(self.diagram.components[place].label, self)
        if dialog.exec():
            self._use_fuse(place, dialog)

    def _use_fuse(self, place: int, dialog: FuseDialog) -> None:
        _, points, number = dialog.chosen()
        module = dialog.module.currentIndex()
        given = {} if number is None else {"curve": number}
        label = self.diagram.components[place].label
        self._change(
            f"fuse curve of {label}",
            lambda d: settings.with_fuse(d, place, module, points, **given),
        )

    def _choose_equation(self) -> None:
        if self.selected is None:
            return
        folder = self.path.parent if self.path else self._folder()
        dialog = EquationDialog(self.diagram, self.selected, folder, self)
        if dialog.exec():
            self._use_equation(self.selected, dialog)

    def _use_equation(self, place: int, dialog: EquationDialog) -> None:
        label = self.diagram.components[place].label
        given = dialog.module.currentIndex(), dialog.equation()
        self._change(f"equation of {label}", lambda d: with_equation(d, place, *given))

    def _choose_conditions(self) -> None:
        if self.selected is None:
            return
        dialog = ConditionsDialog(self.diagram, self.selected, self)
        if dialog.exec():
            self._use_conditions(self.selected, dialog)

    def _use_conditions(self, place: int, dialog: ConditionsDialog) -> None:
        label = self.diagram.components[place].label
        given = dialog.conditions(), dialog.automatic.isChecked()
        self._change(
            f"groups of {label}", lambda d: with_relay_conditions(d, place, *given)
        )

    def _show_group(self, place: int | None) -> None:
        """Tell when the breakers choose another group than the one in the properties."""
        group = None if place is None else other_groups(self.diagram).get(place)
        self.group_note.setVisible(group is not None)
        if group is not None:
            color = tone("#1D4ED8").name()
            self.group_note.setText(
                tr(f"The breakers choose group {group} now. Below are the settings of "
                   "another group.")
                + f" <a href='{group}' style='color: {color}'>{tr(f'Show group {group}')}</a>"
            )  # fmt: skip

    def _show_chosen_group(self, group: str) -> None:
        place = self.selected
        if place is not None:
            label = self.diagram.components[place].label
            self._change(
                f"groups of {label}", lambda d: settings.with_group(d, place, int(group))
            )

    def _change_markers(self, place: int, markers: tuple, text: str) -> None:
        def change(diagram: SldDiagram) -> SldDiagram:
            components = list(diagram.components)
            components[place] = with_distance_markers(components[place], markers)
            return replace(diagram, components=tuple(components))

        self._change(text, change)

    def _save_graph(self, name: str, relays: tuple[int, ...], old: SavedGraph | None) -> None:
        """Keep the relays of the graph in the diagram, instead of a graph with that name."""
        def change(diagram: SldDiagram) -> SldDiagram:
            kind = COORDINATION
            if self.sender() is self.distances and relays:
                kind = distance_graph_kind(diagram.components[relays[0]])
            number = None
            if old is not None and old.kind == kind:
                number = old.number
            elif old is not None:  # the first relay is of the other kind now
                diagram = without_saved_graph(diagram, old.kind, old.number)
            return with_saved_graph(diagram, kind, name, relays, number)

        self._change("saving a graph", change)

    def _remove_graph(self, graph: SavedGraph) -> None:
        self._change(
            "removing a graph", lambda d: without_saved_graph(d, graph.kind, graph.number)
        )

    def _change_label(self) -> None:
        if self.selected is None:
            return
        self._rename(self.selected, self.name.text())

    def _rename(self, place: int, label: str) -> None:
        old = self.diagram.components[place]
        if (label.strip() or ".") != (old.label or "."):
            text = f"label of {old.kind} {old.label}"
            self._change(text, lambda d: change_label(d, place, label))

    def _move_label(self, place: int, x: float, y: float) -> None:
        self._change("moving a label", lambda d: draw.move_label(d, place, x, y))

    def _rename_selected(self) -> None:
        """Begin to change the label of the selected component in the diagram."""
        if self.selected is None:
            return
        component = self.diagram.components[self.selected]
        if component.kind == settings.TEXT:
            self._type_text()
        elif SLD_SYMBOLS[component.symbol].has_label:
            self.view.rename(self.selected)

    def _change_use(self, in_use: bool) -> None:
        places = self.view.selected_places()

        def change(diagram: SldDiagram) -> SldDiagram:
            for place in places:
                diagram = change_use(diagram, place, in_use)
            return diagram

        self._change(self._named("use"), change)

    def _change_marked(self, included: bool) -> None:
        places = self.view.selected_places()

        def change(diagram: SldDiagram) -> SldDiagram:
            for place in places:
                diagram = change_marked(diagram, place, included)
            return diagram

        self._change(self._named("report mark"), change)

    def _change_breaker(self, closed: bool) -> None:
        places = self._selected_breakers()

        def change(diagram: SldDiagram) -> SldDiagram:
            for place in places:
                diagram = change_breaker(diagram, place, closed)
            return diagram

        self._change(self._named("position"), change)

    def _change_negative(self, single: bool) -> None:
        """Elplek keeps this option in the file."""
        text = "I2 or 3·I2 in relays"
        self._change(text, lambda d: replace(d, three_times_negative=not single))

    def show_changed(
        self, diagram: SldDiagram, selected: Sequence[int], drawn: Sequence[int] = ()
    ) -> None:
        """Show the diagram after a change, or before it, and calculate again."""
        if _same_network(self.diagram, diagram):
            self._show_changed_drawings(diagram, selected, drawn)
            return
        corner, moment = self.view.corner(), self.time.currentIndex()
        chosen = self.place.currentIndex(), self.place.currentData()
        label, components = chosen[1], self.diagram.components
        named = self.place.currentText() == tr(f"{_AT_COMPONENT}{label}")
        if label not in (None, ALL_BUSES) and len(components) == len(diagram.components):
            # by its number, because the label may be what changed
            number = next(i for i, c in enumerate(components) if c.label == label)
            label = diagram.components[number].label
        had_places, had_symbol = self.place.count() > 0, self.place.findText(tr(_AT_SYMBOL)) >= 0
        if len(components) != len(diagram.components):
            self._phasor_places = ()  # the others have other places now
        self.diagram = diagram
        self._show_offer()
        self._note_change()
        self._show_scene(DiagramScene(diagram, self.display))
        self._fill_places(diagram)
        if named and label in [c.label for c in diagram.components]:
            self.place.addItem(tr(f"{_AT_COMPONENT}{label}"), label)
        places = [self.place.itemData(i) for i in range(self.place.count())]
        if None in places and not had_symbol:  # a new short circuit is where the fault is
            self.place.setCurrentIndex(0)
        elif had_places:
            found = chosen[0] >= 0 and label in places
            self.place.setCurrentIndex(places.index(label) if found else -1)
        self.single_negative.setChecked(diagram.three_times_negative is False)
        self._show_size()
        scene = self.view.scene()
        scene.blockSignals(True)
        for place in selected:
            scene.items_by_index[place].setSelected(True)
        for place in drawn if self.display.drawings else ():
            scene.drawing_items[place].setSelected(True)
        scene.blockSignals(False)
        self._show_selection()
        self._fill_coordination()
        self.calculators.show_diagram(self.diagram)
        self.matrices.show_diagram(self.diagram, self.scenario.currentData())
        if self.study is not None:
            kept = self.bottom.currentWidget()
            self._run_again(self.study)
            if kept is self.matrices:
                self.bottom.setCurrentWidget(kept)
            if 0 <= moment < self.time.count():
                self.time.setCurrentIndex(moment)
        self._show_curves()
        self.view.move_corner(corner)

    def _show_changed_drawings(
        self, diagram: SldDiagram, selected: Sequence[int], drawn: Sequence[int]
    ) -> None:
        """Show other free drawings or notes. The results stay as they are."""
        self.diagram = diagram
        self._note_change()
        scene = self.view.scene()
        scene.blockSignals(True)
        scene.show_drawings(diagram)
        self.view.select(selected, drawn if self.display.drawings else ())
        scene.blockSignals(False)
        self.view.measure()
        self._show_written(diagram.notes)
        self._show_selection()
        self._fill_coordination()
        self.calculators.show_diagram(diagram)

    def _fill_places(self, diagram: SldDiagram) -> None:
        """The diagram's fault, if it has one, and the buses, whose label must be unique."""
        self.place.clear()
        faults = [c for c in diagram.components if c.kind == "Short Circuit" and c.in_use]
        if len(faults) == 1:
            self.place.addItem(tr(_AT_SYMBOL), None)
        labels = [c.label for c in diagram.components if c.label]
        for component in diagram.components:
            if component.kind == "bus" and labels.count(component.label) == 1:
                self.place.addItem(tr(f"Bus {component.label}"), component.label)
        if any(c.kind == "bus" and c.in_use for c in diagram.components):
            self.place.addItem(tr(_EVERYWHERE), ALL_BUSES)

    def _show_selected(self) -> None:
        self._show_selection()
        if self._shown_places:
            self.side.setCurrentIndex(1)
        elif self.view.selected_drawings():
            self.palette_tabs.setCurrentIndex(1)
        self._show_selected_curves()
        self._show_phasors()

    def _show_selection(self) -> None:
        places = self.view.selected_places()
        self._show_components(tuple(places))
        drawn = free_drawings(self.diagram) if self.diagram is not None else ()
        self.drawings.show_drawings([drawn[i] for i in self.view.selected_drawings()])

    def _show_component(self, place: int | None) -> None:
        self._show_components(() if place is None else (place,))

    def _show_components(self, places: tuple[int, ...]) -> None:
        together = () if not places else several.with_parameters(self.diagram, places)
        if places != self._shown_places:
            self._explain("")
        same = places == self._shown_places and self.properties.rowCount() > 0
        self._shown_places, self._together = places, together
        self.selected = places[0] if len(places) == 1 else None
        self.identity.setVisible(bool(places))
        self._show_identity(places)
        self._show_units(together)
        self.properties.blockSignals(True)
        self._fill_properties(together, same)
        self.properties.blockSignals(False)
        self.properties.setVisible(self.properties.rowCount() > 0)
        self._show_meaning()

    def _show_identity(self, places: tuple[int, ...]) -> None:
        """What the selected components are, and what all kinds have."""
        components = [self.diagram.components[place] for place in places]
        self.kinds.setVisible(len(components) > 1)
        if not components:
            self.heading.setText(tr("Select a component"))
            return
        single = components[0] if len(components) == 1 else None
        if single is None:
            self.heading.setText(tr(f"{len(components)} components"))
            found, color = several.kinds(self.diagram, places), tone("#1D4ED8").name()
            texts = [f"{number} {escape(tr(kind))}" for kind, number in found.items()]
            if len(found) > 1:  # a click leaves only these
                texts = [f"<a href='{escape(kind)}' style='color: {color}'>{text}</a>"
                         for kind, text in zip(found, texts)]  # fmt: skip
            self.kinds.setText(" · ".join(texts))
        else:
            self.heading.setText(tr(single.kind))
            self.name.setText(single.label)
        self.fuse_button.setVisible(single is not None and single.kind == "User defined relay")
        relays = (*settings.COMBINED, *settings.DISTANCE)
        self.equation_button.setVisible(single is not None and single.kind == EQUATION_RELAY)
        self.group_button.setVisible(single is not None and single.kind in relays)
        self.note_button.setVisible(single is not None and single.kind in RELAYS_WITH_NOTE)
        if single is not None and single.kind in RELAYS_WITH_NOTE:
            note = relay_note(single)
            self.note_button.setText(tr("Notes •" if note else "Notes..."))
            self.note_button.setToolTip(note or tr("Write notes about the relay"))
        self._show_group(self.selected if single is not None and single.kind in relays else None)
        labelled = single is not None and SLD_SYMBOLS[single.symbol].has_label
        self.identity_form.setRowVisible(self.name, labelled)
        _check(self.in_use, [component.in_use for component in components])
        breakers = [is_closed(c) for c in components if c.kind in BREAKERS]
        self.identity_form.setRowVisible(self.closed, bool(breakers))
        self.closed.setText(tr("Closed" if single is not None else "Breakers closed"))
        _check(self.closed, breakers)
        marks = [c.marked for c in components if SLD_SYMBOLS[c.symbol].has_label]
        self.identity_form.setRowVisible(self.marked, bool(marks))
        _check(self.marked, marks)

    def _fill_properties(self, places: tuple[int, ...], same: bool) -> None:
        if not places:
            self._cells = settings.Table((), ())
            self.properties.setRowCount(0)
            return
        units, scenario, form = self._units, self.scenario.currentData(), self._form
        cells = bases.table_in(self.diagram, places, units, scenario, form)
        if same and cells == self._cells:  # one of these cells may be what changed; it must stay
            for row, line in enumerate(cells.rows):
                for column, key in enumerate(line.keys, 1):
                    text = bases.value_in(self.diagram, places, key, units, scenario, form)
                    self.properties.item(row, column).setText(text)
            return
        self._cells = cells
        self._set_columns(cells.columns)
        self.properties.setRowCount(len(cells.rows))
        texts = self.diagram.components[places[0]].kind == settings.TEXT
        self.properties.clearSpans()
        for row, line in enumerate(cells.rows):
            if not line.keys:
                self.properties.setSpan(row, 0, 1, len(cells.columns) + 2)
        for row, line in enumerate(cells.rows):
            for column in range(len(cells.columns) + 2):
                key = line.keys[column - 1] if 0 < column <= len(line.keys) else None
                last = column == len(cells.columns) + 1
                text = line.name if column == 0 else line.unit if last else ""
                if key is not None:
                    text = bases.value_in(self.diagram, places, key, units, scenario, form)
                item = QTableWidgetItem(text)
                item.setTextAlignment(_NAMES if key is None or texts else _VALUES)
                item.setToolTip(line.meaning)
                item.setData(Qt.ItemDataRole.UserRole, key)
                if key is not None and key.startswith("equation "):  # it does not widen the columns
                    item.setSizeHint(QSize(1, 1))
                    item.setToolTip(text or line.meaning)
                if not line.keys:  # a title, over the whole line
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                    item.setSizeHint(QSize(1, 1))
                if key is None or line.fixed:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.properties.setItem(row, column, item)

    def _set_columns(self, columns: tuple[str, ...]) -> None:
        self.properties.clearContents()
        self.properties.setColumnCount(len(columns) + 2)
        self.properties.setHorizontalHeaderLabels([tr("Parameter"), *columns, tr("Unit")])
        header = self.properties.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        # the points of a curve may be long, and several columns wider than the panel
        header.setMaximumSectionSize(-1 if len(columns) == 1 else 150)
        if len(columns) == 1:
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)

    def _show_meaning(self, *_: int) -> None:
        """What the current parameter is."""
        text = ""
        if self._together:
            row = self.properties.currentRow()
            if 0 <= row < len(self._cells.rows):
                line = self._cells.rows[row]
                text = f"{line.name}: {line.meaning}" if line.meaning else ""
                text = text or tr(f"{line.name} is not used by pyplek.")
        self.meaning.setText(text)
        self.meaning.setVisible(bool(text))

    # -- the curves of the relays

    def _curves_toggled(self, shown: bool) -> None:
        if shown:
            width = min(max(self.width() * 2 // 5, 420), 620)
            self._resize_beside({self.curves_dock: width})
            self.curves_dock.raise_()
            self._show_curves()
            if not self._show_selected_curves() and self.distances.has_relays():
                if not self.curves.has_relays():
                    self.curve_tabs.setCurrentWidget(self.distances)

    def _show_curves(self) -> None:
        """Those of the diagram as it is now, with the currents of the fault that is shown."""
        if not self.curves_dock.isHidden():
            traces = self.result.traces if self.result is not None else ()
            self.curves.show_diagram(self.diagram, traces)
            self._show_distances()

    def _show_distances(self) -> None:
        """The zones of the distance relays, with what they measure at the time that is shown."""
        if self.curves_dock.isHidden():
            return
        if self.result is None:
            self.distances.show_diagram(self.diagram)
            return
        frame = self.result.frames[max(self.time.currentIndex(), 0)]
        self.distances.show_diagram(self.diagram, frame.distances, self._moment())

    def _show_selected_curves(self) -> bool:
        """The curves or the zones of what is selected, if it has any."""
        if self.curves_dock.isHidden():
            return False
        places = self.view.selected_places()
        if self.curves.has_relays(places):
            self.curves.show_places(places)
            self.curve_tabs.setCurrentWidget(self.curves)
        elif self.distances.show_places(places):
            self.curve_tabs.setCurrentWidget(self.distances)
        else:  # a transformer, line or motor; it does not hide the R-X diagram
            return self.curves.show_places(places)
        return True

    # -- the coordination of relays

    def _make_coordination(self) -> None:
        panel = self.coordination = CoordinationPanel()
        panel.wanted.connect(self.run_coordination)
        panel.curves_wanted.connect(self._show_both_curves)
        panel.picking_changed.connect(self._picking_changed)
        tabs = PanelTabs()
        tabs.addTab(panel.scrolled(), tr("Relay coordination"))
        area = Qt.DockWidgetArea.RightDockWidgetArea
        self.coordination_dock = self._dock("Relay coordination", tabs, area)
        self.coordination_dock.hide()
        self.coordination_dock.visibilityChanged.connect(lambda _: self._fill_coordination())
        self.coordination_dock.toggleViewAction().triggered.connect(
            lambda on: self._give_place(self.coordination_dock) if on else None
        )

    def show_coordination(self) -> None:
        if self.coordination_dock.isHidden():
            self.coordination_dock.show()
            self._give_place(self.coordination_dock)
        self._fill_coordination()
        self.coordination_dock.raise_()

    def _give_place(self, dock: _Dock) -> None:
        """Give the relay coordination or the calculators their width, in place of the other."""
        widths = {self.coordination_dock: 310, self.calculators_dock: 370}
        for other in widths:
            if other is not dock:
                other.hide()
        self._resize_beside({dock: widths[dock]})

    def _fill_coordination(self) -> None:
        if self.coordination_dock.isHidden():
            self.coordination.stop_picking()
        else:
            self.coordination.show_diagram(self.diagram)

    def run_coordination(self, more_impedance: bool = False) -> None:
        self.coordination.show_diagram(self.diagram)
        try:
            study = self.coordination.study(more_impedance)
        except ValueError as error:
            if self.study is not None and self.study.method == "coordination":
                self._reset()
            self.coordination.show_result(None, str(error))
            return
        self._run(replace(study, scenario=self.scenario.currentData(),
                          three_times_negative=not self.single_negative.isChecked()))  # fmt: skip

    def _show_both_curves(self) -> None:
        """The curves of the two relays, with the currents that they have at this fault."""
        wanted = self.study.coordination
        if self.curves_dock.isHidden():
            self.curves_action.trigger()
        self.curves.show_places([
            place for place, component in enumerate(self.diagram.components)
            if component.label in (wanted.downstream, wanted.upstream)
        ])  # fmt: skip
        self.curve_tabs.setCurrentWidget(self.curves)

    # -- the calculators

    def _make_calculators(self) -> None:
        panel = self.calculators = CalculatorsPanel()
        panel.picking_changed.connect(self._calculator_picks)
        panel.added_changed.connect(self._show_added)
        panel.put_wanted.connect(self._put_sum)
        panel.place_wanted.connect(self.view.show_place)
        area = Qt.DockWidgetArea.RightDockWidgetArea
        self.calculators_dock = self._dock("Calculators", panel, area)
        self.calculators_dock.hide()
        self.calculators_dock.visibilityChanged.connect(lambda _: self._show_added())
        self.calculators_dock.toggleViewAction().triggered.connect(
            lambda on: self._give_place(self.calculators_dock) if on else None
        )

    def show_calculator(self, page: int) -> None:
        if self.calculators_dock.isHidden():
            self.calculators_dock.show()
            self._give_place(self.calculators_dock)
        self.calculators.setCurrentIndex(page)
        self.calculators_dock.raise_()

    def _show_added(self) -> None:
        """The components of the sum have a frame in the diagram while the panel is there."""
        hidden = self.calculators_dock.isHidden()
        if hidden:
            self.calculators.stop_picking()
        self.view.show_added(() if hidden else self.calculators.places())

    def _calculator_picks(self, text: str) -> None:
        self.view.pick(self._calculator_picked if text else None)
        if text:
            self._tell(text)
        else:
            self.statusBar().clearMessage()

    def _calculator_picked(self, place: int) -> None:
        self.statusBar().showMessage(tr(self.calculators.take(place)), _SHORT_TIME)

    def _put_sum(self, place: int) -> None:
        found = self.calculators.sum
        self._change("the sum of impedances", lambda d: put_sum(d, place, found))

    def _picking_changed(self, picking: bool) -> None:
        self.view.pick(self._picked if picking else None)
        if picking:
            self._tell("Click it in the diagram")
        else:
            self.statusBar().clearMessage()

    def _picked(self, place: int) -> None:
        """What was clicked in the diagram for the coordination."""
        if self.coordination.take(place):
            text = tr(f"{self.coordination.taken} was chosen")
            self.statusBar().showMessage(text, _SHORT_TIME)
        else:
            self._tell("This is not one of the list. Click another one")

    # -- the phasors

    def _phasors_toggled(self, shown: bool) -> None:
        if shown:
            if self.curves_dock.isHidden():
                width = min(max(self.width() * 2 // 5, 420), 620)
                self._resize_beside({self.phasors_dock: width})
            self.phasors_dock.raise_()  # on a low screen it can be behind the curves
            self._show_phasors()

    def _show_phasors(self) -> None:
        """Those of the selected components, else of the ones before, else of the fault.

        A relay has the phasors of its current transformer.
        """
        if self.phasors_dock.isHidden():
            return
        if self.result is not None and self.result.phasors is None:
            self.phasors.show_phasors((), tr(
                "A fault at every bus has no phasors. Choose one place in the Study panel."
                if self.study.is_fault else "The sequence impedances have no phasors."
                if self.study.method == "z012" else "This result has no phasors."
            ))  # fmt: skip
            return
        if self.result is None:
            self.phasors.show_phasors((), tr("Calculate a fault (F5 to F8) or the load flow (F9)."))
            return
        step = max(self.time.currentIndex(), 0)
        time = self.result.frames[step].time
        heading = tr(self.result.title) + ("" if time is None else f", t = {time:g} s")
        source = self.result.phasors
        fault = self.result.place

        def read(places: Sequence[int]) -> list[Phasors]:
            found = [p for place in places for p in source.at(place, step)]
            if fault in places and self.diagram.components[fault].kind == "Short Circuit":
                found += source.at(None, step)
            return found

        relays = measuring_places(self.diagram)
        selected = [relays.get(place, place) for place in sorted(self.view.selected_places())]
        entries = read(tuple(dict.fromkeys(selected)))
        if entries:
            self._phasor_places = tuple(selected)
        else:
            entries = read(self._phasor_places) or source.at(None, step)
        self.phasors.show_phasors(
            entries, tr("Click a bus, a current transformer or another component in the diagram."),
            heading,
        )  # fmt: skip

    # -- the graphs for documents

    def _copy_graph(self, graph: DocumentWidget) -> None:
        """Put it on the clipboard as an image."""
        QGuiApplication.clipboard().setImage(graph.image())
        self._tell(f"The {graph.NAME} was copied as an image")

    def _export_graph(self, graph: DocumentWidget, kind: str) -> None:
        name = f"{Path(self._file_name()).stem}-{kind}.png"
        name, _ = QFileDialog.getSaveFileName(
            self,
            tr(f"Export the {graph.NAME}"),
            str(self.path.with_name(name) if self.path else self._folder() / name),
            ";;".join(tr(_GRAPH_FILES[ending]) for ending in graph.FORMATS),
        )
        if not name:
            return
        path = Path(name)
        try:
            graph.write(path)
        except (OSError, ValueError) as error:
            text = f"{path.name}\n\n{tr(str(error))}"
            QMessageBox.warning(self, tr(f"The {graph.NAME} was not saved"), text)
            return
        self._tell(f"Saved {path}")

    def _paper(self) -> DiagramPaper | None:
        """The diagram for a document, with the results that are shown."""
        if not self.diagram.components and not self._drawn():
            self._tell("The diagram is empty")
            return None
        return DiagramPaper(self.diagram, self.view.scene().shown, self.display)

    def _copy_diagram(self) -> None:
        if paper := self._paper():
            self._copy_graph(paper)

    def _export_diagram(self) -> None:
        if paper := self._paper():
            self._export_graph(paper, tr("diagram"))

    def _export_data(self, kind: str) -> None:
        """Elplek's files for ATP and EMTP, and those of a dynamic fault with its times."""
        fault = None if self.result is None else self.result.fault
        if kind in ("currents", "impedances"):
            if fault is None:
                self._tell("Calculate a dynamic fault first: F3, and then F5 to F8")
                return
            wanted = CURRENT_TRANSFORMERS if kind == "currents" else DISTANCE
            if not any(c.kind in wanted for c in self.diagram.components):
                self._tell("The diagram has no current transformer" if kind == "currents"
                           else "The diagram has no distance relay")  # fmt: skip
                return
        name, files = _DATA_FILES[kind]
        name = Path(self._file_name()).stem + name
        folder = self.path.parent if self.path else self._folder()
        name, _ = QFileDialog.getSaveFileName(
            self, tr("Export data"), str(folder / name), tr(files)
        )
        if not name:
            return
        path, scenario = Path(name), self.scenario.currentData()
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        problem = ""
        try:
            if kind == "atp":
                write_atp(self.diagram, path, scenario=scenario)
            elif kind == "emtp":
                write_emtp(self.diagram, path, scenario=scenario)
            elif kind == "currents":
                write_currents_with_time(fault, path)
            else:
                write_impedances_with_time(fault, path)
        except (ArithmeticError, LookupError, OSError, RuntimeError, ValueError) as error:
            problem = str(error)
        finally:
            QGuiApplication.restoreOverrideCursor()
        if problem:
            QMessageBox.warning(self, tr("The file was not written"),
                                f"{path.name}\n\n{tr(problem)}")  # fmt: skip
            return
        self._tell(f"Saved {path}")

    def _print(self) -> None:
        """Show the sheet as it will be, with the button that prints it."""
        if (paper := self._paper()) is None:
            return
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setDocName(self._file_name())
        if paper.width() > paper.height():
            printer.setPageOrientation(QPageLayout.Orientation.Landscape)
        result = f" · {tr(self.result.title)}{self._moment()}" if self.result is not None else ""
        title = self.diagram.title
        title = f"{title if len(title) <= 60 else title[:59] + '…'} · " if title else ""
        note = f"{title}{self._file_name()}{result} · {datetime.now():%Y-%m-%d %H:%M} · pyplek"
        dialog = QPrintPreviewDialog(printer, self)
        dialog.setWindowTitle(tr("Print the diagram"))
        dialog.resize(1000, 750)
        dialog.paintRequested.connect(lambda device: paper.print_on(device, note))
        dialog.exec()
        dialog.deleteLater()

    def _show_report(self) -> None:
        """Elplek's reports of the results that are shown and of the parameters."""
        if not self.diagram.components:
            self._tell("The diagram is empty")
            return
        path = self.path or self._folder() / self._file_name()
        dialog = ReportDialog(self.diagram, self.result, self.study,
                              max(self.time.currentIndex(), 0), path, self)  # fmt: skip
        dialog.exec()
        dialog.deleteLater()

    def _table_text(self, separator: str, decimal: str, rows: Sequence[int]) -> str:
        columns = range(self.table.columnCount())
        return sheet.text(
            [self.table.horizontalHeaderItem(column).text() for column in columns],
            [[self.table.item(row, column).text() for column in columns] for row in rows],
            separator, decimal,
        )  # fmt: skip

    def _copy_shown(self) -> None:
        """The button above the results and the matrices."""
        if self.bottom.currentWidget() is not self.matrices:
            self._copy_table()
            return
        text = self.matrices.spreadsheet("\t", QLocale.system().decimalPoint())
        if text:
            QGuiApplication.clipboard().setText(text)
            self._tell("The matrix was copied")

    def _save_shown(self) -> None:
        if self.bottom.currentWidget() is not self.matrices:
            self._save_table()
            return
        decimal = QLocale.system().decimalPoint()
        text = self.matrices.spreadsheet(";" if decimal == "," else ",", decimal)
        if text:
            self._write_table(self.matrices.matrix.currentData(), text)

    def _copy_table(self, only_selected: bool = False) -> None:
        """Copy it as spreadsheets take it: each value is a number in its own cell."""
        rows = range(self.table.rowCount())
        if only_selected:
            chosen = self.table.selectionModel().selectedRows()
            rows = sorted(index.row() for index in chosen)
        if not rows:
            self._tell("No line of the table is selected")
            return
        text = self._table_text("\t", QLocale.system().decimalPoint(), rows)
        QGuiApplication.clipboard().setText(text)
        self._tell(f"{len(rows)} lines of the table were copied")

    def _save_table(self) -> None:
        decimal = QLocale.system().decimalPoint()
        text = self._table_text(";" if decimal == "," else ",", decimal,
                                range(self.table.rowCount()))  # fmt: skip
        self._write_table("results", text)

    def _write_table(self, what: str, text: str) -> None:
        name = f"{Path(self._file_name()).stem}-{what}.csv"
        folder = self.path.parent if self.path else self._folder()
        name, _ = QFileDialog.getSaveFileName(
            self, tr("Save the table"), str(folder / name), tr("Table (*.csv)")
        )
        if not name:
            return
        try:
            Path(name).write_bytes(text.encode("utf-8-sig"))  # the mark is for Excel
        except OSError as error:
            QMessageBox.warning(self, tr("The table was not saved"), f"{name}\n\n{error}")
            return
        self._tell(f"Saved {name}")

    # -- the studies

    def run_fault(self, fault: str = "3ph") -> None:
        method = self.method_actions.checkedAction().data()
        triple = not self.single_negative.isChecked()
        study = Study(method, fault, self.place.currentData(), three_times_negative=triple,
                      scenario=self.scenario.currentData(),
                      impedance_correction=self.impedance_correction.isChecked())  # fmt: skip
        self._run_at_place(study)

    def run_sequence_impedances(self) -> None:
        """Elplek's button "Z012"."""
        self._run_at_place(Study("z012", fault_at=self.place.currentData(),
                                 scenario=self.scenario.currentData()))  # fmt: skip

    def _run_at_place(self, study: Study) -> None:
        if self.place.count() == 0:
            text = "The diagram has no short circuit in use and no bus with a label."
            self._show_error(text, study)
        elif self.place.currentIndex() < 0:
            self._show_error("Choose the place of the fault in the Study panel.", study)
        else:
            self._run(study)

    def run_load_flow(self) -> None:
        self._run(Study("load-flow", tap_changers=self.tap_changers.isChecked(),
                        scenario=self.scenario.currentData(),
                        output_voltages=self.output_voltages.isChecked()))  # fmt: skip

    def run_initial_state(self) -> None:
        """Elplek's button "Yv=i"."""
        self._run(Study("initial-state", scenario=self.scenario.currentData()))

    def run_open_line(self, phases: int) -> None:
        self._run(Study("open-line", scenario=self.scenario.currentData(), open_phases=phases))

    def _run_again(self, study: Study) -> None:
        """This study with what is chosen in the panel now."""
        if study.is_fault:
            self.run_fault(study.fault)
        elif study.method == "z012":
            self.run_sequence_impedances()
        elif study.method == "initial-state":
            self.run_initial_state()
        elif study.method == "open-line":
            self.run_open_line(study.open_phases)
        elif study.method == "coordination":
            self.run_coordination(study.coordination.more_impedance)
        else:
            self.run_load_flow()

    def _recalculate_fault(self) -> None:
        """After another method or place, when a fault or the impedances there are shown."""
        if self.study is not None and self.study.has_place:
            self._run_again(self.study)

    def _change_correction(self) -> None:
        if self.study is not None and self.study.method == "iec":
            self._run_again(self.study)

    def _recalculate_load_flow(self) -> None:
        if self.study is not None and self.study.method == "load-flow":
            self.run_load_flow()

    def _run(self, study: Study) -> None:
        if self.diagram is None:
            return
        self._reset()
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = run_study(self.diagram, study)
        except (ArithmeticError, LookupError, ValueError, RuntimeError) as error:
            # the port refuses what Elplek does not calculate either, or what is not ported
            self._show_error(str(error), study)
            return
        finally:
            QGuiApplication.restoreOverrideCursor()
        self._show_result(result, study)

    def _show_result(self, result: StudyResult, study: Study) -> None:
        self.result, self.study = result, study
        if study.method == "coordination":
            self.coordination.show_result(result)
        for action in self.fault_actions:
            action.setChecked(study.is_fault and action.data() == study.fault)
        self.flow_action.setChecked(study.method == "load-flow")
        self._write_messages(result.messages)
        self.view.mark(result.apart, error=False)
        self.bottom.setTabText(1, tr(f"Messages ({len(result.messages)})" if result.messages
                                  else "Messages"))  # fmt: skip
        self.time.blockSignals(True)
        self.time.addItems([f"{f.time:g} s" for f in result.frames if f.time is not None])
        self.time.blockSignals(False)
        self.form.setRowVisible(self.time, self.time.count() > 0)
        self.bottom.setCurrentIndex(0)
        if not self.bottom_dock.closed_by_user:
            self._show_output()
        self._show_frame()
        self._show_curves()

    def _show_frame(self) -> None:
        if self.result is None:
            return
        frame = self.result.frames[max(self.time.currentIndex(), 0)]
        self._show_notes()
        self.table.blockSignals(True)
        rows = frame.rows
        kinds = [self.diagram.components[place].kind for place in frame.places]
        if kinds:
            rows = tuple(
                (tr(row[0]) if row[0] == NO_LABEL or kind != "bus" else row[0], *row[1:])
                for row, kind in zip(rows, kinds)
            )
        elif rows and rows[0][0] == "Fault":  # the first line is that of the fault
            rows = ((tr(rows[0][0]), *rows[0][1:]), *rows[1:])
        _fill(self.table, frame.columns, rows)
        self.table.blockSignals(False)
        self._show_table_buttons()
        apart = self.result.apart
        warning = f" · {problems.no_source(self.diagram, apart)}" if apart else ""
        self.statusBar().showMessage(tr(self.result.title) + self._moment() + warning)
        self._show_phasors()
        self._show_distances()

    def _moment(self) -> str:
        """The time of the results that are shown, if they have one."""
        time = self.result.frames[max(self.time.currentIndex(), 0)].time
        return "" if time is None else f", t = {time:g} s"

    def _write_messages(self, lines: Sequence[str]) -> None:
        """Write messages, in which the labels of components are links to them."""
        self._messages = tuple(lines)
        color, paragraphs = tone("#1D4ED8").name(), []
        for line in map(tr, lines):
            text, at = "", 0
            for name in problems.named(self.diagram, line):
                label = escape(line[name.start : name.end])
                text += escape(line[at : name.start])
                text += f"<a href='{name.place}' style='color: {color}'>{label}</a>"
                at = name.end
            paragraphs.append(f"<div>{text}{escape(line[at:])}</div>")
        self.messages.setHtml("".join(paragraphs))

    def _go_to(self, link: QUrl) -> None:
        place = int(link.toString())
        if place < len(self.diagram.components):
            self.view.show_place(place)

    def _show_error(self, text: str, study: Study) -> None:
        """A study that was refused is tried again after the next change."""
        self._reset()
        self.study, self._error = study, text
        self._show_output()
        problem = problems.explain(self.diagram, text, study.scenario)
        if study.method == "coordination":
            self.coordination.show_result(None, problem.lines[0])
        self._write_messages(problem.lines)
        self.view.mark(problem.places)
        self.bottom.setCurrentIndex(1)
        self.statusBar().showMessage(tr(f"Not calculated: {problem.lines[0]}"))

    def clear_results(self) -> None:
        self._reset()
        if self.bottom.currentWidget() not in (self.terminal, self.matrices):
            self.bottom_dock.hide()

    def show_matrices(self) -> None:
        """Ybus and Zbus, which Elplek calculates with and does not show."""
        self.bottom.setCurrentWidget(self.matrices)
        if self.bottom_dock.isHidden():
            self.bottom_dock.show()
            self.resizeDocks([self.bottom_dock], [260], Qt.Orientation.Vertical)

    def _toggle_terminal(self) -> None:
        if self.terminal.isVisible():
            self.bottom_dock.hide()
            self.view.setFocus()
            return
        self.bottom.setCurrentWidget(self.terminal)
        if self.bottom_dock.isHidden():
            self.bottom_dock.show()
            self.resizeDocks([self.bottom_dock], [260], Qt.Orientation.Vertical)
        self.terminal.line.setFocus()

    def _show_terminal_action(self, *_) -> None:
        shown = not self.bottom_dock.isHidden()
        self.terminal_action.setChecked(shown and self.bottom.currentWidget() is self.terminal)

    def _show_study(self, study: Study) -> None:
        """What the terminal has calculated, as if it had been chosen in the window."""
        if self.diagram is not self._calculated:
            self.terminal.add("The diagram in the window has changed since then: no results there.")
            return
        self._choose_scenario(study.scenario)
        self._show_missing()
        self._show_selection()
        if study.method == "load-flow":
            self.tap_changers.setChecked(study.tap_changers)
            self.output_voltages.setChecked(study.output_voltages)
        elif study.is_fault:
            for action in self.method_actions.actions():
                action.setChecked(action.data() == study.method)
        if study.has_place:
            self._choose_place(0, study.fault_at)
        if study.method == "coordination":
            self.show_coordination()
            self.coordination.choose(study)
            self.run_coordination(study.coordination.more_impedance)
        else:
            self._run_again(study)
        self._back_to_terminal()

    def _back_to_terminal(self) -> None:
        typing = self.terminal.isAncestorOf(self.focusWidget())
        self.bottom.setCurrentWidget(self.terminal)
        if typing:
            self.terminal.line.setFocus()

    def _show_calculation(self, options: Namespace) -> None:
        """A calculator of the terminal, in the panel with the same values."""
        given = vars(options)
        of_diagram = options.command in ("impedance-sum", "k0")
        if of_diagram and self.diagram is not self._calculated:
            self.terminal.add("The diagram in the window has changed since then: no results there.")
            return
        if options.command == "k0":
            self.calculators.take_line(options.line)
        elif options.command == "impedance-sum":
            chosen = chosen_of(self.diagram, given)
            if chosen is None:
                self.terminal.add("The calculators cannot show this one.")
                return
            self.calculators.show_sum(chosen)
        elif options.command == "capacitor":
            self.calculators.show_bank(given)
        else:
            self.calculators.show_percents(
                options.base_kv, options.base_mva, options.first, options.second
            )
        self.show_calculator({"k0": K0, "impedance-sum": SUM, "capacitor": CAPACITORS,
                              "per-unit": PER_UNIT}[options.command])  # fmt: skip
        self._back_to_terminal()

    def _set_values(self, texts: list[str]) -> None:
        """Changes that were written in the terminal: all of them, or none if one is wrong."""
        if self.diagram is None:
            self.terminal.add("Open a diagram first.")
            return
        self._finish_typing()
        before = new = self.diagram
        try:
            for text in texts:
                new = set_value(new, text)
            check_change(before, new)
        except (ValueError, NotImplementedError) as error:
            self.terminal.add(str(error))
            return
        places = []
        for text in texts:
            place, name, old = value_of(before, text)
            places.append(place)
            self.terminal.add(f"{name} = {value_of(new, text)[2]} (it was {old})")
        self._change("values from the terminal", lambda _: new, selected=sorted(set(places)))
        self._back_to_terminal()

    def _diagram_file(self) -> tuple[Path | None, Path]:
        """A file with the diagram as it is now, and the folder where commands run."""
        # the whole name, because the command does not run where the window was started
        path = self.path.resolve() if self.path is not None else None
        folder = path.parent if path is not None else Path.home()
        if self.diagram is None:
            return None, folder
        self._finish_typing()
        self._calculated = self.diagram
        if path is not None and self.changes.isClean():
            return path, folder
        name = path.name if path is not None else "untitled.sld"
        copy = Path(self._copies.filePath(name))
        save_diagram(self.diagram, copy)
        return copy, folder

    def _output_toggled(self, shown: bool) -> None:
        self.bottom_dock.closed_by_user = not shown

    def _show_output(self) -> None:
        if self.bottom_dock.isHidden():
            self.bottom_dock.show()
            self.resizeDocks([self.bottom_dock], [170], Qt.Orientation.Vertical)

    def _reset(self) -> None:
        self.result = None
        self.study = None
        self.coordination.show_result(None)
        for action in (self.flow_action, *self.fault_actions):
            action.setChecked(False)
        self.view.scene().show_notes({})
        self.table.setRowCount(0)
        self._show_table_buttons()
        self.messages.clear()
        self._messages, self._error = (), ""
        self.view.mark()
        self.bottom.setTabText(1, tr("Messages"))
        self.time.blockSignals(True)
        self.time.clear()
        self.time.blockSignals(False)
        self.form.setRowVisible(self.time, False)
        self._show_curves()
        self._show_phasors()

    def _select_from_table(self) -> None:
        """Show in the diagram the component of the selected result."""
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        if self.result is not None and (
            places := self.result.frames[max(self.time.currentIndex(), 0)].places
        ):
            self._select_result(self.view.scene().items_by_index[places[rows[0].row()]])
            return
        # a component with several terminals has a line for each, such as "T1 (2)"
        label = self.table.item(rows[0].row(), 0).text()
        name = label.rpartition(" (")[0] or label
        fault = self.result.place if self.result is not None and label == tr("Fault") else None
        for item in self.view.scene().items_by_index:
            if item.index == fault or fault is None and item.component.label in (label, name):
                self._select_result(item)
                return

    def _select_result(self, item: ComponentItem) -> None:
        scene = self.view.scene()
        scene.blockSignals(True)
        scene.clearSelection()
        item.setSelected(True)
        scene.blockSignals(False)
        self._show_component(item.index)
        self._show_selected_curves()
        self._show_phasors()
        self.view.ensureVisible(item)
        self.view.viewport().update()


def _check(box: QCheckBox, states: Sequence[bool]) -> None:
    """Check a box, or fill it if only some of several components are so."""
    mixed = len(set(states)) > 1
    box.setTristate(mixed)
    box.setCheckState(Qt.CheckState.PartiallyChecked if mixed
                      else Qt.CheckState.Checked if any(states) else Qt.CheckState.Unchecked)


def _is_labelled(kind: str) -> bool:
    return any(shape.kind == kind and shape.has_label for shape in SLD_SYMBOLS.values())


def _same_network(before: SldDiagram | None, after: SldDiagram) -> bool:
    """Whether only free drawings and notes are different."""
    if before is None or before.components is not after.components:
        return False
    lines = [
        [line for line in diagram.other_lines if not line.startswith(FLAG)]
        for diagram in (before, after)
    ]
    return lines[0] == lines[1] and before == replace(
        after, other_lines=before.other_lines, notes=before.notes
    )


def preferences() -> QSettings:
    """What is kept from one time to the next."""
    return QSettings("pyplek", "pyplek")


def recent() -> list[str]:
    """The files of the last diagrams, the newest first."""
    names = preferences().value("recent") or []
    return [names] if isinstance(names, str) else list(names)  # a list of one comes as a text


def program_icon() -> QIcon:
    """The icon in the sizes that systems ask for, the small ones with fewer lines."""
    icon = QIcon()
    for name, sizes in (("icon-small", (16, 20, 24)), ("icon", (32, 40, 48, 64, 128, 256))):
        drawing = QSvgRenderer(str(Path(__file__).with_name(f"{name}.svg")))
        for size in sizes:
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            drawing.render(painter)
            painter.end()
            icon.addPixmap(pixmap)
    return icon


def _own_taskbar_button() -> None:
    """Without this Windows shows the icon of Python, which runs the program."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("pyplek.gui")


def make_application(arguments: list[str]) -> QApplication:
    application = QApplication.instance() or QApplication(["pyplek", *arguments])
    application.setApplicationName("pyplek")
    application.setStyle("Fusion")
    application.setWindowIcon(program_icon())
    # until a window has a theme, whose colors must go with those that Qt itself uses
    application.styleHints().setColorScheme(Qt.ColorScheme.Light)
    return application


def _take_language(application: QApplication) -> None:
    """Use the chosen language, also for the buttons and dialogs that Qt itself has."""
    use(chosen(preferences().value("language"), QLocale.system().uiLanguages()))
    if current_language() == "pt":
        translator = QTranslator(application)
        folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if translator.load("qtbase_pt_BR", folder):
            application.installTranslator(translator)


def run(arguments: list[str]) -> int:
    """Start the interface, with the diagrams that the arguments name.

    If its window is open already, they are opened there; ``--new-window`` opens another one.
    """
    files = [name for name in arguments if name != NEW_WINDOW]
    _own_taskbar_button()
    application = make_application(files)
    first = None
    if len(files) == len(arguments):
        try:
            first = first_window(files)
        except (OSError, TimeoutError):
            pass  # better another window than none
        else:
            if first is None:
                return 0
    _take_language(application)
    window = MainWindow()
    kept = preferences().value("theme")
    window.set_theme(kept if kept in theme.THEMES else "system")
    window.take_place()
    window.show()
    if first is not None:
        first.asked.connect(window.take_files)
        application.aboutToQuit.connect(first.close)
    window.recover()
    for name in files:
        window.open_file(name)
    return application.exec()
