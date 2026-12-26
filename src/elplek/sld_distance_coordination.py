"""Several distance relays in one impedance plane, to coordinate their zones.

Elplek draws the zones of up to five relays in one graph. The user clicks the lines and
transformers between them, whose impedances are added there, and then the end of an impedance
where the next relay is (``AddImpedance``, ``ImpedImgClick``, ``CharMovedBy``,
``distance.pas``).

`sld_distance_paths` finds the same by itself. It goes from the first relay to each other one
through the lines, impedances and transformers with the least impedance. It also does two
things that Elplek leaves to the user:

* An impedance at another voltage is referred to that of the first relay, by the square of the
  nominal ratios of the transformers. Elplek adds the ohms as they are.
* A relay that looks the other way, by the arrows of the current transformers, is turned
  around. Elplek has a button for this.

An autotransformer has the impedances and ratios that its equations in the calculations give, with
nothing at the third terminal. Elplek cannot add one to the graph.

These are impedances alone. The first relay measures others if there is a source or a load
between it and the fault.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count

import numpy as np

from .impedance_sum import _THREE_WINDING, _TWO_WINDING, _transformer
from .sld import SldComponent, SldDiagram, connect_sld
from .sld_load_flow import _AUTOTRANSFORMER, _autotransformer, _coupled_lines, _line_impedance
from .sld_relays import _current_point, _current_sources

_MAIN_TRANSFORMERS = ("Current Transformer", "Sum Current Transformer")


@dataclass(frozen=True)
class SldPathStep:
    """A component of a path, from one impedance in ohm to the next."""

    label: str
    place: int
    start: complex
    end: complex


@dataclass(frozen=True)
class SldDistancePath:
    """Where a relay is in the impedance plane of the first one.

    ``impedance`` is that between them. An impedance ``z`` that the relay measures is at
    ``impedance + factor * z`` there: the factor refers it to the voltage of the first relay,
    and is negative if the relay looks the other way.
    """

    place: int
    impedance: complex
    factor: float
    steps: tuple[SldPathStep, ...]


@dataclass(frozen=True)
class _Edge:
    """``impedance`` is at the voltage of ``start``, and ``ratio`` is that to ``end``."""

    place: int
    start: int
    end: int
    impedance: complex
    ratio: float = 1.0


def _autotransformer_pairs(component: SldComponent) -> list[tuple[int, int, complex, float]]:
    """The impedance between two terminals, at the voltage of the first one, and their ratio."""
    try:
        currents, voltages = _autotransformer(component, (1, 2, 3)).equations("positive")
    except ValueError:  # its voltages are not those of an autotransformer
        return []
    equations = np.hstack([currents, voltages])  # of three currents and three voltages

    def voltage(one: int, two: int, *given: tuple[int, float]) -> complex:
        """That of a terminal over what is given as 1; the third terminal has no current."""
        rows, values = [*equations], [0.0] * 3
        for unknown, value in ((3 - one - two, 0.0), *given):
            row = np.zeros(6)
            row[unknown] = 1
            rows.append(row)
            values.append(value)
        return np.linalg.solve(np.array(rows), np.array(values))[3 + one]

    return [
        (one, two, complex(voltage(one, two, (3 + two, 0.0), (one, 1.0))),
         abs(voltage(one, two, (3 + two, 1.0), (one, 0.0))))
        for one, two in ((0, 1), (0, 2), (1, 2))
    ]  # fmt: skip


def _pairs(component: SldComponent, nodes: Sequence[int | None]) -> list[_Edge]:
    """The edges of a component from its first terminals; their place is not given yet."""
    if component.kind == "Transmission line/km":
        found = [(0, 1, _line_impedance(component, "R", "X"), 1.0)]
    elif component.kind == "Impedance":
        found = [(0, 1, complex(component["R"], component["X"]), 1.0)]
    elif component.kind == "Mutual impedance":
        lines = _coupled_lines(component, [0] * len(nodes)).lines
        found = [(3 * n, 3 * n + 1, line.impedance, 1.0) for n, line in enumerate(lines)]
    elif component.kind in (*_TWO_WINDING, _THREE_WINDING):
        three = component.kind == _THREE_WINDING
        found = []
        for one, two in ((0, 1), (0, 2), (1, 2)) if three else ((0, 1),):
            high, low = (float(component[f"V{n + 1}"]) for n in (one, two))
            if high > 0 and low > 0:
                impedance = _transformer(component, 10 * (one + 1) + two + 1, False)[0]
                found.append((one, two, impedance, high / low))
    elif component.kind == _AUTOTRANSFORMER:
        found = _autotransformer_pairs(component)
    else:
        return []
    return [
        _Edge(0, nodes[one], nodes[two], impedance, ratio)  # type: ignore[arg-type]
        for one, two, impedance, ratio in found
        if nodes[one] and nodes[two]
    ]


class _Network:
    """What an impedance can be measured through, with the current transformers in it."""

    def __init__(self, diagram: SldDiagram) -> None:
        self.diagram = diagram
        self.nodes = connect_sld(diagram, through_current_transformers=False)
        self.edges: dict[int, list[_Edge]] = {}
        self.windings = {
            place for place, component in enumerate(diagram.components)
            if component.kind in (_THREE_WINDING, _AUTOTRANSFORMER)
        }  # fmt: skip
        for place, component in enumerate(diagram.components):
            if not component.in_use:
                continue
            own = self.nodes[place]
            if component.kind in _MAIN_TRANSFORMERS:
                edges = [_Edge(place, own[0], own[1], 0j)] if own[0] and own[1] else []
            else:
                edges = _pairs(component, own)
            for edge in edges:
                there = _Edge(place, edge.start, edge.end, edge.impedance, edge.ratio)
                back = _Edge(place, edge.end, edge.start, edge.impedance / edge.ratio**2,
                             1 / edge.ratio)  # fmt: skip
                self.edges.setdefault(edge.start, []).append(there)
                self.edges.setdefault(edge.end, []).append(back)

    def paths(self, start: int, without: int = -1) -> dict[int, tuple[float, list[_Edge]]]:
        """The way of the least impedance to each node, at the voltage of the first one."""
        found: dict[int, tuple[float, list[_Edge]]] = {}
        order = count()  # the first way of the file, of those with the same impedance
        waiting: list[tuple[float, int, int, float, list[_Edge]]] = [
            (0.0, next(order), start, 1.0, [])
        ]
        while waiting:
            size, _, node, scale, way = heappop(waiting)
            if node in found:
                continue
            found[node] = size, way
            # an impedance between two windings holds without a current in the third one, so
            # that no way goes from one to another by the third
            inside = way[-1].place if way and way[-1].place in self.windings else -1
            for edge in self.edges.get(node, ()):
                if edge.end not in found and edge.place not in (without, inside):
                    more = size + abs(edge.impedance) * scale
                    ratio = scale * edge.ratio**2
                    heappush(waiting, (more, next(order), edge.end, ratio, [*way, edge]))
        return found

    def looks_ahead(self, transformer: int | None, relay: int, way: Sequence[_Edge]) -> bool:
        """Whether a relay looks in the direction of a way that starts at it.

        That is the direction of its current transformer, from the first to the second end. It
        is taken for granted if it cannot be told.
        """
        if transformer is None:
            return True
        first, second = self.nodes[transformer][:2]
        crossed = next((edge for edge in way if edge.place == transformer), None)
        if crossed is not None:
            return crossed.start == first
        reached = self.paths(relay, without=transformer)
        nearest = [
            (reached[node][0], len(reached[node][1])) if node in reached else (float("inf"), 0)
            for node in (first, second)
        ]
        return nearest[1] <= nearest[0]  # the relay and the way are on the second side

    def look_the_same_way(self, one: int | None, other: int | None) -> bool:
        """Whether two current transformers have the same direction on the way between them."""
        if one is None or other is None or one == other:
            return True
        start, end = self.nodes[one][0], self.nodes[other][0]
        ways = self.paths(start) if start else {}
        if end not in ways:
            return True
        crossed = {edge.place for edge in ways[end][1]}
        return (one in crossed) != (other in crossed)


def sld_distance_paths(
    diagram: SldDiagram, first: int, others: Sequence[int]
) -> tuple[SldDistancePath | None, ...]:
    """Where other distance relays are in the impedance plane of the first one.

    The relays are given by their places in ``diagram.components``. ``None`` is a relay to which
    no lines, impedances and transformers lead.
    """
    network = _Network(diagram)
    sources = _current_sources(diagram)

    def transformer(relay: int) -> int | None:
        place = sources.get(_current_point(diagram.components[relay]))
        if place is None or diagram.components[place].kind not in _MAIN_TRANSFORMERS:
            return None
        return place

    start = network.nodes[first][0]
    ways = network.paths(start) if start else {}
    found: list[SldDistancePath | None] = []
    for other in others:
        end = network.nodes[other][0]
        if end not in ways:
            found.append(None)
            continue
        way = ways[end][1]
        sign = 1 if network.looks_ahead(transformer(first), start, way) else -1
        scale, reached = 1.0, 0j
        steps = []
        for edge in way:
            if edge.impedance:
                before = reached
                reached += sign * scale * edge.impedance
                label = diagram.components[edge.place].label
                steps.append(SldPathStep(label, edge.place, before, reached))
            scale *= edge.ratio**2
        same = network.look_the_same_way(transformer(first), transformer(other))
        found.append(SldDistancePath(other, reached, scale if same else -scale, tuple(steps)))
    return tuple(found)
