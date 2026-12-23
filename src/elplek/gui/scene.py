"""The diagram as a Qt scene, and the view on it."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from math import hypot

from PySide6.QtCore import QLineF, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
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
    QGraphicsView,
    QRubberBand,
)

from ..sld import SldComponent, SldDiagram
from . import draw
from .layout import TEXT, Box, Taken, free_place, label_places, obstacles
from .study import Pieces
from .symbols import Shape, bounds, drawings

BACKGROUND = QColor("#F8FAFC")
_GRID_COLOR = QColor("#D5DCE6")
_INK = QColor("#1E293B")
_NOT_IN_USE = QColor("#B8C0CC")
_SELECTED = QColor("#2563EB")
_ROLES = {
    "winding": QColor("#C026D3"),
    "measure": QColor("#1D4ED8"),
    "green": QColor("#15803D"),
    "electromechanical": QColor("#9F1239"),
    "tint": QColor("#BAE6FD"),
    "highlight": QColor("#FDE047"),
    "fault": QColor("#DC2626"),
}
# Elplek's colors for wires and buses (`ColArr`, `Drawcomp.pas`), a little darker
_COLORS = {1: _INK, 2: QColor("#1D4ED8"), 3: QColor("#15803D"), 4: QColor("#DC2626"),
           5: QColor("#0891B2"), 6: QColor("#C026D3")}  # fmt: skip
# text, tag and its border for a result; no component has these colors
_RESULT = (QColor("#78350F"), QColor("#FEF3C7"), QColor("#F2C94C"))
_FAULT_RESULT = (QColor("#991B1B"), QColor("#FEE2E2"), QColor("#F19A9A"))
# as in Elplek, for the modules of a relay and the one that acts before all the others
_MODULES = {"P": QColor("#A21CAF"), "G": QColor("#15803D"), "Q": QColor("#1D4ED8"),
            "": QColor("#1D4ED8"), "first": QColor("#DC2626")}  # fmt: skip
_APART = 4  # a result farther from its component gets a line to it
_GRID = 16
_ROOM = 2000  # around the diagram, so that it can be moved freely
_SHEET = QRectF(0, 0, 640, 448)  # there is room to draw, also in an empty diagram
_END = 7  # a wire is stretched when it is taken this near its end
_LEGIBLE = 1.0  # the least scale at which a diagram is opened
_FONT = "Segoe UI"


def _font(height: float, bold: bool = False) -> QFont:
    font = QFont(_FONT)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    font.setPixelSize(max(1, round(height)))
    font.setBold(bold)
    return font


class ComponentItem(QGraphicsItem):
    """A component, painted from the shapes of `drawings`."""

    def __init__(self, index: int, component: SldComponent, shapes: tuple[Shape, ...]) -> None:
        super().__init__()
        self.index = index
        self.change(component, shapes)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setToolTip(f"{component.kind} {component.label}".strip())
        self.setZValue(0 if component.kind in ("wire", "bus") else 1)

    def change(self, component: SldComponent, shapes: tuple[Shape, ...]) -> None:
        self.prepareGeometryChange()
        self.component = component
        self.shapes = shapes
        left, top, right, bottom = bounds(shapes)
        self._bounds = QRectF(left, top, right - left, bottom - top).adjusted(-3, -3, 3, 3)

    def boundingRect(self) -> QRectF:  # noqa: N802
        return self._bounds

    def shape(self) -> QPainterPath:
        path = QPainterPath()
        path.addRect(self._bounds)
        return path

    def _color(self, role: str) -> QColor:
        if role in ("tint", "highlight"):
            return _ROLES[role] if self.component.in_use else _GRID_COLOR
        if self.isSelected():
            return _SELECTED
        if not self.component.in_use:
            return _NOT_IN_USE
        return _ROLES.get(role) or _COLORS.get(self.component.color, _INK)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        for shape in self.shapes:
            color = self._color(shape.role)
            pen = QPen(color, shape.width)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            if shape.dashed:
                pen.setDashPattern([4, 3])
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            points = [QPointF(x, y) for x, y in shape.points]
            if shape.kind == "line":
                painter.drawPolyline(QPolygonF(points))
            elif shape.kind == "text":
                self._paint_text(painter, points[0], shape.text, shape.size)
            else:
                if shape.kind in ("area", "disc"):
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(color))
                if shape.kind == "area":
                    painter.drawPolygon(QPolygonF(points))
                else:
                    painter.drawEllipse(points[0], shape.size, shape.size)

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
    """The components, labels and results of a diagram."""

    def __init__(self, diagram: SldDiagram | None = None) -> None:
        super().__init__()
        self.items_by_index: list[ComponentItem] = []
        self.notes: dict[int, QGraphicsSimpleTextItem] = {}
        self.setBackgroundBrush(BACKGROUND)
        components = diagram.components if diagram else ()
        for index, (component, shapes) in enumerate(zip(components, drawings(components))):
            item = ComponentItem(index, component, shapes)
            self.addItem(item)
            self.items_by_index.append(item)
        # the texts go last, because they give way to all the components
        self._taken: list[Taken] = [
            (box, 1.0) for item in self.items_by_index for box in obstacles(item.shapes)
        ]
        self._labels: dict[int, Box] = {}
        self.label_items: dict[int, QGraphicsSimpleTextItem] = {}
        for index, place in enumerate(label_places(components)):
            if components[index].label:
                self._labels[index] = self._add_label(index, components[index], *place)
        self._update_extent()

    def _update_extent(self) -> None:
        area = self.itemsBoundingRect().united(_SHEET)
        self.setSceneRect(area.adjusted(-_ROOM, -_ROOM, _ROOM, _ROOM))

    def _add_label(self, index: int, component: SldComponent, x: float, y: float) -> Box:
        label = self.addSimpleText(component.label, _font(11))
        label.setBrush(_INK if component.in_use else _NOT_IN_USE)
        taken = self._place(label, x, y, self._taken)
        self._taken.append(taken)
        label.setZValue(2)
        self.label_items[index] = label
        return taken[0]

    @staticmethod
    def _place(text: QGraphicsSimpleTextItem, x: float, y: float, taken: list[Taken]) -> Taken:
        """Put a text at this place or, if it covers something there, near it."""
        size = text.boundingRect()
        # a font has some room above and below its letters
        box = (x - 2, y + 2, x + size.width() + 2, y + size.height() - 2)
        place = free_place(box, taken)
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
        line.setPen(QPen(color.darker(125), 0.9))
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
            piece.setBrush(_MODULES[module])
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
        for note in self.notes.values():
            self.removeItem(note)
        self.notes = {}
        taken = list(self._taken)
        for index, text in notes.items():
            item = self.items_by_index[index]
            component = item.component
            note = self.addSimpleText(text, _font(10, bold=True))
            ink, paper, border = _FAULT_RESULT if index == fault else _RESULT
            note.setBrush(ink)
            box = note.boundingRect()
            x, y = _note_place(component, item.boundingRect(), box)
            taken.append(self._place(note, x, y, taken))
            note.setZValue(4)  # above the labels, for a place without room
            label = self._labels.get(index)
            self._add_leader(note, taken[-1][0], item.boundingRect(), border, label)
            tag = QPainterPath()
            tag.addRoundedRect(box.adjusted(-2.5, 1, 2.5, -1), 2.5, 2.5)
            back = QGraphicsPathItem(tag, note)
            back.setBrush(paper)
            back.setPen(QPen(border, 0.6))
            back.setFlag(QGraphicsItem.GraphicsItemFlag.ItemStacksBehindParent)
            if pieces and index in pieces:
                self._add_pieces(note, pieces[index])
            self.notes[index] = note
        self._update_extent()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802
        super().drawBackground(painter, rect)
        if painter.worldTransform().m11() < 0.6:
            return
        painter.setPen(QPen(_GRID_COLOR, 1.2))
        first_x = int(rect.left() // _GRID) * _GRID
        first_y = int(rect.top() // _GRID) * _GRID
        painter.drawPoints(
            [
                QPointF(x, y)
                for x in range(first_x, int(rect.right()) + _GRID, _GRID)
                for y in range(first_y, int(rect.bottom()) + _GRID, _GRID)
            ]
        )


class DiagramView(QGraphicsView):
    """The view: the wheel zooms at the pointer and dragging the paper moves the diagram.

    Until then the diagram stays fitted when the size of the view changes. Dragging a
    component, or the end of a wire or bus, and the tools only show what would change: the
    signals ask for the change itself. ``tool`` is empty, "wire", "bus" or the symbol of the
    component that a click adds.
    """

    moved = Signal(int, int)
    stretched = Signal(int, bool, float)
    placed = Signal(str, float, float)
    lined = Signal(str, tuple, tuple)
    tool_changed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.tool = ""
        self._ghost: ComponentItem | None = None
        self._line: QGraphicsPathItem | None = None
        self._start: draw.Point | None = None  # of the wire that is being drawn
        self._pointer = QPointF()
        self._grip: tuple[ComponentItem, QPointF, bool | None] | None = None
        self._panning = False
        self._band: QRubberBand | None = None
        self._band_start = QPointF()
        self._fit = self.fit
        self._area = QRectF()
        self.show_scene(DiagramScene())
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def show_scene(self, scene: DiagramScene) -> None:
        self._ghost = self._line = self._grip = None  # they are of the old scene
        self._scene = scene  # the view of Qt does not keep it alive
        self._area = scene.itemsBoundingRect().adjusted(-24, -24, 24, 24)
        self.setScene(scene)
        self._show_ghost()

    def corner(self) -> QPointF:
        return self.mapToScene(0, 0)

    def move_corner(self, corner: QPointF) -> None:
        """Bring the point of the diagram that was in the corner back to it."""
        moved = self.mapFromScene(corner)
        for bar, distance in (
            (self.horizontalScrollBar(), moved.x()),
            (self.verticalScrollBar(), moved.y()),
        ):
            bar.setValue(bar.value() + distance)

    def zoom(self, factor: float) -> None:
        scale = self.transform().m11() * factor
        if 0.1 <= scale <= 12:
            self._fit = None
            self.scale(factor, factor)

    def fit(self) -> None:
        """Show the whole diagram."""
        self._fit = self.fit
        self._show_area(0.0)

    def fit_legible(self) -> None:
        """Show the whole diagram or, if its texts were too small then, a part of it."""
        self._fit = self.fit_legible
        self._show_area(_LEGIBLE)

    def _show_area(self, least: float) -> None:
        size = self.viewport().size()
        if self._area.isEmpty() or size.isEmpty():
            return
        whole = min(size.width() / self._area.width(), size.height() / self._area.height())
        scale = min(max(whole, least), 2.0)  # a small diagram is not blown up
        self.setTransform(QTransform.fromScale(scale, scale))
        centre = self._area.center()
        fault = self._scene.fault_item()
        if scale > whole and fault is not None:  # the part with the fault
            half_width, half_height = (n / scale / 2 for n in (size.width(), size.height()))
            place = fault.boundingRect().center()
            if self._area.width() > 2 * half_width:
                centre.setX(min(max(place.x(), self._area.left() + half_width),
                                self._area.right() - half_width))  # fmt: skip
            if self._area.height() > 2 * half_height:
                centre.setY(min(max(place.y(), self._area.top() + half_height),
                                self._area.bottom() - half_height))  # fmt: skip
        self.centerOn(centre)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._fit is not None:
            self._fit()

    # -- selecting, moving and drawing

    def selected_places(self) -> list[int]:
        return [item.index for item in self._scene.items_by_index if item.isSelected()]

    def set_tool(self, tool: str) -> None:
        self.tool, self._start = tool, None
        shape = Qt.CursorShape.CrossCursor if tool else Qt.CursorShape.ArrowCursor
        self.viewport().setCursor(shape)
        self.viewport().setMouseTracking(True)
        self._show_ghost()
        self.tool_changed.emit(tool)

    def turn_tool(self) -> None:
        self.set_tool(draw.next_symbol(self.tool))

    def _show_ghost(self) -> None:
        """What a click would add, at the pointer."""
        for item in (self._ghost, self._line):
            if item is not None:
                self._scene.removeItem(item)
        self._ghost = self._line = None
        if self.tool in ("wire", "bus"):
            if self._start is None:
                return
            x, y = self._pointer.x(), self._pointer.y()
            end = draw.nearest(x), draw.nearest(y)
            path = QPainterPath(QPointF(*self._start))
            path.lineTo(*draw.corner(self._start, end))
            if self.tool == "wire":
                path.lineTo(*end)
            self._line = QGraphicsPathItem(path)
            self._line.setPen(QPen(_SELECTED, 4.6 if self.tool == "bus" else 1.7))
            self._scene.addItem(self._line)
            self._line.setZValue(5)
        elif self.tool:
            component = draw.at_point(self.tool, self._pointer.x(), self._pointer.y())
            (shapes,) = drawings([component])
            self._ghost = ComponentItem(-1, component, shapes)
            self._ghost.setOpacity(0.55)
            self._ghost.setZValue(5)
            self._scene.addItem(self._ghost)

    def _component_at(self, position) -> ComponentItem | None:
        """The component there, or the one whose label is there."""
        found = self.items(position)
        labels = {id(label): place for place, label in self._scene.label_items.items()}
        for item in found:
            if isinstance(item, ComponentItem) and item.index >= 0:
                return item
        for item in found:
            if id(item) in labels:
                return self._scene.items_by_index[labels[id(item)]]
        return None

    @staticmethod
    def _end_at(item: ComponentItem, point: QPointF) -> bool | None:
        """Whether the last (or the first) end of a wire or bus is there, else ``None``."""
        along = draw.direction(item.component)
        if not along:
            return None
        ends = [QPointF(*end) for end in item.component.points[:2]]
        distances = [(end - point).manhattanLength() for end in ends]
        if min(distances) > _END:
            return None
        return distances[1] < distances[0]

    def _press_tool(self, point: QPointF, again: bool) -> None:
        if self.tool in ("wire", "bus"):
            place = draw.nearest(point.x()), draw.nearest(point.y())
            if self._start is None:
                self._start = place
            else:
                self._end_line(place)
            return
        tool = self.tool
        if not again:
            self.set_tool("")
        self.placed.emit(tool, point.x(), point.y())

    def _end_line(self, end: draw.Point) -> None:
        start, self._start = self._start, None
        self._show_ghost()
        if start is not None and end != start:
            self.lined.emit(self.tool, start, end)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        point = self.mapToScene(event.position().toPoint())
        self._pointer = point
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if self.tool and event.button() == Qt.MouseButton.RightButton:
            if self._start is not None:
                self._start = None
                self._show_ghost()
            else:
                self.set_tool("")
            return
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        if self.tool:
            self._press_tool(point, shift)
            return
        item = self._component_at(event.position().toPoint())
        if item is None:
            if shift:
                self._band = QRubberBand(QRubberBand.Shape.Rectangle, self.viewport())
                self._band_start = event.position().toPoint()
                self._band.setGeometry(QRect(self._band_start, QSize()))
                self._band.show()
            else:
                self._panning = True
                super().mousePressEvent(event)
            return
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            item.setSelected(not item.isSelected())
            return
        if not item.isSelected():
            self.select([item.index])
        alone = len(self.selected_places()) == 1
        self._grip = item, point, self._end_at(item, point) if alone else None

    def select(self, places: Sequence[int]) -> None:
        """Select these components, with one signal of the scene."""
        self._scene.blockSignals(True)
        self._scene.clearSelection()
        for place in places:
            self._scene.items_by_index[place].setSelected(True)
        self._scene.blockSignals(False)
        self._scene.selectionChanged.emit()
        self.viewport().update()

    def _show_grip(self, point: QPointF) -> tuple[int, int]:
        """Show the selected components, or the end of one, at the pointer."""
        item, start, last = self._grip
        dx, dy = draw.nearest(point.x() - start.x()), draw.nearest(point.y() - start.y())
        if last is not None:
            component = self._stretched(item, last, point)
            item.change(component, drawings([component])[0])
            return 0, 0
        for place in self.selected_places():
            for part in (
                self._scene.items_by_index[place],
                self._scene.label_items.get(place),
                self._scene.notes.get(place),
            ):
                if part is not None:
                    home = part.data(0)
                    if home is None:
                        home = part.pos()
                        part.setData(0, home)
                    part.setPos(home + QPointF(dx, dy))
        return dx, dy

    def _stretched(self, item: ComponentItem, last: bool, point: QPointF) -> SldComponent:
        if item.data(1) is None:
            item.setData(1, item.component)
        component = item.data(1)
        to = point.x() if draw.direction(component) == "h" else point.y()
        return draw.stretched(component, last, to)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        point = self.mapToScene(event.position().toPoint())
        self._pointer = point
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._fit = None
        if self.tool:
            self._show_ghost()
        elif self._grip is not None:
            self._show_grip(point)
        elif self._band is not None:
            corner = event.position().toPoint()
            self._band.setGeometry(QRect(self._band_start, corner).normalized())
        else:
            super().mouseMoveEvent(event)
            if not event.buttons():
                self._show_cursor(event.position().toPoint(), point)

    def _show_cursor(self, position, point: QPointF) -> None:
        item = self._component_at(position)
        shape = Qt.CursorShape.ArrowCursor
        if item is not None and self._end_at(item, point) is not None:
            wide = draw.direction(item.component) == "h"
            shape = Qt.CursorShape.SizeHorCursor if wide else Qt.CursorShape.SizeVerCursor
        self.viewport().setCursor(shape)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        point = self.mapToScene(event.position().toPoint())
        if self.tool:
            if self._start is not None and event.button() == Qt.MouseButton.LeftButton:
                end = draw.nearest(point.x()), draw.nearest(point.y())
                if end != self._start:  # the wire was drawn with the button held
                    self._end_line(end)
        elif self._grip is not None:
            item, _, last = self._grip
            dx, dy = self._show_grip(point)
            self._grip = None
            if last is not None:
                before, after = item.data(1), item.component
                item.change(before, drawings([before])[0])
                if after != before:
                    along = 0 if draw.direction(before) == "h" else 1
                    self.stretched.emit(item.index, last, after.points[int(last)][along])
                return
            if dx or dy:
                self._put_back()
                self.moved.emit(dx, dy)
        elif self._band is not None:
            area = self._band.geometry()
            self._band.deleteLater()
            self._band = None
            box = self.mapToScene(area).boundingRect()
            items = self._scene.items_by_index
            self.select([i.index for i in items if box.contains(i.boundingRect())])
        elif self._panning:  # or Qt takes a click for one on the paper, and unselects
            self._panning = False
            super().mouseReleaseEvent(event)
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def _put_back(self) -> None:
        """The change may be refused, and else the scene is made anew."""
        for part in self._scene.items():
            home = part.data(0)
            if home is not None:
                part.setPos(home)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        steps = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
                 Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}  # fmt: skip
        if event.key() in steps and self.selected_places():
            dx, dy = steps[event.key()]
            self.moved.emit(dx * _GRID, dy * _GRID)
        else:
            super().keyPressEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802
        self.zoom(1.0015 ** event.angleDelta().y())
        event.accept()
