"""Where a fault is on the bus of a power station that has an auxiliary transformer.

Elplek's correction factor of the unit transformer is another one if the fault is on the
branch from the power station to the auxiliary transformer, and not between the generator and
the unit transformer. Both are the same node, so that `fault_at_auxiliary` looks at the
drawing, as ``ShortNearPowerStation`` (`nodes.pas`) does.
"""

from __future__ import annotations

from collections.abc import Collection, Hashable, Sequence
from itertools import combinations

import numpy as np

from .sld import SldComponent, SldDiagram, _on_segment
from .sld_symbols import SLD_SYMBOLS

_SOURCE = 100.0  # V
_SAME = 0.015625  # V, the tolerance of equal voltages
_HIGHER = 1.0  # V

Point = tuple[int, int]


class _Groups:
    """Keys that are joined to nodes."""

    def __init__(self) -> None:
        self._parent: dict[Hashable, Hashable] = {}

    def find(self, key: Hashable) -> Hashable:
        while self._parent.setdefault(key, key) != key:
            key = self._parent[key]
        return key

    def join(self, one: Hashable, other: Hashable) -> None:
        self._parent[self.find(one)] = self.find(other)


def _stretches(component: SldComponent) -> bool:
    shape = SLD_SYMBOLS[component.symbol]
    return shape.stretch_horizontal or shape.stretch_vertical


def _crossing(one: Sequence[Point], other: Sequence[Point]) -> Point | None:
    """Where a horizontal and a vertical line cross between their ends."""
    for (first, second), (third, fourth) in ((one, other), (other, one)):
        if first[1] == second[1] and third[0] == fourth[0]:
            x, y = third[0], first[1]
            if min(first[0], second[0]) < x < max(first[0], second[0]) and (
                min(third[1], fourth[1]) < y < max(third[1], fourth[1])
            ):
                return x, y
    return None


def fault_at_auxiliary(
    diagram: SldDiagram,
    nodes: Sequence[Sequence[int | None]],
    bus: int,
    fault: int,
    generators: Collection[int],
    unit: int,
    auxiliaries: Collection[int],
) -> bool:
    """Whether the fault is on the branch to an auxiliary transformer.

    ``nodes`` are those of `connect_sld`, and ``fault``, ``generators``, ``unit`` and
    ``auxiliaries`` the places of components in the diagram, all at the node ``bus``.

    Elplek solves a network made up for this (``FictiveVoltages``). A wire is two resistances
    of 1 ohm in series, and what is connected anywhere between its ends is connected between
    the two. A current transformer, a relay or a breaker is one resistance and a bus is one
    node. The generators are 100 V behind 1 ohm, and the unit transformer is 1 ohm to earth.
    Without current in the auxiliary transformers the fault is on a branch without current if
    other nodes have the same voltage. The branch leads to an auxiliary transformer if a
    current in these makes the voltage of one of those nodes higher than that of the fault.
    """
    components = diagram.components
    groups = _Groups()
    ends: dict[int, list[tuple[Point, Hashable]]] = {}
    lines: dict[int, Hashable] = {}  # buses and wires, with the node between their ends
    resistances: list[tuple[Hashable, Hashable]] = []
    single = {*generators, unit, *auxiliaries}
    for place, component in enumerate(components):
        if bus not in nodes[place] or component.kind == "Short Circuit":
            continue
        points = component.points
        if place in single:
            terminals = zip(points, nodes[place], strict=False)
            ends[place] = [(point, place) for point, node in terminals if node == bus]
        elif component.kind == "bus":
            ends[place] = [(points[0], place), (points[1], place)]
            lines[place] = place
        elif len(points) > 1:
            first, middle, second = ((place, part) for part in range(3))
            ends[place] = [(points[0], first), (points[1], second)]
            if component.kind == "wire" and _stretches(component):
                lines[place] = middle
                resistances += [(first, middle), (middle, second)]
            else:
                resistances.append((first, second))

    def connect(point: Point, key: Hashable, place: int) -> None:
        """Connect a point to the component at this place, if it touches it."""
        for end, there in ends[place]:
            if end == point:
                groups.join(key, there)
                return
        if place in lines and _on_segment(point, [end for end, _ in ends[place]], True):
            groups.join(key, lines[place])

    for one, other in combinations(ends, 2):
        for first, second in ((one, other), (other, one)):
            for point, key in ends[first]:
                connect(point, key, second)
    marker = components[fault]
    position = next(
        point for point, node in zip(marker.points, nodes[fault], strict=False) if node == bus
    )
    short = "fault"
    for place in ends:
        connect(position, short, place)

    crossings = []
    for one, other in combinations(lines, 2):
        point = _crossing(*([end for end, _ in ends[place]] for place in (one, other)))
        if point is None:
            continue
        kinds = components[one].kind, components[other].kind
        if kinds[0] == kinds[1]:
            groups.join(lines[one], lines[other])
        else:
            crossings.append((point, *((one, other) if kinds[1] == "bus" else (other, one))))
    for point, wire, crossed in crossings:
        there = lines[wire]
        if groups.find(there) == groups.find(short) and point != position:
            # Elplek connects the bus to the end of the wire on its side of the fault
            (first, key), (second, other_key) = sorted(ends[wire], key=lambda end: end[0])
            there = key if point < position else other_key
        groups.join(lines[crossed], there)

    index: dict[Hashable, int] = {}

    def number(key: Hashable) -> int:
        return index.setdefault(groups.find(key), len(index))

    branches = [(number(one), number(other)) for one, other in resistances]
    sources = [number(place) for place in generators]
    sink = number(unit)
    drawn = [number(place) for place in auxiliaries]
    at_fault = number(short)
    conductance = np.zeros((len(index), len(index)))
    for one, other in branches:
        conductance[[one, other], [one, other]] += 1
        conductance[one, other] -= 1
        conductance[other, one] -= 1
    current = np.zeros(len(index))
    for node in sources:
        conductance[node, node] += 1
        current[node] += _SOURCE
    conductance[sink, sink] += 1
    before = np.linalg.solve(conductance, current)
    for node in drawn:
        current[node] -= before[sink] / (2 * len(drawn))
    after = np.linalg.solve(conductance, current)
    same = abs(before - before[at_fault]) <= _SAME
    return bool(np.any(after[same] - after[at_fault] > _HIGHER))
