"""The graph of the time-current characteristics of the relays, on logarithmic axes.

Each relay has a color, which it keeps while it is shown. The line is solid for the phase,
dashed for the earth and dotted for the negative sequence current. After a fault a thin line
is the current of the relay as time goes on, and a dot is where the relay acts.

To compare relays at different voltages their currents are referred to one of them.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from math import ceil, floor, log10
from pathlib import Path

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSize, QSizeF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QIcon,
    QImage,
    QPageSize,
    QPainter,
    QPdfWriter,
    QPen,
    QPixmap,
    QPolygonF,
)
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
from ..sld_relay_characteristics import SldRelayCharacteristic, sld_relay_characteristics
from .curves_page import curves_page
from .study import RelayTrace, quantity

# an order in which neighbors differ also for those who do not see all colors
COLORS = ("#257DE0", "#F47230", "#00B894", "#F2A600", "#EE7FAC", "#008A17", "#6A4CE2", "#EC4647")
_OTHERS = "#7C8796"  # when there are more relays than colors
_INK, _QUIET, _GRID, _MINOR = "#191919", "#666666", "#D5DAE1", "#EEF0F4"
_STYLES = {
    "G": Qt.PenStyle.DashLine,
    "Q": Qt.PenStyle.DotLine,
}
_DASHES = {"G": "8 4", "Q": "2 4"}  # the same on a page
_SHORTEST, _LONGEST = 0.01, 1000.0  # s, the usual ends of the time axis
_LEFT, _TOP, _RIGHT, _BOTTOM = 52, 14, 16, 44
_DETAIL = 3  # pixels of an image for one on the screen
_FORMATS = (".png", ".svg", ".pdf", ".html")
_EXACT = QPageSize.SizeMatchPolicy.ExactMatch


def curve_name(curve: SldRelayCharacteristic, two_units: bool) -> str:
    """The relays of a curve and, for a combined one, its module: "q1 P" or "rc1 G2"."""
    unit = str(curve.unit) if two_units else ""
    module = f" {curve.quantity}{unit}" if curve.quantity else ""
    return " + ".join(curve.relays) + module


@dataclass(frozen=True)
class ShownCurve:
    name: str
    curve: SldRelayCharacteristic
    color: str
    trace: RelayTrace | None = None

    def pen(self, width: float = 2.0) -> QPen:
        style = _STYLES.get(self.curve.quantity or "", Qt.PenStyle.SolidLine)
        pen = QPen(QColor(self.color), width, style)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        return pen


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


class CurveChart(QWidget):
    """Draws the curves. The pointer reads their times at a current."""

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

    def _font(self, size: int = 11, bold: bool = False) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(size)
        font.setBold(bold)
        return font

    def paintEvent(self, event) -> None:  # noqa: N802
        self.draw(QPainter(self))

    def draw(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("white"))
        if not self.curves:
            painter.setPen(QColor(_QUIET))
            painter.setFont(self._font(13))
            flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
            painter.drawText(self.rect().adjusted(24, 24, -24, -24), int(flags), self.message)
            return
        self._draw_axes(painter)
        area = self.area()
        for shown in self.curves:
            if shown.trace is not None:
                color = QColor(shown.color)
                color.setAlpha(130)
                painter.setPen(QPen(color, 1.0))
                trace = [(i, t) for i, t in shown.trace.points if i > 0]
                if len(trace) == 1:  # one current for all the time
                    trace = [(trace[0][0], 1e-9), (trace[0][0], 1e9)]
                self._draw_line(painter, trace, area)
        for shown in self.curves:
            painter.setPen(shown.pen())
            self._draw_line(painter, shown.curve.points, area)
        self._draw_names(painter)
        self._draw_actions(painter)
        self._draw_readings(painter)
        if self.legend:
            self._draw_legend(painter)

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
            painter.setPen(QColor(_INK))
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
        for shown in self.curves:
            trace = shown.trace
            passed = [(i, t) for i, t in trace.points if i > 0] if trace is not None else []
            if len(passed) == 1:  # one current for all the time
                passed = [(passed[0][0], 1e-9), (passed[0][0], 1e9)]
            acts = trace is not None and trace.time is not None
            curves.append({
                "name": shown.name,
                "color": shown.color,
                "dashes": _DASHES.get(shown.curve.quantity or "", "none"),
                "points": shown.curve.points,
                "trace": passed,
                "acts": (trace.current, trace.time) if acts else None,
            })  # fmt: skip
        return curves_page(title, {
            "currents": self.currents,
            "times": self.times,
            "longest": MAX_TIME,
            "at_voltage": self.at_voltage,
            "curves": curves,
        })  # fmt: skip

    def image(self) -> QImage:
        chart = self.for_document()
        image = QImage(chart.size() * _DETAIL, QImage.Format.Format_RGB32)
        image.fill(QColor("white"))
        painter = QPainter(image)
        painter.scale(_DETAIL, _DETAIL)
        chart.draw(painter)
        painter.end()
        return image

    def write(self, path: Path) -> None:
        """Save the graph as an image, with lines instead of pixels as SVG or PDF, or as a web
        page where the pointer reads the times."""
        kind = path.suffix.lower()
        if kind not in _FORMATS:
            raise ValueError(f"The graph can be saved as {', '.join(_FORMATS)}, not as {kind}.")
        path.open("ab").close()  # the error of a place where nothing can be written
        if kind == ".html":
            path.write_text(self.page(path.stem), encoding="utf-8")
            return
        if kind == ".png":
            if not self.image().save(str(path), "PNG"):
                raise OSError("The image could not be written.")
            return
        chart = self.for_document()
        size = chart.size()
        if kind == ".svg":
            from PySide6.QtSvg import QSvgGenerator

            device, scale = QSvgGenerator(), 1.0
            device.setFileName(str(path))
            device.setSize(size)
            device.setViewBox(chart.rect())
            device.setTitle("Relay curves")
        else:
            device, scale = QPdfWriter(str(path)), 10.0
            page = QSizeF(size) * 0.75  # points
            device.setPageSize(QPageSize(page, QPageSize.Unit.Point, "", _EXACT))
            device.setPageMargins(QMarginsF())
            device.setResolution(960)
            device.setTitle("Relay curves")
        painter = QPainter()
        if not painter.begin(device):
            raise OSError("The file could not be written.")
        painter.scale(scale, scale)
        chart.draw(painter)
        if not painter.end():
            raise OSError("The file could not be written.")

    def _draw_axes(self, painter: QPainter) -> None:
        area = self.area()
        (i1, i2), (t1, t2) = self.currents, self.times
        for minor in (True, False):
            painter.setPen(QPen(QColor(_MINOR if minor else _GRID), 1))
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
        painter.setPen(QColor(_QUIET))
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
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, f"Primary current (A){self.at_voltage}")
        painter.save()
        painter.translate(10, area.center().y())
        painter.rotate(-90)
        painter.drawText(QRectF(-60, -8, 120, 16), Qt.AlignmentFlag.AlignCenter, "Time (s)")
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
            painter.fillRect(box, QColor(255, 255, 255, 215))
            painter.setPen(QColor(_INK))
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
            painter.setPen(QPen(QColor("white"), 2))
            painter.setBrush(QColor(shown.color))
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
            painter.fillRect(box, QColor(255, 255, 255, 215))
            painter.setPen(QColor(_INK))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_readings(self, painter: QPainter) -> None:
        found = self.readings()
        if found is None:
            return
        current, times = found
        area, x = self.area(), self.pointer.x()
        painter.setPen(QPen(QColor(_QUIET), 1))
        painter.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
        for shown, time in times:
            at = self.place(current, time)
            if area.contains(at):
                painter.setPen(QPen(QColor("white"), 1.5))
                painter.setBrush(QColor(shown.color))
                painter.drawEllipse(at, 4, 4)
        lines = [(None, quantity(current, "A"), "", "")]
        room = max(int((area.height() - 30) // 17) - 2, 1)
        before = None
        for shown, time in times[:room]:  # with the time after the relay before it
            later = "" if before is None else f"+{time - before:.2f}"
            lines.append((shown, shown.name, f"{time:.3g} s", later))
            before = time
        if len(times) > room:
            lines.append((None, f"and {len(times) - room} more", "", ""))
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
        painter.setPen(QPen(QColor(_GRID), 1))
        painter.setBrush(QColor(255, 255, 255, 240))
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
            painter.setPen(QColor(_INK))
            painter.drawText(line, middle | Qt.AlignmentFlag.AlignLeft, name)
            right = middle | Qt.AlignmentFlag.AlignRight
            painter.drawText(line.adjusted(0, 0, -third, 0), right, value)
            painter.setPen(QColor(_QUIET))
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

    HINT = "Click a relay or a current transformer in the diagram, or check curves in the list."
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.chart = CurveChart()
        self.list = QListWidget()
        self.list.setIconSize(QSize(22, 10))
        self.list.setFixedWidth(128)
        self.list.itemChanged.connect(self._checked)
        self.all_button = QToolButton(text="All")
        self.all_button.clicked.connect(lambda: self._check_all(True))
        self.none_button = QToolButton(text="None")
        self.none_button.clicked.connect(lambda: self._check_all(False))
        self.voltages = QComboBox()
        self.voltages.setToolTip(
            "The voltage that the currents are referred to, to compare relays at different ones"
        )
        self.voltages.activated.connect(self._voltage_chosen)
        self.voltages_label = QLabel("Currents at")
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
        self.copy_button = QToolButton(text="Copy")
        self.copy_button.setToolTip("Copy the graph as an image, for a document or a message")
        self.export_button = QToolButton(text="Export...")
        self.export_button.setToolTip(
            "Save the graph as PNG, SVG or PDF, or as a web page that reads the times"
        )
        document = QHBoxLayout()
        document.addWidget(self.copy_button)
        document.addWidget(self.export_button)
        document.addStretch()
        beside.addLayout(document)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.chart, 1)
        layout.addLayout(beside)
        self._all: list[tuple[str, SldRelayCharacteristic]] = []
        self._traces: tuple[RelayTrace, ...] = ()
        self._visible: set[str] = set()  # the names of the curves that are shown
        self._slots: dict[tuple[str, ...], int] = {}  # the relays shown and their colors
        self._message = self.HINT
        self._voltage: float | None = None  # that of the graph; None is each relay's own
        self._chosen = False  # in the box, so that it does not follow the relays

    def show_diagram(self, diagram: SldDiagram | None, traces: Sequence[RelayTrace] = ()) -> None:
        """The curves of a diagram, and the currents of the fault if there are any."""
        self._all, self._traces, self._message = [], (), self.HINT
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
            if diagram.components and not curves and self._message == self.HINT:
                self._message = "No overcurrent relay of the diagram is at a current transformer."
        self._visible &= {name for name, curve in self._all if curve.points}
        self._update()

    def show_labels(self, labels: Collection[str]) -> None:
        """Only the curves of these relays or current transformers, if they are any."""
        labels = {label for label in labels if label}
        chosen = [
            (name, curve) for name, curve in self._all
            if labels & {*curve.relays, curve.current_transformer}
        ]  # fmt: skip
        if not chosen:
            return
        self._visible = {name for name, curve in chosen if curve.points}
        relays = dict.fromkeys(label for _, curve in chosen for label in curve.relays)
        self._message = f"No curve is set in {', '.join(relays)}."
        self._update()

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
        items = [(quantity(level, "V"), level) for level in levels] + [("Own voltage", None)]
        self.voltages.clear()
        for text, level in items:
            self.voltages.addItem(text, level)
        self.voltages.setCurrentIndex([level for _, level in items].index(self._voltage))
        if not several:
            return ""
        if self._voltage is not None:
            return f" at {quantity(self._voltage, 'V')}"
        return ", each at its own voltage" if len(set(shown)) > 1 else ""

    def _color(self, curve: SldRelayCharacteristic) -> str:
        slot = self._slots.get((curve.current_transformer, *curve.relays), len(COLORS))
        return COLORS[slot] if slot < len(COLORS) else _OTHERS

    def _update(self) -> None:
        shown_relays = dict.fromkeys(
            (curve.current_transformer, *curve.relays)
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
            trace = self._traces[number] if self._traces else None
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
            item.setToolTip(f"{name}, at {curve.current_transformer}{voltage}")
            item.setIcon(_sample(entry) if visible else QIcon())
            if visible:
                shown.append(entry)
        self.list.blockSignals(False)
        self.chart.show_curves(shown, self._message, at_voltage)
        self.copy_button.setEnabled(bool(shown))
        self.export_button.setEnabled(bool(shown))
        self.changed.emit()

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
