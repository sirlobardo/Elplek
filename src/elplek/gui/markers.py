"""The window for a marker of the R-X diagram, and what the markers look like."""

from __future__ import annotations

from cmath import phase, rect
from dataclasses import replace
from math import degrees, radians

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from ..sld_distance_markers import SYMBOLS, DistanceLine, DistancePoint, Marker
from .edit import encoded
from .language import tr
from .settings import number
from .theme import tone

_SHAPES = 5
_POINT_COLORS = ("#DC2626", "#2563EB", "#191919")  # red, blue and black, as in Elplek
# for the sixteen of ``gColor``, those of the window that are nearest
LINE_COLORS = (
    "#DC2626", "#16A34A", "#2563EB", "#191919", "#C026D3", "#0891B2", "#EA580C", "#94A3B8",
    "#1D4ED8", "#15803D", "#B91C1C", "#64748B", "#A21CAF", "#475569", "#EAB308", "#008A17",
)  # fmt: skip


def draw_symbol(painter: QPainter, at: QPointF, symbol: int) -> None:
    """``DrawMark``: a circle or a square, alone or with a cross."""
    color, shape = divmod(min(max(symbol, 1), SYMBOLS) - 1, _SHAPES)
    painter.setPen(QPen(tone(_POINT_COLORS[color]), 1.6))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    size = 5.5 if shape < 2 else 4.2
    box = QRectF(at.x() - size, at.y() - size, 2 * size, 2 * size)
    if shape in (1, 3):
        painter.drawRect(box)
    else:
        painter.drawEllipse(box)
    if shape >= 2:
        arms = ((1, 0), (0, 1)) if shape < 4 else ((1, 1), (1, -1))
        for x, y in arms:
            arm = QPointF(6.5 * x, 6.5 * y)
            painter.drawLine(at - arm, at + arm)


def _icon(symbol: int | None, color: int | None = None) -> QIcon:
    picture = QPixmap(20, 20)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if symbol is not None:
        draw_symbol(painter, QPointF(10, 10), symbol)
    else:
        painter.setPen(QPen(tone(LINE_COLORS[color - 1]), 4))
        painter.drawLine(1, 10, 19, 10)
    painter.end()
    return QIcon(picture)


class MarkerDialog(QDialog):
    """What a marker is, where it is and how it looks."""

    def __init__(self, marker: Marker, new: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.removed = False
        self._first = marker
        point = isinstance(marker, DistancePoint)
        title = "point" if point else "line"
        self.setWindowTitle(tr(f"New {title}" if new else f"Change the {title}"))
        self.name = QLineEdit(marker.name, placeholderText=tr("No name"))
        self.form = form = QFormLayout()
        form.addRow(tr("Name"), self.name)
        self.r, self.x, self.size, self.angle = (QLineEdit() for _ in range(4))
        self.at, self.start, self.end = (QLineEdit() for _ in range(3))
        self.direction, self.look, self.function = QComboBox(), QComboBox(), QComboBox()
        self.width_box = QComboBox()
        self.look.setIconSize(QSize(20, 20))
        self._polar = point and marker.polar
        if point:
            self.r.setText(f"{marker.impedance.real:.6g}")
            self.x.setText(f"{marker.impedance.imag:.6g}")
            if marker.polar:
                self.size.setText(f"{marker.values[0]:g}")
                self.angle.setText(f"{marker.values[1]:g}")
            else:
                self._to_polar()
            self.r.textEdited.connect(self._to_polar)
            self.x.textEdited.connect(self._to_polar)
            self.size.textEdited.connect(self._to_rectangular)
            self.angle.textEdited.connect(self._to_rectangular)
            form.addRow("R (Ω)", self.r)
            form.addRow("X (Ω)", self.x)
            form.addRow("|Z| (Ω)", self.size)
            form.addRow(tr("Angle (°)"), self.angle)
            for symbol in range(1, SYMBOLS + 1):
                self.look.addItem(_icon(symbol), "", symbol)
            self.look.setCurrentIndex(self.look.findData(marker.symbol))
            form.addRow(tr("Symbol"), self.look)
        else:
            self.direction.addItem(tr("Vertical, at a resistance"), True)
            self.direction.addItem(tr("Horizontal, at a reactance"), False)
            self.direction.setCurrentIndex(self.direction.findData(marker.vertical))
            self.direction.currentIndexChanged.connect(self._name_axes)
            form.addRow(tr("Line"), self.direction)
            for box, value in ((self.at, marker.at), (self.start, marker.start),
                               (self.end, marker.end)):  # fmt: skip
                box.setText(f"{value:g}")
                form.addRow(" ", box)
            for color in range(1, len(LINE_COLORS) + 1):
                self.look.addItem(_icon(None, color), "", color)
            self.look.setCurrentIndex(max(self.look.findData(marker.color), 0))
            form.addRow(tr("Color"), self.look)
            for width in range(1, 6):
                self.width_box.addItem(str(width), width)
            self.width_box.setCurrentIndex(max(self.width_box.findData(marker.width), 0))
            form.addRow(tr("Thickness"), self.width_box)
            self._name_axes()
        for text, data in (("Phase and ground", "both"), ("Phase element (21)", "21"),
                           ("Ground element (21N)", "21N")):  # fmt: skip
            self.function.addItem(tr(text), data)
        self.function.setCurrentIndex(self.function.findData(marker.function))
        form.addRow(tr("Shown with"), self.function)
        self.problem = QLabel(objectName="problem", wordWrap=True)
        self.problem.hide()
        standard = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(standard.Ok | standard.Cancel)
        buttons.button(standard.Ok).setText(tr("Add" if new else "Use"))
        buttons.button(standard.Cancel).setText(tr("Cancel"))
        if not new:
            remove = buttons.addButton(tr("Remove"), QDialogButtonBox.ButtonRole.DestructiveRole)
            remove.clicked.connect(self._remove)
        buttons.accepted.connect(self._check)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.problem)
        layout.addWidget(buttons)
        self.name.setFocus()

    def _name_axes(self, *_) -> None:
        across, along = ("R", "X") if self.direction.currentData() else ("X", "R")
        for box, text in ((self.at, f"{across} (Ω)"), (self.start, tr(f"From {along} (Ω)")),
                          (self.end, tr(f"To {along} (Ω)"))):  # fmt: skip
            self.form.labelForField(box).setText(text)

    def _to_polar(self, *_) -> None:
        """|Z| and the angle follow R and X; an unfinished number changes nothing."""
        self._polar = False
        try:
            value = complex(number(self.r.text()), number(self.x.text()))
        except ValueError:
            return
        self.size.setText(f"{abs(value):.6g}")
        self.angle.setText(f"{degrees(phase(value)):.6g}")

    def _to_rectangular(self, *_) -> None:
        self._polar = True
        try:
            value = rect(number(self.size.text()), radians(number(self.angle.text())))
        except ValueError:
            return
        self.r.setText(f"{value.real:.6g}")
        self.x.setText(f"{value.imag:.6g}")

    def marker(self) -> Marker:
        name, function = self.name.text().strip(), self.function.currentData()
        if "\\" in name or ";" in name:
            raise ValueError("The name of a marker cannot have \\ or ;")
        encoded(name)
        if isinstance(self._first, DistancePoint):
            boxes = (self.size, self.angle) if self._polar else (self.r, self.x)
            first, second = (number(box.text()) for box in boxes)
            return replace(
                self._first, name=name, values=(first, second), polar=self._polar,
                symbol=self.look.currentData(), function=function,
            )  # fmt: skip
        vertical = self.direction.currentData()
        at, start, end = (number(box.text()) for box in (self.at, self.start, self.end))
        if start == end:
            raise ValueError("The line has no length")
        kept = self._first.name_at if vertical == self._first.vertical else None
        return DistanceLine(
            name, vertical, at, start, end, self.look.currentData(),
            self.width_box.currentData(), function, kept,
        )  # fmt: skip

    def _check(self) -> None:
        try:
            self.marker()
        except ValueError as error:
            self.problem.setText(f"{tr(str(error))}.")
            self.problem.show()
            return
        self.accept()

    def _remove(self) -> None:
        self.removed = True
        self.accept()
