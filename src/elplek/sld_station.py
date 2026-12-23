"""Where a fault is on the bus of a power station that has an auxiliary transformer.

Elplek's correction factor of the unit transformer is another one if the fault is on the
branch from the power station to the auxiliary transformer, and not between the generator and
the unit transformer. Both are the same node, so that `fault_at_auxiliary` looks at the
drawing, as ``ShortNearPowerStation`` (`nodes.pas`) does.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from itertools import pairwise

import numpy as np

from .sld import SldComponent, SldDiagram, _on_segment
from .sld_symbols import SLD_SYMBOLS

_SOURCE = 100.0  # V
_SAME = 0.015625  # V, the tolerance of equal voltages
_HIGHER = 1.0  # V

Point = tuple[int, int]


def _stretches(component: SldComponent) -> bool:
    shape = SLD_SYMBOLS[component.symbol]
    return shape.stretch_horizontal or shape.stretch_vertical


def _place_on(line: SldComponent, point: Point) -> int | None:
    """``InWire``: 1 or 2 at this end of a bus or wire, 3 between them, None beside it."""
    ends = line.points[:2]
    if point in ends:
        return ends.index(point) + 1
    return 3 if _on_segment(point, ends, True) else None


def _cross(one: SldComponent, other: SldComponent) -> bool:
    """Whether a horizontal and a vertical line cross between their ends."""
    for (first, second), (third, fourth) in (
        (one.points[:2], other.points[:2]),
        (other.points[:2], one.points[:2]),
    ):
        if first[1] == second[1] and third[0] == fourth[0]:
            x, y = third[0], first[1]
            return min(first[0], second[0]) < x < max(first[0], second[0]) and (
                min(third[1], fourth[1]) < y < max(third[1], fourth[1])
            )
    return False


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

    ``NodesNearPowerStation`` starts at the fault and connects each component once, to the
    one that it is found from, in the order of the diagram. A ring of wires is therefore open
    somewhere, and the answer can depend on that order.
    """
    components = diagram.components
    single = {*generators, unit, *auxiliaries}
    members = [
        place
        for place, component in enumerate(components)
        if bus in nodes[place] and component.kind != "Short Circuit"
    ]
    buses = {place for place in members if components[place].kind == "bus"}
    wires = {
        place
        for place in members
        if components[place].kind == "wire" and _stretches(components[place])
    }
    lines = buses | wires
    points = {
        place: [
            point
            for point, node in zip(components[place].points, nodes[place], strict=False)
            if node == bus
        ]
        if place in single
        else components[place].points[:2]
        for place in members
    }
    position = next(
        point
        for point, node in zip(components[fault].points, nodes[fault], strict=False)
        if node == bus
    )

    # The node at each end of a component, and as number 3 the one between the ends of a wire.
    # A transformer, a generator and a bus have one node.
    found: dict[int, dict[int, int]] = {}
    count = 1  # node 0 is that of the fault
    order: list[int] = []

    def connect(place: int, end: int, node: int) -> None:
        one_node = place in buses or place in single
        found[place] = dict.fromkeys((1, 2, 3), node) if one_node else {end: node}
        order.append(place)

    def from_point(point: Point, node: int) -> None:
        """Connect what is at the fault or at the far end of a component."""
        for place in members:
            if place in found:
                continue
            if place in lines:
                end = _place_on(components[place], point)
            else:
                end = points[place].index(point) + 1 if point in points[place] else None
            if end:
                connect(place, end, node)

    def from_line(line: int) -> None:
        ends = found[line]
        for place in members:
            if place in found:
                continue
            if place in lines:
                for end in (1, 2):
                    there = _place_on(components[place], components[line].points[end - 1])
                    if there:
                        connect(place, there, ends[end])
                        break
                if place in found:
                    continue
            for end, point in enumerate(points[place], 1):
                there = _place_on(components[line], point)
                if there:
                    connect(place, end, ends[there])
                    break
            if place in found or place not in lines:
                continue
            if _cross(components[line], components[place]):
                node = ends[3]
                if place in buses and line in wires and node == 0:
                    # Elplek connects the bus to the end of the wire on its side of the fault
                    crossed = components[place].points[0]
                    first, second = components[line].points[:2]
                    axis = 0 if first[1] == second[1] else 1
                    if crossed[axis] != position[axis]:
                        node = ends[1] if crossed[axis] < position[axis] else ends[2]
                connect(place, 3, node)

    from_point(position, 0)
    done = 0
    while done < len(order):
        place = order[done]
        done += 1
        if place in single:
            continue
        ends = found[place]
        for end in (1, 2, 3) if place in wires else (1, 2):
            if end not in ends:
                ends[end] = count
                count += 1
                if place not in lines and len(points[place]) >= end:
                    from_point(points[place][end - 1], ends[end])
        if place in lines:
            from_line(place)

    conductance = np.zeros((count, count))
    current = np.zeros(count)
    for place in order:
        if place in buses or place in single:
            continue
        ends = found[place]
        steps = (1, 3, 2) if place in wires else (1, 2)
        for one, other in pairwise(ends[step] for step in steps):
            conductance[[one, other], [one, other]] += 1
            conductance[one, other] -= 1
            conductance[other, one] -= 1
    for place in generators:
        node = found[place][1]
        conductance[node, node] += 1
        current[node] += _SOURCE
    sink = found[unit][1]
    conductance[sink, sink] += 1
    before = np.linalg.solve(conductance, current)
    for place in auxiliaries:
        current[found[place][1]] -= before[sink] / (2 * len(auxiliaries))
    after = np.linalg.solve(conductance, current)
    same = abs(before - before[0]) <= _SAME
    return bool(np.any(after[same] - after[0] > _HIGHER))
