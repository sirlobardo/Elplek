"""The free drawings of a diagram: rectangles, ellipses, lines, triangles, arrows and texts.

They are not part of the network. Elplek's menu of graphical elements makes them
(``drawmenu.pas``) and its files have them in lines with a ``^``: a number that tells what
follows, and that in the next line. The numbers are

1. the shape, which begins a drawing;
2. two opposite corners, or the ends of a line, as ``x1;y1;x2;y2``;
3. the color of the line, as a Windows color (blue, green and red in one number);
4. the color of the inside, where white stands for none;
5. the width of the line, where 0 stands for a dashed one;
6. the direction, clockwise from 0 for up;
7. the direction in which a line was drawn;
8. the text, whose lines are separated by a line feed alone;
9. the font as ``name;style;size;color``, with 1 for bold and 2 for italic in the style;
10. the corner where the text begins, around which it turns.

The same lines without the ``^`` are Elplek's own files with drawings (``.grf``).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from .sld import SldDiagram
from .sld_notes import unwritable

FLAG = "^"
RECTANGLE, ELLIPSE, LINE, TRIANGLE, ARROW, TEXT = (
    "rectangle", "ellipse", "line", "triangle", "arrow", "text"
)  # fmt: skip
SHAPES = (RECTANGLE, ELLIPSE, LINE, TRIANGLE, ARROW, TEXT)
DIRECTIONS = ("up", "right", "down", "left")
_NUMBERS = {1: RECTANGLE, 2: ELLIPSE, 3: LINE, 4: TRIANGLE, 5: ARROW, 6: TEXT, 7: TEXT}
_ONE_LINE = 6  # an older text of one line, which is always horizontal
_WHITE = "#FFFFFF"

Point = tuple[int, int]


@dataclass(frozen=True)
class SldDrawing:
    """A free drawing.

    ``start`` and ``end`` are the ends of a line, or opposite corners of the others. ``fill`` is
    empty for a drawing without color inside. ``width`` 0 is a thin dashed line. ``direction`` is
    where a triangle or arrow points, and where a text goes. The size of a text is in points.
    """

    shape: str
    start: Point
    end: Point
    color: str = "#000000"
    fill: str = ""
    width: int = 1
    direction: str = "right"
    text: str = ""
    font: str = "Arial"
    size: int = 10
    bold: bool = False
    italic: bool = False
    text_color: str = "#000000"
    origin: Point | None = None  # where a text begins; ``None`` is at its first corner

    @property
    def box(self) -> tuple[int, int, int, int]:
        """The left, top, right and bottom side."""
        (x1, y1), (x2, y2) = self.start, self.end
        return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)

    @property
    def anchor(self) -> Point:
        """The point around which a text turns."""
        return self.start if self.origin is None else self.origin

    def moved(self, dx: int, dy: int) -> SldDrawing:
        origin = self.origin
        return replace(
            self,
            start=(self.start[0] + dx, self.start[1] + dy),
            end=(self.end[0] + dx, self.end[1] + dy),
            origin=None if origin is None else (origin[0] + dx, origin[1] + dy),
        )

    def corners(self) -> tuple[Point, ...]:
        """The corners of a triangle or arrow (``DrawTriangle`` and ``ArrowPoints``)."""
        left, top, right, bottom = self.box
        wide = self.direction in ("left", "right")
        # as if it pointed up, along its base (u) and from its tip (v)
        (u1, u2), (v1, v2) = ((top, bottom), (left, right)) if wide else (
            (left, right), (top, bottom)
        )  # fmt: skip
        if self.direction in ("right", "down"):
            v1, v2 = v2, v1
        middle = (u1 + u2) // 2
        if self.shape == TRIANGLE:
            points = [(u1, v2), (u2, v2), (middle, v1)]
        else:
            side, neck = (u2 - u1) // 4, v1 + int((v2 - v1) / 4)
            points = [(middle, v1), (u2, neck), (u2 - side, neck), (u2 - side, v2),
                      (u1 + side, v2), (u1 + side, neck), (u1, neck)]  # fmt: skip
        return tuple((v, u) if wide else (u, v) for u, v in points)


def _color(text: str, default: str) -> str:
    """A Windows color. The colors of the system, which are negative, have no fixed value."""
    try:
        number = int(text)
    except ValueError:
        return default
    if not 0 <= number <= 0xFFFFFF:
        return default
    return f"#{number & 0xFF:02X}{number >> 8 & 0xFF:02X}{number >> 16:02X}"


def _color_number(color: str) -> int:
    red, green, blue = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return red | green << 8 | blue << 16


def _integers(text: str, count: int) -> list[int] | None:
    parts = [part for part in text.split(";") if part]
    try:
        numbers = [int(part) for part in parts[:count]]
    except ValueError:
        return None
    return numbers if len(numbers) == count else None


def _whole(text: str, default: int) -> int:
    try:
        return int(text)
    except ValueError:
        return default


def parse_drawings(lines: Sequence[str]) -> tuple[SldDrawing, ...]:
    """The drawings of lines without the ``^``, in the order in which they are drawn."""
    found: list[SldDrawing] = []
    for key, value in zip(lines[::2], lines[1::2]):
        if key == "1":
            shape = _NUMBERS.get(_whole(value, 0))
            if shape is None:  # Elplek draws nothing for it
                found.append(SldDrawing("", (0, 0), (0, 0)))
                continue
            found.append(SldDrawing(shape, (0, 0), (0, 0), direction="up"))
            continue
        if not found:
            continue
        one = found[-1]
        if key == "2":
            x1, y1, x2, y2 = _integers(value, 4) or (0, 0, 0, 0)
            one = replace(one, start=(x1, y1), end=(x2, y2), origin=None)
        elif key == "3":
            one = replace(one, color=_color(value, one.color))
        elif key == "4":
            color = _color(value, "")
            one = replace(one, fill="" if color == _WHITE else color)
        elif key == "5":
            one = replace(one, width=max(_whole(value, one.width), 0))
        elif key == "6":
            number = _whole(value, 0)
            one = replace(one, direction=DIRECTIONS[number if 0 <= number < 4 else 0])
        elif key == "8":
            one = replace(one, text=value.replace("\r", ""))
        elif key == "9":
            parts = [part for part in value.split(";") if part]
            if len(parts) >= 4:
                style = _whole(parts[1], 0)
                one = replace(
                    one, font=parts[0], bold=style in (1, 3), italic=style in (2, 3),
                    size=abs(_whole(parts[2], one.size)) or one.size,
                    text_color=_color(parts[3], one.text_color),
                )  # fmt: skip
        elif key == "10":
            origin = _integers(value, 2)
            one = replace(one, origin=None if origin is None else (origin[0], origin[1]))
        found[-1] = one
    return tuple(one for one in found if one.shape)


def drawing_lines(drawings: Iterable[SldDrawing]) -> list[str]:
    """The lines of drawings, without the ``^`` (``OneElementToList``)."""
    lines = []
    numbers = {shape: number for number, shape in _NUMBERS.items()}  # a text is that of 7
    for one in drawings:
        (x1, y1), (x2, y2) = one.start, one.end
        lines += [
            "1", str(numbers[one.shape]), "2", f"{x1};{y1};{x2};{y2}",
            "3", str(_color_number(one.color)), "4", str(_color_number(one.fill or _WHITE)),
            "5", str(one.width), "6", str(DIRECTIONS.index(one.direction)),
        ]  # fmt: skip
        if one.shape == LINE:  # right and down, right and up, left and down, left and up
            lines += ["7", str(2 * (x1 > x2) + (y1 >= y2 if x1 > x2 else y1 > y2))]
        if one.shape == TEXT:
            style = one.bold + 2 * one.italic
            lines += ["8", one.text or "?",
                      "9", f"{one.font};{style};{one.size};{_color_number(one.text_color)}"]
        lines += ["10", "{};{}".format(*one.anchor)]
    return lines


def drawings(diagram: SldDiagram) -> tuple[SldDrawing, ...]:
    """The free drawings of a diagram, the one at the back first."""
    return parse_drawings([line[1:] for line in diagram.other_lines if line.startswith(FLAG)])


def with_drawings(diagram: SldDiagram, drawn: Iterable[SldDrawing]) -> SldDiagram:
    """The diagram with these drawings instead of its own."""
    drawn = tuple(drawn)
    for one in drawn:
        if refused := unwritable(one.text + one.font):
            raise ValueError(f"Elplek's file format cannot hold these characters: {refused}")
    others = [line for line in diagram.other_lines if not line.startswith(FLAG)]
    lines = [FLAG + line for line in drawing_lines(drawn)]
    return replace(diagram, other_lines=(*others, *lines))
