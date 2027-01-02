"""The drawings of the components, as lines, circles and short texts.

They are redrawn after the symbols of Elplek (``Imagopas.dfm``) with its sizes and
connection points, so that a diagram keeps its layout. Most are drawn once, connected at
the top of a square of 32 x 32, and turned to the side of the first connection point.
Texts keep upright. `drawing` gives the shapes in the coordinates of the diagram.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from math import cos, pi, sin

from ..sld import SldComponent
from ..sld_relays import _current_point
from ..sld_symbols import SLD_SYMBOLS
from .several import symbol_of

Point = tuple[float, float]
_WIRE = 1.7
_BUS = 4.6
_DASHED = (4.0, 3.0)
_WIRE_DASHES = {0: (), 1: (4.0, 2.5), 2: (1.2, 1.8)}
_SIDES = {(16, 0): "top", (0, 16): "left", (16, 32): "bottom", (32, 16): "right"}


@dataclass(frozen=True)
class Shape:
    """A line through ``points``, a circle around the only one or a text centred on it.

    The two points of "words" are the left end of their base line and, by an estimate of
    their length, the upper right corner.

    ``role`` names the color: "main" is that of the component, and the others, such as
    "winding" and "fault", are the same for all of them.
    """

    kind: str  # "line", "area", "circle", "disc", "text" or "words"
    points: tuple[Point, ...]
    size: float = 0.0  # radius of a circle, height of a text
    text: str = ""
    role: str = "main"
    width: float = 1.4
    dash: tuple[float, ...] = ()  # lengths of the dashes and the spaces, in widths

    def moved(self, change: Callable[[float, float], Point]) -> Shape:
        return replace(self, points=tuple(change(x, y) for x, y in self.points))


def _line(
    *numbers: float, role: str = "main", width: float = 1.4, dash: tuple[float, ...] = ()
) -> Shape:
    points = tuple(zip(numbers[::2], numbers[1::2], strict=True))
    return Shape("line", points, role=role, width=width, dash=dash)


def _area(*numbers: float, role: str = "main") -> Shape:
    return Shape("area", tuple(zip(numbers[::2], numbers[1::2], strict=True)), role=role)


def _box(x: float, y: float, width: float, height: float, role: str = "main") -> Shape:
    right, bottom = x + width, y + height
    return _line(x, y, right, y, right, bottom, x, bottom, x, y, role=role)


def _circle(x: float, y: float, radius: float, role: str = "main") -> Shape:
    return Shape("circle", ((x, y),), radius, role=role)


def _text(x: float, y: float, text: str, size: float, role: str = "main") -> Shape:
    return Shape("text", ((x, y),), size, text, role)


def _arc(x: float, y: float, radius: float, start: float, end: float) -> Shape:
    """An arc as a line, with the angles in degrees, clockwise from the right."""
    angles = [(start + (end - start) * i / 16) * pi / 180 for i in range(17)]
    return Shape("line", tuple((x + radius * cos(a), y + radius * sin(a)) for a in angles))


def _capacitor(_: SldComponent) -> list[Shape]:
    return [
        _line(16, 0, 16, 14),
        _line(8, 14, 24, 14, width=2),
        _line(8, 18, 24, 18, width=2),
        _line(16, 18, 16, 32),
    ]


def _ground(_: SldComponent) -> list[Shape]:
    lines = [_line(8, 15, 24, 15), _line(11, 18.5, 21, 18.5), _line(14, 22, 18, 22)]
    return [_line(16, 0, 16, 15), *lines]


def _transformer(_: SldComponent) -> list[Shape]:
    return [
        _circle(16, 11.2, 7.7),
        _circle(16, 20.8, 7.7),
        _line(16, 0, 16, 3.5, width=_WIRE),
        _line(16, 28.5, 16, 32, width=_WIRE),
    ]


def _three_windings(component: SldComponent) -> list[Shape]:
    # the symbols "3c" have the second and the third winding in the other order
    second, third = "32" if component.symbol.startswith("Trafo3c") else "23"
    return [
        _circle(16, 8, 6.5),
        _circle(11, 16, 6.5),
        _circle(21, 16, 6.5),
        _line(16, 0, 16, 1.5, width=_WIRE),
        _line(0, 16, 4.5, 16, width=_WIRE),
        _line(27.5, 16, 32, 16, width=_WIRE),
        _text(25, 3.5, "1", 7, "fault"),
        _text(2.5, 22, second, 7, "fault"),
        _text(29.5, 22, third, 7, "fault"),
    ]


def _connections(component: SldComponent) -> str:
    """Y or D for each circle of a transformer."""
    if component.kind != "Three-winding transformer":
        return component.kind.removeprefix("Transformator").replace(" ", "") or "YY"
    tertiary = "Y" if component["type"] == 1 else "D"
    return f"Y{tertiary}Y" if component.symbol.startswith("Trafo3c") else f"YY{tertiary}"


def _windings(component: SldComponent, circles: list[Shape]) -> list[Shape]:
    """The star or the delta in each circle, away from where the circles overlap."""
    centres = [circle.points[0] for circle in circles]
    x0, y0 = (sum(values) / len(centres) for values in zip(*centres))
    shapes = []
    for (x, y), connection in zip(centres, _connections(component)):
        x, y = x + 0.3 * (x - x0), y + 0.3 * (y - y0)
        if connection == "Y":
            arms = _line(x - 3, y - 3, x, y, x + 3, y - 3, role="winding", width=1.2)
            shapes += [arms, _line(x, y, x, y + 3.6, role="winding", width=1.2)]
        else:
            corners = (x, y - 3.3, x + 3.4, y + 2.7, x - 3.4, y + 2.7, x, y - 3.3)
            shapes.append(_line(*corners, role="winding", width=1.2))
    return shapes


def _autotransformer(_: SldComponent) -> list[Shape]:
    return [
        _line(16, 0, 16, 4),
        _arc(16, 11, 7, 270, 360),
        _circle(16, 20, 8),
        _line(16, 28, 16, 32),
        _line(23, 11, 23, 16, 32, 16),
        _text(23, 3, "1", 7, "winding"),
    ]


def _ideal_transformer(_: SldComponent) -> list[Shape]:
    return [
        _line(16, 0, 16, 2),
        _box(9, 2, 14, 12),
        _line(9, 14, 23, 2),
        _line(16, 14, 16, 16),
        _text(12.5, 5.5, "Y", 5.5, "winding"),
        _text(19.5, 10.5, "Δ", 5.5, "winding"),
    ]


def _generator(_: SldComponent) -> list[Shape]:
    return [_line(16, 0, 16, 6, width=_WIRE), _circle(16, 16, 10), _text(16, 16, "G", 11)]


def _motor(_: SldComponent) -> list[Shape]:
    return [_line(16, 0, 16, 5, width=_WIRE), _circle(16, 15.5, 10.5)]


def _upright(component: SldComponent, side: str, shapes: list[Shape]) -> list[Shape]:
    """What does not turn with the symbol."""
    if component.kind == "Generator":  # its star point is always at the same place
        arms = _line(1.5, 19.5, 6, 24, 9, 21, role="winding")
        return [_line(0, 24, 6, 24), arms, _line(6, 24, 6, 30, role="winding")]
    if "otor" in component.kind:
        ((x, y),) = shapes[1].points
        letter = _text(x, y - 4, "M", 8.5)
        if component.kind == "Synch.Motor":
            spot = Shape("disc", ((x, y + 4.3),), 4.2, role="highlight")
            return [letter, spot, _text(x, y + 4.3, "S", 7, "winding")]
        return [letter, _text(x, y + 4.5, "AS", 7, "fault")]
    if component.kind.startswith("Transformator"):
        x, y = {"top": (26, 3.5), "left": (3, 25), "bottom": (26, 28.5), "right": (29, 25)}[side]
        return [_text(x, y, "1", 7, "winding"), *_windings(component, shapes[:2])]
    if component.kind == "Three-winding transformer":
        return _windings(component, shapes[:3])
    return []


def _load(_: SldComponent) -> list[Shape]:
    half = _area(4, 21, 28, 11, 28, 21)
    return [_line(16, 0, 16, 11, width=_WIRE), _box(4, 11, 24, 10), half]


def _current_drain(_: SldComponent) -> list[Shape]:
    arrow = _area(12, 18, 20, 18, 16, 24, role="measure")
    return [_line(16, 0, 16, 5), _box(8, 5, 16, 21), _line(16, 8, 16, 19, role="measure"), arrow]


def _unsymmetrical_load(_: SldComponent) -> list[Shape]:
    return [
        _line(16, 0, 16, 5),
        _box(8.5, 5, 15, 10.5),
        _line(8.5, 15.5, 23.5, 5, role="fault"),
        _area(12.5, 11, 19.5, 11, 16, 15.5),
    ]


def _feeder(_: SldComponent) -> list[Shape]:
    return [_line(16, 0, 16, 16, width=_WIRE), _line(3, 16, 29, 16, width=5)]


def _impedance(component: SldComponent) -> list[Shape]:
    text, size = {
        "Isolating impedance": ("∞", 9),
        "Sequence Impedance": ("012", 5),
    }.get(component.kind, ("Z", 8))
    box = [_line(16, 0, 16, 6), _box(11, 6, 10, 20), _line(16, 26, 16, 32)]
    return [*box, _text(16, 16, text, size, "winding")]


def _is_open(component: SldComponent) -> bool:
    if component.kind == "Breaker":
        return component.status not in ("wire", "nowire")
    return component.status == "open"


def _breaker(component: SldComponent) -> list[Shape]:
    """Closed as a line through its contacts; open on yellow, as in Elplek."""
    number, is_open = symbol_of(component), _is_open(component)
    if number in (1, 2):
        return _square_breaker(is_open, withdrawable=number == 2)
    contact = [_line(12.5, 4.5, 19.5, 11.5), _line(12.5, 11.5, 19.5, 4.5)]
    if number:
        contact = []
    ends = [_line(16, 0, 16, 8, width=_WIRE), _line(16, 26, 16, 32, width=_WIRE)]
    if number == 4 and not is_open:
        return _arc_breaker()
    if is_open:
        ground = _area(6, 3, 22, 3, 22, 28, 6, 28, role="highlight")
        return [ground, *ends, *contact, _line(16, 26, 8, 11, width=_WIRE)]
    fixed = _area(13.8, 23, 18.2, 23, 18.2, 27.5, 13.8, 27.5)
    return [*ends, *contact, _line(16, 8, 16, 26, width=_WIRE), fixed]


def _square_breaker(is_open: bool, withdrawable: bool) -> list[Shape]:
    fill = _area(10, 10, 22, 10, 22, 22, 10, 22, role="highlight" if is_open else "main")
    shapes = [*_ends(10, 22), fill, _box(10, 10, 12, 12)]
    if withdrawable:
        for y in (1, 4):
            shapes += [
                _line(11.5, y + 4, 16, y, 20.5, y + 4, width=1.2),
                _line(11.5, 28 - y, 16, 32 - y, 20.5, 28 - y, width=1.2),
            ]
    return shapes


def _arc_breaker() -> list[Shape]:
    """A contact that is drawn as an arc, with three short lines across it."""
    arc = _line(14.5, 7, 11.5, 11, 10.5, 16, 11.5, 21, 14.5, 25)
    across = [_line(8, y, 13, y, width=1.1) for y in (14, 16, 18)]
    return [*_ends(4, 28), _circle(16, 6, 2), _circle(16, 26, 2), arc, *across]


def _ends(top: float, bottom: float) -> list[Shape]:
    return [_line(16, 0, 16, top, width=_WIRE), _line(16, bottom, 16, 32, width=_WIRE)]


def _breaker_box(component: SldComponent) -> list[Shape]:
    """The second breaker, whose symbol is one of 18 for equipment that opens a circuit.

    What is open is yellow, as in Elplek.
    """
    number, is_open = symbol_of(component), _is_open(component)

    def body(left: float, top: float, width: float, height: float) -> list[Shape]:
        ground = _area(left, top, left + width, top, left + width, top + height, left, top + height,
                       role="highlight")  # fmt: skip
        return [ground] if is_open else []

    if number == 1:
        fill = body(11, 6, 10, 20) or [_area(11, 6, 21, 6, 21, 26, 11, 26)]
        return [*_ends(6, 26), *fill, _box(11, 6, 10, 20)]
    contacts = [Shape("disc", ((16, 7),), 2), Shape("disc", ((16, 25),), 2)]
    if number in (2, 3):
        switch = [_line(16, 7, 15.2, 13, 13, 19.5), Shape("disc", ((13, 20),), 1.7)]
        motor = [_text(19.6, 17, "M", 6, "measure")] if number == 3 else []
        return [*body(9, 3, 14, 26), *_ends(7, 25), *contacts, *switch, *motor, _box(9, 3, 14, 26)]
    if number == 4:
        bridge = _line(20.5, 7, 20.5, 25)
        return [*body(9, 4, 14, 24), *_ends(7, 25), *contacts, bridge]
    if number == 5:
        wave = _line(16, 7, 12, 8.5, 10.8, 11.5, 12.5, 14, 19.5, 18, 21.2, 20.5, 20, 23.5, 16, 25)
        return [*body(9, 4, 14, 24), *_ends(7, 25), *contacts, wave]
    if number == 6:
        ground = [Shape("disc", ((16, 16),), 9, role="highlight")] if is_open else []
        cross = [_line(9.7, 9.7, 22.3, 22.3), _line(9.7, 22.3, 22.3, 9.7)]
        return [*ground, *_ends(7, 25), _circle(16, 16, 9), *cross]
    if number in (13, 14):
        ground = [*body(12, 7, 8, 8), *body(12, 17, 8, 8)]
        arms = [_line(20, 7, 23, 4, 23, 1), _line(20, 25, 23, 28, 23, 31)] if number == 14 else []
        return [*ground, *_ends(7, 25), _box(12, 7, 8, 8), _box(12, 17, 8, 8), *arms]
    if number == 15:
        ground = [Shape("disc", ((16, y),), 4, role="highlight") for y in (11, 21)]
        circles = [_circle(16, 11, 4), _circle(16, 21, 4)]
        return [*(ground if is_open else []), *_ends(7, 25), *circles]
    if number in (17, 18):
        radius = 3 if number == 17 else 2
        circles = [_circle(16, 10, radius), _circle(16, 22, radius)]
        letter = [_text(21.5, 10, "R", 6, "fault")] if number == 18 else []
        ends = _ends(10 - radius, 22 + radius)
        return [*body(7, 5, 18, 22), *ends, *circles, *letter, _box(7, 5, 18, 22)]
    inside = {
        7: [_area(9, 9, 16, 9, 16, 16, 9, 16)],
        8: [_area(9, 9, 16, 9, 16, 16, 9, 16), _area(16, 16, 23, 16, 23, 23, 16, 23)],
        9: [_area(9, 9, 16, 9, 16, 16, 9, 16), _area(16, 16, 23, 16, 23, 23, 16, 23),
            _area(18, 11, 21, 11, 21, 14, 18, 14)],
        10: [_area(9, 9, 23, 23, 9, 23)],
        11: [_area(13, 9, 19, 9, 19, 23, 13, 23)],
        12: [_line(11, 15, 12.5, 12.5, 14.5, 12.5, 17.5, 15.5, 19.5, 15.5, 21, 13, width=1.2),
             _line(11.5, 19.5, 20.5, 19.5, width=1.2)],
        16: [_line(9, 9, 23, 23, width=1.2), _line(9, 23, 23, 9, width=1.2)],
    }[number]  # fmt: skip
    return [*body(9, 9, 14, 14), *_ends(9, 23), *inside, _box(9, 9, 14, 14)]


def _transmission_line(component: SldComponent) -> list[Shape]:
    """An overhead line or, with the other symbol, a cable; its ends are filled if there are
    several in parallel."""
    if symbol_of(component):
        ends = ((11.5, 0, 16, 0, 20.5, 0, 16, 5.5), (11.5, 32, 16, 32, 20.5, 32, 16, 26.5))
        cones = [_line(*end, *end[:2], width=1.2) for end in ends]
        if component["parall"] > 1:
            cones += [_area(*end) for end in ends]
        return [*cones, _line(16, 5.5, 16, 26.5, width=_WIRE, dash=(2.6, 1.9))]
    ticks = [_line(12, y + 3, 20, y - 3, width=1.2) for y in (11, 16, 21)]
    return [_line(16, 0, 16, 32, width=_WIRE), *ticks]


def _fault(_: SldComponent) -> list[Shape]:
    """Three flashes from the faulted point, the middle one the strongest."""
    left = _area(12, 4.5, 6.5, 8.6, 10.4, 8.8, 2.5, 16.5, 7.6, 10.2, 3.6, 9.6, role="fault")
    right = _area(20, 4.5, 24.6, 9.4, 24.9, 5.2, 30.8, 11, 26, 8.4, 25.8, 13, role="fault")
    middle = _area(15, 5, 18, 5, 21.5, 17, 14.2, 14.8, 16, 28, 10, 11.6, 16.8, 13.6, role="fault")
    return [_area(12.5, 3.2, 14, 0, 18, 0, 19.5, 3.2), left, right, middle]


def _open_line(_: SldComponent) -> list[Shape]:
    flash = _line(12, 2.5, 13.2, 10, 18.6, 5.8, 20, 13.5, role="fault", width=1.8)
    ends = [_line(16, 0, 16, 4.5, width=_WIRE), _line(16, 11.5, 16, 16, width=_WIRE)]
    return [Shape("disc", ((16, 8),), 6, role="highlight"), *ends, flash]


def _star(_: SldComponent) -> list[Shape]:
    return [
        _line(16, 0, 16, 8),
        _line(16, 8, 10, 3, role="winding"),
        _line(16, 8, 22, 3, role="winding"),
        _line(16, 8, 16, 15, role="winding"),
    ]


def _current_transformer(component: SldComponent) -> list[Shape]:
    shapes = [_line(16, 0, 16, 32, width=_WIRE)]
    if component.kind == "Summing Current Transformer":
        shapes.append(_box(12, 12, 8, 8, "measure"))
    else:
        shapes.append(_circle(16, 16, 4.5, "measure"))
    shapes.append(_line(20.5, 16, 32, 16, role="measure"))
    if component.kind == "Sum Current Transformer":
        shapes += [_line(x, 12.5, x - 2, 19.5, role="measure") for x in (24, 27, 30)]
    shapes.append(_line(23, 20, 23, 26, role="measure", width=1))
    shapes.append(_area(20.5, 25, 25.5, 25, 23, 30, role="measure"))
    return shapes


# the letter of the characteristic and its color; the normal one has none
_SIMPLE_RELAYS = {
    "relay (normal inverse)": ("", "main"),
    "relay (very inverse)": ("V", "green"),
    "relay (extremely inverse)": ("E", "winding"),
    "relay (long time inverse)": ("L", "measure"),
}


def _simple_relay(component: SldComponent) -> list[Shape]:
    # shorter than Elplek's, which touches a bus under it as if it were connected
    twice = component.symbol.startswith("Relay2")
    shapes = [
        _line(0, 16, 1, 16),
        _line(15, 16, 16, 16),
        _box(1, 5, 14, 22),
        _text(8, 10.5, "I≫" if twice else "I>", 7.5),
    ]
    if component.kind not in _SIMPLE_RELAYS:  # a definite time
        ends = [_line(x, 17.5, x, 24, width=1.2) for x in (4, 12)]
        return [*shapes, _line(4, 20.75, 12, 20.75, width=1.2), *ends]
    letter, role = _SIMPLE_RELAYS[component.kind]
    shapes.append(_line(4, 15.5, 4.5, 19, 6, 22, 9, 24, 12.5, 24.5, role=role, width=1.2))
    if letter:
        shapes.append(_text(10.5, 18.5, letter, 6.5, role))
    return shapes


_RELAYS = (
    "Mho distance relay",
    "Polygonal distance relay",
    "PGQ Overcurrent relay",
    "Electromechanical relay",
    "Recloser relay",
    "User defined relay",
)


def _relay(component: SldComponent) -> list[Shape]:
    role = "electromechanical" if component.kind == "Electromechanical relay" else "main"
    trip = _area(13, 0, 19, 0, 19, 3.2, 13, 3.2, role="fault")
    return [_line(0, 16, 2, 16), _box(2, 4, 14, 23, role), trip]


def _relay_sign(kind: str, box: Shape) -> list[Shape]:
    """The sign in the box of a combined relay, upright for every direction."""
    left, top = map(min, zip(*box.points))
    right, bottom = map(max, zip(*box.points))
    x, y = (left + right) / 2, (top + bottom) / 2
    upright = bottom - top > right - left
    (x1, y1), (x2, y2) = ((x, y - 6), (x, y + 6)) if upright else ((x - 6, y), (x + 6, y))
    if kind == "Mho distance relay":
        slash = _line(x2 - 3, y2 + 5, x2 + 3, y2 - 5, role="fault", width=1.2)
        return [_circle(x1, y1, 4.5, "fault"), _circle(x2, y2, 3.8, "fault"), slash]
    if kind == "Polygonal distance relay":
        zone = (x1 - 5, y1 + 4, x1 - 2, y1 - 4, x1 + 5, y1 - 4, x1 + 2, y1 + 4, x1 - 5, y1 + 4)
        line = _line(x2, y2 - 5, x2, y2 + 5, role="green", width=1.2)
        return [_line(*zone, role="green"), _circle(x2, y2, 3.6, "green"), line]
    if kind == "PGQ Overcurrent relay":
        letters = (("G", "green"), ("P", "fault"), ("Q", "measure"))
        places = [(x, y + 7 * i) if upright else (x + 8 * i, y) for i in (-1, 0, 1)]
        return [_text(*at, text, 7, role) for at, (text, role) in zip(places, letters)]
    if kind == "Electromechanical relay":
        role = "electromechanical"
        hand = _line(x1, y1, x1 + 2.6, y1 - 2.6, role=role, width=1.2)
        return [_circle(x1, y1, 4.2, role), hand, _text(x2, y2, "EM", 5.5, role)]
    fill = _area(left, top, right, top, right, bottom, left, bottom, role="tint")
    if kind == "Recloser relay":
        cross = [_line(left, top, right, bottom, width=1), _line(left, bottom, right, top, width=1)]
        return [fill, *cross]
    points = (0.2, 0.15), (0.4, 0.4), (0.65, 0.55), (0.85, 0.8)
    places = [(left + a * (right - left), top + b * (bottom - top)) for a, b in points]
    curve = Shape("line", tuple(places), role="measure", width=1.2)
    return [fill, curve, *(Shape("disc", (place,), 1.4, role="measure") for place in places)]


def _signed(kind: str, shapes: list[Shape]) -> list[Shape]:
    """A combined relay with its sign, below the lines of the box."""
    tick, box, trip = shapes
    return [tick, *_relay_sign(kind, box), box, trip]


_TURNED: dict[str, Callable[[SldComponent], list[Shape]]] = {
    "Capacitor": _capacitor,
    "Ground": _ground,
    "Transformator": _transformer,
    "Transformator Y D": _transformer,
    "Transformator D Y": _transformer,
    "Transformator D D": _transformer,
    "Three-winding transformer": _three_windings,
    "Autotrafo": _autotransformer,
    "Ideal 1:1 YD transformer": _ideal_transformer,
    "Generator": _generator,
    "Synch.Motor": _motor,
    "Asynchronous Motor or Generator": _motor,
    "Load": _load,
    "Load (current drain)": _current_drain,
    "Unsymmetrical load": _unsymmetrical_load,
    "Feeder": _feeder,
    "Impedance": _impedance,
    "Isolating impedance": _impedance,
    "Sequence Impedance": _impedance,
    "Breaker": _breaker,
    "breaker-2": _breaker_box,
    "Transmission line/km": _transmission_line,
    "Short Circuit": _fault,
    "Open line fault": _open_line,
    "Terminating Star": _star,
}
_CURRENT_TRANSFORMERS = (
    "Current Transformer",
    "Sum Current Transformer",
    "Summing Current Transformer",
)


def _turned(x: float, y: float, side: str) -> Point:
    return {
        "top": (x, y),
        "left": (y, 32 - x),
        "bottom": (32 - x, 32 - y),
        "right": (32 - y, x),
    }[side]


def _mirrored(x: float, y: float, direction: str, along: float) -> Point:
    """Current transformers, combined relays and breakers, which are mirrored rather than turned.

    ``along`` is how far the horizontal symbols are moved to the left, because their
    secondary side is not at the middle.
    """
    return {
        "d": (x, y),
        "u": (x, 32 - y),
        "r": (y - along, x),
        "l": (32 - y - along, x),
    }[direction]


def _horizontal_transformer(shapes: list[Shape], direction: str) -> list[Shape]:
    """The secondary side moves to the first quarter; the line keeps its place."""
    main, *others = shapes
    return [
        main.moved(lambda x, y: _mirrored(x, y, direction, 0)),
        *(shape.moved(lambda x, y: _mirrored(x, y, direction, 8)) for shape in others),
    ]


def _horizontal_relay(shapes: list[Shape], direction: str) -> list[Shape]:
    """The box is turned. The tick stays where the relay gets its current in Elplek, which is
    the same place for every direction, and reaches the corner of the box."""
    _, *others = shapes
    turned = [shape.moved(lambda x, y: _mirrored(x, y, direction, 0)) for shape in others]
    return [_line(0, 16, min(x for x, _ in turned[0].points), 16), *turned]


def _wire(component: SldComponent) -> list[Shape]:
    (x1, y1), (x2, y2) = component.points
    if component.kind == "bus":
        return [_line(x1, y1, x2, y2, width=_BUS)]
    dash = _WIRE_DASHES[symbol_of(component)]
    if component.symbol == "wireb_a_img":  # it crosses another wire
        arc = _arc((x1 + x2) / 2, y1, 5, 180, 360)
    elif component.symbol == "wirevb_a_img":
        arc = _arc(x1, (y1 + y2) / 2, 5, -90, 90)
    else:
        return [_line(x1, y1, x2, y2, width=_WIRE, dash=dash)]
    return [Shape("line", ((x1, y1), *arc.points, (x2, y2)), width=_WIRE, dash=dash)]


def _words(component: SldComponent) -> list[Shape]:
    """The lines of a "Text", where Elplek has the image with them."""
    x, y = component.left + 8, component.top
    return [
        Shape("words", ((x, base := y + 11 + 14 * number), (x + 6.5 * len(text), base - 10)),
              11, text)
        for number, text in enumerate(component.descriptions[:3])
        if text.strip()
    ]  # fmt: skip


def _mutual_impedance(component: SldComponent) -> list[Shape]:
    points = component.points
    shapes: list[Shape] = []
    middles = []
    for line in range(len(points) // 5):
        (x1, y1), (x2, y2), (x, y) = points[5 * line : 5 * line + 3]
        middles.append((x, y))
        shapes.append(_line(x1, y1, x2, y2, width=_WIRE))
        for part in (-5, 0, 5):
            if y1 == y2:
                shapes.append(_line(x + part - 3, y + 4, x + part + 3, y - 4, width=1.2))
            else:
                shapes.append(_line(x - 4, y + part + 3, x + 4, y + part - 3, width=1.2))
        shapes.append(_text(x1 + (4 if y1 == y2 else 7), y1 + (7 if y1 == y2 else 4),
                            str(line + 1), 6.5, "winding"))  # fmt: skip
    return [Shape("line", tuple(middles), role="winding", dash=_DASHED), *shapes]


def _grounding_impedance() -> list[Shape]:
    lines = [_line(20, 27, 32, 27), _line(22.5, 29.2, 29.5, 29.2), _line(24.5, 31.4, 27.5, 31.4)]
    return [_line(32, 8, 26, 8, 26, 11), _box(23, 11, 6, 12), _line(26, 23, 26, 27), *lines]


def _ground_current() -> list[Shape]:
    role = "measure"
    return [
        _line(0, 16, 0, 0, 24, 0, role=role),
        _line(24, 0, 28, -4, 32, 0, 28, 4, 24, 0, role=role),
    ]


def _square(component: SldComponent) -> list[Shape]:
    """The shapes in the square of a component that does not stretch."""
    kind = component.kind
    first = SLD_SYMBOLS[component.symbol].points[0]
    direction = component.symbol.removesuffix("_img")[-1]
    if kind in _CURRENT_TRANSFORMERS:
        shapes = _current_transformer(component)
        if direction in "rl":
            return _horizontal_transformer(shapes, direction)
        return [shape.moved(lambda x, y: _mirrored(x, y, direction, 0)) for shape in shapes]
    if kind in _RELAYS:
        shapes = _relay(component)
        if direction in "rl":
            return _signed(kind, _horizontal_relay(shapes, direction))
        moved = [shape.moved(lambda x, y: _mirrored(x, y, direction, 0)) for shape in shapes]
        return _signed(kind, moved)
    if kind == "relay" or kind in _SIMPLE_RELAYS:
        return _simple_relay(component)
    if kind == "Grounding Impedance":
        return _grounding_impedance()
    if kind == "Ground current trafo":
        return _ground_current()
    if kind == "Voltmeter":
        return [Shape("disc", ((16, 16),), 3.5, role="measure")]
    if kind == "Breaker":  # its open contact stays above it or on its left
        shapes = _breaker(component)
        return [shape.moved(lambda x, y: _mirrored(x, y, direction, 0)) for shape in shapes]
    side = _SIDES[first]
    shapes = [s.moved(lambda x, y: _turned(x, y, side)) for s in _TURNED[kind](component)]
    return shapes + _upright(component, side, shapes)


def drawing(component: SldComponent) -> tuple[Shape, ...]:
    """The shapes of a component, in the coordinates of the diagram."""
    if component.kind == "Text":  # one without any text can still be seen and selected
        x, y = component.left, component.top
        empty = _line(x + 8, y, x + 8, y + 14, role="grid")
        return tuple(_words(component)) or (empty,)
    if component.kind in ("wire", "bus"):
        return tuple(_wire(component))
    if component.kind == "Mutual impedance":
        return tuple(_mutual_impedance(component))
    first = SLD_SYMBOLS[component.symbol].points[0]
    place = component.points[0]
    left, top = place[0] - first[0], place[1] - first[1]
    return tuple(s.moved(lambda x, y: (left + x, top + y)) for s in _square(component))


def drawings(components: Sequence[SldComponent]) -> list[tuple[Shape, ...]]:
    """The shapes of every component of a diagram.

    A relay below its current transformer also has the end of the line between them.
    It is not in `drawing`, because above other relays there may be a bus. The tick of a
    combined or distance relay beside what gives it a current continues that line.
    """
    ends, beside = set(), set()
    for component in components:
        if component.kind in _CURRENT_TRANSFORMERS:
            is_above = component.symbol.endswith(("_r_img", "_l_img"))
            (ends if is_above else beside).add(component.points[2])
        elif component.kind == "relay" or component.kind in _SIMPLE_RELAYS:
            beside.add(component.points[1])
    shapes = []
    for component in components:
        drawn = drawing(component)
        point = None
        if component.kind == "relay" or component.kind in _SIMPLE_RELAYS:
            point = next((point for point in component.points if point in ends), None)
        elif component.kind in _RELAYS and _current_point(component) in ends:
            point = _current_point(component)
        if component.kind in _RELAYS and point is not None:
            drawn = drawn[1:]  # the line comes from above
        elif component.kind in _RELAYS and _current_point(component) in beside:
            drawn = (replace(drawn[0], role="measure"), *drawn[1:])
        if point is not None:
            left = point[0] if component.kind in _RELAYS else component.points[0][0]
            x, y = left + 8, point[1] - 16
            box = min(y for shape in drawn if len(shape.points) == 5 for _, y in shape.points)
            drawn += (_line(x, y, x, box, role="measure"),)
        shapes.append(drawn)
    return shapes


def bounds(shapes: Iterable[Shape]) -> tuple[float, float, float, float]:
    """Left, top, right and bottom of what the shapes cover."""
    boxes = []
    for shape in shapes:
        margin = shape.size if shape.kind not in ("line", "words") else shape.width / 2
        for x, y in shape.points:
            boxes.append((x - margin, y - margin, x + margin, y + margin))
    if not boxes:
        return (0.0, 0.0, 0.0, 0.0)
    lefts, tops, rights, bottoms = zip(*boxes, strict=True)
    return (min(lefts), min(tops), max(rights), max(bottoms))
