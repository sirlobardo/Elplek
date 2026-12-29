"""The currents of the current transformers in a load flow.

A current transformer is a plain wire in the network. As in a fault, its current is what the
components on its first side give out (`elplek.sld_dynamic_fault`), here for one phase.
"""

from __future__ import annotations

from .sld import _current_transformer_side, _warn_reversed_secondary
from .sld_load_flow import _MUTUAL, _STAR, SldLoadFlowResult, _gives_out, _terminal_nodes
from .sld_summing import SUMMING_TRANSFORMER, summed_currents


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
    for component, own, state in zip(diagram.components, nodes, result.states, strict=True):
        if state is None or component.kind == _STAR:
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
    return total
