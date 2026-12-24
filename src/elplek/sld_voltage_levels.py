"""The nominal voltage levels of a diagram.

Elplek gives each component the voltage of the transformer winding that it is connected to,
directly or through other components, and without one that of a generator or feeder
(``TVoltComp``, ``nodes.pas``). It refers the curves of relays to a common voltage with them.

Two differences: here the windings of an autotransformer are levels of their own, while
Elplek goes through it as through an impedance, and the lines of a mutual impedance are not
connected with each other.
"""

from __future__ import annotations

from .sld import _MUTUAL_NODES, SldComponent, SldDiagram, connect_sld

_WINDINGS = {
    **dict.fromkeys(
        ("Transformator", "Transformator Y D", "Transformator D Y", "Transformator D D"),
        ("V1", "V2"),
    ),
    "Autotrafo": ("V1", "V2"),
    "Three-winding transformer": ("V1", "V2", "V3"),
}
_SOURCES = {"Generator": "Vn", "Feeder": "Vpp"}
_MUTUAL = "Mutual impedance"


def _connections(component: SldComponent, nodes: tuple[int | None, ...]) -> list[list[int]]:
    """The nodes at one voltage, for each part of a component. Ground is none of them."""
    if component.kind in _WINDINGS:
        parts = [nodes[place : place + 1] for place in range(len(_WINDINGS[component.kind]))]
    elif component.kind == _MUTUAL:
        parts = [nodes[n : n + 3] for n in range(0, len(nodes), _MUTUAL_NODES)]
    elif component.kind in _SOURCES:
        parts = [nodes[:1]]  # the others are its neutral
    else:
        parts = [nodes]
    return [[node for node in part if node] for part in parts]


def sld_voltage_levels(diagram: SldDiagram) -> tuple[float | None, ...]:
    """The nominal voltage of each component, phase to phase in V, as in ``diagram.components``.

    It is that of a component's first terminal, so of a transformer's primary. ``None`` is a
    component without a node or a part of the network without a transformer and a source.
    """
    components, nodes = diagram.components, connect_sld(diagram)
    at_node: dict[int, list[tuple[int, int]]] = {}
    parts = [_connections(component, entry) for component, entry in zip(components, nodes)]
    for index, connected in enumerate(parts):
        for part, ends in enumerate(connected):
            for node in dict.fromkeys(ends):
                at_node.setdefault(node, []).append((index, part))

    levels: dict[int, float | None] = {}
    for first in sorted(at_node):
        if first in levels:
            continue
        # Elplek's order, because the first voltage counts if several are not the same
        winding = source = None
        found, waiting = [], [first]
        while waiting:
            node = waiting.pop(0)
            found.append(node)
            for index, part in at_node[node]:
                component = components[index]
                if component.kind in _WINDINGS:
                    voltage = float(component[_WINDINGS[component.kind][part]])
                    if winding is None and voltage > 0:
                        winding = voltage
                elif component.kind in _SOURCES:
                    voltage = float(component[_SOURCES[component.kind]])
                    if source is None and voltage > 0:
                        source = voltage
                for other in parts[index][part]:
                    if other not in found and other not in waiting:
                        waiting.append(other)
        levels.update(dict.fromkeys(found, winding if winding is not None else source))
    first_nodes = [next((n for ends in connected for n in ends), None) for connected in parts]
    return tuple(None if node is None else levels[node] for node in first_nodes)
