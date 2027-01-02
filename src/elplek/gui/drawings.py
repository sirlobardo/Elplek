"""The free drawings of a diagram on the screen, and the panel for them."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QFontMetricsF,
    QIcon,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPixmap,
    QPolygonF,
    QTransform,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
    QComboBox,
    QGraphicsItem,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..sld_drawings import (
    ARROW,
    DIRECTIONS,
    ELLIPSE,
    LINE,
    RECTANGLE,
    SHAPES,
    TEXT,
    TRIANGLE,
    SldDrawing,
)
from .language import tr
from .theme import adapted, tone

TOOL = "draw "  # before the shape, in the name of a tool of the view
STEP = 8  # the corners are on lines this far apart
_USUAL = (96, 48)  # the size of what is added with a click
_HANDLE = 7  # pixels of the screen
_NEAR = 8  # around a line, to take it
_SELECTED = "#2563EB"
_TURNS = {"right": 0, "down": 90, "left": 180, "up": 270}
# from the corner of a text to its first line, along it and across (`MemoTextOut`)
_OFFSETS = {"right": (8, 2), "up": (-2, 2), "left": (4, -2), "down": (2, -2)}
# those of Elplek's buttons
COLORS = {
    "#000000": "Black", "#808080": "Gray", "#FF0000": "Red", "#008000": "Green",
    "#0000FF": "Blue", "#FFFF00": "Yellow", "#00FF00": "Lime", "#00FFFF": "Cyan",
    "#FF00FF": "Magenta",
}  # fmt: skip


def snapped(point: QPointF) -> tuple[int, int]:
    return round(point.x() / STEP) * STEP, round(point.y() / STEP) * STEP


def with_usual_size(drawing: SldDrawing) -> SldDrawing:
    """Around its first corner, for one that was not drawn but only placed."""
    (x, y), (width, height) = drawing.start, _USUAL
    return replace(drawing, start=(x - width // 2, y - height // 2),
                   end=(x + width // 2, y + height // 2))  # fmt: skip


# -- the text


def text_font(drawing: SldDrawing) -> QFont:
    font = QFont(drawing.font)
    font.setPixelSize(max(1, round(drawing.size * 96 / 72)))
    font.setBold(drawing.bold)
    font.setItalic(drawing.italic)
    return font


def fitted(drawing: SldDrawing) -> SldDrawing:
    """A text with the corners that Elplek gives it (``MemoBoxExit``)."""
    if drawing.shape != TEXT:
        return drawing
    metrics = QFontMetrics(text_font(drawing))
    lines = drawing.text.split("\n")
    along = max(map(metrics.horizontalAdvance, lines)) + 16
    across = len(lines) * metrics.height() + metrics.height() // 2
    x, y = drawing.anchor
    left, top, right, bottom = {
        "right": (0, 0, along, across), "up": (0, -along, across, 0),
        "left": (-along, -across, 0, 0), "down": (-across, 0, 0, along),
    }[drawing.direction]  # fmt: skip
    return replace(drawing, start=(x + left, y + top), end=(x + right, y + bottom), origin=(x, y))


def _path(drawing: SldDrawing) -> QPainterPath:
    """The outline; that of a text is the box around it."""
    path = QPainterPath()
    left, top, right, bottom = drawing.box
    box = QRectF(left, top, right - left, bottom - top)
    if drawing.shape == LINE:
        path.moveTo(*drawing.start)
        path.lineTo(*drawing.end)
    elif drawing.shape == ELLIPSE:
        path.addEllipse(box)
    elif drawing.shape in (TRIANGLE, ARROW):
        path.addPolygon(QPolygonF([QPointF(*point) for point in drawing.corners()]))
        path.closeSubpath()
    elif drawing.shape == TEXT:
        change = QTransform().translate(*drawing.anchor).rotate(_TURNS[drawing.direction])
        metrics = QFontMetricsF(text_font(drawing))
        lines = drawing.text.split("\n")
        size = QRectF(*_OFFSETS[drawing.direction],
                      max(map(metrics.horizontalAdvance, lines)),
                      metrics.height() * len(lines))  # fmt: skip
        path.addPolygon(change.map(QPolygonF(size.adjusted(-2, 0, 2, 0))))
    else:
        path.addRect(box)
    return path


def paint(painter: QPainter, drawing: SldDrawing) -> None:
    if drawing.shape == TEXT:
        font = text_font(drawing)
        metrics = QFontMetricsF(font)
        painter.save()
        painter.translate(*drawing.anchor)
        painter.rotate(_TURNS[drawing.direction])
        painter.setFont(font)
        painter.setPen(adapted(drawing.text_color))
        x, y = _OFFSETS[drawing.direction]
        for number, line in enumerate(drawing.text.split("\n")):
            painter.drawText(QPointF(x, y + metrics.ascent() + number * metrics.height()), line)
        painter.restore()
        return
    pen = QPen(adapted(drawing.color), max(drawing.width, 1))
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    if not drawing.width:
        pen.setStyle(Qt.PenStyle.DashLine)
    painter.setPen(pen)
    fill = drawing.fill and drawing.shape != LINE
    painter.setBrush(adapted(drawing.fill, surface=True) if fill else Qt.BrushStyle.NoBrush)
    painter.drawPath(_path(drawing))


class DrawingItem(QGraphicsItem):
    """A free drawing. It is behind all the components, as in Elplek."""

    def __init__(self, index: int, drawing: SldDrawing) -> None:
        super().__init__()
        self.index = index
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setZValue(-1)
        self.change(drawing)

    def change(self, drawing: SldDrawing) -> None:
        self.prepareGeometryChange()
        self.drawing = drawing
        self._outline = _path(drawing)
        stroker = QPainterPathStroker()
        stroker.setWidth(max(drawing.width, 1) + _NEAR)
        self._near = stroker.createStroke(self._outline)
        margin = max(drawing.width, 1) + _NEAR
        self._bounds = self._outline.boundingRect().adjusted(-margin, -margin, margin, margin)

    def boundingRect(self) -> QRectF:  # noqa: N802
        return self._bounds

    def frame(self) -> QRectF:
        """What it takes, without the margin around it."""
        return self._outline.boundingRect()

    def shape(self) -> QPainterPath:
        """Where a click takes it: at its lines and, while one draws, also inside it.

        Else a large rectangle around components would be moved instead of selecting them.
        """
        inside = self.drawing.fill and getattr(self.scene(), "inside_counts", False)
        if self.drawing.shape == TEXT or inside and self.drawing.shape != LINE:
            return self._near.united(self._outline)
        return self._near

    def handles(self) -> tuple[QPointF, ...]:
        """The points that change its size."""
        if self.drawing.shape == TEXT:
            return ()
        (x1, y1), (x2, y2) = self.drawing.start, self.drawing.end
        points = [(x1, y1), (x2, y2)]
        if self.drawing.shape != LINE:
            points += [(x1, y2), (x2, y1)]
        return tuple(QPointF(*point) for point in points)

    def resized(self, handle: int, point: QPointF) -> SldDrawing:
        """With this handle at another place."""
        x, y = snapped(point)
        (x1, y1), (x2, y2) = self.drawing.start, self.drawing.end
        start, end = {0: ((x, y), (x2, y2)), 1: ((x1, y1), (x, y)),
                      2: ((x, y1), (x2, y)), 3: ((x1, y), (x, y2))}[handle]  # fmt: skip
        return replace(self.drawing, start=start, end=end, origin=None)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        paint(painter, self.drawing)
        if not self.isSelected():
            return
        scale = painter.worldTransform().m11() or 1
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.drawing.shape != LINE:
            painter.setPen(QPen(tone(_SELECTED), 1 / scale, Qt.PenStyle.DashLine))
            painter.drawPath(self._outline if self.drawing.shape == TEXT else _box_path(self))
        painter.setPen(QPen(tone(_SELECTED), 1.2 / scale))
        painter.setBrush(tone("white"))
        half = _HANDLE / 2 / scale
        for point in self.handles():
            painter.drawRect(QRectF(point.x() - half, point.y() - half, 2 * half, 2 * half))


def _box_path(item: DrawingItem) -> QPainterPath:
    path = QPainterPath()
    path.addRect(item.frame())
    return path


def ordered(corners: SldDrawing) -> SldDrawing:
    """With the upper left corner first, as Elplek keeps all but the lines."""
    if corners.shape in (LINE, TEXT):
        return corners
    left, top, right, bottom = corners.box
    return replace(corners, start=(left, top), end=(right, bottom), origin=None)


def brought(
    drawn: Sequence[SldDrawing], chosen: Iterable[int], front: bool
) -> tuple[tuple[SldDrawing, ...], tuple[int, ...]]:
    """The drawings with the chosen ones in front of or behind the others, and their places."""
    chosen = sorted(chosen)
    others = [one for place, one in enumerate(drawn) if place not in chosen]
    moved = [drawn[place] for place in chosen]
    first = len(others) if front else 0
    result = [*others, *moved] if front else [*moved, *others]
    return tuple(result), tuple(range(first, first + len(moved)))


# -- the field for a text


class DrawingField(QPlainTextEdit):
    """Writes a text at its place. A click elsewhere takes it; Esc leaves it as it was."""

    entered = Signal(object, str)  # what `begin` got, and the text
    left = Signal(object)  # before that, and also with Esc

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("rename")
        self.key: object = None
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(2)
        self.setTabChangesFocus(True)
        self.textChanged.connect(self._settle)
        self.hide()

    def begin(self, key: object, drawing: SldDrawing, at: QPoint, scale: float) -> None:
        self.key = key
        font = text_font(drawing)
        size = max(12, round(font.pixelSize() * scale))
        # the style of the window has a size for all fields, which goes before a font
        self.setStyleSheet(
            f"font-family: '{font.family()}'; font-size: {size}px; "
            f"font-weight: {700 if drawing.bold else 400}; "
            f"font-style: {'italic' if drawing.italic else 'normal'}"
        )
        self.ensurePolished()
        self.setPlainText(drawing.text)
        self._settle()
        self.move(at)
        self.show()
        self.setFocus()
        self.selectAll()

    def _settle(self) -> None:
        metrics = QFontMetrics(self.font())
        lines = self.toPlainText().split("\n")
        width = max(map(metrics.horizontalAdvance, lines)) + 2 * metrics.averageCharWidth()
        self.resize(max(width, 80) + 14, len(lines) * metrics.lineSpacing() + 10)

    def finish(self, take: bool = True) -> None:
        if self.key is None:
            return
        key, self.key = self.key, None  # hiding it takes the focus away: only once
        text, inside = self.toPlainText(), self.hasFocus()
        self.hide()
        if inside:
            self.parentWidget().setFocus()
        self.left.emit(key)
        if take:
            self.entered.emit(key, text)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        if event.reason() != Qt.FocusReason.PopupFocusReason:  # its own menu
            self.finish()

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape:
            event.accept()  # else it would be the shortcut of the window
            return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        ctrl = event.modifiers() & Qt.KeyboardModifier.ControlModifier
        if event.key() == Qt.Key.Key_Escape:
            self.finish(take=False)
        elif ctrl and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.finish()
        else:
            super().keyPressEvent(event)


# -- the panel


def _pixmap(draw: Callable[[QPainter], None]) -> QIcon:
    pixmap = QPixmap(72, 72)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(3, 3)
    draw(painter)
    painter.end()
    return QIcon(pixmap)


def shape_icon(shape: str, direction: str = "right") -> QIcon:
    if shape == TEXT:
        def write(painter: QPainter) -> None:
            font = QFont("Segoe UI")
            font.setPixelSize(20)
            painter.setFont(font)
            painter.setPen(tone("#1E293B"))
            painter.drawText(QRectF(0, 0, 24, 24), int(Qt.AlignmentFlag.AlignCenter), "T")

        return _pixmap(write)
    start, end = {LINE: ((3, 20), (21, 4)), RECTANGLE: ((3, 5), (21, 19)),
                  ELLIPSE: ((2, 5), (22, 19))}.get(shape, ((4, 4), (20, 20)))  # fmt: skip
    one = SldDrawing(shape, start, end, direction=direction)

    def draw(painter: QPainter) -> None:
        painter.setPen(QPen(tone("#1E293B"), 1.5))
        painter.drawPath(_path(one))

    return _pixmap(draw)


def _color_icon(color: str) -> QIcon:
    def draw(painter: QPainter) -> None:
        painter.setPen(QPen(tone("#94A3B8"), 1))
        painter.setBrush(adapted(color) if color else Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(3, 3, 18, 18), 3, 3)
        if not color:  # none
            painter.setPen(QPen(tone("#DC2626"), 1.6))
            painter.drawLine(QPointF(4, 20), QPointF(20, 4))

    return _pixmap(draw)


class _Colors(QWidget):
    """Elplek's colors, and any other one."""

    chosen = Signal(str)

    def __init__(self, none: bool = False) -> None:
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(1)
        self.color = "#000000"
        self.buttons: dict[str, QToolButton] = {}
        names = {**({"": "No fill"} if none else {}), **COLORS}
        for color, name in names.items():
            self.buttons[color] = self._button(name, partial_choice(self._choose, color))
        self.other = self._button("Other color...", self._ask)
        for number, button in enumerate([*self.buttons.values(), self.other]):
            grid.addWidget(button, number // 6, number % 6)
        grid.setColumnStretch(6, 1)
        self.draw_icons()
        self.show_color("" if none else self.color)

    def _button(self, name: str, slot: Callable[[], None]) -> QToolButton:
        button = QToolButton(checkable=True, objectName="tool")
        button.setToolTip(tr(name))
        button.setIconSize(QSize(20, 20))
        button.setFixedSize(28, 28)
        button.clicked.connect(lambda _: slot())
        return button

    def draw_icons(self) -> None:
        for color, button in self.buttons.items():
            button.setIcon(_color_icon(color))
        self.other.setIcon(_color_icon(self.color) if self.color not in self.buttons else QIcon())
        self.other.setText("" if self.color not in self.buttons else "…")

    def show_color(self, color: str | None) -> None:
        """The color of what is selected, or none if there are several."""
        for name, button in self.buttons.items():
            button.setChecked(name == color)
        self.other.setChecked(color is not None and color not in self.buttons)
        if color is not None:
            self.color = color
        self.draw_icons()

    def _choose(self, color: str) -> None:
        self.show_color(color)
        self.chosen.emit(color)

    def _ask(self) -> None:
        color = QColorDialog.getColor(QColor(self.color or "white"), self, tr("Other color"))
        if color.isValid():
            self._choose(color.name().upper())
        else:
            self.show_color(self.color)


def partial_choice(slot: Callable[[str], None], value: str) -> Callable[[], None]:
    return lambda: slot(value)


class DrawingsPanel(QWidget):
    """The shapes, and how the selected drawings or else the next one look."""

    tool_wanted = Signal(str)  # a shape, or nothing
    changed = Signal(dict)  # fields of `SldDrawing`

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.next = SldDrawing(RECTANGLE, (0, 0), (0, 0))
        self._shown: tuple[SldDrawing, ...] = ()
        self.tools: dict[str, QToolButton] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 6, 10)
        layout.setSpacing(4)
        self.heading = self._section(layout, "Add a drawing")
        grid = QGridLayout()
        grid.setSpacing(2)
        for number, (shape, name) in enumerate(zip(SHAPES, (
            "Rectangle", "Ellipse", "Line", "Triangle", "Arrow", "Text"
        ))):  # fmt: skip
            button = QToolButton(checkable=True, objectName="tool")
            button.setToolTip(tr(name))
            button.setIconSize(QSize(28, 28))
            button.setFixedSize(44, 42)
            button.clicked.connect(
                lambda on, shape=shape: self.tool_wanted.emit(shape if on else "")
            )
            self.tools[shape] = button
            grid.addWidget(button, number // 4, number % 4)
        grid.setColumnStretch(4, 1)
        layout.addLayout(grid)
        self.about = QLabel(wordWrap=True, objectName="meaning")
        layout.addWidget(self.about)

        self.lines = self._part(layout, "Line")
        self.line_color = _Colors()
        self.line_color.chosen.connect(lambda color: self._change(color=color))
        self.lines.layout().addWidget(self.line_color)
        self.width = QComboBox()
        self.width.addItem(tr("Dashed"), 0)
        for width in range(1, 7):
            self.width.addItem(tr(f"Width {width}"), width)
        self.width.setCurrentIndex(1)
        self.width.activated.connect(lambda _: self._change(width=self.width.currentData()))
        self.lines.layout().addWidget(self.width)

        self.inside = self._part(layout, "Fill")
        self.fill_color = _Colors(none=True)
        self.fill_color.chosen.connect(lambda color: self._change(fill=color))
        self.inside.layout().addWidget(self.fill_color)

        self.letters = self._part(layout, "Text")
        self.text_color = _Colors()
        self.text_color.chosen.connect(lambda color: self._change(text_color=color))
        self.letters.layout().addWidget(self.text_color)
        row = QHBoxLayout()
        self.size = QSpinBox(minimum=4, maximum=96, value=self.next.size, suffix=" pt")
        self.size.setKeyboardTracking(False)
        self.size.valueChanged.connect(lambda size: self._change(size=size))
        row.addWidget(self.size)
        self.bold = QToolButton(text=tr("B"), checkable=True, toolTip=tr("Bold"))
        self.italic = QToolButton(text=tr("I"), checkable=True, toolTip=tr("Italic"))
        for button, name in ((self.bold, "bold"), (self.italic, "italic")):
            font = button.font()
            getattr(font, "set" + name.capitalize())(True)
            button.setFont(font)
            button.clicked.connect(lambda on, name=name: self._change(**{name: on}))
            row.addWidget(button)
        row.addStretch()
        self.letters.layout().addLayout(row)

        self.ways = self._part(layout, "Direction")
        row = QHBoxLayout()
        row.setSpacing(2)
        self.directions = QButtonGroup(self)
        self.direction: dict[str, QToolButton] = {}
        for name, title in zip(DIRECTIONS, ("Up", "Right", "Down", "Left")):
            button = QToolButton(checkable=True, objectName="tool", toolTip=tr(title))
            button.setIconSize(QSize(20, 20))
            button.setFixedSize(32, 30)
            button.clicked.connect(lambda _, name=name: self._change(direction=name))
            self.directions.addButton(button)
            self.direction[name] = button
            row.addWidget(button)
        row.addStretch()
        self.ways.layout().addLayout(row)
        layout.addStretch()
        self.draw_icons()
        self.show_drawings(())

    @staticmethod
    def _section(layout, title: str) -> QLabel:
        label = QLabel(tr(title).upper(), objectName="section")
        label.setContentsMargins(2, 6, 0, 0)
        layout.addWidget(label)
        return label

    def _part(self, layout: QVBoxLayout, title: str) -> QWidget:
        part = QWidget()
        inner = QVBoxLayout(part)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(4)
        self._section(inner, title)
        layout.addWidget(part)
        return part

    def draw_icons(self) -> None:
        """Also after a change of the theme."""
        for shape, button in self.tools.items():
            button.setIcon(shape_icon(shape))
        for name, button in self.direction.items():
            button.setIcon(shape_icon(ARROW, name))
        for colors in (self.line_color, self.fill_color, self.text_color):
            colors.draw_icons()

    def drawing(self, shape: str) -> SldDrawing:
        """The next one of this shape."""
        return replace(self.next, shape=shape)

    def _change(self, **values) -> None:
        self.next = replace(self.next, **values)
        if self._shown:
            self.changed.emit(values)
        else:
            self._show_parts()

    def show_tool(self, shape: str) -> None:
        for name, button in self.tools.items():
            button.setChecked(name == shape)
        self._show_parts()

    def show_drawings(self, drawn: Sequence[SldDrawing]) -> None:
        """How the selected ones look."""
        self._shown = tuple(drawn)
        self._show_parts()

    def _show_parts(self) -> None:
        tool = next((name for name, button in self.tools.items() if button.isChecked()), "")
        shown = self._shown or (self.drawing(tool or RECTANGLE),)
        shapes = {one.shape for one in shown}
        if not self._shown and not tool:
            shapes = {RECTANGLE}

        def common(name: str):
            values = {getattr(one, name) for one in shown}
            return values.pop() if len(values) == 1 else None

        text = "Select a drawing to change it, or choose one to add"
        if self._shown:
            text = "These are of what is selected"
        elif tool:
            text = "These are of the next drawing"
        self.about.setText(tr(text))
        self.lines.setVisible(bool(shapes - {TEXT}))
        self.inside.setVisible(bool(shapes - {TEXT, LINE}))
        self.letters.setVisible(TEXT in shapes)
        self.ways.setVisible(bool(shapes & {TEXT, TRIANGLE, ARROW}))
        self.line_color.show_color(common("color"))
        self.fill_color.show_color(common("fill"))
        self.text_color.show_color(common("text_color"))
        self.width.setCurrentIndex(self.width.findData(common("width")))
        self.size.blockSignals(True)
        self.size.setValue(common("size") or self.size.value())
        self.size.blockSignals(False)
        self.bold.setChecked(bool(common("bold")))
        self.italic.setChecked(bool(common("italic")))
        direction = common("direction")
        self.directions.setExclusive(False)
        for name, button in self.direction.items():
            button.setChecked(name == direction)
        self.directions.setExclusive(True)
