"""Put a new component into a wire, which then ends at its two sides. This does not use Qt.

Elplek leaves the wire below the component, and so joins its ends: it has no effect then, or the
calculation refuses the diagram.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from itertools import combinations

from ..sld import SldComponent, SldDiagram
from . import draw
from .draw import Point
from .follow import Followed
from .problems import loose_ends, terminals
from .settings import MUTUAL


def _pairs(component: SldComponent) -> Iterator[tuple[Point, Point]]:
    """The terminals between which the component is, one pair for each line."""
    points = terminals(component)
    if component.kind == MUTUAL:  # a wire at one side of the lines puts them in parallel
        yield from zip(points[::2], points[1::2])
    else:
        yield from combinations(points, 2)


def _opened(diagram: SldDiagram, start: Point, end: Point) -> SldDiagram:
    """The diagram without the wire between two points, if there is one."""
    places = draw.wires_under(diagram, start, end)
    if not places:
        return diagram
    along = 0 if start[1] == end[1] else 1
    first, last = sorted((start[along], end[along]))
    components, gone, more = list(diagram.components), [], []
    for place in places:
        wire = components[place]
        begin, stop = (point[along] for point in wire.points[:2])
        parts = []
        if begin < first:
            parts.append(draw.stretched(wire, True, first))
        if stop > last:
            parts.append(draw.stretched(wire, False, last))
        if any(p.points[0][along] < last and p.points[1][along] > first for p in parts):
            return diagram  # what is left is too short for a wire
        if parts:
            components[place] = parts[0]
            more += parts[1:]
        else:
            gone.append(place)
    diagram = draw.delete(replace(diagram, components=tuple(components)), gone)
    identifiers = draw._identifiers(diagram, len(more))
    more = [replace(part, identifier=i) for part, i in zip(more, identifiers, strict=True)]
    return replace(diagram, components=(*diagram.components, *more))


def insert(diagram: SldDiagram, symbol: str, x: float, y: float) -> SldDiagram:
    """Add a component as `draw.add` does, and open a wire that is all along below it.

    The new component is the last one.
    """
    for start, end in _pairs(draw.at_point(symbol, x, y)):
        diagram = _opened(diagram, start, end)
    return draw.add(diagram, symbol, x, y)


def moved_onto(before: SldDiagram, place: int, after: Followed) -> tuple[SldDiagram, int]:
    """Open a wire below a component that was moved there, if it was connected to nothing before.

    ``place`` is its place before the move. The other result is that after it.
    """
    diagram, now = after.diagram, after.places[0]
    component, loose = diagram.components[now], set(loose_ends(before.components))
    ends = terminals(before.components[place])
    if not ends or draw.direction(component) or not loose.issuperset(ends):
        return diagram, now
    for start, end in _pairs(component):
        diagram = _opened(diagram, start, end)
    return diagram, next(i for i, c in enumerate(diagram.components) if c is component)
