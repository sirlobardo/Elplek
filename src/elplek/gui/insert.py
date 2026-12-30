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
from .draw import GRID, Point, Targets, direction
from .problems import terminals
from .settings import MUTUAL


def _pairs(component: SldComponent) -> Iterator[tuple[Point, Point]]:
    """The terminals between which the component is, one pair for each line."""
    points = terminals(component)
    if component.kind == MUTUAL:  # a wire at one side of the lines puts them in parallel
        yield from zip(points[::2], points[1::2])
    else:
        yield from combinations(points, 2)


def _wires_under(diagram: SldDiagram, start: Point, end: Point) -> list[int]:
    """The wires that join these points in a straight line, or nothing.

    There are none either if something else is connected between the points: without the wire it
    would be connected to nothing.
    """
    along = 0 if start[1] == end[1] else 1
    if start == end or start[1 - along] != end[1 - along]:
        return []
    first, last = sorted((start[along], end[along]))
    found = []
    for place, wire in enumerate(diagram.components):
        if wire.kind != "wire" or not wire.in_use or direction(wire) != "hv"[along]:
            continue
        one, other = wire.points[:2]
        if one[1 - along] == start[1 - along] and one[along] < last and other[along] > first:
            found.append((one[along], other[along], place))
    reached = first
    for begin, stop, _ in sorted(found):
        if begin > reached:
            return []
        reached = max(reached, stop)
    if reached < last:
        return []
    places = [place for _, _, place in found]
    targets = Targets([replace(c, in_use=True) for c in diagram.components], places)
    across = start[1 - along]
    for at in range(first + GRID, last, GRID):
        if targets.connects((at, across) if along == 0 else (across, at)):
            return []
    return places


def _opened(diagram: SldDiagram, start: Point, end: Point) -> SldDiagram:
    """The diagram without the wire between two points, if there is one."""
    places = _wires_under(diagram, start, end)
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
