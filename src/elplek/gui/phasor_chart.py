"""The diagram of the phasors of the selected components, and its panel.

The currents and the voltages have a circle each, with the same directions for the angles. A
phase or sequence has the same color at all components, and each component has its own kind
of line.
"""

from __future__ import annotations

from cmath import phase
from collections.abc import Sequence
from dataclasses import dataclass
from math import cos, degrees, floor, log10, radians, sin

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QFontMetricsF, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .document import DocumentWidget
from .language import tr
from .phasors import Phasors
from .study import quantity
from .theme import tone

_INK, _QUIET, _GRID, _MINOR = "#191919", "#666666", "#D5DAE1", "#EEF0F4"
_PHASES = ("#257DE0", "#F47230", "#00B894")
_SEQUENCES = ("#6A4CE2", "#F2A600", "#008A17")
_STYLES = (
    Qt.PenStyle.SolidLine,
    Qt.PenStyle.DashLine,
    Qt.PenStyle.DotLine,
    Qt.PenStyle.DashDotLine,
    Qt.PenStyle.DashDotDotLine,
)
MOST = len(_STYLES)  # components or terminals in a circle
_CIRCLES = (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10)
_NOTHING = 1e-6  # of the largest value: what the calculation leaves of a zero
_SHORT = 8  # pixels
_ROW = 17


@dataclass(frozen=True)
class Arrow:
    """A phasor as it is drawn. ``short`` is its name without that of the component."""

    name: str
    short: str
    value: complex
    unit: str
    color: str
    style: Qt.PenStyle

    def pen(self, width: float = 2.0) -> QPen:
        pen = QPen(tone(self.color), width, self.style)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        return pen

    def texts(self) -> tuple[str, str]:
        """The size and the angle, if there is one."""
        size = quantity(abs(self.value), self.unit)
        return size, "" if self.value == 0 else f"{degrees(phase(self.value)):.1f}°"


def arrows(entries: Sequence[Phasors], sequences: bool, between: bool) -> list[Arrow]:
    """Three for each entry: its phases, its voltages between phases or its sequences."""
    found = []
    for unit, letter in (("A", "I"), ("V", "U")):
        own = [entry for entry in entries if entry.unit == unit][:MOST]
        sets = []
        for entry in own:
            if sequences:
                sets.append(entry.sequences())
            else:
                sets.append(entry.between_phases() if between and unit == "V" else entry.phases)
        largest = max((abs(value) for values in sets for value in values), default=0.0)
        if sequences:
            names, colors = "120", _SEQUENCES
        else:
            names, colors = ("ab", "bc", "ca") if between and unit == "V" else "abc", _PHASES
        for entry, values, style in zip(own, sets, _STYLES):
            for value, name, color in zip(values, names, colors):
                short = letter + name
                if abs(value) <= _NOTHING * largest:
                    value = 0j
                found.append(
                    Arrow(f"{entry.name} {short}", short, value, unit, color, style)
                )  # fmt: skip
    return found


def _circle(largest: float) -> float:
    """The value of the outer circle."""
    if largest <= 0:
        return 1.0
    power = 10.0 ** floor(log10(largest) + 1e-9)
    return next(n * power for n in _CIRCLES if n * power >= largest * (1 - 1e-9))


class PhasorChart(DocumentWidget):
    """Draws the circles of the currents and of the voltages, those that there are."""

    TITLE = "Phasors"

    def __init__(self) -> None:
        super().__init__()
        self.arrows: tuple[Arrow, ...] = ()
        self.message = self.heading = ""
        self.values = False  # below the circles, where there is no table
        self.setMinimumSize(260, 200)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(460, 420)

    def show_arrows(self, arrows: Sequence[Arrow], message: str = "", heading: str = "") -> None:
        self.arrows, self.message, self.heading = tuple(arrows), message, heading
        self.update()

    def groups(self) -> list[tuple[str, list[Arrow]]]:
        titles = (("Currents", "A"), ("Voltages", "V"))
        groups = [(title, [a for a in self.arrows if a.unit == unit]) for title, unit in titles]
        found = []
        for title, own in groups:
            if 0 < len(own) <= 3:
                title += f" of {own[0].name.removesuffix(own[0].short).rstrip()}"
            if own:
                found.append((tr(title), own))
        return found

    def for_document(self) -> PhasorChart:
        """The same diagram in a fixed size, with the values below it."""
        chart = PhasorChart()
        chart.setFont(self.font())
        chart.values = True
        chart.show_arrows(self.arrows, self.message, self.heading)
        groups = self.groups()
        rows = max((len(own) for _, own in groups), default=0)
        chart.resize(380 * max(len(groups), 1), 24 + 380 + _ROW * rows + 16)
        return chart

    def draw(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), tone("white"))
        groups = self.groups()
        if not groups:
            painter.setPen(tone(_QUIET))
            painter.setFont(self._font(13))
            flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
            painter.drawText(self.rect().adjusted(24, 24, -24, -24), int(flags), self.message)
            return
        painter.setPen(tone(_QUIET))
        painter.setFont(self._font())
        middle = Qt.AlignmentFlag.AlignCenter
        painter.drawText(QRectF(0, 4, self.width(), 18), middle, self.heading)
        width, height = self.width(), self.height() - 24
        if self.values:
            height = 380
        across = self.values or width >= height
        for number, (title, own) in enumerate(groups):
            if across:
                part = width / len(groups)
                box = QRectF(number * part, 24, part, height)
            else:
                part = height / len(groups)
                box = QRectF(0, 24 + number * part, width, part)
            self._draw_circle(painter, box, title, own)
            if self.values:
                self._draw_values(painter, QRectF(box.left(), box.bottom(), box.width(), 0), own)

    def _draw_circle(
        self, painter: QPainter, box: QRectF, title: str, own: Sequence[Arrow]
    ) -> None:
        painter.setFont(self._font(12, True))
        painter.setPen(tone(_INK))
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        painter.drawText(QRectF(box.left() + 10, box.top(), box.width() - 10, 18), left, title)
        center = QPointF(box.center().x(), box.center().y() + 4)
        radius = max(min(box.width() / 2 - 40, box.height() / 2 - 26), 10)
        full = _circle(max(abs(arrow.value) for arrow in own))
        unit = own[0].unit

        def at(angle: float, distance: float) -> QPointF:
            return QPointF(
                center.x() + distance * cos(angle), center.y() - distance * sin(angle)
            )  # fmt: skip

        for step in range(12):
            axis = step % 3 == 0
            painter.setPen(QPen(tone(_GRID if axis else _MINOR), 1))
            painter.drawLine(center, at(radians(30 * step), radius))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for part in (0.25, 0.5, 0.75, 1.0):
            painter.setPen(QPen(tone(_MINOR if part in (0.25, 0.75) else _GRID), 1))
            painter.drawEllipse(center, part * radius, part * radius)
        painter.setFont(self._font())
        painter.setPen(tone(_QUIET))
        middle = Qt.AlignmentFlag.AlignCenter
        taken: list[QRectF] = []  # by texts
        for angle, text in ((0, "0°"), (90, "90°"), (180, "180°"), (270, "-90°")):
            place = at(radians(angle), radius + (20 if angle % 180 == 0 else 10))
            taken.append(QRectF(place.x() - 14, place.y() - 7, 28, 14))
            painter.drawText(taken[-1].adjusted(-6, -1, 6, 1), middle, text)
        if not any(arrow.value for arrow in own):
            painter.drawText(QRectF(center.x() - 60, center.y() - 24, 120, 16), middle,
                             tr("All zero"))  # fmt: skip
            return
        for part in (0.5, 1.0):  # what the circles are, between two of the lines
            place = at(radians(-75), part * radius)
            text = quantity(part * full, unit)
            width = QFontMetricsF(self._font()).horizontalAdvance(text) + 4
            label = QRectF(place.x() - width / 2, place.y() - 7, width, 14)
            painter.fillRect(label, tone("white", 215))
            painter.drawText(label, middle, text)
            taken.append(label)
        for arrow in sorted(own, key=lambda arrow: -abs(arrow.value)):  # the short ones on top
            if arrow.value:
                self._draw_arrow(painter, arrow, center, abs(arrow.value) / full * radius)
        self._draw_names(painter, own, box, at, radius / full, taken)

    def _draw_arrow(
        self, painter: QPainter, arrow: Arrow, center: QPointF, length: float
    ) -> None:
        angle = phase(arrow.value)
        along, beside = (cos(angle), -sin(angle)), (sin(angle), cos(angle))
        head = min(9.0, length)

        def at(distance: float, side: float) -> QPointF:
            return QPointF(
                center.x() + distance * along[0] + side * beside[0],
                center.y() + distance * along[1] + side * beside[1],
            )

        painter.setPen(arrow.pen())
        painter.drawLine(center, at(length - head, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tone(arrow.color))
        back, half = length - head, 0.45 * head
        painter.drawPolygon(QPolygonF([at(length, 0), at(back, half), at(back, -half)]))
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_names(
        self, painter: QPainter, own: Sequence[Arrow], box: QRectF, at, scale, taken
    ) -> None:
        """The names near the ends of the phasors, where there is room.

        Those that are too short to be seen have none. All are in the table.
        """
        font = self._font(11, True)
        painter.setFont(font)
        metrics = QFontMetricsF(font)
        several = len(own) > 3
        moves = [(out, aside) for out in range(0, 43, 7) for aside in range(-42, 43, 14)]
        moves.sort(key=lambda move: abs(move[0]) + abs(move[1]))
        for arrow in sorted(own, key=lambda arrow: -abs(arrow.value)):
            angle, length = phase(arrow.value), abs(arrow.value) * scale
            if length < _SHORT:
                continue
            text = arrow.name if several else arrow.short
            width = metrics.horizontalAdvance(text) + 4
            for out, aside in moves:
                place = at(angle, length + 9 + abs(cos(angle)) * width / 2 + out)
                place += QPointF(aside * sin(angle), aside * cos(angle))
                label = QRectF(place.x() - width / 2, place.y() - 7, width, 14)
                label.moveLeft(min(max(label.left(), box.left() + 2), box.right() - width - 2))
                label.moveTop(min(max(label.top(), box.top() + 18), box.bottom() - 15))
                if not any(label.intersects(other) for other in taken):
                    break
            else:
                continue  # there is no room, but the table has it
            taken.append(label)
            painter.fillRect(label, tone("white", 215))
            painter.setPen(tone(_INK))
            painter.drawText(label, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_values(self, painter: QPainter, box: QRectF, own: Sequence[Arrow]) -> None:
        painter.setFont(self._font())
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        for number, arrow in enumerate(own):
            line = QRectF(box.left() + 30, box.top() + 8 + _ROW * number, box.width() - 60, _ROW)
            painter.setPen(arrow.pen())
            y = line.center().y()
            painter.drawLine(QPointF(line.left(), y), QPointF(line.left() + 22, y))
            size, angle = arrow.texts()
            painter.setPen(tone(_INK))
            painter.drawText(line.adjusted(30, 0, -130, 0), left, arrow.name)
            painter.drawText(line.adjusted(0, 0, -60, 0), right, size)
            painter.drawText(line, right, angle)


def _sample(arrow: Arrow) -> QIcon:
    pixmap = QPixmap(66, 30)
    pixmap.setDevicePixelRatio(3)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setPen(arrow.pen(2.4))
    painter.drawLine(QPointF(0, 5), QPointF(22, 5))
    painter.end()
    return QIcon(pixmap)


class PhasorPanel(QWidget):
    """The diagram, its options and the values."""

    def __init__(self) -> None:
        super().__init__()
        self.chart = PhasorChart()
        self.kind = QComboBox()
        self.kind.addItems([tr("Phases a, b, c"), tr("Sequences 1, 2, 0")])
        self.kind.setToolTip(tr("The phases, or the positive, negative and zero sequences"))
        self.kind.activated.connect(lambda _: self._update())
        self.between = QCheckBox(tr("Voltages between phases"))
        self.between.clicked.connect(lambda _: self._update())
        self.copy_button = QToolButton(text=tr("Copy"))
        self.copy_button.setToolTip(tr("Copy the diagram as an image, for a document or a message"))
        self.export_button = QToolButton(text=tr("Export..."))
        self.export_button.setToolTip(tr("Save the diagram as PNG, SVG or PDF"))
        options = QHBoxLayout()
        options.setContentsMargins(8, 6, 8, 6)
        options.setSpacing(12)
        for widget in (self.kind, self.between):
            options.addWidget(widget)
        options.addStretch()
        for widget in (self.copy_button, self.export_button):
            options.addWidget(widget)
        self.table = QTableWidget(0, 3)
        headers = "Phasor", "Size (rms)", "Angle"
        self.table.setHorizontalHeaderLabels([tr(header) for header in headers])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(23)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setShowGrid(False)
        self.table.setIconSize(QSize(22, 10))
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setMinimumHeight(23 * 2 + 34)
        self.table.setMaximumHeight(23 * 6 + 34)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(options)
        layout.addWidget(self.chart, 3)
        layout.addWidget(self.table, 2)
        self._entries: tuple[Phasors, ...] = ()
        self._message = self._heading = ""
        self._update()

    def show_phasors(
        self, entries: Sequence[Phasors], message: str = "", heading: str = ""
    ) -> None:
        self._entries, self._message, self._heading = tuple(entries), message, heading
        self._update()

    def _update(self) -> None:
        sequences = self.kind.currentIndex() == 1
        self.between.setEnabled(not sequences)
        found = arrows(self._entries, sequences, self.between.isChecked())
        heading = self._heading
        for unit in "AV":
            if sum(entry.unit == unit for entry in self._entries) > MOST:
                heading = tr(f"{self._heading} — only the first {MOST} of the selection")
        self.chart.show_arrows(found, tr(self._message), heading)
        self.table.setVisible(bool(found))
        self.table.setRowCount(len(found))
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        for row, arrow in enumerate(found):
            name = QTableWidgetItem(_sample(arrow), arrow.name)
            self.table.setItem(row, 0, name)
            for column, text in enumerate(arrow.texts(), start=1):
                item = QTableWidgetItem(text)
                item.setTextAlignment(right)
                self.table.setItem(row, column, item)
        self.copy_button.setEnabled(bool(found))
        self.export_button.setEnabled(bool(found))
