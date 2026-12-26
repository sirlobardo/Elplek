"""The currents and voltages of the components of a study as phasors.

This does not use Qt. All values are those of the primary side, in amperes and in volts
between a phase and earth, with the angles of the calculation. The currents have the
directions of `elplek.sld_dynamic_fault.SldDynamicFault.currents` in every study: feeders and
generators give out current, loads and motors take it, and components with several terminals
take it at the first and give it out at the others.
"""

from __future__ import annotations

from cmath import exp, pi
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache

from ..sld import SldDiagram, SldError, connect_sld
from ..sld_distance_relays import _iec_voltages
from ..sld_dynamic_fault import SldDynamicFault, _phases
from ..sld_iec60909 import SldIecFault
from ..sld_initial_state import SldInitialState
from ..sld_load_flow import _LINE, SldLoadFlowResult
from ..sld_load_flow_currents import sld_load_flow_current
from ..sld_open_line import SldOpenLineFault
from ..sld_relays import _current_point, _current_sources, _relay_groups
from ..symmetrical_components import PhaseCurrents
from .language import tr

_TURN = exp(2j * pi / 3)
_AT_NODES = (
    "bus",
    "Voltmeter",
    "Current Transformer",
    "Sum Current Transformer",
    "Summing Current Transformer",
)
_MOTORS = ("Synch.Motor", "Asynchronous Motor or Generator")


@dataclass(frozen=True)
class Phasors:
    """Three phasors of a component. ``unit`` is "A" or "V", ``phases`` those of a, b and c."""

    name: str
    unit: str
    phases: PhaseCurrents

    def between_phases(self) -> PhaseCurrents:
        a, b, c = self.phases
        return a - b, b - c, c - a

    def sequences(self) -> PhaseCurrents:
        """The positive, the negative and the zero sequence."""
        a, b, c = self.phases
        return (
            (a + _TURN * b + _TURN**2 * c) / 3,
            (a + _TURN**2 * b + _TURN * c) / 3,
            (a + b + c) / 3,
        )


@dataclass(frozen=True)
class PhasorSource:
    """What a study has for a component, by its place in the diagram and the step in time.

    The place ``None`` is that of the fault.
    """

    read: Callable[[int | None, int], tuple[Phasors, ...]]

    def at(self, place: int | None, step: int = 0) -> tuple[Phasors, ...]:
        try:
            return self.read(place, step)
        except (KeyError, StopIteration, SldError):
            # without values, its label is not unique, or it is bridged
            return ()


def _named(name: str, unit: str, values: Sequence[PhaseCurrents]) -> list[Phasors]:
    """One entry for each terminal, whose number is in the name if there are several."""
    if len(values) == 1:
        return [Phasors(name, unit, values[0])]
    return [Phasors(f"{name} ({end})", unit, v) for end, v in enumerate(values, start=1)]


def _name(diagram: SldDiagram, place: int) -> str:
    component = diagram.components[place]
    return component.label or tr(component.kind)


def dynamic_phasors(fault: SldDynamicFault) -> PhasorSource:
    diagram, nodes = fault.data.diagram, connect_sld(fault.data.diagram)

    @cache
    def values(place: int) -> tuple[list[Sequence[PhaseCurrents]], list[Sequence[PhaseCurrents]]]:
        """The currents and the voltages of each terminal at all times."""
        component = diagram.components[place]
        if component.kind in _AT_NODES:
            row = fault._rows.get(nodes[place][0]) if component.in_use else None
            voltages = [] if row is None else [_phases(fault._voltages[:, :, row])]
            measured = component.kind not in ("bus", "Voltmeter") and component.in_use
            return ([fault.currents(component.label)] if measured else []), voltages
        if place not in fault._into:
            return [], []
        ends = range(len(fault.data._terminals(place)))
        return (
            [fault.currents(component.label, end) for end in ends],
            [fault.voltages(component.label, end) for end in ends],
        )

    def read(place: int | None, step: int) -> tuple[Phasors, ...]:
        if place is None:
            row = fault._rows[fault.fault_bus_id]
            voltage = _phases(fault._voltages[step : step + 1, :, row])[0]
            return (
                Phasors(tr("Fault"), "A", fault.fault_currents[step]),
                Phasors(tr("Fault"), "V", voltage),
            )  # fmt: skip
        name = _name(diagram, place)
        currents, voltages = values(place)
        return tuple(
            _named(name, "A", [v[step] for v in currents])
            + _named(name, "V", [v[step] for v in voltages])
        )

    return PhasorSource(read)


def steady_phasors(state: SldInitialState | SldOpenLineFault) -> PhasorSource:
    """A state that has one time and no fault."""
    diagram, nodes = state.data.diagram, connect_sld(state.data.diagram)

    def read(place: int | None, step: int) -> tuple[Phasors, ...]:
        if place is None:
            return ()
        component = diagram.components[place]
        label, currents, voltages = component.label, [], []
        if component.kind in _AT_NODES:
            row = state._rows.get(nodes[place][0]) if component.in_use else None
            if row is not None:
                voltages = [_phases(state._voltages[:, :, row])[0]]
            if component.kind not in ("bus", "Voltmeter") and component.in_use:
                currents = [state.currents(label)]
        elif place in state._into:
            ends = range(len(state.data._terminals(place)))
            currents = [state.currents(label, end) for end in ends]
            voltages = [state.voltages(label, end) for end in ends]
        name = _name(diagram, place)
        return tuple(_named(name, "A", currents) + _named(name, "V", voltages))

    return PhasorSource(read)


def iec_phasors(fault: SldIecFault) -> PhasorSource:
    """The initial currents, and the voltages as distance relays get them."""
    diagram, nodes = fault.data.diagram, connect_sld(fault.data.diagram)

    def voltage(node: int | None) -> list[PhaseCurrents]:
        if node is None or node not in fault.solution.voltage_changes:
            return []
        return [_iec_voltages(fault, node)]

    @cache
    def read(place: int | None, step: int) -> tuple[Phasors, ...]:
        if place is None:
            current = fault.solution.fault.phase_currents
            voltages = voltage(fault.data.fault_bus_id)
            return (Phasors(tr("Fault"), "A", current), *_named(tr("Fault"), "V", voltages))
        component = diagram.components[place]
        if not component.in_use:
            return ()
        name = _name(diagram, place)
        voltages = voltage(nodes[place][0]) if component.kind in _AT_NODES else []
        if component.kind in ("bus", "Voltmeter"):
            return tuple(_named(name, "V", voltages))
        currents = list(fault[component.label])
        shifted = {p for group in fault._transformer_currents() for p in fault.data.places[group]}
        if place in shifted or component.kind in _MOTORS:
            # these are given as currents into the bus
            a, b, c = currents[0]
            currents[0] = -a, -b, -c
        return tuple(_named(name, "A", currents) + _named(name, "V", voltages))

    return PhasorSource(read)


def balanced(value: complex) -> PhaseCurrents:
    """The three phases of a load flow from phase a."""
    return value, value * _TURN**2, value * _TURN


def load_flow_phasors(result: SldLoadFlowResult) -> PhasorSource:
    diagram = result.data.diagram

    def read(place: int | None, step: int) -> tuple[Phasors, ...]:
        if place is None:
            return ()
        component, state = diagram.components[place], result.states[place]
        name = _name(diagram, place)
        if component.kind in _AT_NODES and component.in_use:
            voltage = result.load_flow.bus_voltages.get(result.data.nodes[place][0])
            found = [] if voltage is None else [Phasors(name, "V", balanced(voltage))]
            if component.kind not in ("bus", "Voltmeter"):
                current = sld_load_flow_current(result, component.label)
                found.insert(0, Phasors(name, "A", balanced(current)))
            return tuple(found)
        if state is None:
            return ()
        return tuple(
            _named(name, "A", [balanced(current) for current in state.currents])
            + _named(name, "V", [balanced(voltage / _LINE) for voltage in state.voltages])
        )

    return PhasorSource(read)


def measuring_places(diagram: SldDiagram) -> dict[int, int]:
    """The place of the current transformer of each relay that has one."""
    places = {id(component): place for place, component in enumerate(diagram.components)}
    points = _current_sources(diagram)
    found = {}
    for place, component in enumerate(diagram.components):
        if "distance relay" in component.kind and component.in_use:
            transformer = points.get(_current_point(component))
            if transformer is not None:
                found[place] = transformer
    for transformer, relays in _relay_groups(diagram):
        found |= {places[id(relay)]: transformer for relay in relays}
    return found
