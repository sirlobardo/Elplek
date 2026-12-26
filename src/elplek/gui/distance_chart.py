"""The R-X diagram of a distance relay, and its panel.

It has the zones of the relay, the impedance of its line and, after a fault, the three
impedances that the relay measures. Resistance and reactance have the same scale, so that the
circles are round and the angles are right.
"""

from __future__ import annotations

from cmath import phase
from collections.abc import Sequence
from dataclasses import dataclass
from math import ceil, cos, degrees, floor, hypot, log10, pi, radians, sin

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QFontMetricsF, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..sld import SldDiagram
from ..sld_distance_relays import (
    SldDistanceCharacteristic,
    SldDistanceMeasurement,
    SldDistanceRelay,
    SldDistanceZone,
    sld_distance_characteristics,
)
from ..sld_relay_groups import _DISTANCE_ROWS, sld_relay_parameter_groups
from .document import DocumentWidget
from .language import tr
from .theme import tone

_INK, _QUIET, _GRID, _MINOR = "#191919", "#666666", "#D5DAE1", "#EEF0F4"
_ZONES = ("#EC4647", "#F2A600", "#008A17", "#6A4CE2", "#EE7FAC")
_PHASES = ("#257DE0", "#F47230", "#00B894")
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
class Measured:
    """One of the impedances of a relay. ``number`` is that of the phase, from 0 to 2."""

    name: str
    number: int
    value: complex

    def draw(self, painter: QPainter, at: QPointF, size: float = 5.0) -> None:
        """Its mark: each phase has a color and a shape."""
        painter.setPen(QPen(tone("white"), 1.5))
        painter.setBrush(tone(_PHASES[self.number]))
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
    """Draws a characteristic and what the relay measures.

    The wheel changes the scale at the pointer, dragging moves the diagram, and a double click
    shows all of it again.
    """

    TITLE = "R-X diagram"

    def __init__(self) -> None:
        super().__init__()
        self.characteristic: SldDistanceCharacteristic | None = None
        self.measurement: SldDistanceMeasurement | None = None
        self.hidden: frozenset[int] = frozenset()  # numbers of zones
        self.heading = self.message = ""
        self.values = False  # below the diagram, where there is no table
        self.view: tuple[complex, float] | None = None  # the middle and the ohm of a pixel
        self.pointer: QPointF | None = None
        self._dragged: QPointF | None = None
        self.setMouseTracking(True)
        self.setMinimumSize(260, 220)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(460, 460)

    def show_relay(
        self,
        characteristic: SldDistanceCharacteristic | None,
        measurement: SldDistanceMeasurement | None = None,
        hidden: Sequence[int] = (),
        heading: str = "",
        message: str = "",
    ) -> None:
        """The part that is seen stays the same until another relay or function is shown."""
        before = self.characteristic
        same = characteristic is not None and before is not None and (
            before.relay == characteristic.relay and before.function == characteristic.function
        )
        if not same:
            self.view = None
        self.characteristic, self.measurement = characteristic, measurement
        self.hidden, self.heading, self.message = frozenset(hidden), heading, message
        self.update()

    def fit(self) -> None:
        self.view = None
        self.update()

    # -- the places

    def zones(self) -> list[SldDistanceZone]:
        """Those that are shown, the smallest first."""
        if self.characteristic is None:
            return []
        return [z for z in self.characteristic.zones if z.number not in self.hidden]

    def impedances(self) -> list[Measured]:
        """What the relay measures, without the phases that have nearly no current."""
        if self.characteristic is None or self.measurement is None:
            return []
        names = _NAMES[self.characteristic.function]
        return [
            Measured(name, number, value)
            for number, (name, value) in enumerate(zip(names, self.measurement.impedances))
            if value is not None and abs(value) < _NO_CURRENT
        ]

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
        points = [0j]
        for zone in self.zones():
            points += outline(zone)
        if self.characteristic is not None:
            points.append(self.characteristic.line)
        reach = max(map(abs, points))
        more = [measured.value for measured in self.impedances()]
        if self.characteristic is not None:
            for zone in self.characteristic.out_of_step_zones:
                more += zone.corners
            for load in self.characteristic.load_zones:
                more += [
                    load.radius * complex(cos(radians(a)), sin(radians(a))) for a in load.angles
                ]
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

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._dragged = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self.fit()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.pointer = None
        self.update()

    # -- the drawing

    def for_document(self) -> DistanceChart:
        """The same part of the diagram in a fixed size, with the values below it."""
        chart = DistanceChart()
        chart.setFont(self.font())
        chart.values = True
        chart.show_relay(self.characteristic, self.measurement, tuple(self.hidden), self.heading,
                         self.message)  # fmt: skip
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
        painter.setPen(tone(_INK))
        painter.setFont(self._font(12, True))
        painter.drawText(QRectF(8, 4, self.width() - 16, 20), _MIDDLE, self.heading)
        self._draw_grid(painter, area)
        painter.save()
        painter.setClipRect(area)
        self._draw_other_zones(painter, area)
        self._draw_zones(painter)
        self._draw_line(painter)
        painter.restore()
        taken = self._draw_impedances(painter, area)
        self._draw_names(painter, area, taken)
        if self.values:
            self._draw_values(painter, area)
        self._draw_reading(painter, area)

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
        active = self.measurement.zone if self.measurement is not None else None
        for zone in reversed(self.zones()):
            chosen = zone.number == active
            color = _ZONES[zone.number - 1]
            painter.setPen(QPen(tone(color), 2.6 if chosen else 1.6))
            painter.setBrush(tone(color, 38) if chosen else Qt.BrushStyle.NoBrush)
            if zone.radius:
                radius = zone.radius / self._seen()[1]
                painter.drawEllipse(self.place(zone.center), radius, radius)
            elif any(zone.corners):
                painter.drawPolygon(QPolygonF([self.place(corner) for corner in zone.corners]))
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_line(self, painter: QPainter) -> None:
        if self.characteristic.line:
            pen = QPen(tone(_INK), 2.6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(self.place(0j), self.place(self.characteristic.line))

    def _draw_impedances(self, painter: QPainter, area: QRectF) -> list[QRectF]:
        """Their marks, or an arrow at the border to one that is farther away."""
        taken, groups = [], []
        for measured in self.impedances():
            at = self.place(measured.value)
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
            text = ", ".join(measured.name for measured, _ in own)
            if not inside:
                text += f" {_ohm(abs(own[0][0].value))}"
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
        painter.setBrush(tone(_PHASES[measured.number]))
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
        around = {  # from the end of the zone, where it is away from the others
            z.number: [self.place(p) for p in sorted(outline(z), key=abs, reverse=True)]
            for z in self.zones()
        }
        line = self.characteristic.line
        others = [self.place(line * part / 40) for part in range(41)] if line else []

        def put(text: str, points: Sequence[QPointF], covered: Sequence[QPointF], ink) -> None:
            width = metrics.horizontalAdvance(text) + 6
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
            painter.setPen(ink)
            painter.drawText(best[1], _MIDDLE, text)

        if line:
            end = self.place(line)
            spots = [end + QPointF(x, y) for x, y in ((0, -12), (24, 0), (-24, 0), (0, 12))]
            every = [point for points in around.values() for point in points]
            put(tr("Line"), spots, every, tone(_INK))
        for zone in self.zones():
            covered = [p for n, points in around.items() if n != zone.number for p in points]
            put(f"Z{zone.number} · {zone.time_s:.4g} s", around[zone.number], covered + others,
                tone(_INK))  # fmt: skip

    def _draw_values(self, painter: QPainter, area: QRectF) -> None:
        painter.setFont(self._font())
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        for row, measured in enumerate(self.impedances()):
            y = area.bottom() + _BOTTOM + 6 + _ROW * row
            measured.draw(painter, QPointF(area.left() + 8, y + _ROW / 2), 4.5)
            painter.setPen(tone(_INK))
            r, x, size, angle = _texts(measured.value)
            text = f"{measured.name} = {size} ∠ {angle}   (R = {r}, X = {x})"
            painter.drawText(QRectF(area.left() + 22, y, area.width() - 22, _ROW), left, text)

    def reading(self) -> tuple[complex, SldDistanceZone | None] | None:
        """The impedance at the pointer and the zone that it would be in."""
        if self.pointer is None or self.characteristic is None or self._dragged is not None:
            return None
        if self.message or not self.area().contains(self.pointer):
            return None
        impedance = self.impedance_at(self.pointer)
        return impedance, self.characteristic.zone_at(impedance)

    def _draw_reading(self, painter: QPainter, area: QRectF) -> None:
        found = self.reading()
        if found is None:
            return
        impedance, zone = found
        r, x, size, angle = _texts(impedance)
        lines = [f"R {r}   X {x}", f"{size} ∠ {angle}"]
        lines.append(tr("outside the zones") if zone is None
                     else f"{tr(f'zone {zone.number}')}, {zone.time_s:.4g} s")  # fmt: skip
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


def _other_groups(diagram: SldDiagram) -> dict[int, int]:
    """The groups of settings of the relays for which breakers choose another one."""
    found = {}
    relays = zip(diagram.components, sld_relay_parameter_groups(diagram).components)
    for place, (own, chosen) in enumerate(relays):
        if own.kind in _DISTANCE_ROWS:
            row = _DISTANCE_ROWS[own.kind][0]
            if own.parameters[row] != chosen.parameters[row]:
                found[place] = round(chosen.parameters[row])
    return found


class DistancePanel(QWidget):
    """The R-X diagram, the choice of the relay and the impedances."""

    NO_RELAY = "The diagram has no distance relay in use."

    def __init__(self) -> None:
        super().__init__()
        self.chart = DistanceChart()
        self.relays = QComboBox()
        self.relays.setToolTip(tr("The distance relay, which a click in the diagram chooses too"))
        self.relays.activated.connect(lambda _: self._relay_chosen())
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
        for widget in (self.relays, self.function):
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
        below.addWidget(self.fit_button)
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
        layout.addWidget(self.chart, 1)
        layout.addWidget(self.table)
        self._diagram: SldDiagram | None = None
        self._all: dict[str, tuple[SldDistanceCharacteristic, ...]] = {}
        self._measured: tuple[SldDistanceRelay, ...] = ()
        self._groups: dict[int, int] = {}  # those that the breakers choose, by the relay's place
        self._moment = self._problem = ""
        self._wanted = ""  # the label of the relay
        self._update()

    def choice(self) -> tuple:
        """The relay, its function and the hidden zones, for `choose`."""
        return self._wanted, self.function.currentIndex(), self._hidden()

    def choose(self, choice: tuple | None = None) -> None:
        self._wanted, function, hidden = choice or ("", 0, ())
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
                    self._groups = _other_groups(diagram)
            except (ArithmeticError, LookupError, ValueError) as error:
                self._all, self._problem = {}, str(error)
            relays = self._all.get("phase", ())
            self.relays.clear()
            for characteristic in relays:
                self.relays.addItem(characteristic.relay or "–", characteristic.place)
        self._update()

    def has_relays(self) -> bool:
        return self.relays.count() > 0

    def show_places(self, places: Sequence[int]) -> bool:
        """The first of these components that is a distance relay, if there is one."""
        for place in places:
            row = self.relays.findData(place)
            if row >= 0:
                self.relays.setCurrentIndex(row)
                self._relay_chosen()
                return True
        return False

    def _relay_chosen(self) -> None:
        self._wanted = self.relays.currentText()
        self._update()

    def _update(self) -> None:
        count = self.relays.count()
        if count and self.relays.currentText() != self._wanted:
            self.relays.setCurrentIndex(max(self.relays.findText(self._wanted), 0))
        measured = characteristic = None
        row = self.relays.currentIndex()
        if row >= 0:
            label = self._all["phase"][row].relay
            measured = next((r for r in self._measured if r.relay == label), None)
            automatic = measured.function if measured is not None else "phase"
            characteristic = self._all[self.function.currentData() or automatic][row]
        for widget in (self.relays, self.function, self.zones_label, self.fit_button):
            widget.setVisible(count > 0)
        used = {zone.number for zone in characteristic.zones} if characteristic else set()
        for number, box in enumerate(self.zones, start=1):
            box.setVisible(number in used)
        measurement, message = None, ""
        if characteristic is None:
            message = tr(self._problem or self.NO_RELAY)
        else:
            if measured is not None:
                measurement = getattr(measured, characteristic.function)
            if not characteristic.zones and measurement is None:
                message = tr(f"No zone is set in {characteristic.relay}.")
        self.chart.show_relay(characteristic, measurement, self._hidden(), message=message)
        if characteristic is not None:
            self.chart.heading = self._heading(characteristic, measurement)
        self._fill_table()
        drawn = characteristic is not None and not message
        for button in (self.copy_button, self.export_button, self.fit_button):
            button.setEnabled(drawn)

    def _heading(
        self, characteristic: SldDistanceCharacteristic, measurement: SldDistanceMeasurement | None
    ) -> str:
        code = "21N" if characteristic.function == "ground" else "21"
        text = f"{characteristic.relay} ({code})"
        if characteristic.place in self._groups:
            text += f" · {tr(f'settings group {self._groups[characteristic.place]}')}"
        if measurement is None:
            return text
        if measurement.zone is not None:
            text += f" · {tr(f'zone {measurement.zone}')}"
            if measurement.time_s is not None:
                text += f", {measurement.time_s:.4g} s"
        elif self.chart.impedances():
            text += f" · {tr('outside the zones')}"
        return f"{text} · {self._moment}" if self._moment else text

    def _fill_table(self) -> None:
        chart = self.chart
        self.table.setVisible(chart.measurement is not None)
        if chart.measurement is None or chart.characteristic is None:
            self.table.setRowCount(0)
            return
        there = {measured.number: measured for measured in chart.impedances()}
        self.table.setRowCount(3)
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        for number, name in enumerate(_NAMES[chart.characteristic.function]):
            measured = there.get(number)
            icon = QIcon() if measured is None else _sample(measured)
            self.table.setItem(number, 0, QTableWidgetItem(icon, name))
            texts = ("–",) * 4 if measured is None else _texts(measured.value)
            for column, text in enumerate(texts, start=1):
                item = QTableWidgetItem(text)
                item.setTextAlignment(right)
                self.table.setItem(number, column, item)

    def change_colors(self) -> None:
        self._fill_table()
        self.chart.update()
