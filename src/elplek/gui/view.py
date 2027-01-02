"""The view on the diagram: zooming, selecting, moving and drawing."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsView,
    QRubberBand,
    QToolTip,
)

from ..sld import SldComponent
from ..sld_drawings import LINE, TEXT, SldDrawing
from . import draw
from .drawings import (
    TOOL,
    DrawingField,
    DrawingItem,
    fitted,
    ordered,
    snapped,
    with_usual_size,
)
from .follow import Followed, follow, moved_alone
from .layout import label_places
from .problems import loose_ends
from .rename import LabelField
from .scene import SELECTED, ComponentItem, DiagramScene, label_font
from .symbols import drawings
from .theme import tone

LEGIBLE = 1.0  # the least scale at which a diagram is opened
_END = 7  # a wire is stretched when it is taken this near its end
_STILL = 4  # a shorter drag is a click
_TURN = 8  # how far the pointer goes, on the screen, before a wire goes on to it
_HANDLE = 9  # pixels around a handle of a drawing
_AROUND = 60  # what is found is not nearer to the edge, where the field to find is
_NO_KEYS = Qt.KeyboardModifier.NoModifier
_EDGE = 14  # the diagram moves while something is dragged this near the edge of the view
_TERMINAL = "#94A3B8"
_CONTACT = "#16A34A"
_LOOSE = "#EA580C"
_WRONG = "#DC2626"


class DiagramView(QGraphicsView):
    """The view: the wheel zooms at the pointer and dragging the paper selects.

    The hand, the middle button and the space bar move the diagram; until then, or until the
    wheel turns, it stays fitted when the size of the view changes. Dragging a component, or
    the end of a wire or bus, and the tools only show what would change: the signals ask for
    the change itself. ``tool`` is empty, "wire", "bus", the symbol of the component that a
    click adds, or "draw " with the shape of a free drawing.
    """

    moved = Signal(int, int, bool)  # the last: without the wires
    stretched = Signal(int, bool, float)
    placed = Signal(str, float, float)
    lined = Signal(str, list)
    tool_changed = Signal(str)
    opened = Signal(int)  # with a double click
    label_moved = Signal(int, float, float)
    drawn = Signal(object)  # a new drawing
    redrawn = Signal(int, object)  # one that has another size or text now
    renamed = Signal(int, str)
    menu_wanted = Signal(object, QPointF, QPoint)  # component or None, its place, on the screen

    def __init__(self) -> None:
        super().__init__()
        self.tool = ""
        self._ghost: ComponentItem | DrawingItem | None = None
        self._line: QGraphicsPathItem | None = None
        self.points: list[draw.Point] = []  # of the wire that is being drawn
        self.tip: Callable[[int], str] = lambda place: ""  # what the pointer shows there
        self.next_drawing: Callable[[str], SldDrawing] = lambda shape: SldDrawing(
            shape, (0, 0), (0, 0)
        )
        self._from: tuple[int, int] | None = None  # where a drawing begins
        self._sizing: tuple[DrawingItem, int, SldDrawing] | None = None  # with its handle
        self.takes_inside = False  # whether a click inside a drawing takes it
        self.hand = False
        self.picker: Callable[[int], None] | None = None  # has the next clicks, if there is one
        self._space = False
        self._pan: QPoint | None = None
        self._pan_start = QPoint()
        self._pointer = QPointF()
        self._loose: list[draw.Point] = []
        self.loose_shown = True
        self._marked: tuple[int, ...] = ()  # what an error or a warning is about
        self._mark_color = _WRONG
        self._added: tuple[int, ...] = ()  # of a sum of impedances
        self._targets = self._rest = draw.Targets(())
        self._contacts: list[draw.Point] = []
        self._grip: tuple[ComponentItem, QPointF, bool | None] | None = None
        self._held_label: tuple[int, QPointF] | None = None  # with where it was
        self._alone = False  # with Alt a component leaves its wires
        self._dragged: tuple[tuple[int, int, bool], Followed] | None = None
        self._new_wires: list[ComponentItem] = []  # as they would be
        self._double = False  # the button is down for the second time
        self._left_tool = False  # with the right button, which then has no menu
        self._band: QRubberBand | None = None
        self._band_start = QPointF()
        self._since = QPointF()  # where the pointer was at the last point of the wire
        self._pressed = QPoint()
        self._last = QPoint()  # the pointer, in the view
        self._inside = False  # whether it is there
        self._edge_timer = QTimer(self, interval=20)
        self._edge_timer.timeout.connect(self._move_at_edge)
        self._fit = self.fit
        self._area = QRectF()
        self.field = LabelField(self.viewport())
        self.field.left.connect(self._show_label)
        self.field.entered.connect(self.renamed)
        self.text_field = DrawingField(self.viewport())
        self.text_field.left.connect(self._show_text)
        self.text_field.entered.connect(self._take_text)
        self.show_scene(DiagramScene())
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        self.viewport().setMouseTracking(True)

    def show_scene(self, scene: DiagramScene) -> None:
        self._ghost = self._line = self._grip = None  # they are of the old scene
        self._dragged, self._new_wires, self._held_label = None, [], None
        self._from = self._sizing = None
        self.field.finish(take=False)
        self.text_field.finish(take=False)
        self._targets = draw.Targets(scene.components)
        self._loose, self._marked, self._added = loose_ends(scene.components), (), ()
        self._scene = scene  # the view of Qt does not keep it alive
        scene.inside_counts = self.takes_inside
        self.setScene(scene)
        self.measure()
        self._show_ghost()

    def measure(self) -> None:
        """Take the size of what there is now, for `fit`."""
        self._area = self._scene.itemsBoundingRect().adjusted(-24, -24, 24, 24)

    def take_inside(self, inside: bool) -> None:
        """Let a click inside a filled drawing take it, or only one at its lines."""
        self.takes_inside = self._scene.inside_counts = inside

    def corner(self) -> QPointF:
        return self.mapToScene(0, 0)

    def move_corner(self, corner: QPointF) -> None:
        """Bring the point of the diagram that was in the corner back to it."""
        self._scroll(self.mapFromScene(corner))

    def begin_at(self, x: float, y: float) -> None:
        """Have this point in the corner, also when the view gets another size.

        It is for an empty diagram, which cannot be fitted, until it is moved or zoomed.
        """
        self.resetTransform()
        self._fit = lambda: self.move_corner(QPointF(x, y))
        self._fit()

    def look(self) -> tuple:
        """The part of the diagram that is shown, for `look_again`."""
        return self.transform(), self.corner(), self._fit

    def look_again(self, look: tuple) -> None:
        transform, corner, fit = look
        self.setTransform(transform)
        self.move_corner(corner)
        self._fit = fit
        if fit is not None:  # the view may have another size now
            fit()

    def show_selected(self) -> None:
        """Bring the selected components into the window if they are outside."""
        box = QRectF()
        for place in self.selected_places():
            box = box.united(self._scene.items_by_index[place].boundingRect())
        for index in self.selected_drawings():
            box = box.united(self._scene.drawing_items[index].frame())
        view = self.mapToScene(self.viewport().rect()).boundingRect()
        if not box.isEmpty() and not view.contains(box):
            self._fit = None
            self.ensureVisible(box)

    def zoom(self, factor: float, at: QPoint | None = None) -> None:
        """Zoom, and keep the point of the diagram there, or in the middle, where it is."""
        scale = self.transform().m11() * factor
        if 0.1 <= scale <= 12:
            self._fit = None
            at = self.viewport().rect().center() if at is None else at
            place = self.mapToScene(at)
            self.scale(factor, factor)
            self._scroll(self.mapFromScene(place) - at)

    def _scroll(self, distance: QPoint) -> None:
        self.field.finish()
        self.text_field.finish()
        for bar, part in (
            (self.horizontalScrollBar(), distance.x()),
            (self.verticalScrollBar(), distance.y()),
        ):
            bar.setValue(bar.value() + part)

    def fit(self) -> None:
        """Show the whole diagram."""
        self._fit = self.fit
        self._show_area(0.0)

    def fit_legible(self) -> None:
        """Show the whole diagram or, if its texts were too small then, a part of it."""
        self._fit = self.fit_legible
        self._show_area(LEGIBLE)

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

    def selected_drawings(self) -> list[int]:
        return [item.index for item in self._scene.drawing_items if item.isSelected()]

    def set_tool(self, tool: str) -> None:
        """Take a tool, or none, which is to select and to move components."""
        self._end_line()  # what is drawn already stays
        self._from = None
        self.tool, self.hand = tool, False
        self._changed_tool()

    def set_hand(self) -> None:
        """Move the diagram with every drag, also one that begins at a component."""
        self._end_line()
        self.tool, self.hand = "", True
        self._changed_tool()

    def _changed_tool(self) -> None:
        self._rest_cursor()
        self._show_ghost()
        self.setFocus()
        self.tool_changed.emit(self.tool)

    def _rest_cursor(self) -> None:
        shapes = Qt.CursorShape
        shape = shapes.CrossCursor if self.tool else shapes.ArrowCursor
        shape = shapes.PointingHandCursor if self.picker else shape
        self.viewport().setCursor(shapes.OpenHandCursor if self.hand else shape)

    def pick(self, picker: Callable[[int], None] | None) -> None:
        """Give the components that are clicked from now on to ``picker``, not to the selection."""
        if picker is not None:
            self.set_tool("")
        self.picker = picker
        self._rest_cursor()

    def turn_tool(self) -> None:
        self.set_tool(draw.next_symbol(self.tool))

    def escape(self) -> bool:
        """End the wire that is being drawn or else leave the tool, if there is any."""
        if self._from is not None:
            self._from = None
            self._show_ghost()
            return True
        if self.points:
            self._end_line()
            return True
        if self.tool or self.hand:
            self.set_tool("")
            return True
        return False

    def _next_point(self) -> draw.Point:
        """The point of the wire or bus at the pointer."""
        x, y = self._pointer.x(), self._pointer.y()
        if not self.points:
            return self._targets.start(x, y)
        way = self._pointer - self._since
        if max(abs(way.x()), abs(way.y())) * self.transform().m11() < _TURN:
            return self.points[-1]  # the pointer may be beside it, which is not a way to go
        before = self.points[-2] if len(self.points) > 1 else None
        return self._targets.end(self.points[-1], x, y, self._since.toTuple(), before)

    def _show_ghost(self) -> None:
        """What a click would add, at the pointer, and what it would connect to."""
        for item in (self._ghost, self._line):
            if item is not None:
                self._scene.removeItem(item)
        self._ghost = self._line = None
        self._contacts = []
        if self.tool in ("wire", "bus"):
            points = [*self.points, self._next_point()]
            self._contacts = self._targets.of_path(points)
            path = QPainterPath(QPointF(*points[0]))
            for point in points[1:]:
                path.lineTo(*point)
            self._line = QGraphicsPathItem(path)
            self._line.setPen(QPen(tone(SELECTED), 4.6 if self.tool == "bus" else 1.7))
            self._line.setZValue(0.2)  # below the buses, as wires are
            self._scene.addItem(self._line)
        elif self.tool.startswith(TOOL):
            if self._from is not None:
                self._ghost = DrawingItem(-1, self._new_drawing())
                self._scene.addItem(self._ghost)
        elif self.tool:
            component = draw.at_point(self.tool, self._pointer.x(), self._pointer.y())
            self._contacts = self._targets.of_components([component])
            (shapes,) = drawings([component])
            self._ghost = ComponentItem(-1, component, shapes)
            self._ghost.setOpacity(0.55)
            self._ghost.setZValue(5)
            self._scene.addItem(self._ghost)
        self.viewport().update()

    def _new_drawing(self) -> SldDrawing:
        """The one from where the button was pressed to the pointer."""
        one = self.next_drawing(self.tool.removeprefix(TOOL))
        return replace(one, start=self._from, end=snapped(self._pointer), origin=None)

    def _press_drawing(self) -> None:
        """Begin a drawing, or write a text there."""
        self._from = snapped(self._pointer)
        if self.tool == TOOL + TEXT:
            one = self._new_drawing()
            self._from = None
            self.set_tool("")
            self.write_text(None, one)
        else:
            self._show_ghost()

    def _release_drawing(self, several: bool) -> None:
        one, tool = self._new_drawing(), self.tool
        (x1, y1), (x2, y2) = one.start, one.end
        small = max(abs(x2 - x1), abs(y2 - y1)) <= 8
        flat = one.shape != LINE and min(abs(x2 - x1), abs(y2 - y1)) == 0
        one = with_usual_size(one) if small or flat else ordered(one)
        self._from = None
        self.set_tool(tool if several else "")
        self.drawn.emit(one)

    def write_text(self, index: int | None, one: SldDrawing) -> None:
        """Let a text be written at its place: that of a drawing, or a new one."""
        if index is not None:
            self._scene.drawing_items[index].setVisible(False)
        at = self.mapFromScene(QPointF(*one.anchor))
        self.text_field.begin((index, one), one, at, self.transform().m11())

    def _show_text(self, key: tuple[int | None, SldDrawing]) -> None:
        if key[0] is not None:
            self._scene.drawing_items[key[0]].setVisible(True)

    def _take_text(self, key: tuple[int | None, SldDrawing], text: str) -> None:
        index, one = key
        after = fitted(replace(one, text=text.rstrip()))
        if index is not None:
            if after.text != one.text:
                self.redrawn.emit(index, after)
        elif after.text:
            self.drawn.emit(after)

    def _drawing_at(self, position) -> DrawingItem | None:
        for item in self.items(position):
            if isinstance(item, DrawingItem) and item.index >= 0:
                return item
        return None

    def _handle_at(self, position: QPoint) -> tuple[DrawingItem, int] | None:
        """The handle there, of the only drawing that is selected."""
        chosen = self.selected_drawings()
        if len(chosen) != 1:
            return None
        item = self._scene.drawing_items[chosen[0]]
        for number, handle in enumerate(item.handles()):
            if (self.mapFromScene(handle) - position).manhattanLength() <= _HANDLE:
                return item, number
        return None

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802
        """Where a wire can be connected, and where what is being drawn or moved will be."""
        super().drawForeground(painter, rect)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.tool in ("wire", "bus"):
            painter.setPen(QPen(tone(_TERMINAL), 0.9))
            for x, y in self._targets.terminals:
                painter.drawEllipse(QPointF(x, y), 2.4, 2.4)
        if self.loose_shown:
            painter.setPen(QPen(tone(_LOOSE), 1.3))
            for x, y in self._loose:
                painter.drawEllipse(QPointF(x, y), 3.6, 3.6)
        if self._dragged is None:
            self._paint_marks(painter, self._marked, self._mark_color)
            self._paint_marks(painter, self._added, SELECTED)
        if self._held_label is not None:  # whose label it is
            place = self._held_label[0]
            label = self._scene.label_items[place].sceneBoundingRect().center()
            painter.setPen(QPen(tone(SELECTED), 0.9, Qt.PenStyle.DashLine))
            painter.drawLine(label, self._scene.items_by_index[place].boundingRect().center())
        for start, end in self._targets.lines_at(self._contacts):
            painter.setPen(QPen(tone(_CONTACT, 70), 10))
            painter.drawLine(QPointF(*start), QPointF(*end))
        for x, y in self._contacts:
            painter.setPen(QPen(tone(_CONTACT), 1.6))
            painter.setBrush(tone(_CONTACT, 70))
            painter.drawEllipse(QPointF(x, y), 5, 5)

    def _paint_marks(self, painter: QPainter, places: Sequence[int], color: str) -> None:
        """A frame at the marked components, and a band along wires and buses."""
        for place in places:
            item = self._scene.items_by_index[place]
            if draw.direction(item.component):
                painter.setPen(QPen(tone(color, 60), 7))
                painter.drawLine(*(QPointF(*end) for end in item.component.points[:2]))
            else:
                painter.setPen(QPen(tone(color), 1.2))
                painter.setBrush(tone(color, 28))
                painter.drawRoundedRect(item.boundingRect(), 3, 3)
                painter.setBrush(Qt.BrushStyle.NoBrush)

    def viewportEvent(self, event) -> bool:  # noqa: N802
        if event.type() != QEvent.Type.ToolTip:
            return super().viewportEvent(event)
        item = None if self.tool or self._dragged else self._component_at(event.pos())
        text = "" if item is None else self.tip(item.index)
        if text:
            box = self.mapFromScene(item.boundingRect()).boundingRect()
            # it goes when the pointer leaves the component
            around = box.united(QRect(event.pos(), QSize(1, 1)))
            QToolTip.showText(event.globalPos(), text, self.viewport(), around, 60000)
        else:
            QToolTip.hideText()
        return True

    def _component_at(self, position) -> ComponentItem | None:
        """The component there, or the one whose label is there."""
        place = self._label_at(position)
        if place is not None:
            return self._scene.items_by_index[place]
        for item in self.items(position):
            if isinstance(item, ComponentItem) and item.index >= 0:
                return item
        return None

    def _label_at(self, position) -> int | None:
        """The place of the component whose label is there."""
        point = self.mapToScene(position)
        for place, label in self._scene.label_items.items():
            # a font has some room above and below its letters
            if label.sceneBoundingRect().adjusted(0, 2, 0, -2).contains(point):
                return place
        return None

    def rename(self, place: int) -> None:
        """Let the label of a component be changed where it is."""
        self.show_place(place)
        label = self._scene.label_items.get(place)
        component = self._scene.components[place]
        if label is None:
            at = QPointF(*label_places(self._scene.components)[place])
        else:
            at = label.pos()
            label.setVisible(False)
        text = "" if component.label == "." else component.label
        scale = self.transform().m11()
        self.field.begin(place, text, self.mapFromScene(at), label_font(), scale)

    def _show_label(self, place: int) -> None:
        label = self._scene.label_items.get(place)
        if label is not None:
            label.setVisible(True)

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

    def _press_line(self) -> None:
        """Begin a wire or bus, or go on with it from its last point.

        A bus has two points. A wire goes on until it reaches something that it connects
        to, or until a click where it is already.
        """
        point = self._next_point()
        self._since = self._pointer
        if not self.points:
            self.points = [point]
        elif point == self.points[-1]:
            if len(self.points) > 1:
                self._end_line()
        else:
            self.points = draw.joined([*self.points, point])
            if self.tool == "bus" or self._targets.connects(point):
                self._end_line()
        self._show_ghost()

    def _end_line(self) -> None:
        points, self.points = self.points, []
        if len(points) > 1:
            self.lined.emit(self.tool, points)
        self._show_ghost()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        position = self._pressed = event.position().toPoint()
        point = self._pointer = self.mapToScene(position)
        left = event.button() == Qt.MouseButton.LeftButton
        if event.button() == Qt.MouseButton.MiddleButton or left and (self.hand or self._space):
            self._pan, self._pan_start = position, position
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if event.button() == Qt.MouseButton.RightButton:
            self._left_tool = self.escape()
            return
        if not left:
            return
        if self.tool in ("wire", "bus"):
            self._press_line()
            return
        if self.tool.startswith(TOOL):
            self._press_drawing()
            return
        if self.tool:
            tool = self.tool
            if not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.set_tool("")
            self.placed.emit(tool, point.x(), point.y())
            return
        item = self._component_at(position)
        if self.picker is not None:
            if item is not None:
                self.picker(item.index)
            return
        if handle := self._handle_at(position):
            self._sizing = *handle, handle[0].drawing
            return
        item = item or self._drawing_at(position)
        if item is None:
            self._band = QRubberBand(QRubberBand.Shape.Rectangle, self.viewport())
            self._band_start = point
            self._band.setGeometry(QRect(position, QSize()))
            self._band.show()
            return
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            item.setSelected(not item.isSelected())
            return
        if isinstance(item, DrawingItem):
            if not item.isSelected():
                self.select([], [item.index])
            self._held_label = None
            self._grip = item, point, None
            self._rest = draw.Targets(self._scene.components, self.selected_places())
            return
        if not item.isSelected():
            self.select([item.index])
        places = self.selected_places()
        held = self._label_at(position)
        self._held_label = None
        if held is not None and len(places) == 1:  # the label goes alone
            self._held_label = held, self._scene.label_items[held].pos()
        alone = len(places) == 1 and self._held_label is None and not self.selected_drawings()
        end = self._end_at(item, point) if alone else None
        self._grip = item, point, end
        self._rest = draw.Targets(self._scene.components, places)  # what stays

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self.mousePressEvent(event)  # two quick clicks are two clicks
        self._double = self._grip is not None and event.modifiers() == _NO_KEYS

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        event.accept()
        if event.reason() != event.Reason.Mouse:  # the key for the menu
            chosen = self.selected_places()
            place = chosen[0] if chosen else None
            box = self._scene.items_by_index[place].boundingRect() if chosen else None
            point = box.center() if box else self.mapToScene(self.viewport().rect().center())
            at = self.viewport().mapToGlobal(self.mapFromScene(point))
            self.menu_wanted.emit(place, point, at)
            return
        left_tool, self._left_tool = self._left_tool, False
        if left_tool or self._grip is not None or self._band is not None:
            return
        item = self._component_at(event.pos())
        drawing = self._drawing_at(event.pos()) if item is None else None
        if item is None and drawing is None:
            self.select([])
        elif item is None:
            if not drawing.isSelected():
                self.select([], [drawing.index])
        elif not item.isSelected():
            self.select([item.index])
        place = None if item is None else item.index
        self.menu_wanted.emit(place, self.mapToScene(event.pos()), event.globalPos())

    def select(self, places: Sequence[int], drawn: Sequence[int] = ()) -> None:
        """Select these components and free drawings, with one signal of the scene."""
        self._scene.blockSignals(True)
        self._scene.clearSelection()
        for place in places:
            self._scene.items_by_index[place].setSelected(True)
        for index in drawn:
            self._scene.drawing_items[index].setSelected(True)
        self._scene.blockSignals(False)
        self._scene.selectionChanged.emit()
        self.viewport().update()

    def mark(self, places: Sequence[int] = (), error: bool = True) -> None:
        """Show which components an error is about or, in another color, a warning."""
        self._marked = tuple(places)
        self._mark_color = _WRONG if error else _LOOSE
        self.viewport().update()

    def show_added(self, places: Sequence[int]) -> None:
        """Show which components are in the sum of impedances."""
        self._added = tuple(places)
        self.viewport().update()

    def show_loose(self, shown: bool) -> None:
        self.loose_shown = shown
        self.viewport().update()

    def show_place(self, place: int) -> None:
        """Select a component and bring it into the view, at a scale where it can be read."""
        self.select([place])
        box = self._scene.items_by_index[place].boundingRect()
        scale = self.transform().m11()
        margin = _AROUND / scale
        view = self.mapToScene(self.viewport().rect()).boundingRect()
        if scale < LEGIBLE:
            self.setTransform(QTransform.fromScale(LEGIBLE, LEGIBLE))
        elif view.adjusted(margin, margin, -margin, -margin).contains(box):
            return
        self._fit = None
        self.centerOn(box.center())

    def _show_grip(self, point: QPointF) -> tuple[int, int]:
        """Show the selected components, or the end of one, at the pointer."""
        item, start, last = self._grip
        if self._held_label is not None:
            place, home = self._held_label
            if not self._still(point):
                to = home + point - start
                self._scene.put_label(place, to.x(), to.y())
            self.viewport().update()
            return 0, 0
        dx, dy = draw.nearest(point.x() - start.x()), draw.nearest(point.y() - start.y())
        if last is not None:
            component = self._stretched(item, last, point)
            item.change(component, drawings([component])[0])
            self._contacts = self._rest.of_components([component])
            self.viewport().update()
            return 0, 0
        wanted = dx, dy, self._alone
        if self._dragged is not None and self._dragged[0] == wanted:
            return dx, dy
        self._show_as_it_is()
        if dx or dy:
            places = self.selected_places()
            change = moved_alone if self._alone or not places else follow
            after = change(self._scene.diagram, places, dx, dy)
            self._dragged = wanted, after
            self._show_moved(after)
        self.viewport().update()
        return dx, dy

    def _parts_of(self, place: int) -> list[QGraphicsItem]:
        """A component with its label and its result."""
        scene = self._scene
        parts = [
            scene.items_by_index[place], scene.label_items.get(place), scene.notes.get(place),
        ]  # fmt: skip
        return [part for part in parts if part is not None]

    def _show_moved(self, after: Followed) -> None:
        """Show how it would be after a move, with the wires that follow."""
        components = self._scene.components
        for index in self.selected_drawings():
            self._scene.drawing_items[index].setPos(*after.shift)
        for place in after.moved:
            for part in self._parts_of(place):
                part.setData(0, part.pos())
                part.setPos(part.pos() + QPointF(*after.shift))
        for place in after.replaced:
            for part in self._parts_of(place):
                part.setVisible(False)
        for wire in after.wires:
            item = ComponentItem(-1, wire, drawings([wire])[0])
            self._scene.addItem(item)
            self._new_wires.append(item)
        rest = [
            component for place, component in enumerate(components)
            if place not in after.moved and place not in after.replaced
        ]  # fmt: skip
        self._loose = loose_ends(after.diagram.components)
        self._contacts = draw.Targets([*rest, *after.wires]).of_components(
            [components[place] for place in after.moved], *after.shift
        )

    def _show_as_it_is(self) -> None:
        for item in self._new_wires:
            self._scene.removeItem(item)
        self._new_wires = []
        self._contacts = []
        if self._dragged is not None:
            after, self._dragged = self._dragged[1], None
            self._loose = loose_ends(self._scene.components)
            for item in self._scene.drawing_items:
                item.setPos(0, 0)
            for place in after.moved:
                for part in self._parts_of(place):
                    part.setPos(part.data(0))
            for place in after.replaced:
                for part in self._parts_of(place):
                    part.setVisible(True)

    def _stretched(self, item: ComponentItem, last: bool, point: QPointF) -> SldComponent:
        if item.data(1) is None:
            item.setData(1, item.component)
        component = item.data(1)
        to = point.x() if draw.direction(component) == "h" else point.y()
        return draw.stretched(component, last, to)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._last = event.position().toPoint()
        self._inside = self.viewport().rect().contains(self._last)
        self._alone = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
        self._follow(self._last)
        dragging = any((self._grip, self._band, self._from, self._sizing))
        far = (self._last - self._pressed).manhattanLength() >= _STILL
        if (dragging or self.points) and far and not self._beyond_edge().isNull():
            if not self._edge_timer.isActive():
                self._edge_timer.start()
        else:
            self._edge_timer.stop()

    def _beyond_edge(self) -> QPoint:
        """How far the pointer is beyond the edge of the view, or too near it."""
        area = self.viewport().rect().adjusted(_EDGE, _EDGE, -_EDGE, -_EDGE)
        x, y = self._last.x(), self._last.y()
        return QPoint(
            min(x - area.left(), 0) + max(x - area.right(), 0),
            min(y - area.top(), 0) + max(y - area.bottom(), 0),
        )

    def _move_at_edge(self) -> None:
        """Go on moving the diagram, so that what is dragged stays in the view."""
        beyond = self._beyond_edge()
        held = self.points or self._grip or self._band or self._from or self._sizing
        if beyond.isNull() or not held:
            self._edge_timer.stop()
            return
        self._fit = None
        self._scroll(QPoint(*(max(-24, min(24, round(n / 2))) for n in beyond.toTuple())))
        self._follow(self._last)

    def pointed(self) -> QPointF | None:
        """The place of the diagram at the pointer, if that is in the view."""
        return self.mapToScene(self._last) if self._inside else None

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._inside = False
        if self._grip is None and self._band is None:
            self._edge_timer.stop()  # the pointer is on its way to a panel
        super().leaveEvent(event)

    def _follow(self, position: QPoint) -> None:
        """Show what the pointer does at this place of the view."""
        point = self._pointer = self.mapToScene(position)
        if self._pan is not None:
            self._fit = None
            step, self._pan = position - self._pan, position
            self._scroll(-step)
        elif self.tool:
            self._show_ghost()
        elif self._sizing is not None:
            item, handle, _ = self._sizing
            item.change(item.resized(handle, point))
        elif self._grip is not None:
            self._show_grip(point)
        elif self._band is not None:
            start = self.mapFromScene(self._band_start)
            self._band.setGeometry(QRect(start, position).normalized())
        elif not self.hand and not self._space:
            self._show_cursor(position, point)

    def _show_cursor(self, position, point: QPointF) -> None:
        item = self._component_at(position)
        shape = Qt.CursorShape.ArrowCursor
        if self._handle_at(position):
            shape = Qt.CursorShape.CrossCursor
        elif item is None and self._drawing_at(position):
            shape = Qt.CursorShape.SizeAllCursor
        elif item is not None:
            shape = Qt.CursorShape.SizeAllCursor
            if self._end_at(item, point) is not None:
                wide = draw.direction(item.component) == "h"
                shape = Qt.CursorShape.SizeHorCursor if wide else Qt.CursorShape.SizeVerCursor
        self.viewport().setCursor(shape)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._edge_timer.stop()
        self._alone = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
        position = event.position().toPoint()
        point = self._pointer = self.mapToScene(position)
        if self._pan is not None:
            still = (position - self._pan_start).manhattanLength() < _STILL
            self._pan = None
            self._rest_cursor()
            if still and self.hand:
                item = self._component_at(position)
                self.select([] if item is None else [item.index])
        elif self.tool in ("wire", "bus"):
            left = event.button() == Qt.MouseButton.LeftButton
            if left and self.points and self._next_point() != self.points[-1]:
                self._press_line()  # it was drawn with the button held
        elif self._from is not None:
            several = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self._release_drawing(several)
        elif self._sizing is not None:
            item, _, before = self._sizing
            self._sizing = None
            after = ordered(item.drawing)
            item.change(before)
            if after != before:
                self.redrawn.emit(item.index, after)
        elif self._grip is not None:
            self._release_grip(point)
        elif self._band is not None:
            self._band.deleteLater()
            self._band = None
            box = QRectF(self._band_start, point).normalized()
            places = [
                item.index
                for item in self._scene.items_by_index
                if box.contains(item.boundingRect())
            ]
            drawn = [i.index for i in self._scene.drawing_items if box.contains(i.frame())]
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                places += self.selected_places()
                drawn += self.selected_drawings()
            self.select(places, drawn)

    def _still(self, point: QPointF) -> bool:
        """Whether the pointer is still where the button was pressed."""
        return (self.mapFromScene(point) - self._pressed).manhattanLength() < _STILL

    def _release_grip(self, point: QPointF) -> None:
        item, _, last = self._grip
        dx, dy = self._show_grip(point)
        self._grip = None
        self._contacts = []
        self.viewport().update()
        double, self._double = self._double, False
        still = self._still(point)
        held, self._held_label = self._held_label, None
        if double and still and isinstance(item, DrawingItem):
            self.select([], [item.index])
            if item.drawing.shape == TEXT:
                self.write_text(item.index, item.drawing)
            return
        if double and still:
            self.select([item.index])
            if held is not None:
                self.rename(item.index)
            else:
                self.opened.emit(item.index)
            return
        if held is not None:
            to = self._scene.label_items[held[0]].pos()
            if to != held[1]:
                self.label_moved.emit(held[0], to.x(), to.y())
            return
        if last is not None:
            before, after = item.data(1), item.component
            item.change(before, drawings([before])[0])
            if after != before:
                along = 0 if draw.direction(before) == "h" else 1
                self.stretched.emit(item.index, last, after.points[int(last)][along])
        elif dx or dy:
            self._show_as_it_is()  # the change may be refused
            self.moved.emit(dx, dy, self._alone)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        steps = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
                 Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}  # fmt: skip
        if event.key() in steps and (self.selected_places() or self.selected_drawings()):
            dx, dy = steps[event.key()]
            alone = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            self.moved.emit(dx * draw.GRID, dy * draw.GRID, alone)
            self.show_selected()
        elif event.key() == Qt.Key.Key_Backspace and self.points:
            self.points.pop()  # one corner back
            self._since = QPointF(*self.points[-1]) if self.points else self._pointer
            self._show_ghost()
        elif event.key() == Qt.Key.Key_Space:
            if not event.isAutoRepeat():
                self._space = True
                self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space = False
            self._rest_cursor()
        super().keyReleaseEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        self._space = False  # its release goes elsewhere
        super().focusOutEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802
        self.zoom(1.0015 ** event.angleDelta().y(), event.position().toPoint())
        event.accept()
