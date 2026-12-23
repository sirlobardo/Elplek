"""The diagram as a Qt scene, and the view on it."""

from __future__ import annotations

from collections.abc import Mapping

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QTransform,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)

from ..sld import SldComponent, SldDiagram
from .layout import TEXT, Taken, free_place, obstacles
from .symbols import bounds, drawing

BACKGROUND = QColor("#F8FAFC")
_GRID_COLOR = QColor("#D5DCE6")
_INK = QColor("#1E293B")
_NOT_IN_USE = QColor("#B8C0CC")
_SELECTED = QColor("#2563EB")
_ROLES = {
    "winding": QColor("#7E22CE"),
    "measure": QColor("#1D4ED8"),
    "green": QColor("#15803D"),
    "electromechanical": QColor("#9F1239"),
    "tint": QColor("#BAE6FD"),
    "fault": QColor("#DC2626"),
}
# Elplek's colors for wires and buses (`ColArr`, `Drawcomp.pas`), a little darker
_COLORS = {1: _INK, 2: QColor("#1D4ED8"), 3: QColor("#15803D"), 4: QColor("#DC2626"),
           5: QColor("#0891B2"), 6: QColor("#C026D3")}  # fmt: skip
_GRID = 16
_FONT = "Segoe UI"


def _font(height: float, bold: bool = False) -> QFont:
    font = QFont(_FONT)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    font.setPixelSize(max(1, round(height)))
    font.setBold(bold)
    return font


class ComponentItem(QGraphicsItem):
    """A component, painted from the shapes of `drawing`."""

    def __init__(self, index: int, component: SldComponent) -> None:
        super().__init__()
        self.index = index
        self.component = component
        self.shapes = drawing(component)
        left, top, right, bottom = bounds(self.shapes)
        self._bounds = QRectF(left, top, right - left, bottom - top).adjusted(-3, -3, 3, 3)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setToolTip(f"{component.kind} {component.label}".strip())
        self.setZValue(0 if component.kind in ("wire", "bus") else 1)

    def boundingRect(self) -> QRectF:  # noqa: N802
        return self._bounds

    def shape(self) -> QPainterPath:
        path = QPainterPath()
        path.addRect(self._bounds)
        return path

    def _color(self, role: str) -> QColor:
        if role == "tint":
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
        for index, component in enumerate(diagram.components if diagram else ()):
            item = ComponentItem(index, component)
            self.addItem(item)
            self.items_by_index.append(item)
        # the texts go last, because they give way to all the components
        self._taken: list[Taken] = [
            (box, 1.0) for item in self.items_by_index for box in obstacles(item.shapes)
        ]
        for item in self.items_by_index:
            if item.component.label:
                self._add_label(item.component)
        self._update_extent()

    def _update_extent(self) -> None:
        self.setSceneRect(self.itemsBoundingRect().adjusted(-80, -80, 80, 80))

    def _add_label(self, component: SldComponent) -> None:
        label = self.addSimpleText(component.label, _font(11))
        label.setBrush(_INK if component.in_use else _NOT_IN_USE)
        x, y = component.label_position
        if (x, y) == (0, 0):  # the file gives none
            x, y = component.left + component.width + 4, component.top
        self._taken.append(self._place(label, x, y, self._taken))
        label.setZValue(2)

    @staticmethod
    def _place(text: QGraphicsSimpleTextItem, x: float, y: float, taken: list[Taken]) -> Taken:
        """Put a text at this place or, if it covers something there, near it."""
        size = text.boundingRect()
        # a font has some room above and below its letters
        box = (x - 1, y + 2, x + size.width() + 1, y + size.height() - 2)
        place = free_place(box, taken)
        text.setPos(place[0] + 1, place[1] - 2)
        return place, TEXT

    def show_notes(self, notes: Mapping[int, str]) -> None:
        """Replace the results that are shown at the components."""
        for note in self.notes.values():
            self.removeItem(note)
        self.notes = {}
        taken = list(self._taken)
        for index, text in notes.items():
            item = self.items_by_index[index]
            component = item.component
            note = self.addSimpleText(text, _font(10, bold=True))
            note.setBrush(_ROLES["fault" if component.kind == "Short Circuit" else "measure"])
            box = note.boundingRect()
            x, y = _note_place(component, item.boundingRect(), box)
            taken.append(self._place(note, x, y, taken))
            note.setZValue(4)  # above the labels, for a place without room
            back = QGraphicsRectItem(box.adjusted(-1, 2, 1, -2), note)
            back.setBrush(QColor(255, 255, 255, 215))
            back.setPen(QPen(Qt.PenStyle.NoPen))
            back.setFlag(QGraphicsItem.GraphicsItemFlag.ItemStacksBehindParent)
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
    """The view: the wheel zooms at the pointer and dragging moves the diagram."""

    def __init__(self) -> None:
        super().__init__()
        self.show_scene(DiagramScene())
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def show_scene(self, scene: DiagramScene) -> None:
        self._scene = scene  # the view of Qt does not keep it alive
        self.setScene(scene)

    def zoom(self, factor: float) -> None:
        scale = self.transform().m11() * factor
        if 0.1 <= scale <= 12:
            self.scale(factor, factor)

    def fit(self) -> None:
        area = self.scene().itemsBoundingRect().adjusted(-24, -24, 24, 24)
        self.fitInView(area, Qt.AspectRatioMode.KeepAspectRatio)
        if self.transform().m11() > 2:  # a small diagram is not blown up
            self.setTransform(QTransform.fromScale(2, 2))
            self.centerOn(area.center())

    def wheelEvent(self, event) -> None:  # noqa: N802
        self.zoom(1.0015 ** event.angleDelta().y())
        event.accept()
