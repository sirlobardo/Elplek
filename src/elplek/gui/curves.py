"""The graph of the time-current characteristics of the relays, on logarithmic axes.

Each relay has a color, which it keeps while it is shown. The line is solid for the phase,
dashed for the earth and dotted for the negative sequence current. After a fault a thin line
is the current of the relay as time goes on, and a dot is where the relay acts.

To compare relays at different voltages their currents are referred to one of them.

The equipment has curves too: what a transformer or a cable withstands, in dashes and dots, and
how a motor starts, with two dots.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from math import ceil, floor, log10
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFontMetricsF, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..relay_curves import MAX_TIME
from ..sld import SldDiagram
from ..sld_equipment_curves import SldEquipmentCurve, sld_equipment_curves
from ..sld_relay_characteristics import SldRelayCharacteristic, sld_relay_characteristics
from ..sld_relays import relays_at_transformers
from ..sld_saved_graphs import COORDINATION, SavedGraph, saved_graphs
from .curves_page import curves_page
from .document import DocumentWidget
from .language import tr
from .saved_graphs import SavedGraphsButton
from .study import RelayTrace, quantity
from .theme import tone

# an order in which neighbors differ also for those who do not see all colors
COLORS = ("#257DE0", "#F47230", "#00B894", "#F2A600", "#EE7FAC", "#008A17", "#6A4CE2", "#EC4647")
_OTHERS = "#7C8796"  # when there are more relays than colors
_INK, _QUIET, _GRID, _MINOR = "#191919", "#666666", "#D5DAE1", "#EEF0F4"
_STYLES = {
    "G": Qt.PenStyle.DashLine,
    "Q": Qt.PenStyle.DotLine,
    "withstand": Qt.PenStyle.DashDotLine,
    "start": Qt.PenStyle.DashDotDotLine,
}
# the same on a page
_DASHES = {"G": "8 4", "Q": "2 4", "withstand": "8 4 2 4", "start": "8 4 2 4 2 4"}
_SHORTEST, _LONGEST = 0.01, 1000.0  # s, the usual ends of the time axis
_LEFT, _TOP, _RIGHT, _BOTTOM = 52, 14, 16, 44


Curve = SldRelayCharacteristic | SldEquipmentCurve


def _labels(curve: Curve) -> tuple[str, ...]:
    """Those of the relays and their current transformer, or of the equipment."""
    if isinstance(curve, SldEquipmentCurve):
        return (curve.component,)
    return (*curve.relays, curve.current_transformer)


def _kind(curve: Curve) -> str:
    """What the style of its line shows."""
    return curve.kind if isinstance(curve, SldEquipmentCurve) else curve.quantity or ""


def _color_key(curve: Curve) -> tuple:
    """The curves of one relay or component have one color."""
    if isinstance(curve, SldEquipmentCurve):
        return (curve.place,)
    return (curve.current_transformer, *curve.relays)


def curve_name(curve: SldRelayCharacteristic, two_units: bool) -> str:
    """The relays of a curve and, for a combined one, its module: "q1 P" or "rc1 G2"."""
    unit = str(curve.unit) if two_units else ""
    module = f" {curve.quantity}{unit}" if curve.quantity else ""
    return " + ".join(curve.relays) + module


@dataclass(frozen=True)
class ShownCurve:
    name: str
    curve: Curve
    color: str
    trace: RelayTrace | None = None

    def pen(self, width: float = 2.0) -> QPen:
        style = _STYLES.get(_kind(self.curve), Qt.PenStyle.SolidLine)
        pen = QPen(tone(self.color), width, style)
        if width != 2.0 and style != Qt.PenStyle.SolidLine:  # the dashes stay as long as others
            pen.setDashPattern([length * 2.0 / width for length in pen.dashPattern()])
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        return pen

    def frequent(self) -> tuple[tuple[float, float], ...]:
        """The second line of a transformer, for frequent faults."""
        return self.curve.frequent if isinstance(self.curve, SldEquipmentCurve) else ()


def _decades(least: float, largest: float) -> tuple[int, int]:
    """The powers of ten around two values, at least two decades."""
    first, last = floor(log10(least) + 1e-9), ceil(log10(largest) - 1e-9)
    return (first, last) if last - first >= 2 else (last - 2, last)


def _inside(points: Sequence[QPointF], area: QRectF) -> list[list[QPointF]]:
    """The parts of a line within a rectangle. Not every file format can clip a drawing."""
    parts: list[list[QPointF]] = []
    for start, end in zip(points, points[1:]):
        dx, dy = end.x() - start.x(), end.y() - start.y()
        first, last = 0.0, 1.0
        for step, room in (
            (-dx, start.x() - area.left()), (dx, area.right() - start.x()),
            (-dy, start.y() - area.top()), (dy, area.bottom() - start.y()),
        ):  # fmt: skip
            if step < 0:
                first = max(first, room / step)
            elif step > 0:
                last = min(last, room / step)
            elif room < 0:
                last = -1.0
        if first > last:
            continue
        begin = QPointF(start.x() + first * dx, start.y() + first * dy)
        if not parts or first > 0 or parts[-1][-1] != start:
            parts.append([begin])
        parts[-1].append(
            end if last == 1 else QPointF(start.x() + last * dx, start.y() + last * dy)
        )
    return parts


class CurveChart(DocumentWidget):
    """Draws the curves. The pointer reads their times at a current."""

    TITLE = "Relay curves"
    FORMATS = (*DocumentWidget.FORMATS, ".html")

    def __init__(self) -> None:
        super().__init__()
        self.curves: tuple[ShownCurve, ...] = ()
        self.message = ""
        self.at_voltage = ""  # what is said about the voltage of the currents
        self.pointer: QPointF | None = None
        self.legend = False  # beside the graph, where there is no list
        self.currents, self.times = (1, 4), (-2, 3)  # powers of ten at the ends of the axes
        self.setMouseTracking(True)
        self.setMinimumSize(260, 220)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(460, 480)

    def show_curves(
        self, curves: Sequence[ShownCurve], message: str = "", at_voltage: str = ""
    ) -> None:
        self.curves, self.message, self.at_voltage = tuple(curves), message, at_voltage
        if curves:
            self._scale()
        self.update()

    def _scale(self) -> None:
        """Axes with what matters of the curves: up to 20 times where one begins, its definite
        times and the currents of the fault."""
        currents, times = [], [_SHORTEST]
        for shown in self.curves:
            points = shown.curve.points
            currents += [points[0][0], min(20 * points[0][0], points[-1][0])]
            for (_, before), (current, time), (_, after) in zip(points, points[1:], points[2:]):
                if before != time == after:  # a horizontal line begins
                    currents.append(current)
            times += [max(time, 1e-3) for _, time in points]
        least = min(currents)
        for shown in self.curves:
            # a current that is far too small for the relays would only stretch the axis
            if shown.trace is not None and shown.trace.points[0][0] > 0.1 * least:
                currents.append(shown.trace.points[0][0])
        self.currents = _decades(min(currents), 1.05 * max(currents))
        self.times = (_decades(min(times), _LONGEST)[0], round(log10(_LONGEST)))

    # -- the places on the graph

    def area(self) -> QRectF:
        right = _RIGHT + (self._legend_columns()[1] if self.legend else 0)
        return QRectF(
            _LEFT, _TOP, max(self.width() - _LEFT - right, 1),
            max(self.height() - _TOP - _BOTTOM, 1),
        )  # fmt: skip

    def place(self, current: float, time: float) -> QPointF:
        area = self.area()
        (i1, i2), (t1, t2) = self.currents, self.times
        x = (log10(max(current, 1e-9)) - i1) / (i2 - i1)
        y = (log10(max(time, 1e-9)) - t1) / (t2 - t1)
        return QPointF(area.left() + x * area.width(), area.bottom() - y * area.height())

    def current_at(self, x: float) -> float:
        area, (first, last) = self.area(), self.currents
        return 10 ** (first + (x - area.left()) / area.width() * (last - first))

    def readings(self) -> tuple[float, list[tuple[ShownCurve, float]]] | None:
        """The current at the pointer and the times of the curves there, the shortest first."""
        if self.pointer is None or not self.curves or not self.area().contains(self.pointer):
            return None
        current = self.current_at(self.pointer.x())
        found = [(shown, shown.curve.time(current)) for shown in self.curves]
        times = [(shown, time) for shown, time in found if time is not None]
        return current, sorted(times, key=lambda entry: entry[1])

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self.pointer = event.position()
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.pointer = None
        self.update()

    # -- drawing

    def draw(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), tone("white"))
        if not self.curves:
            painter.setPen(tone(_QUIET))
            painter.setFont(self._font(13))
            flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
            painter.drawText(self.rect().adjusted(24, 24, -24, -24), int(flags), self.message)
            return
        self._draw_axes(painter)
        area = self.area()
        for shown in self.curves:
            if shown.trace is not None:
                color = tone(shown.color)
                color.setAlpha(130)
                painter.setPen(QPen(color, 1.0))
                trace = [(i, t) for i, t in shown.trace.points if i > 0]
                if len(trace) == 1:  # one current for all the time
                    trace = [(trace[0][0], 1e-9), (trace[0][0], 1e9)]
                self._draw_line(painter, trace, area)
        for shown, width in zip(self.curves, self._widths()):
            painter.setPen(shown.pen(width))
            self._draw_line(painter, shown.curve.points, area)
            if shown.frequent():
                painter.setPen(shown.pen(1.2))
                self._draw_line(painter, shown.frequent(), area)
        self._draw_names(painter)
        self._draw_actions(painter)
        self._draw_readings(painter)
        if self.legend:
            self._draw_legend(painter)

    def _widths(self) -> list[float]:
        """Those of the lines. One that others lie on is wider, so that its color is beside them."""
        first, last = self.currents
        currents = [10 ** (first + (last - first) * step / 40) for step in range(1, 40)]
        times = [[shown.curve.time(current) for current in currents] for shown in self.curves]

        def lies_on(one: int, other: int) -> bool:
            if self.curves[one].color == self.curves[other].color:
                return False
            both = [(a, b) for a, b in zip(times[one], times[other]) if a and b]
            same = sum(abs(log10(a / b)) < 0.01 for a, b in both)
            return same > max(2, len(both) // 4)

        count = len(self.curves)
        above = [
            {self.curves[j].color for j in range(i + 1, count) if lies_on(j, i)}
            for i in range(count)
        ]
        return [2.0 + 3.0 * len(colors) for colors in above]

    def _draw_line(
        self, painter: QPainter, points: Sequence[tuple[float, float]], area: QRectF
    ) -> None:
        for part in _inside([self.place(i, t) for i, t in points], area):
            painter.drawPolyline(QPolygonF(part))

    def _legend_columns(self) -> tuple[int, float, float]:
        """How many names there are in a column, and the widths of all and of one."""
        rows = max(int((self.height() - _TOP - _BOTTOM) // 17), 1)
        metrics = QFontMetricsF(self._font())
        width = max((metrics.horizontalAdvance(s.name) for s in self.curves), default=0) + 44
        return rows, width * ceil(len(self.curves) / rows), width

    def _draw_legend(self, painter: QPainter) -> None:
        rows, _, width = self._legend_columns()
        left = self.area().right() + _RIGHT
        painter.setFont(self._font())
        for number, shown in enumerate(self.curves):
            column, row = divmod(number, rows)
            x, y = left + column * width, _TOP + 17 * row
            painter.setPen(shown.pen())
            painter.drawLine(QPointF(x, y + 8.5), QPointF(x + 22, y + 8.5))
            painter.setPen(tone(_INK))
            box = QRectF(x + 28, y, width - 28, 17)
            left_middle = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            painter.drawText(box, left_middle, shown.name)

    # -- the graph for a document

    def for_document(self) -> CurveChart:
        """The same graph in a fixed size, with a legend and without the pointer."""
        chart = CurveChart()
        chart.setFont(self.font())
        chart.legend = True
        chart.show_curves(self.curves, self.message, self.at_voltage)
        chart.resize(640, 560)
        chart.resize(ceil(640 + chart._legend_columns()[1]), 560)
        return chart

    def page(self, title: str) -> str:
        """A web page with the graph, where the pointer reads the times as it does here."""
        curves = []
        for shown, width in zip(self.curves, self._widths()):
            trace = shown.trace
            passed = [(i, t) for i, t in trace.points if i > 0] if trace is not None else []
            if len(passed) == 1:  # one current for all the time
                passed = [(passed[0][0], 1e-9), (passed[0][0], 1e9)]
            acts = trace is not None and trace.time is not None
            curves.append({
                "name": shown.name,
                "color": shown.color,
                "width": width,
                "dashes": _DASHES.get(_kind(shown.curve), "none"),
                "points": shown.curve.points,
                "frequent": shown.frequent(),
                "trace": passed,
                "acts": (trace.current, trace.time) if acts else None,
            })  # fmt: skip
        return curves_page(title, {
            "currents": self.currents,
            "times": self.times,
            "longest": MAX_TIME,
            "across": tr("Primary current (A)") + self.at_voltage,
            "down": tr("Time (s)"),
            "curves": curves,
        })  # fmt: skip

    def _write(self, path: Path, kind: str) -> None:
        """Also as a web page where the pointer reads the times."""
        if kind == ".html":
            path.write_text(self.page(path.stem), encoding="utf-8")
        else:
            super()._write(path, kind)

    def _draw_axes(self, painter: QPainter) -> None:
        area = self.area()
        (i1, i2), (t1, t2) = self.currents, self.times
        for minor in (True, False):
            painter.setPen(QPen(tone(_MINOR if minor else _GRID), 1))
            for power in range(i1, i2 + 1):
                for digit in range(2, 10) if minor else (1,):
                    x = self.place(digit * 10.0**power, 1).x()
                    if x <= area.right() + 0.5:
                        painter.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
            for power in range(t1, t2 + 1):
                for digit in range(2, 10) if minor else (1,):
                    y = self.place(1, digit * 10.0**power).y()
                    if y >= area.top() - 0.5:
                        painter.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
        painter.setPen(tone(_QUIET))
        painter.setFont(self._font())
        for power in range(i1, i2 + 1):
            x = self.place(10.0**power, 1).x()
            text = f"{10.0**power:g}"
            for factor, prefix in ((6, "M"), (3, "k")):
                if power >= factor:
                    text = f"{10.0 ** (power - factor):g}{prefix}"
                    break
            box = QRectF(x - 30, area.bottom() + 4, 60, 16)
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        for power in range(t1, t2 + 1):
            y = self.place(1, 10.0**power).y()
            box = QRectF(18, y - 8, _LEFT - 24, 16)
            right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            painter.drawText(box, right, f"{10.0**power:g}")
        box = QRectF(area.left(), area.bottom() + 22, area.width(), 18)
        across = tr("Primary current (A)") + self.at_voltage
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, across)
        painter.save()
        painter.translate(10, area.center().y())
        painter.rotate(-90)
        painter.drawText(QRectF(-60, -8, 120, 16), Qt.AlignmentFlag.AlignCenter, tr("Time (s)"))
        painter.restore()

    def _draw_names(self, painter: QPainter) -> None:
        """The names of up to four curves at their right ends, if these are well apart.

        Otherwise they would hide where the curves meet. The list or the legend has them all.
        """
        if self.legend or len(self.curves) > 4:
            return
        area, font = self.area(), self._font()
        painter.setFont(font)
        ends = []
        for shown in self.curves:
            current = min(self.current_at(area.right()), shown.curve.points[-1][0])
            time = shown.curve.time(current * (1 - 1e-9))
            if time is not None:
                ends.append((self.place(current, time), shown.name))
        heights = sorted(end.y() for end, _ in ends)
        if any(after - before < 18 for before, after in zip(heights, heights[1:])):
            return
        for end, name in ends:
            width = QFontMetricsF(font).horizontalAdvance(name) + 6
            y = min(max(end.y() - 17, area.top()), area.bottom() - 15)
            box = QRectF(min(end.x(), area.right()) - width - 2, y, width, 15)
            painter.fillRect(box, tone("white", 215))
            painter.setPen(tone(_INK))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, name)

    def _draw_actions(self, painter: QPainter) -> None:
        """Where the relays act, with their times unless they are too many to be read."""
        many = sum(s.trace is not None and s.trace.time is not None for s in self.curves) > 8
        area, font = self.area(), self._font(11, True)
        painter.setFont(font)
        taken: list[QRectF] = []
        for shown in self.curves:
            trace = shown.trace
            if trace is None or trace.time is None:
                continue
            at = self.place(trace.current, trace.time)
            if not area.adjusted(-1, -1, 1, 1).contains(at):
                continue
            painter.setPen(QPen(tone("white"), 2))
            painter.setBrush(tone(shown.color))
            painter.drawEllipse(at, 5.5, 5.5)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if many:
                continue
            text = f"{trace.time:.3g} s"
            width = QFontMetricsF(font).horizontalAdvance(text) + 6
            box = QRectF(at.x() + 8, at.y() - 19, width, 15)
            if box.right() > area.right():
                box.moveRight(at.x() - 8)
            while any(box.intersects(other) for other in taken):
                box.translate(0, -16)
            taken.append(box)
            painter.fillRect(box, tone("white", 215))
            painter.setPen(tone(_INK))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_readings(self, painter: QPainter) -> None:
        found = self.readings()
        if found is None:
            return
        current, times = found
        area, x = self.area(), self.pointer.x()
        painter.setPen(QPen(tone(_QUIET), 1))
        painter.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
        for shown, time in times:
            at = self.place(current, time)
            if area.contains(at):
                painter.setPen(QPen(tone("white"), 1.5))
                painter.setBrush(tone(shown.color))
                painter.drawEllipse(at, 4, 4)
        lines = [(None, quantity(current, "A"), "", "")]
        room = max(int((area.height() - 30) // 17) - 2, 1)
        before = None
        for shown, time in times[:room]:  # with the time after the relay before it
            later = "" if before is None else f"+{time - before:.2f}"
            lines.append((shown, shown.name, f"{time:.3g} s", later))
            before = time
        if len(times) > room:
            lines.append((None, tr(f"and {len(times) - room} more"), "", ""))
        font = self._font()
        metrics = QFontMetricsF(font)
        first = max(metrics.horizontalAdvance(name) for _, name, _, _ in lines)
        second = max(metrics.horizontalAdvance(value) for _, _, value, _ in lines)
        third = max(metrics.horizontalAdvance(later) for _, _, _, later in lines)
        third += 12 if third else 0
        width = first + second + third + 48
        box = QRectF(x + 12, area.top() + 8, width, 17 * len(lines) + 10)
        if box.right() > area.right():
            box.moveRight(x - 12)
        painter.setPen(QPen(tone(_GRID), 1))
        painter.setBrush(tone("white", 240))
        painter.drawRoundedRect(box, 4, 4)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        middle = Qt.AlignmentFlag.AlignVCenter
        for number, (shown, name, value, later) in enumerate(lines):
            line = QRectF(box.left() + 8, box.top() + 5 + 17 * number, box.width() - 16, 17)
            painter.setFont(self._font(bold=shown is None))
            if shown is not None:
                painter.setPen(shown.pen())
                y = line.center().y()
                painter.drawLine(QPointF(line.left(), y), QPointF(line.left() + 16, y))
                line.setLeft(line.left() + 22)
            painter.setPen(tone(_INK))
            painter.drawText(line, middle | Qt.AlignmentFlag.AlignLeft, name)
            right = middle | Qt.AlignmentFlag.AlignRight
            painter.drawText(line.adjusted(0, 0, -third, 0), right, value)
            painter.setPen(tone(_QUIET))
            painter.drawText(line, right, later)


def _sample(shown: ShownCurve) -> QIcon:
    pixmap = QPixmap(66, 30)
    pixmap.setDevicePixelRatio(3)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setPen(shown.pen(2.4))
    painter.drawLine(QPointF(0, 5), QPointF(22, 5))
    painter.end()
    return QIcon(pixmap)


class CurvePanel(QWidget):
    """The graph and the list of the curves that can be shown on it."""

    HINT = (
        "Click a relay, a transformer or a motor in the diagram, or check curves in the list. "
        "Ctrl+click adds others."
    )
    changed = Signal()
    graph_saved = Signal(str, object, object)  # the name, the places of the relays, the old one

    def __init__(self) -> None:
        super().__init__()
        self.chart = CurveChart()
        self.list = QListWidget()
        self.list.setIconSize(QSize(22, 10))
        self.list.setFixedWidth(128)
        self.list.itemChanged.connect(self._checked)
        self.all_button = QToolButton(text=tr("All"))
        self.all_button.clicked.connect(lambda: self._check_all(True))
        self.none_button = QToolButton(text=tr("None"))
        self.none_button.clicked.connect(lambda: self._check_all(False))
        self.voltages = QComboBox()
        self.voltages.setToolTip(
            tr("The voltage that the currents are referred to, to compare relays at different ones")
        )
        self.voltages.activated.connect(self._voltage_chosen)
        self.voltages_label = QLabel(tr("Currents at"))
        buttons = QHBoxLayout()
        buttons.addWidget(self.all_button)
        buttons.addWidget(self.none_button)
        buttons.addStretch()
        beside = QVBoxLayout()
        beside.setSpacing(2)
        beside.addWidget(self.voltages_label)
        beside.addWidget(self.voltages)
        beside.addLayout(buttons)
        beside.addWidget(self.list)
        self.copy_button = QToolButton(text=tr("Copy"))
        self.copy_button.setToolTip(tr("Copy the graph as an image, for a document or a message"))
        self.export_button = QToolButton(text=tr("Export..."))
        self.export_button.setToolTip(
            tr("Save the graph as PNG, SVG or PDF, or as a web page that reads the times")
        )
        document = QHBoxLayout()
        document.addWidget(self.copy_button)
        document.addWidget(self.export_button)
        document.addStretch()
        beside.addLayout(document)
        self.saved_button = SavedGraphsButton()
        self.saved_button.chosen.connect(self._show_saved)
        self.saved_button.saved.connect(
            lambda name, old: self.graph_saved.emit(name, self.shown_relays(), old)
        )
        beside.addWidget(self.saved_button)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.chart, 1)
        layout.addLayout(beside)
        self._all: list[tuple[str, Curve]] = []  # those of the relays first
        self._diagram: SldDiagram | None = None
        self._traces: tuple[RelayTrace, ...] = ()
        self._visible: set[str] = set()  # the names of the curves that are shown
        self._slots: dict[tuple, int] = {}  # the relays shown and their colors
        self._message = self.HINT
        self._voltage: float | None = None  # that of the graph; None is each relay's own
        self._chosen = False  # in the box, so that it does not follow the relays
        self._new = True  # a diagram that was not shown yet

    def choice(self) -> tuple:
        """The curves and the voltage that are chosen, for `choose`."""
        return (
            set(self._visible), dict(self._slots), self._voltage, self._chosen, self._new
        )  # fmt: skip

    def choose(self, choice: tuple | None = None) -> None:
        """What was chosen for a diagram, before it is shown; nothing for a new one."""
        self._visible, self._slots, self._voltage, self._chosen, self._new = choice or (
            set(), {}, None, False, True
        )  # fmt: skip

    def show_diagram(self, diagram: SldDiagram | None, traces: Sequence[RelayTrace] = ()) -> None:
        """The curves of a diagram, and the currents of the fault if there are any."""
        self._all, self._traces, self._message = [], (), self.HINT
        self._diagram = diagram
        if diagram is not None:
            try:
                curves = sld_relay_characteristics(diagram)
            except (ArithmeticError, LookupError, ValueError) as error:
                self._message = str(error)
                curves = ()
            two = {(c.current_transformer, c.relays) for c in curves if c.unit == 2}
            self._all = [
                (curve_name(c, (c.current_transformer, c.relays) in two), c) for c in curves
            ]
            if len(traces) == len(curves):
                self._traces = tuple(traces)
            equipment = self._equipment(diagram)
            if diagram.components and not curves and self._message == self.HINT:
                self._message = "No overcurrent relay of the diagram is at a current transformer."
            self._all += equipment
            if self._new and diagram.components:  # those that Elplek has on its graph
                self._visible |= {name for name, curve in equipment if curve.chosen}
                self._new = False
        self._visible &= {name for name, curve in self._all if curve.points}
        self._update()

    @staticmethod
    def _equipment(diagram: SldDiagram) -> list[tuple[str, Curve]]:
        """The curves of the transformers, cables and motors, with their names."""
        try:
            curves = sld_equipment_curves(diagram)
        except (ArithmeticError, LookupError, TypeError, ValueError):
            return []  # the study tells what is wrong with the diagram
        return [
            (f"{curve.component} {curve.number}" if curve.number > 1 else curve.component, curve)
            for curve in curves
        ]

    def show_labels(self, labels: Collection[str]) -> bool:
        """Only the curves of these relays or current transformers, if they are any."""
        labels = {label for label in labels if label}
        chosen = [
            (name, curve) for name, curve in self._all
            if labels & {*_labels(curve)}
        ]  # fmt: skip
        if not chosen:
            return False
        self._visible = {name for name, curve in chosen if curve.points}
        relays = dict.fromkeys(_labels(curve)[0] for _, curve in chosen)
        self._message = f"No curve is set in {', '.join(relays)}."
        self._update()
        return True

    def shown_relays(self) -> tuple[int, ...]:
        """The places of the relays whose curves are shown, those of a transformer together."""
        shown = {
            (curve.current_transformer, curve.relays) for name, curve in self._all
            if name in self._visible and isinstance(curve, SldRelayCharacteristic)
        }  # fmt: skip
        if not shown or self._diagram is None:
            return ()
        return tuple(
            place for transformer, relays in relays_at_transformers(self._diagram)
            if (self._diagram.components[transformer].label,
                tuple(self._diagram.components[place].label for place in relays)) in shown
            for place in relays
        )  # fmt: skip

    def _show_saved(self, graph: SavedGraph) -> None:
        """The curves of these relays only. Those of equipment are not in Elplek's list, and
        stay as they are."""
        chosen = {
            (self._diagram.components[transformer].label,
             tuple(self._diagram.components[place].label for place in relays))
            for transformer, relays in relays_at_transformers(self._diagram)
            if {*relays} & {*graph.relays}
        }  # fmt: skip
        self._set_visible(
            name for name, curve in self._all
            if curve.points and (
                (curve.current_transformer, curve.relays) in chosen
                if isinstance(curve, SldRelayCharacteristic) else name in self._visible
            )
        )  # fmt: skip

    def has_relays(self, labels: Collection[str] | None = None) -> bool:
        """Whether there are curves of relays, or those of one with one of these labels."""
        return any(
            labels is None or {*labels} & {*_labels(curve)}
            for _, curve in self._all if isinstance(curve, SldRelayCharacteristic)
        )  # fmt: skip

    def _voltage_chosen(self, place: int) -> None:
        self._voltage, self._chosen = self.voltages.itemData(place), True
        self._update()

    def _update_voltages(self) -> str:
        """Refer the currents to the voltage of the first relay shown, unless one was chosen.

        Returns what the graph says about it, which is nothing if there is only one voltage.
        """
        curves = [(name in self._visible, curve) for name, curve in self._all if curve.points]
        levels = sorted({c.voltage for _, c in curves if c.voltage}, reverse=True)
        shown = [curve.voltage for visible, curve in curves if visible and curve.voltage]
        if self._chosen and self._voltage is not None and self._voltage not in levels:
            self._chosen = False  # in another diagram
        if not self._chosen and self._voltage not in shown:
            self._voltage = shown[0] if shown else None
        several = len(levels) > 1
        self.voltages.setVisible(several)
        self.voltages_label.setVisible(several)
        items = [(quantity(level, "V"), level) for level in levels] + [(tr("Own voltage"), None)]
        self.voltages.clear()
        for text, level in items:
            self.voltages.addItem(text, level)
        self.voltages.setCurrentIndex([level for _, level in items].index(self._voltage))
        if not several:
            return ""
        if self._voltage is not None:
            return tr(f" at {quantity(self._voltage, 'V')}")
        return tr(", each at its own voltage") if len(set(shown)) > 1 else ""

    def _color(self, curve: Curve) -> str:
        slot = self._slots.get(_color_key(curve), len(COLORS))
        return COLORS[slot] if slot < len(COLORS) else _OTHERS

    def _update(self) -> None:
        shown_relays = dict.fromkeys(
            _color_key(curve)
            for name, curve in self._all
            if name in self._visible
        )
        self._slots = {k: slot for k, slot in self._slots.items() if k in shown_relays}
        for key in shown_relays:
            if key not in self._slots:
                free = (n for n in range(len(COLORS)) if n not in self._slots.values())
                self._slots[key] = next(free, len(COLORS))
        at_voltage = self._update_voltages()
        shown = []
        self.list.blockSignals(True)
        names = [name for name, curve in self._all if curve.points]
        if names != [self.list.item(row).text() for row in range(self.list.count())]:
            self.list.clear()  # not after a click on one of them, which is still in use then
            self.list.addItems(names)
        row = 0
        for number, (name, curve) in enumerate(self._all):
            if not curve.points:
                continue
            item = self.list.item(row)
            row += 1
            trace = self._traces[number] if number < len(self._traces) else None
            share = curve.share_at(self._voltage)
            if trace is not None and share != 1:
                points = tuple((current * share, time) for current, time in trace.points)
                trace = replace(trace, points=points, current=trace.current * share)
            entry = ShownCurve(
                name, curve.referred_to(self._voltage), self._color(curve), trace
            )
            visible = name in self._visible
            item.setCheckState(Qt.CheckState.Checked if visible else Qt.CheckState.Unchecked)
            voltage = f", {quantity(curve.voltage, 'V')}" if curve.voltage else ""
            if not isinstance(curve, SldEquipmentCurve):
                item.setToolTip(tr(f"{name}, at {curve.current_transformer}{voltage}"))
            elif curve.kind == "start":
                item.setToolTip(tr(f"starting curve of {name}{voltage}"))
            else:
                item.setToolTip(tr(f"withstand curve of {name}{voltage}"))
            item.setIcon(_sample(entry) if visible else QIcon())
            if visible:
                shown.append(entry)
        self.list.blockSignals(False)
        self.chart.show_curves(shown, tr(self._message), at_voltage)
        saved = () if self._diagram is None else saved_graphs(self._diagram)
        self.saved_button.show_graphs(
            [graph for graph in saved if graph.kind == COORDINATION], bool(self.shown_relays())
        )
        self.saved_button.setEnabled(self.has_relays())
        self.copy_button.setEnabled(bool(shown))
        self.export_button.setEnabled(bool(shown))
        self.changed.emit()

    def change_colors(self) -> None:
        """Draw the lines beside the names again, in the colors of the theme."""
        self._update()
        self.chart.update()

    def shown(self) -> tuple[str, ...]:
        return tuple(shown.name for shown in self.chart.curves)

    def _set_visible(self, names: Iterable[str]) -> None:
        self._visible = set(names)
        self._message = self.HINT
        self._update()

    def _checked(self, item: QListWidgetItem) -> None:
        checked = item.checkState() == Qt.CheckState.Checked
        name = item.text()
        self._set_visible(self._visible | {name} if checked else self._visible - {name})

    def _check_all(self, checked: bool) -> None:
        self._set_visible(name for name, curve in self._all if checked and curve.points)
