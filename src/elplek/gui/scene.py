"""The diagram as a Qt scene."""

from __future__ import annotations

from collections.abc import Mapping
from math import hypot

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QTransform,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
)

from ..sld import SldComponent, SldDiagram
from ..sld_drawings import drawings as free_drawings
from ..sld_symbols import SLD_SYMBOLS
from .drawings import DrawingItem
from .labels import Display
from .layout import (
    TEXT,
    WIRE,
    Box,
    Note,
    Taken,
    free_place,
    label_places,
    note_places,
    obstacles,
    within_reach,
)
from .near import Near
from .study import Pieces
from .symbols import Shape, bounds, drawings
from .theme import is_dark, tone

BACKGROUND = "#F8FAFC"
_GRID_COLOR = "#D5DCE6"
_INK = "#1E293B"
_NOT_IN_USE = "#B8C0CC"
SELECTED = "#2563EB"
_ROLES = {
    "grid": _GRID_COLOR,
    "winding": "#C026D3",
    "measure": "#1D4ED8",
    "green": "#15803D",
    "electromechanical": "#9F1239",
    "tint": "#BAE6FD",
    "highlight": "#FDE047",
    "fault": "#DC2626",
}
# Elplek's colors for wires and buses (`ColArr`, `Drawcomp.pas`), a little darker
COLORS = {1: _INK, 2: "#1D4ED8", 3: "#15803D", 4: "#DC2626",
           5: "#0891B2", 6: "#C026D3"}  # fmt: skip
# text, tag and its border for a result; no component has these colors
_RESULT = ("#78350F", "#FEF3C7", "#F2C94C")
_FAULT_RESULT = ("#991B1B", "#FEE2E2", "#F19A9A")
# as in Elplek, for the modules of a relay and the one that acts before all the others
_MODULES = {"P": "#A21CAF", "G": "#15803D", "Q": "#1D4ED8",
            "": "#1D4ED8", "own": _RESULT[0], "first": "#DC2626"}  # fmt: skip
_APART = 4  # a result farther from its component gets a line to it
_GRID = 16
_ROOM = 20000  # around the diagram, so that it can be moved freely
_SHEET = QRectF(0, 0, 640, 448)  # there is room to draw, also in an empty diagram
_FONT = "Segoe UI"


def _font(height: float, bold: bool = False) -> QFont:
    font = QFont(_FONT)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    font.setPixelSize(max(1, round(height)))
    font.setBold(bold)
    return font


def label_font() -> QFont:
    return _font(11)


class ComponentItem(QGraphicsItem):
    """A component, painted from the shapes of `drawings`."""

    def __init__(self, index: int, component: SldComponent, shapes: tuple[Shape, ...]) -> None:
        super().__init__()
        self.index = index
        self.change(component, shapes)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        # a wire ends at the middle of a bus, which covers that end
        self.setZValue({"wire": 0.0, "bus": 0.5}.get(component.kind, 1.0))

    def change(self, component: SldComponent, shapes: tuple[Shape, ...]) -> None:
        self.prepareGeometryChange()
        self.component = component
        self.shapes = shapes
        left, top, right, bottom = bounds(shapes)
        for shape in shapes:
            if shape.kind == "words":
                x, y = shape.points[0]
                width = QFontMetricsF(_font(shape.size)).horizontalAdvance(shape.text)
                right, bottom = max(right, x + width), max(bottom, y + 3)
        self._bounds = QRectF(left, top, right - left, bottom - top).adjusted(-3, -3, 3, 3)

    def boundingRect(self) -> QRectF:  # noqa: N802
        return self._bounds

    def shape(self) -> QPainterPath:
        path = QPainterPath()
        path.addRect(self._bounds)
        return path

    def _color(self, role: str) -> str:
        if role in ("tint", "highlight"):
            return _ROLES[role] if self.component.in_use else _GRID_COLOR
        if self.isSelected():
            return SELECTED
        if not self.component.in_use:
            return _NOT_IN_USE
        return _ROLES.get(role) or COLORS.get(self.component.color, _INK)

    def _paint_selection(self, painter: QPainter) -> None:
        """A tinted frame and, at the ends of what can be stretched, two handles."""
        painter.setPen(QPen(tone(SELECTED), 0.8))
        painter.setBrush(tone(SELECTED, 45))
        painter.drawRoundedRect(self._bounds.adjusted(0.5, 0.5, -0.5, -0.5), 3, 3)
        shape = SLD_SYMBOLS[self.component.symbol]
        if shape.stretch_horizontal or shape.stretch_vertical:
            painter.setBrush(tone(BACKGROUND))
            for x, y in self.component.points[:2]:
                painter.drawRect(QRectF(x - 2.5, y - 2.5, 5, 5))

    def paint(self, painter: QPainter, option, widget=None) -> None:
        for shape in self.shapes:
            color = tone(self._color(shape.role))
            pen = QPen(color, shape.width)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            if shape.dash:
                pen.setDashPattern(shape.dash)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            points = [QPointF(x, y) for x, y in shape.points]
            if shape.kind == "line":
                painter.drawPolyline(QPolygonF(points))
            elif shape.kind == "text":
                self._paint_text(painter, points[0], shape.text, shape.size)
            elif shape.kind == "words":
                painter.setFont(_font(shape.size))
                painter.drawText(points[0], shape.text)
            else:
                if shape.kind in ("area", "disc"):
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(color))
                if shape.kind == "area":
                    painter.drawPolygon(QPolygonF(points))
                else:
                    painter.drawEllipse(points[0], shape.size, shape.size)
        if self.isSelected():
            self._paint_selection(painter)

    def _paint_text(self, painter: QPainter, centre: QPointF, text: str, height: float) -> None:
        # a path, because Qt does not make fonts of a few pixels well
        path = QPainterPath()
        path.addText(0, 0, _font(100), text)
        box = path.boundingRect()
        scale = height / 100
        change = QTransform()
        change.translate(centre.x(), centre.y())
        change.scale(scale, scale)
        change.translate(-box.center().x(), -box.center().y())
        painter.fillPath(change.map(path), painter.pen().color())


def _note_place(component: SldComponent, area: QRectF, text: QRectF) -> tuple[float, float]:
    """Where the result of a component goes: at the place of Elplek's own box for it.

    A file does not always give one. Then the result goes beside the component, and for a
    current transformer to the side where its relay is not.
    """
    beside = component.left - text.width() - 2
    if component.image_offset and component.image_offset != (0, 0):
        x, y = component.image_offset
        left = component.left + x
        if x < 0 and component.kind != "bus":  # it must not cover the component
            left = min(left, beside)
        return left, component.top + y
    if "Current Transformer" in component.kind:
        if component.symbol.removesuffix("_img")[-1] in "rl":
            return area.left(), component.top - text.height()
        return beside, component.top + 2
    return area.right() + 2, area.center().y() - text.height() / 2


class DiagramScene(QGraphicsScene):
    """The components, labels, results and free drawings of a diagram."""

    def __init__(
        self, diagram: SldDiagram | None = None, display: Display = Display()
    ) -> None:
        super().__init__()
        self.display = display
        self.drawing_items: list[DrawingItem] = []
        self.inside_counts = False  # whether a click inside a drawing takes it
        self.items_by_index: list[ComponentItem] = []
        self.notes: dict[int, QGraphicsSimpleTextItem] = {}
        self.shown: tuple = ({}, None, None)  # as `show_notes` got them
        self.plain = False  # without the grid, for a document
        self.setBackgroundBrush(tone(BACKGROUND))
        self.diagram = diagram
        self.components = components = diagram.components if diagram else ()
        for index, (component, shapes) in enumerate(zip(components, drawings(components))):
            item = ComponentItem(index, component, shapes)
            item.setVisible(display.shows(component))
            self.addItem(item)
            self.items_by_index.append(item)
        # the texts go last, because they give way to all the components
        self._taken: Near[Taken] = Near(
            (box, (box, 1.0)) for item in self.items_by_index for box in obstacles(item.shapes)
        )
        self._relays = {  # they often touch each other, and then their labels have little room
            index: item.boundingRect().adjusted(3, 3, -3, -3).getCoords()
            for index, item in enumerate(self.items_by_index)
            if "relay" in item.component.kind
        }  # fmt: skip
        self._labels: dict[int, Box] = {}
        self.label_items: dict[int, QGraphicsSimpleTextItem] = {}
        for index, place in enumerate(label_places(components)):
            if display.has_label(components[index]):
                self._labels[index] = self._add_label(index, components[index], *place)
        self.show_drawings(diagram)

    def show_drawings(self, diagram: SldDiagram | None) -> None:
        """Take the free drawings of this diagram, whose components are the same."""
        self.diagram = diagram
        for item in self.drawing_items:
            self.removeItem(item)
        drawn = free_drawings(diagram) if diagram and self.display.drawings else ()
        self.drawing_items = [DrawingItem(index, one) for index, one in enumerate(drawn)]
        for item in self.drawing_items:
            self.addItem(item)
        self._update_extent()

    def _update_extent(self) -> None:
        area = self.itemsBoundingRect().united(_SHEET)
        self.setSceneRect(area.adjusted(-_ROOM, -_ROOM, _ROOM, _ROOM))

    def _add_label(self, index: int, component: SldComponent, x: float, y: float) -> Box:
        label = self.addSimpleText(component.label, label_font())
        label.setBrush(tone(_INK if component.in_use else _NOT_IN_USE))
        taken = self._place(label, x, y, relay=self._relays.get(index))
        self._taken.add(taken[0], taken)
        label.setZValue(2)
        self.label_items[index] = label
        return taken[0]

    def put_label(self, index: int, x: float, y: float) -> None:
        """Put a label there or, if it would cover something, at the nearest free place."""
        self._place(self.label_items[index], round(x), round(y), self._labels[index])

    def _place(
        self,
        text: QGraphicsSimpleTextItem,
        x: float,
        y: float,
        own: Box | None = None,
        relay: Box | None = None,
    ) -> Taken:
        """Put a text at this place or, if it covers something there, near it.

        ``own`` is where it was before, which does not count. ``relay`` is what it is the label
        of, so that it does not go to another relay.
        """
        size = text.boundingRect()
        # a font has some room above and below its letters
        box = (x - 2, y + 2, x + size.width() + 2, y + size.height() - 2)
        reach, others = within_reach(box), []
        if relay is not None:
            reach = (reach[0], min(reach[1], relay[1] - size.height()), *reach[2:])
            others = [one for one in self._relays.values() if one is not relay
                      and one[0] < reach[2] and one[2] > reach[0]
                      and one[1] < reach[3] and one[3] > reach[1]]  # fmt: skip
        near = [entry for entry in self._taken.around(reach) if entry[0] is not own]
        place = free_place(box, near, relay, others)
        text.setPos(place[0] + 2, place[1] - 2)
        return place, TEXT

    def _add_leader(
        self,
        note: QGraphicsSimpleTextItem,
        box: Box,
        area: QRectF,
        color: QColor,
        label: Box | None,
    ) -> None:
        """A thin line from a result that had to move away to its component.

        It stops at the label of the component when that is between them.
        """
        left, top, right, bottom = box
        x = min(max((left + right) / 2, area.left()), area.right())
        y = min(max((top + bottom) / 2, area.top()), area.bottom())
        start = QPointF(min(max(x, left), right), min(max(y, top), bottom))
        if hypot(start.x() - x, start.y() - y) < _APART:
            return
        x, y = (x + area.center().x()) / 2, (y + area.center().y()) / 2
        if label:
            name = QRectF(QPointF(*label[:2]), QPointF(*label[2:]))
            path = QPainterPath(start)
            path.lineTo(x, y)
            path.lineTo(x, y + 0.1)  # a path without area crosses nothing
            if path.intersects(name):
                x = min(max((left + right) / 2, name.left()), name.right())
                y = min(max((top + bottom) / 2, name.top()), name.bottom())
                start = QPointF(min(max(x, left), right), min(max(y, top), bottom))
                if hypot(start.x() - x, start.y() - y) < _APART:
                    return
        line = QGraphicsLineItem(QLineF(note.mapFromScene(start), note.mapFromScene(x, y)), note)
        line.setPen(QPen(color if is_dark() else color.darker(125), 0.9))
        line.setFlag(QGraphicsItem.GraphicsItemFlag.ItemStacksBehindParent)

    def fault_item(self) -> ComponentItem | None:
        """The short circuit of the diagram."""
        for item in self.items_by_index:
            if item.component.kind == "Short Circuit" and item.component.in_use:
                return item
        return None

    @staticmethod
    def _add_pieces(note: QGraphicsSimpleTextItem, pieces: Pieces) -> None:
        """Write the pieces of a note in their colors over its text, which gives the size."""
        note.setBrush(Qt.GlobalColor.transparent)
        metrics = QFontMetricsF(note.font())
        x, y = 0.0, 0.0
        for text, module in pieces:
            if text.startswith("\n"):
                x, y, text = 0.0, y + metrics.lineSpacing(), text[1:]
            piece = QGraphicsSimpleTextItem(text, note)
            piece.setFont(note.font())
            piece.setBrush(tone(_MODULES[module]))
            piece.setPos(x, y)
            x += metrics.horizontalAdvance(text)

    def show_notes(
        self,
        notes: Mapping[int, str],
        fault: int | None = None,
        pieces: Mapping[int, Pieces] | None = None,
    ) -> None:
        """Replace the results at the components.

        ``fault`` is the place of the faulted one, and ``pieces`` those of `Frame`.
        """
        self.shown = notes, fault, pieces
        for note in self.notes.values():
            self.removeItem(note)
        self.notes = {}
        wanted = []
        for index, text in notes.items():
            item = self.items_by_index[index]
            note = self.notes[index] = self.addSimpleText(text, _font(10, bold=True))
            box, area = note.boundingRect(), item.boundingRect()
            x, y = _note_place(item.component, area, box)
            # a font has some room above and below its letters, and an item around its lines
            wanted.append(Note((area.left() + 3, area.top() + 3, area.right() - 3,
                                area.bottom() - 3),
                               (x - 2, y + 2, x + box.width() + 2, y + box.height() - 2)))
        taken = [(box, WIRE if item.component.kind in ("wire", "bus") else 1.0)
                 for item in self.items_by_index for box in obstacles(item.shapes)]  # fmt: skip
        taken += [(box, TEXT) for box in self._labels.values()]
        for (index, note), place in zip(self.notes.items(), note_places(wanted, taken)):
            item = self.items_by_index[index]
            note.setPos(place[0] + 2, place[1] - 2)
            ink, paper, border = map(tone, _FAULT_RESULT if index == fault else _RESULT)
            note.setBrush(ink)
            box = note.boundingRect()
            note.setZValue(4)  # above the labels, for a place without room
            label = self._labels.get(index)
            self._add_leader(note, place, item.boundingRect(), border, label)
            tag = QPainterPath()
            tag.addRoundedRect(box.adjusted(-2.5, 1, 2.5, -1), 2.5, 2.5)
            back = QGraphicsPathItem(tag, note)
            back.setBrush(paper)
            back.setPen(QPen(border, 0.6))
            back.setFlag(QGraphicsItem.GraphicsItemFlag.ItemStacksBehindParent)
            if pieces and index in pieces:
                self._add_pieces(note, pieces[index])
        self._update_extent()

    def change_colors(self) -> None:
        """Take the colors of the theme, which has changed."""
        self.setBackgroundBrush(tone(BACKGROUND))
        for index, label in self.label_items.items():
            label.setBrush(tone(_INK if self.components[index].in_use else _NOT_IN_USE))
        self.show_notes(*self.shown)
        self.update()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802
        super().drawBackground(painter, rect)
        if self.plain or painter.worldTransform().m11() < 0.6:
            return
        painter.setPen(QPen(tone(_GRID_COLOR), 1.2))
        first_x = int(rect.left() // _GRID) * _GRID
        first_y = int(rect.top() // _GRID) * _GRID
        painter.drawPoints(
            [
                QPointF(x, y)
                for x in range(first_x, int(rect.right()) + _GRID, _GRID)
                for y in range(first_y, int(rect.bottom()) + _GRID, _GRID)
            ]
        )
