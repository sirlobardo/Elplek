"""The currents of the current transformers in a load flow.

A current transformer is a plain wire in the network. As in a fault, its current is what the
components on its first side give out (`elplek.sld_dynamic_fault`), here for one phase.
"""

from __future__ import annotations

from .sld import _current_transformer_side, _warn_reversed_secondary
from .sld_iec60909 import _warn_star_left_out
from .sld_load_flow import _MUTUAL, _STAR, SldLoadFlowResult, _gives_out, _terminal_nodes
from .sld_summing import SUMMING_TRANSFORMER, summed_currents
from .ybus import build_ybus

_TRANSMISSION_LINE = "Transmission line/km"


def sld_load_flow_current(result: SldLoadFlowResult, label: str | int) -> complex:
    """The current of phase a in A from the first terminal of a current transformer to its
    second one, or the weighted sum of a summing current transformer. It is given by its label
    or by its place in the diagram, as labels may repeat.

    Raises KeyError for another component, or if the label is not unique.
    """
    diagram = result.data.diagram
    component = diagram.components[label] if isinstance(label, int) else diagram.find(label)
    if "Current Transformer" not in component.kind or not component.in_use:
        raise KeyError(f"{component.kind} {label} measures no current")
    place = next(i for i, c in enumerate(diagram.components) if c is component)
    if component.kind != SUMMING_TRANSFORMER:
        return _through(result, place)
    added = summed_currents(diagram, place)
    return sum((factor * _through(result, other) for other, factor in added), 0j)


def _through(result: SldLoadFlowResult, place: int) -> complex:
    diagram = result.data.diagram
    nodes, side = _current_transformer_side(diagram, place)
    total = 0j
    of_components = zip(diagram.components, nodes, result.states, strict=True)
    for other, (component, own, state) in enumerate(of_components):
        if state is None:
            continue
        if component.kind == _STAR:
            if own[0] in side:
                _warn_star_left_out(diagram.components[place].label)
            continue
        if component.kind == _MUTUAL:
            own = _terminal_nodes(component, own)
        for end, (node, current) in enumerate(zip(own, state.currents)):
            if node not in side:
                continue
            gives_out = _gives_out(component, end)
            if component.kind == "Autotrafo" and end == 1:
                _warn_reversed_secondary(diagram.components[place].label)
                gives_out = not gives_out
            total += current if gives_out else -current
        if component.kind == _TRANSMISSION_LINE and len(own) > 2 and own[2] in side:
            total += _out_of_the_middle(result, other)
    return total


def _out_of_the_middle(result: SldLoadFlowResult, place: int) -> complex:
    """What a line gives out at the node in its middle: ``Ic3`` of `lineres`."""
    network = result.data.component_network(place)
    voltages = {0: 0j, **result.load_flow.bus_voltages}
    inward = build_ybus(network) @ [voltages[bus.id] for bus in network.buses]
    return -complex(inward[network.bus_index[result.data.nodes[place][2]]])
