"""The R-X diagram of distance relays, and its panel.

It has the zones of a relay, the impedance of its line and, after a fault, the three
impedances that the relay measures. Resistance and reactance have the same scale, so that the
circles are round and the angles are right.

Other relays can be added, to coordinate them. Their zones begin at the impedance of the lines
and transformers that lead to them from the first relay, whose voltage all impedances are at.
"""

from __future__ import annotations

from cmath import phase
from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import ceil, cos, degrees, floor, hypot, log10, pi, radians, sin

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFontMetricsF, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..sld import SldDiagram
from ..sld_distance_coordination import SldPathStep, sld_distance_paths
from ..sld_distance_markers import (
    DistanceLine,
    DistancePoint,
    Marker,
    distance_markers,
)
from ..sld_distance_relays import (
    SldDistanceCharacteristic,
    SldDistanceMeasurement,
    SldDistanceRelay,
    SldDistanceZone,
    sld_distance_characteristics,
)
from ..sld_relay_groups import other_groups
from ..sld_saved_graphs import COORDINATION, saved_graphs
from .document import DocumentWidget
from .language import tr
from .markers import LINE_COLORS, MarkerDialog, draw_symbol
from .names import distinct_names
from .saved_graphs import SavedGraphsButton
from .theme import tone

_INK, _QUIET, _GRID, _MINOR = "#191919", "#666666", "#D5DAE1", "#EEF0F4"
_ZONES = ("#EC4647", "#F2A600", "#008A17", "#6A4CE2", "#EE7FAC")
_PHASES = ("#257DE0", "#F47230", "#00B894")
_RELAYS = ("#257DE0", "#F47230", "#00B894", "#F2A600", "#EE7FAC")  # when there are several
MOST = len(_RELAYS)  # as in Elplek
_NAMES = {"ground": ("Za", "Zb", "Zc"), "phase": ("Zab", "Zbc", "Zca")}
_NO_CURRENT = 1e6  # ohm, for a current of nearly zero
_LEFT, _TOP, _RIGHT, _BOTTOM = 50, 28, 12, 34
_ROW = 17
_AWAY = 2.0  # of the size of the zones: what is farther does not make them smaller
_CLOSE = 14  # pixels between impedances that have one label
_MIDDLE = Qt.AlignmentFlag.AlignCenter


def _ohm(value: float) -> str:
    return f"{value:.4g} Ω"


def _step(least: float) -> float:
    """A round distance between two lines of the grid, not below this one."""
    power = 10.0 ** floor(log10(least))
    return next(n * power for n in (1, 2, 5, 10) if n * power >= least * (1 - 1e-9))


def outline(zone: SldDistanceZone) -> list[complex]:
    """Points around a zone, close to each other. A polygon without a size has none."""
    if zone.radius:
        turns = (radians(angle) for angle in range(90, -270, -4))
        return [zone.center + zone.radius * complex(cos(turn), sin(turn)) for turn in turns]
    if not any(zone.corners):
        return []
    ends = (*zone.corners[1:], zone.corners[0])
    return [
        start + (end - start) * part / 20
        for start, end in zip(zone.corners, ends)
        for part in range(20)
    ]


@dataclass(frozen=True)
class Placed:
    """A relay in the plane of the first one, where its impedance z is at offset + factor z.

    ``color`` is that of all its zones, or empty if it is alone and each zone has its own.
    """

    characteristic: SldDistanceCharacteristic
    measurement: SldDistanceMeasurement | None = None
    offset: complex = 0j
    factor: float = 1.0
    color: str = ""

    def at(self, impedance: complex) -> complex:
        return self.offset + self.factor * impedance

    def zone_at(self, impedance: complex) -> SldDistanceZone | None:
        """The zone at an impedance of the plane."""
        return self.characteristic.zone_at((impedance - self.offset) / self.factor)

    def impedances(self) -> list[Measured]:
        """What the relay measures, without the phases that have nearly no current."""
        if self.measurement is None:
            return []
        names = _NAMES[self.characteristic.function]
        return [
            Measured(name, number, value, self.at(value), self.color,
                     self.characteristic.relay if self.color else "")
            for number, (name, value) in enumerate(zip(names, self.measurement.impedances))
            if value is not None and abs(value) < _NO_CURRENT
        ]  # fmt: skip


@dataclass(frozen=True)
class Measured:
    """One of the impedances of a relay. ``number`` is that of the phase, from 0 to 2.

    ``at`` is where it is in the plane. ``relay`` is empty if there is only one.
    """

    name: str
    number: int
    value: complex
    at: complex
    color: str = ""
    relay: str = ""

    def full_name(self) -> str:
        return f"{self.relay} {self.name}" if self.relay else self.name

    def fill(self) -> str:
        return self.color or _PHASES[self.number]

    def draw(self, painter: QPainter, at: QPointF, size: float = 5.0) -> None:
        """Its mark: each phase has a shape, and each relay or phase a color."""
        painter.setPen(QPen(tone("white"), 1.5))
        painter.setBrush(tone(self.fill()))
        x, y = at.x(), at.y()
        if self.number == 0:
            painter.drawEllipse(at, size, size)
        elif self.number == 1:
            painter.drawRect(QRectF(x - 0.9 * size, y - 0.9 * size, 1.8 * size, 1.8 * size))
        else:
            corners = (x, y - 1.25 * size), (x + 1.2 * size, y + size), (x - 1.2 * size, y + size)
            painter.drawPolygon(QPolygonF([QPointF(*corner) for corner in corners]))
        painter.setBrush(Qt.BrushStyle.NoBrush)


class DistanceChart(DocumentWidget):
    """Draws the characteristics of relays and what they measure.

    The wheel changes the scale at the pointer, dragging moves the diagram, and a double click
    shows all of it again.
    """

    TITLE = "R-X diagram"

    asked = Signal(QPointF, object)  # a right click, here and on the screen
    marker_chosen = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.relays: tuple[Placed, ...] = ()
        self.steps: tuple[SldPathStep, ...] = ()  # from the first relay to the others
        self.all_markers: tuple[Marker, ...] = ()  # of the first relay
        self.hidden: frozenset[int] = frozenset()  # numbers of zones
        self.heading = self.message = ""
        self.values = False  # below the diagram, where there is no table
        self.view: tuple[complex, float] | None = None  # the middle and the ohm of a pixel
        self.pointer: QPointF | None = None
        self._fitted: tuple | None = None  # the size of the area, and what then shows everything
        self._dragged: QPointF | None = None
        self.setMouseTracking(True)
        self.setMinimumSize(260, 140)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(460, 460)

    @property
    def characteristic(self) -> SldDistanceCharacteristic | None:
        """That of the first relay."""
        return self.relays[0].characteristic if self.relays else None

    @property
    def measurement(self) -> SldDistanceMeasurement | None:
        return self.relays[0].measurement if self.relays else None

    def show_relays(
        self,
        relays: Sequence[Placed],
        steps: Sequence[SldPathStep] = (),
        hidden: Sequence[int] = (),
        heading: str = "",
        message: str = "",
        markers: Sequence[Marker] = (),
    ) -> None:
        """The part that is seen stays the same until other relays or functions are shown."""
        before, now = (
            [(one.characteristic.relay, one.characteristic.function) for one in shown]
            for shown in (self.relays, relays)
        )
        if before != now:
            self.view = None
        self.relays, self.steps = tuple(relays), tuple(steps)
        self.all_markers = tuple(markers)
        self.hidden, self.heading, self.message = frozenset(hidden), heading, message
        self.update()

    def fit(self) -> None:
        self.view = None
        self.update()

    # -- the places

    def zones(self) -> list[tuple[Placed, SldDistanceZone]]:
        """Those that are shown, the smallest of each relay first."""
        return [
            (one, zone)
            for one in self.relays
            for zone in one.characteristic.zones
            if zone.number not in self.hidden
        ]

    def markers(self) -> list[tuple[int, Marker]]:
        """Those of the function that is shown, with their number among all of the relay."""
        if self.characteristic is None:
            return []
        own = "21N" if self.characteristic.function == "ground" else "21"
        return [
            (number, marker) for number, marker in enumerate(self.all_markers)
            if marker.function in ("both", own)
        ]  # fmt: skip

    def marker_at(self, at: QPointF) -> int | None:
        """The number of the marker at a place of the widget."""
        near: tuple[float, int] | None = None
        for number, marker in self.markers():
            if isinstance(marker, DistancePoint):
                away = at - self.place(marker.impedance)
                distance = hypot(away.x(), away.y()) - 4  # it is above a line
            else:
                start, end = map(self.place, marker.ends)
                x = min(max(at.x(), min(start.x(), end.x())), max(start.x(), end.x()))
                y = min(max(at.y(), min(start.y(), end.y())), max(start.y(), end.y()))
                distance = hypot(at.x() - x, at.y() - y)
            if distance <= 6 and (near is None or distance < near[0]):
                near = distance, number
        return None if near is None else near[1]

    def impedances(self) -> list[Measured]:
        """What the relays measure."""
        return [measured for one in self.relays for measured in one.impedances()]

    def area(self) -> QRectF:
        below = _BOTTOM + (_ROW * len(self.impedances()) + 12 if self.values else 0)
        return QRectF(
            _LEFT, _TOP, max(self.width() - _LEFT - _RIGHT, 10),
            max(self.height() - _TOP - below, 10),
        )  # fmt: skip

    def _seen(self) -> tuple[complex, float]:
        """The middle and the ohm of a pixel, chosen or so that everything is there."""
        if self.view is not None:
            return self.view
        size = self.area().size()
        if self._fitted is None or self._fitted[0] != size:
            self._fitted = size, self._everything()
        return self._fitted[1]

    def update(self, *args) -> None:
        self._fitted = None
        super().update(*args)

    def _everything(self) -> tuple[complex, float]:
        points = [0j]
        for one, zone in self.zones():
            points += map(one.at, outline(zone))
        points += [step.end for step in self.steps]
        if self.characteristic is not None and not self.steps:
            points.append(self.characteristic.line)
        reach = max(map(abs, points))
        more = [measured.at for measured in self.impedances()]
        if self.characteristic is not None:
            for zone in self.characteristic.out_of_step_zones:
                more += zone.corners
            for load in self.characteristic.load_zones:
                more += [
                    load.radius * complex(cos(radians(a)), sin(radians(a))) for a in load.angles
                ]
        for _, marker in self.markers():
            if isinstance(marker, DistancePoint):
                more.append(marker.impedance)
            else:
                more.append(complex(marker.at, 0) if marker.vertical else complex(0, marker.at))
        points += [value for value in more if abs(value) <= _AWAY * reach or not reach]
        right, left = max(p.real for p in points), min(p.real for p in points)
        top, bottom = max(p.imag for p in points), min(p.imag for p in points)
        area = self.area()
        scale = 1.16 * max((right - left) / area.width(), (top - bottom) / area.height())
        return complex(right + left, top + bottom) / 2, scale or 1 / area.width()

    def place(self, impedance: complex) -> QPointF:
        (middle, scale), center = self._seen(), self.area().center()
        away = (impedance - middle) / scale
        return QPointF(center.x() + away.real, center.y() - away.imag)

    def impedance_at(self, point: QPointF) -> complex:
        (middle, scale), center = self._seen(), self.area().center()
        return middle + scale * complex(point.x() - center.x(), center.y() - point.y())

    # -- the mouse

    def wheelEvent(self, event) -> None:  # noqa: N802
        if self.characteristic is None:
            return
        at = event.position()
        fixed, (_, scale) = self.impedance_at(at), self._seen()
        scale = min(max(scale * 0.85 ** (event.angleDelta().y() / 120), 1e-7), 1e5)
        center = self.area().center()
        middle = fixed - scale * complex(at.x() - center.x(), center.y() - at.y())
        self.view = middle, scale
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.characteristic is not None:
            self._dragged = event.position()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self.pointer = event.position()
        if self._dragged is not None:
            middle, scale = self._seen()
            moved = self.pointer - self._dragged
            self.view = middle - scale * complex(moved.x(), -moved.y()), scale
            self._dragged = self.pointer
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.update()
        else:
            self.follow_pointer()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._dragged = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        number = self.marker_at(event.position())
        if number is None:
            self.fit()
        else:
            self._dragged = None
            self.marker_chosen.emit(number)

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        at = QPointF(event.pos())
        if self.characteristic is not None and not self.message and self.area().contains(at):
            self.asked.emit(at, event.globalPos())

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.pointer = None
        self.follow_pointer()

    # -- the drawing

    def for_document(self) -> DistanceChart:
        """The same part of the diagram in a fixed size, with the values below it."""
        chart = DistanceChart()
        chart.setFont(self.font())
        chart.values = True
        chart.show_relays(self.relays, self.steps, tuple(self.hidden), self.heading, self.message,
                          self.all_markers)  # fmt: skip
        chart.resize(600, 580 + _ROW * len(self.impedances()) + 12)
        if self.view is not None:
            (middle, scale), old, new = self.view, self.area(), chart.area()
            wider = max(old.width() / new.width(), old.height() / new.height())
            chart.view = middle, scale * wider
        return chart

    def draw(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), tone("white"))
        if self.characteristic is None or self.message:
            painter.setPen(tone(_QUIET))
            painter.setFont(self._font(13))
            flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
            painter.drawText(self.rect().adjusted(24, 24, -24, -24), int(flags), self.message)
            return
        area = self.area()
        self._draw_heading(painter)
        self._draw_grid(painter, area)
        painter.save()
        painter.setClipRect(area)
        self._draw_other_zones(painter, area)
        self._draw_zones(painter)
        self._draw_line(painter)
        names = self._draw_markers(painter, area)
        painter.restore()
        taken = names + self._draw_impedances(painter, area)
        self._draw_names(painter, area, taken)
        if self.values:
            self._draw_values(painter, area)

    def _draw_heading(self, painter: QPainter) -> None:
        """The heading, after the names of several relays with their colors."""
        font = self._font(12, True)
        painter.setFont(font)
        painter.setPen(tone(_INK))
        metrics = QFontMetricsF(font)
        colored = [one for one in self.relays if one.color]
        widths = [metrics.horizontalAdvance(one.characteristic.relay) + 34 for one in colored]
        left = (self.width() - sum(widths) - metrics.horizontalAdvance(self.heading)) / 2
        left = max(left, 8)
        for one, width in zip(colored, widths):
            painter.setPen(QPen(tone(one.color), 3))
            painter.drawLine(QPointF(left, 14), QPointF(left + 16, 14))
            painter.setPen(tone(_INK))
            painter.drawText(QPointF(left + 21, 18), one.characteristic.relay)
            left += width
        painter.drawText(QPointF(left, 18), self.heading)

    def _draw_grid(self, painter: QPainter, area: QRectF) -> None:
        _, scale = self._seen()
        step = _step(55 * scale)
        low = self.impedance_at(area.bottomLeft())
        high = self.impedance_at(area.topRight())
        painter.setFont(self._font())

        def lines(first: float, last: float):
            for number in range(ceil(first / step - 1e-9), floor(last / step + 1e-9) + 1):
                axis = number == 0
                painter.setPen(QPen(tone(_QUIET if axis else _MINOR), 1.2 if axis else 1))
                yield number * step, f"{number * step:.6g}"

        for value, text in lines(low.real, high.real):
            x = self.place(complex(value, 0)).x()
            painter.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
            painter.setPen(tone(_QUIET))
            painter.drawText(QRectF(x - 30, area.bottom() + 3, 60, 14), _MIDDLE, text)
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        for value, text in lines(low.imag, high.imag):
            y = self.place(complex(0, value)).y()
            painter.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            if y > area.top() + 14:  # where the name of the axis is
                painter.setPen(tone(_QUIET))
                painter.drawText(QRectF(0, y - 7, area.left() - 5, 14), right, text)
        painter.setPen(QPen(tone(_GRID), 1))
        painter.drawRect(area)
        painter.setPen(tone(_INK))
        painter.drawText(QRectF(0, area.top() - 3, area.left() - 5, 14), right, "X (Ω)")
        painter.drawText(QRectF(area.right() - 60, area.bottom() + 17, 60, 14), right, "R (Ω)")

    def _draw_other_zones(self, painter: QPainter, area: QRectF) -> None:
        """The load zones and the out-of-step zones, which have no effect on the relay."""
        pen = QPen(tone(_QUIET), 1.3, Qt.PenStyle.DashLine)
        painter.setFont(self._font())
        far = area.width() + area.height()
        _, scale = self._seen()
        origin = self.place(0j)

        def name(text: str, at: QPointF) -> None:
            painter.setPen(tone(_QUIET))
            painter.drawText(QRectF(at.x() - 100, at.y() - 8, 200, 16), _MIDDLE, text)

        for load in self.characteristic.load_zones:
            painter.setPen(pen)
            radius = load.radius / scale
            first, last = load.angles
            if radius < 1e5:
                box = QRectF(origin.x() - radius, origin.y() - radius, 2 * radius, 2 * radius)
                painter.drawArc(box, round(16 * first), round(16 * (last - first)))
            for angle in load.angles:
                turn = complex(cos(radians(angle)), sin(radians(angle)))
                end = self.place(load.radius * turn)
                out = end + QPointF(far * turn.real, -far * turn.imag)
                painter.drawLine(end, out)
            middle = radians((first + last) / 2)
            turn = complex(cos(middle), sin(middle))
            away = QPointF(30 * turn.real, -14 * turn.imag)
            name(load.name or tr("Load"), self.place(load.radius * turn) + away)
        for zone in self.characteristic.out_of_step_zones:
            painter.setPen(pen)
            corners = [self.place(corner) for corner in zone.corners]
            painter.drawPolygon(QPolygonF(corners))
            top = min(corners, key=lambda corner: corner.y())
            name(zone.name or tr("Out of step"), top - QPointF(0, 10))

    def _draw_zones(self, painter: QPainter) -> None:
        for one, zone in reversed(self.zones()):
            chosen = one.measurement is not None and zone.number == one.measurement.zone
            color = one.color or _ZONES[zone.number - 1]
            painter.setPen(QPen(tone(color), 2.6 if chosen else 1.6))
            painter.setBrush(tone(color, 38) if chosen else Qt.BrushStyle.NoBrush)
            if zone.radius:
                radius = zone.radius * abs(one.factor) / self._seen()[1]
                painter.drawEllipse(self.place(one.at(zone.center)), radius, radius)
            elif any(zone.corners):
                corners = [self.place(one.at(corner)) for corner in zone.corners]
                painter.drawPolygon(QPolygonF(corners))
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_line(self, painter: QPainter) -> None:
        """The impedance of the line of the relay or, with others, those that lead to them."""
        pen = QPen(tone(_INK), 2.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        for step in self.steps:
            painter.drawLine(self.place(step.start), self.place(step.end))
        if self.characteristic.line and not self.steps:
            painter.drawLine(self.place(0j), self.place(self.characteristic.line))
        painter.setPen(QPen(tone("white"), 1.2))
        painter.setBrush(tone(_INK))
        for end in {0j, *(step.end for step in self.steps)} if self.steps else ():
            painter.drawEllipse(self.place(end), 3.6, 3.6)
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_markers(self, painter: QPainter, area: QRectF) -> list[QRectF]:
        """The markers and their names, whose places it gives."""
        font = self._font()
        painter.setFont(font)
        width_of = QFontMetricsF(font).horizontalAdvance
        taken = []
        shown = sorted((m for _, m in self.markers()), key=lambda m: isinstance(m, DistancePoint))
        for marker in shown:
            width = width_of(marker.name) + 4
            if isinstance(marker, DistanceLine):
                start, end = map(self.place, marker.ends)
                painter.setPen(QPen(tone(LINE_COLORS[marker.color - 1]), marker.width * 0.8))
                painter.drawLine(start, end)
                if marker.vertical:  # the name at its lower end
                    low = min(max(start.y(), end.y()), area.bottom() - 2)
                    box = QRectF(start.x() + 4, low - 16, width, 14)
                else:
                    right = min(max(start.x(), end.x()), area.right() - 2)
                    box = QRectF(right - width, start.y() + 2, width, 14)
            else:
                at = self.place(marker.impedance)
                draw_symbol(painter, at, marker.symbol)
                box = QRectF(at.x() + 9, at.y() - 7, width, 14)
                if box.right() > area.right():
                    box.moveRight(at.x() - 9)
                taken.append(QRectF(at.x() - 7, at.y() - 7, 14, 14))
            if marker.name:
                painter.setPen(tone(_INK))
                painter.drawText(box, _MIDDLE, marker.name)
                taken.append(box)
        return taken

    def _draw_impedances(self, painter: QPainter, area: QRectF) -> list[QRectF]:
        """Their marks, or an arrow at the border to one that is farther away."""
        taken, groups = [], []
        for measured in self.impedances():
            at = self.place(measured.at)
            inside = area.contains(at)
            if not inside:
                at = self._at_border(at, area)
            for place, there, own in groups:
                if there == inside and hypot(at.x() - place.x(), at.y() - place.y()) < _CLOSE:
                    own.append((measured, at))
                    break
            else:
                groups.append((at, inside, [(measured, at)]))
        font = self._font(11, True)
        metrics = QFontMetricsF(font)
        for place, inside, own in groups:
            for number, (measured, at) in reversed([*enumerate(own)]):  # the first one on top
                if any(hypot(at.x() - o.x(), at.y() - o.y()) < 2 for _, o in own[:number]):
                    continue  # it is at the same place, which the names tell
                if inside:
                    measured.draw(painter, at)
                else:
                    self._draw_arrow(painter, measured, at, area)
                taken.append(QRectF(at.x() - 8, at.y() - 8, 16, 16))
        for place, inside, own in groups:
            text = _together([measured for measured, _ in own])
            if not inside:
                text += f" {_ohm(abs(own[0][0].at))}"
            width = metrics.horizontalAdvance(text) + 6
            spots = [(10, -7), (-10 - width, -7), (-width / 2, -24), (-width / 2, 10),
                     (10, -22), (10, 8), (-10 - width, -22), (-10 - width, 8)]  # fmt: skip
            boxes = [QRectF(place.x() + x, place.y() + y, width, 14) for x, y in spots]
            boxes = [box for box in boxes if area.contains(box)] or boxes[:1]
            free = (box for box in boxes if not any(box.intersects(other) for other in taken))
            box = next(free, boxes[0])
            taken.append(box)
            painter.fillRect(box, tone("white", 215))
            painter.setFont(font)
            painter.setPen(tone(_INK))
            painter.drawText(box, _MIDDLE, text)
        return taken

    @staticmethod
    def _at_border(at: QPointF, area: QRectF) -> QPointF:
        """Where the way from the middle to a point leaves the area."""
        inner, center = area.adjusted(9, 9, -9, -9), area.center()
        x, y = at.x() - center.x(), at.y() - center.y()
        share = min(
            inner.width() / 2 / abs(x) if x else 1.0, inner.height() / 2 / abs(y) if y else 1.0
        )
        return QPointF(center.x() + share * x, center.y() + share * y)

    @staticmethod
    def _draw_arrow(painter: QPainter, measured: Measured, at: QPointF, area: QRectF) -> None:
        away = at - area.center()
        length = hypot(away.x(), away.y()) or 1.0
        x, y = away.x() / length, away.y() / length
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tone(measured.fill()))
        painter.drawPolygon(QPolygonF([
            QPointF(at.x() + 7 * x, at.y() + 7 * y),
            QPointF(at.x() - 6 * x - 6 * y, at.y() - 6 * y + 6 * x),
            QPointF(at.x() - 6 * x + 6 * y, at.y() - 6 * y - 6 * x),
        ]))  # fmt: skip
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_names(self, painter: QPainter, area: QRectF, taken: list[QRectF]) -> None:
        """Each zone has its name and time on its own line, where it covers the least."""
        font = self._font()
        painter.setFont(font)
        metrics = QFontMetricsF(font)
        around = [  # from the end of the zone, where it is away from the others
            [self.place(one.at(p)) for p in sorted(outline(z), key=abs, reverse=True)]
            for one, z in self.zones()
        ]
        ways = [(step.start, step.end) for step in self.steps]
        if not ways and self.characteristic.line:
            ways = [(0j, self.characteristic.line)]
        others = [
            self.place(start + (end - start) * part / 40)
            for start, end in ways
            for part in range(41)
        ]

        def put(
            text: str, points: Sequence[QPointF], covered: Sequence[QPointF], ink, color: str = ""
        ) -> None:
            width = metrics.horizontalAdvance(text) + (12 if color else 6)
            best = None
            for point in points:
                box = QRectF(point.x() - width / 2, point.y() - 7, width, 14)
                if not area.contains(box) or any(box.intersects(other) for other in taken):
                    continue
                cost = sum(box.contains(other) for other in covered)
                if best is None or cost < best[0]:
                    best = cost, box
                if not cost:
                    break
            if best is None:
                return  # there is no room
            taken.append(best[1])
            painter.fillRect(best[1], tone("white", 230))
            if color:  # that of the relay
                bar = QRectF(best[1].left() + 1, best[1].top() + 1, 3, 12)
                painter.fillRect(bar, tone(color))
            painter.setPen(ink)
            painter.drawText(best[1].adjusted(6 if color else 0, 0, 0, 0), _MIDDLE, text)

        every = [point for points in around for point in points]
        if ways and not self.steps:
            end = self.place(ways[0][1])
            spots = [end + QPointF(x, y) for x, y in ((0, -12), (24, 0), (-24, 0), (0, 12))]
            put(tr("Line"), spots, every, tone(_INK))
        for number, (one, zone) in enumerate(self.zones()):
            covered = [p for n, points in enumerate(around) if n != number for p in points]
            put(f"Z{zone.number} · {zone.time_s:.4g} s", around[number], covered + others,
                tone(_INK), one.color)  # fmt: skip
        for step in self.steps:  # beside its middle
            start, end = self.place(step.start), self.place(step.end)
            along, length = end - start, hypot(end.x() - start.x(), end.y() - start.y())
            if length < 16:
                continue
            away = 10 + metrics.horizontalAdvance(step.label) / 2 * abs(along.y()) / length
            beside = QPointF(-along.y(), along.x()) * (away / length)
            middle = (start + end) / 2
            put(step.label, [middle + beside, middle - beside], every + others, tone(_QUIET))

    def _draw_values(self, painter: QPainter, area: QRectF) -> None:
        painter.setFont(self._font())
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        for row, measured in enumerate(self.impedances()):
            y = area.bottom() + _BOTTOM + 6 + _ROW * row
            measured.draw(painter, QPointF(area.left() + 8, y + _ROW / 2), 4.5)
            painter.setPen(tone(_INK))
            r, x, size, angle = _texts(measured.value)
            text = f"{measured.full_name()} = {size} ∠ {angle}   (R = {r}, X = {x})"
            painter.drawText(QRectF(area.left() + 22, y, area.width() - 22, _ROW), left, text)

    def reading(self) -> tuple[complex, list[SldDistanceZone | None]] | None:
        """The impedance at the pointer and the zone of each relay that it would be in."""
        if self.pointer is None or self.characteristic is None or self._dragged is not None:
            return None
        if self.message or not self.area().contains(self.pointer):
            return None
        impedance = self.impedance_at(self.pointer)
        return impedance, [one.zone_at(impedance) for one in self.relays]

    def draw_pointer(self, painter: QPainter) -> None:
        found = self.reading()
        if found is None:
            return
        area = self.area()
        impedance, zones = found
        r, x, size, angle = _texts(impedance)
        lines = [f"R {r}   X {x}", f"{size} ∠ {angle}"]
        for one, zone in zip(self.relays, zones):
            relay = f"{one.characteristic.relay}: " if one.color else ""
            lines.append(relay + (tr("outside the zones") if zone is None
                         else f"{tr(f'zone {zone.number}')}, {zone.time_s:.4g} s"))  # fmt: skip
        font = self._font()
        painter.setFont(font)
        width = max(QFontMetricsF(font).horizontalAdvance(line) for line in lines) + 16
        box = QRectF(self.pointer.x() + 14, self.pointer.y() + 14, width, 17 * len(lines) + 8)
        if box.right() > area.right():
            box.moveRight(self.pointer.x() - 10)
        if box.bottom() > area.bottom():
            box.moveBottom(self.pointer.y() - 10)
        painter.setPen(QPen(tone(_GRID), 1))
        painter.setBrush(tone("white", 240))
        painter.drawRoundedRect(box, 4, 4)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(tone(_INK))
        for number, line in enumerate(lines):
            painter.drawText(QPointF(box.left() + 8, box.top() + 16 + 17 * number), line)


def _together(own: Sequence[Measured]) -> str:
    """The names of impedances at one place; a relay with all three has only its own name."""
    if not own[0].relay:
        return ", ".join(measured.name for measured in own)
    names: dict[str, list[str]] = {}
    for measured in own:
        names.setdefault(measured.relay, []).append(measured.name)
    return ", ".join(
        relay if len(phases) == 3 else f"{relay} {', '.join(phases)}"
        for relay, phases in names.items()
    )


def _texts(value: complex) -> tuple[str, str, str, str]:
    """The resistance, the reactance, the size and the angle."""
    angle = "–" if value == 0 else f"{degrees(phase(value)):.1f}°"
    return _ohm(value.real), _ohm(value.imag), _ohm(abs(value)), angle


def _sample(measured: Measured) -> QIcon:
    pixmap = QPixmap(48, 48)
    pixmap.setDevicePixelRatio(3)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    measured.draw(painter, QPointF(8, 8))
    painter.end()
    return QIcon(pixmap)


class DistancePanel(QWidget):
    """The R-X diagram, the choice of the relay and the impedances."""

    markers_changed = Signal(int, object, str)  # of the relay at a place, and what was done
    graph_saved = Signal(str, object, object)  # the name, the places of the relays, the old one
    NO_RELAY = "The diagram has no distance relay in use."

    def __init__(self) -> None:
        super().__init__()
        self.chart = DistanceChart()
        self.relays = QComboBox()
        self.relays.setToolTip(tr("The distance relay, which a click in the diagram chooses too"))
        self.relays.activated.connect(lambda _: self._relay_chosen())
        self.others_menu = QMenu(self)
        self.others_menu.triggered.connect(lambda _: self._others_chosen())
        self.others_button = QToolButton(text=tr("Other relays"))
        self.others_button.setToolTip(
            tr("Relays to show with this one, each at the impedance that leads to it. "
               "Ctrl+click in the diagram chooses them too.")
        )  # fmt: skip
        self.others_button.setMenu(self.others_menu)
        self.others_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.function = QComboBox()
        for text, data in (("Automatic", None), ("Phase element (21)", "phase"),
                           ("Ground element (21N)", "ground")):  # fmt: skip
            self.function.addItem(tr(text), data)
        self.function.setToolTip(
            tr("The settings and impedances for faults between phases or to ground. "
               "Automatic takes those of the calculated fault.")
        )  # fmt: skip
        self.function.activated.connect(lambda _: self._update())
        self.fit_button = QToolButton(text=tr("Show all"))
        self.fit_button.setToolTip(
            tr("Show all zones again. The wheel zooms, and dragging moves the diagram.")
        )
        self.fit_button.clicked.connect(self.chart.fit)
        self.copy_button = QToolButton(text=tr("Copy"))
        self.copy_button.setToolTip(tr("Copy the graph as an image, for a document or a message"))
        self.export_button = QToolButton(text=tr("Export..."))
        self.export_button.setToolTip(tr("Save the diagram as PNG, SVG or PDF"))
        options = QHBoxLayout()
        options.setContentsMargins(8, 6, 8, 2)
        options.setSpacing(8)
        for widget in (self.relays, self.others_button, self.function):
            options.addWidget(widget)
        options.addStretch()
        for widget in (self.copy_button, self.export_button):
            options.addWidget(widget)
        below = QHBoxLayout()
        below.setContentsMargins(8, 2, 8, 4)
        below.setSpacing(10)
        self.zones_label = QLabel(tr("Zones"))
        below.addWidget(self.zones_label)
        self.zones = [QCheckBox(str(number)) for number in range(1, len(_ZONES) + 1)]
        for box in self.zones:
            box.setChecked(True)
            box.clicked.connect(lambda _: self._update())
            below.addWidget(box)
        below.addStretch()
        self.markers_menu = QMenu(self)
        self.markers_menu.aboutToShow.connect(self._fill_markers)
        self.markers_button = QToolButton(text=tr("Markers"))
        self.markers_button.setToolTip(
            tr("Points and lines of your own in the diagram. A right click in it adds one there.")
        )
        self.markers_button.setMenu(self.markers_menu)
        self.markers_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.saved_button = SavedGraphsButton()
        self.saved_button.chosen.connect(lambda graph: self.show_only(graph.relays))
        self.saved_button.saved.connect(
            lambda name, old: self.graph_saved.emit(
                name, tuple(one.characteristic.place for one in self.chart.relays), old
            )
        )
        below.addWidget(self.saved_button)
        below.addWidget(self.markers_button)
        below.addWidget(self.fit_button)
        self.chart.asked.connect(self._show_menu)
        self.chart.marker_chosen.connect(self._edit_marker)
        self.table = QTableWidget(0, 5)
        headers = "Impedance", "R", "X", "|Z|", "Angle"
        self.table.setHorizontalHeaderLabels([tr(headers[0]), *headers[1:4], tr(headers[4])])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(23)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setShowGrid(False)
        self.table.setIconSize(QSize(16, 16))
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setFixedHeight(23 * 3 + 32)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(options)
        layout.addLayout(below)
        self.note = QLabel(wordWrap=True)
        self.note.setContentsMargins(8, 0, 8, 4)
        layout.addWidget(self.note)
        layout.addWidget(self.chart, 1)
        layout.addWidget(self.table)
        self._diagram: SldDiagram | None = None
        self._all: dict[str, tuple[SldDistanceCharacteristic, ...]] = {}
        self._measured: tuple[SldDistanceRelay, ...] = ()
        self._groups: dict[int, int] = {}  # those that the breakers choose, by the relay's place
        self._moment = self._problem = ""
        self._automatic = "phase"  # the function that the fault asks for
        self._wanted = ""  # the label of the relay
        self._others: tuple[str, ...] = ()  # those of the relays with it
        self._update()

    def choice(self) -> tuple:
        """The relay, its function, the hidden zones and the other relays, for `choose`."""
        return self._wanted, self.function.currentIndex(), self._hidden(), self._others

    def choose(self, choice: tuple | None = None) -> None:
        self._wanted, function, hidden, self._others = choice or ("", 0, (), ())
        self.function.setCurrentIndex(function)
        for number, box in enumerate(self.zones, start=1):
            box.setChecked(number not in hidden)
        self.chart.view = None

    def _hidden(self) -> tuple[int, ...]:
        return tuple(n for n, box in enumerate(self.zones, start=1) if not box.isChecked())

    def show_diagram(
        self, diagram: SldDiagram | None, measured: Sequence[SldDistanceRelay] = (),
        moment: str = "",
    ) -> None:  # fmt: skip
        """The relays of a diagram, with what they measure in a fault at a moment."""
        self._measured, self._moment = tuple(measured), moment.lstrip(", ")
        if diagram is not self._diagram:
            self._diagram, self._all, self._problem, self._groups = diagram, {}, "", {}
            try:
                if diagram is not None:
                    self._all = {
                        function: sld_distance_characteristics(diagram, function)
                        for function in ("phase", "ground")
                    }
                    names = distinct_names(diagram, [c.place for c in self._all["phase"]])
                    self._all = {  # by names that the list can tell apart
                        function: tuple(replace(c, relay=names[c.place]) for c in found)
                        for function, found in self._all.items()
                    }
                    self._groups = other_groups(diagram)
            except (ArithmeticError, LookupError, ValueError) as error:
                self._all, self._problem = {}, str(error)
            relays = self._all.get("phase", ())
            self.relays.clear()
            for characteristic in relays:
                self.relays.addItem(characteristic.relay, characteristic.place)
        self._update()

    def has_relays(self) -> bool:
        return self.relays.count() > 0

    def show_places(self, places: Sequence[int]) -> bool:
        """The distance relays of these components, if there are any.

        The one that is shown already stays the first one, which the others are added to.
        """
        rows = [row for place in places if (row := self.relays.findData(place)) >= 0]
        if not rows:
            return False
        labels = [self.relays.itemText(row) for row in rows]
        first = self._wanted if self._wanted in labels else labels[0]
        self._others = tuple(label for label in labels if label != first)
        self._wanted = first
        self._update()
        return True

    def show_only(self, places: Sequence[int]) -> None:
        """These relays, with the first one of them as the one that the others are seen from."""
        rows = [row for place in places if (row := self.relays.findData(place)) >= 0]
        if rows:
            self._wanted, *others = (self.relays.itemText(row) for row in rows)
            self._others = tuple(others)
            self.chart.view = None
            self._update()

    def _others_chosen(self) -> None:
        chosen = [a.data() for a in self.others_menu.actions() if a.isChecked()]
        kept = [label for label in self._others if label in chosen]
        self._others = (*kept, *(label for label in chosen if label not in kept))
        self._update()

    def _relay_chosen(self) -> None:
        self._wanted = self.relays.currentText()
        self._others = tuple(label for label in self._others if label != self._wanted)
        self._update()

    def _placed(self, row: int) -> Placed:
        place = self._all["phase"][row].place
        measured = next((r for r in self._measured if r.place == place), None)
        automatic = measured.function if measured is not None else self._automatic
        function = self.function.currentData() or automatic
        measurement = getattr(measured, function) if measured is not None else None
        return Placed(self._all[function][row], measurement)

    # -- the markers of the first relay

    def _fill_markers(self) -> None:
        self.markers_menu.clear()
        add = self.markers_menu.addAction
        add(tr("Add a point...")).triggered.connect(
            lambda: self._add_marker(DistancePoint("", (0.0, 0.0)))
        )
        add(tr("Add a line...")).triggered.connect(
            lambda: self._add_marker(DistanceLine("", True, 0.0))
        )
        if self.chart.all_markers:
            self.markers_menu.addSeparator()
        for number, marker in enumerate(self.chart.all_markers):
            name = (marker.name or tr("(no name)")).replace("&", "&&")
            add(tr(f"Change {name}...")).triggered.connect(
                lambda _=False, number=number: self._edit_marker(number)
            )

    def _show_menu(self, at: QPointF, point) -> None:
        menu = self.menu_at(at)
        menu.exec(point)
        menu.deleteLater()

    def menu_at(self, at: QPointF) -> QMenu:
        """What can be done at a place of the diagram: with its marker, or with none there."""
        menu = QMenu(self)
        number = self.chart.marker_at(at)
        if number is not None:
            name = self.chart.all_markers[number].name.replace("&", "&&") or tr("(no name)")
            menu.addAction(tr(f"Change {name}...")).triggered.connect(
                lambda: self._edit_marker(number)
            )
            menu.addAction(tr(f"Remove {name}")).triggered.connect(
                lambda: self._put_marker(number, None)
            )
            return menu
        where, (_, scale) = self.chart.impedance_at(at), self.chart._seen()
        digits = max(0, 1 - floor(log10(scale)))  # as fine as the pointer
        r, x = (round(part, digits) + 0.0 for part in (where.real, where.imag))
        for text, marker in (
            (f"Point here (R = {r:.6g}, X = {x:.6g} Ω)...", DistancePoint("", (r, x))),
            (f"Vertical line here (R = {r:.6g} Ω)...", DistanceLine("", True, r)),
            (f"Horizontal line here (X = {x:.6g} Ω)...", DistanceLine("", False, x)),
        ):
            menu.addAction(tr(text)).triggered.connect(
                lambda _=False, marker=marker: self._add_marker(marker)
            )
        return menu

    def _add_marker(self, marker: Marker) -> None:
        dialog = MarkerDialog(marker, True, self)
        if dialog.exec():
            self._put_marker(None, dialog.marker())

    def _edit_marker(self, number: int) -> None:
        dialog = MarkerDialog(self.chart.all_markers[number], False, self)
        if dialog.exec():
            self._put_marker(number, None if dialog.removed else dialog.marker())

    def _put_marker(self, number: int | None, marker: Marker | None) -> None:
        """Add a marker, or change or remove the one with this number."""
        markers = list(self.chart.all_markers)
        if number is None:
            markers.append(marker)
        elif marker is None:
            del markers[number]
        else:
            markers[number] = marker
        what = "add" if number is None else "remove" if marker is None else "change"
        self.markers_changed.emit(self.relays.currentData(), tuple(markers), f"{what} marker")

    def _with_others(self, first: Placed) -> tuple[list[Placed], list[SldPathStep], str]:
        """The relays with the first one, what leads to them, and which ones cannot be there."""
        rows = [row for label in self._others if (row := self.relays.findText(label)) >= 0]
        more, rows = rows[MOST - 1 :], rows[: MOST - 1]
        others = [self._placed(row) for row in rows]
        if not others or self._diagram is None:
            return [first], [], ""
        try:
            paths = sld_distance_paths(
                self._diagram, first.characteristic.place, [o.characteristic.place for o in others]
            )
        except (ArithmeticError, LookupError, ValueError) as error:
            return [first], [], tr(str(error))
        placed, steps, apart = [replace(first, color=_RELAYS[0])], [], []
        for color, one, path in zip(_RELAYS[1:], others, paths):
            if path is None:
                apart.append(one.characteristic.relay)
                continue
            placed.append(replace(one, offset=path.impedance, factor=path.factor, color=color))
            steps += [step for step in path.steps if step not in steps]
        notes = []
        if apart:
            notes.append(tr(f"No line or transformer leads from {first.characteristic.relay} "
                            f"to {', '.join(apart)}."))  # fmt: skip
        if more:
            notes.append(tr(f"Only the first {MOST} relays are shown."))
        return (placed if len(placed) > 1 else [first]), steps, " ".join(notes)

    def _show_others(self, first: str) -> None:
        self.others_menu.clear()
        for row in range(self.relays.count()):
            label = self.relays.itemText(row)
            if label != first:
                action = self.others_menu.addAction(label.replace("&", "&&"))
                action.setCheckable(True)
                action.setChecked(label in self._others)
                action.setData(label)

    def _update(self) -> None:
        count = self.relays.count()
        if count and self.relays.currentText() != self._wanted:
            self.relays.setCurrentIndex(max(self.relays.findText(self._wanted), 0))
        self._automatic = next((r.function for r in self._measured), "phase")
        row = self.relays.currentIndex()
        placed: list[Placed] = []
        steps: list[SldPathStep] = []
        note = message = ""
        if row >= 0:
            placed, steps, note = self._with_others(self._placed(row))
        for widget in (self.relays, self.function, self.zones_label, self.fit_button,
                       self.markers_button, self.saved_button):  # fmt: skip
            widget.setVisible(count > 0)
        self.others_button.setVisible(count > 1)
        self._show_others(self.relays.currentText())
        self.note.setText(note)
        self.note.setVisible(bool(note))
        used = {zone.number for one in placed for zone in one.characteristic.zones}
        for number, box in enumerate(self.zones, start=1):
            box.setVisible(number in used)
        if not placed:
            message = tr(self._problem or self.NO_RELAY)
        elif not used and placed[0].measurement is None:
            names = ", ".join(one.characteristic.relay for one in placed)
            message = tr(f"No zone is set in {names}.")
        markers: Sequence[Marker] = ()
        if placed and self._diagram is not None:
            relay = self._diagram.components[placed[0].characteristic.place]
            markers = distance_markers(relay)
        self.chart.show_relays(
            placed, steps, self._hidden(), self._heading(placed), message, markers
        )
        saved = () if self._diagram is None else saved_graphs(self._diagram)
        self.saved_button.show_graphs(
            [graph for graph in saved if graph.kind != COORDINATION], bool(placed)
        )
        self._fill_table()
        for button in (self.copy_button, self.export_button, self.fit_button):
            button.setEnabled(bool(placed) and not message)

    def _heading(self, placed: Sequence[Placed]) -> str:
        """The function and the time; for one relay, its name and the zone that is active too."""
        if not placed:
            return ""
        function = placed[0].characteristic.function
        text = "" if len(placed) > 1 else f"{placed[0].characteristic.relay} "
        text += "(21N)" if function == "ground" else "(21)"
        measurement = placed[0].measurement
        if len(placed) == 1:
            place = placed[0].characteristic.place
            if place in self._groups:
                text += f" · {tr(f'settings group {self._groups[place]}')}"
            if measurement is None:
                return text
            if measurement.zone is not None:
                text += f" · {tr(f'zone {measurement.zone}')}"
                if measurement.time_s is not None:
                    text += f", {measurement.time_s:.4g} s"
            elif placed[0].impedances():
                text += f" · {tr('outside the zones')}"
        elif all(one.measurement is None for one in placed):
            return text
        return f"{text} · {self._moment}" if self._moment else text

    def _fill_table(self) -> None:
        """What each relay measures, at its own voltage."""
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        relays = [one for one in self.chart.relays if one.measurement is not None]
        self.table.setVisible(bool(relays))
        self.table.setRowCount(3 * len(relays))
        self.table.setFixedHeight(23 * (4 if len(relays) > 1 else 3) + 32)
        for number, one in enumerate(relays):
            there = {measured.number: measured for measured in one.impedances()}
            for phase_number, name in enumerate(_NAMES[one.characteristic.function]):
                row = 3 * number + phase_number
                measured = there.get(phase_number)
                icon = QIcon() if measured is None else _sample(measured)
                full = f"{one.characteristic.relay} {name}" if one.color else name
                self.table.setItem(row, 0, QTableWidgetItem(icon, full))
                texts = ("–",) * 4 if measured is None else _texts(measured.value)
                for column, text in enumerate(texts, start=1):
                    item = QTableWidgetItem(text)
                    item.setTextAlignment(right)
                    self.table.setItem(row, column, item)

    def change_colors(self) -> None:
        self._fill_table()
        self.chart.update()
