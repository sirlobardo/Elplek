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
_WITH_POWER = ("Load",)  # without a power it is nothing
_LOADS = (*_WITH_POWER, "Synch.Motor", "Asynchronous Motor or Generator")
_MUTUAL = "Mutual impedance"
FAR = 3.0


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


def _levels(diagram: SldDiagram) -> tuple[list[list[list[int]]], dict[int, float | None]]:
    """The connections of each component, and the nominal voltage at each node."""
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
    return parts, levels


def sld_voltage_levels(diagram: SldDiagram) -> tuple[float | None, ...]:
    """The nominal voltage of each component, phase to phase in V, as in ``diagram.components``.

    It is that of a component's first terminal, so of a transformer's primary. ``None`` is a
    component without a node or a part of the network without a transformer and a source.
    """
    parts, levels = _levels(diagram)
    first_nodes = [next((n for ends in connected for n in ends), None) for connected in parts]
    return tuple(None if node is None else levels[node] for node in first_nodes)


def sld_node_voltages(diagram: SldDiagram) -> dict[int, float]:
    """The nominal voltage at each node of `connect_sld` that has one, phase to phase in V."""
    return {node: level for node, level in _levels(diagram)[1].items() if level is not None}


def sld_windings_at(diagram: SldDiagram, node: int) -> tuple[tuple[int, int], ...]:
    """The components that a node of `connect_sld` is connected to without a transformer between.

    Each entry has the place of the component and the number of its winding, from 0. It is 0 for
    everything that is no transformer.
    """
    components, nodes = diagram.components, connect_sld(diagram)
    parts = [
        (place, winding, set(ends))
        for place, (component, entry) in enumerate(zip(components, nodes)) if component.in_use
        for winding, ends in enumerate(_connections(component, entry))
    ]  # fmt: skip
    reached, count = {node}, 0
    while count < len(reached):
        count = len(reached)
        for _, _, ends in parts:
            if ends & reached:
                reached |= ends
    return tuple((place, winding) for place, winding, ends in parts if ends & reached)


def sld_wrong_voltages(diagram: SldDiagram) -> tuple[tuple[int, str, float, float], ...]:
    """The components whose nominal voltage is far from that of the network at their terminal.

    Each entry has the place of the component, the name of the parameter, its value and the
    voltage of the network, both in V. Far is more than `FAR` times as much or as little: a
    typing error such as 230 V in place of 230 kV, but not a voltage from phase to earth. The
    voltages of buses and voltmeters are not among them, because no calculation uses them.
    """
    parts, levels = _levels(diagram)
    found = []
    for place, (component, connected) in enumerate(zip(diagram.components, parts)):
        kind = component.kind
        names = _WINDINGS.get(kind) or (
            (_SOURCES[kind],) if kind in _SOURCES else ("Vn",) if kind in _LOADS else ()
        )
        if not component.in_use or kind in _WITH_POWER and not float(component["VA"]):
            continue
        for name, ends in zip(names, connected):
            own, there = float(component[name]), levels.get(ends[0]) if ends else None
            if there and own > 0 and not 1 / FAR <= own / there <= FAR:
                found.append((place, name, own, there))
    return tuple(found)
