r"""The markers that a distance relay has in the R-X diagram, points and lines.

They have no effect on the relay. Elplek keeps them as descriptions of the relay
(``Impmark.pas``, ``RXLines.pas``), all points in one and all lines in another, with ``\``
after each value::

    fault 1\ R = 2 Ohm\ X = 3 Ohm\   ( 13 )\both\point\0\-18\
    limit\ R = 8 Ohm\ \   ( 1 )\21\Xstart = -5\Xend = 20\line\4\334\

A point can also be given by ``Z`` and its angle. The number in brackets is the symbol of a
point, or the color of a line, whose width is the number of spaces before it. Then come the
function that has the marker, phase (21), ground (21N) or both, and where its name is. Files of
older versions leave some of these out (``MarkerAge``, ``UpdateMarkerString``).
"""

from __future__ import annotations

import re
from cmath import rect
from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import isfinite, radians

from .delphi_format import remove_spaces
from .sld import SldComponent

_POINTS, _LINES = 7, 2  # the third description of G and the first of Q
_FUNCTIONS = ("both", "21", "21N")
_FORBIDDEN = ("\\", ";")
SYMBOLS = 15  # five shapes in red, blue and black
COLORS = 16  # of the lines
_DEFAULT_END = 100.0  # of the lines of older files


@dataclass(frozen=True)
class DistancePoint:
    """A point at R and X, or at |Z| and its angle in degrees if it is ``polar``."""

    name: str
    values: tuple[float, float]
    polar: bool = False
    symbol: int = 1
    function: str = "both"
    name_at: tuple[str, str] = ("0", "-18")  # pixels of Elplek

    @property
    def impedance(self) -> complex:
        return rect(self.values[0], radians(self.values[1])) if self.polar \
            else complex(*self.values)  # fmt: skip


@dataclass(frozen=True)
class DistanceLine:
    """A line at a resistance (``vertical``) or at a reactance, from ``start`` to ``end``."""

    name: str
    vertical: bool
    at: float
    start: float = -_DEFAULT_END
    end: float = _DEFAULT_END
    color: int = 1
    width: int = 2
    function: str = "both"
    name_at: tuple[str, str] | None = None  # at the lower or right end if it is not given

    @property
    def ends(self) -> tuple[complex, complex]:
        if self.vertical:
            return complex(self.at, self.start), complex(self.at, self.end)
        return complex(self.start, self.at), complex(self.end, self.at)


Marker = DistancePoint | DistanceLine


def _value(text: str) -> float | None:
    """``OnlyValue``: the number after the sign of equality, with a decimal point or comma."""
    found = re.search(r"[-+]?\d*[.,]?\d+(?:[eE][-+]?\d+)?", text.rpartition("=")[2])
    return float(found[0].replace(",", ".")) if found else None


def _read(text: str, kind: str) -> list[Marker]:
    fields = text.split("\\")[:-1]
    found: list[Marker] = []
    at = 0
    while at + 4 <= len(fields):
        name, first, second, style = fields[at : at + 4]
        at += 4
        function, ends, name_at = "both", [None, None], None
        if at < len(fields) and fields[at] in _FUNCTIONS and at + 1 < len(fields) and (
            fields[at + 1] == kind or "start" in fields[at + 1]
        ):  # fmt: skip
            function = fields[at]
            at += 1
        if kind == "line" and at + 1 < len(fields) and "start" in fields[at]:
            ends = [_value(fields[at]), _value(fields[at + 1])]
            at += 2
        if at + 2 < len(fields) and fields[at] == kind:
            name_at = fields[at + 1], fields[at + 2]
            at += 3
        number = round(_value(style) or 1)
        one, two = _value(first), _value(second)
        place = {} if name_at is None else {"name_at": name_at}
        if kind == "point":
            polar = first[1:2] == "Z"
            found.append(DistancePoint(
                name, (one or 0.0, two or 0.0), polar, number, function, **place
            ))  # fmt: skip
        elif one is not None or two is not None:
            start, end = (
                given if given is not None else default
                for given, default in zip(ends, (-_DEFAULT_END, _DEFAULT_END))
            )
            spaces = len(style) - len(style.lstrip(" "))
            found.append(DistanceLine(
                name, one is not None, one if one is not None else two, start, end, number,
                spaces - 1 if spaces > 1 else 2, function, **place,
            ))  # fmt: skip
    return found


def distance_markers(relay: SldComponent) -> tuple[Marker, ...]:
    """The markers of a distance relay, the points first."""
    points, lines = (
        relay.descriptions[place] if len(relay.descriptions) > place else ""
        for place in (_POINTS, _LINES)
    )
    return (*_read(points, "point"), *_read(lines, "line"))


def _written(marker: Marker) -> str:
    if any(sign in marker.name for sign in _FORBIDDEN) or "\n" in marker.name:
        raise ValueError("The name of a marker cannot have \\ or ;")
    if marker.function not in _FUNCTIONS:
        raise ValueError(f"There is no function {marker.function}")
    if isinstance(marker, DistancePoint):
        numbers = marker.values
        most, number = SYMBOLS, marker.symbol
    else:
        numbers = marker.at, marker.start, marker.end
        most, number = COLORS, marker.color
    if not all(map(isfinite, numbers)):
        raise ValueError("The place of a marker is not a number")
    if not 1 <= number <= most:
        raise ValueError(f"There is no such symbol or color: {number}")
    texts = [remove_spaces(value) for value in numbers]
    name_at = marker.name_at
    if name_at is None:
        name_at = ("4", "334") if marker.vertical else ("334", "4")
    if isinstance(marker, DistancePoint):
        where = (
            [f" Z = {texts[0]} Ohm", f" \xd8 = {texts[1]} deg"] if marker.polar
            else [f" R = {texts[0]} Ohm", f" X = {texts[1]} Ohm"]
        )  # fmt: skip
        fields = [*where, f"   ( {number} )", marker.function, "point"]
    else:
        across, axis = (("R", "X") if marker.vertical else ("X", "R"))
        where = [f" {across} = {texts[0]} Ohm", " "]
        fields = [
            *(where if marker.vertical else reversed(where)),
            " " * (min(max(marker.width, 1), 5) + 1) + f"( {number} )", marker.function,
            f"{axis}start = {texts[1]}", f"{axis}end = {texts[2]}", "line",
        ]  # fmt: skip
    return "".join(field + "\\" for field in (marker.name, *fields, *name_at))


def with_distance_markers(relay: SldComponent, markers: Sequence[Marker]) -> SldComponent:
    """The relay with these markers and no others."""
    descriptions = [*relay.descriptions, *[""] * (12 - len(relay.descriptions))]
    for place, kind in ((_POINTS, DistancePoint), (_LINES, DistanceLine)):
        descriptions[place] = "".join(_written(m) for m in markers if isinstance(m, kind))
    return replace(relay, descriptions=tuple(descriptions))
