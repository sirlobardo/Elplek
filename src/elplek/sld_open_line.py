"""A line with one or two open phases in a diagram.

`solve_sld_open_line_fault` ports Elplek's buttons for the component "Open line fault"
(``OpenLineFault``, ``IEC.pas``), which is drawn between two buses. With one open line phase
c is open there, with two b and c are; the other phases have no impedance. The state is the
steady one, from the same network as `solve_sld_initial_state`: the given voltages of
feeders and generators and constant impedances as loads. Elplek does not check relays.

Elplek looks for the voltages at both ends for which the currents are equal in the closed
phases and zero in the open ones. The port solves the same equations for the currents in
the closed phases. These rules of Elplek change the results:

* The first terminal has a conductance of 2 uS to earth in all sequences and the second one
  -2 uS, so that a part of the network behind the open line is not floating
  (``OpenLineMat``). They are not part of the currents of the component.
* A feeder has at least 0.001 ohm in the positive and in the negative sequence; a smaller
  impedance becomes this resistance (``Feedmat``, ``FeedNeg``).
* The rule of `sld_initial_state` for the shown current of synchronous motors.

With "use old initial state" Elplek starts from the last load flow instead (``ConstrMatr``
with ``IsInitState``): the feeders and generators have their internal voltages from it, the
loads its impedances V/I and the transformers its taps (``Feedmat``, ``Genmat``,
``LoadImped``, ``Trafoimp``). Motors are the same impedances in both. Pass the load flow
as ``load_flow``; in it, as in every calculation but this one, the open line is closed.

Like Elplek, the port needs exactly one such component and no unsymmetrical loads.

**An earthed end is not at earth potential in Elplek.** The equation for the current there is
empty, and ``CheckUnconnectedNodes`` puts a one into its diagonal. The current is then as
large as the voltage of the component, in all sequences, so that a resistance of 1 ohm
leads to earth from the second end, and one of -1 ohm from the first end. The port does the
same. The voltage of the earthed end is given as zero.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .sld import SldComponent, SldDiagram, SldError
from .sld_dynamic_fault import _load_flow_sources
from .sld_initial_state import _TO_PHASES, _TO_SEQUENCES, _nominal_network, _SteadyState
from .sld_load_flow import _OPEN_LINE, SldLoadFlowResult, _value, sld_load_flow_network
from .sld_symbols import SLD_PARAMETERS

_EARTH_ADMITTANCE = 2e-6
_EARTHED_END_ADMITTANCE = -1.0  # S, of the first end; the opposite one at the second end
_SMALLEST_FEEDER_IMPEDANCE = 0.001  # ohm


@dataclass(frozen=True)
class SldOpenLineFault(_SteadyState):
    """The voltages and currents of a diagram with an open line.

    The values are rms phase values in volts and amperes, of phases a, b and c or of the
    positive, negative and zero sequence. ``open_lines`` is 1 if phase c is open and 2 for
    b and c.
    """

    open_lines: int


def _with_impedance(component: SldComponent) -> SldComponent:
    """A feeder with Elplek's smallest impedances."""
    if component.kind != "Feeder":
        return component
    values = list(component.parameters)
    names = SLD_PARAMETERS[component.kind][0]
    for sequence in "12":
        impedance = complex(_value(component, f"R{sequence}"), _value(component, f"X{sequence}"))
        if abs(impedance) < _SMALLEST_FEEDER_IMPEDANCE:
            values[names.index(f"R{sequence}")] = _SMALLEST_FEEDER_IMPEDANCE
            values[names.index(f"X{sequence}")] = 0.0
    return replace(component, parameters=tuple(values))


def solve_sld_open_line_fault(
    diagram: SldDiagram,
    open_lines: int = 1,
    *,
    scenario: str | None = None,
    load_flow: SldLoadFlowResult | None = None,
) -> SldOpenLineFault:
    """Calculate the steady state with one or two open phases at the "Open line fault".

    ``open_lines`` is 1 to open phase c and 2 to open b and c. ``scenario`` is the load
    scenario "A", "B" or "C". ``load_flow`` is a result of `solve_sld_load_flow` for the
    same diagram, for "use old initial state"; it brings its own scenario.
    """
    if open_lines not in (1, 2):
        raise ValueError("open_lines must be 1 or 2")
    places = [i for i, c in enumerate(diagram.components) if c.kind == _OPEN_LINE and c.in_use]
    if len(places) != 1:
        raise SldError(f"the diagram has {len(places)} open line faults instead of one")
    (place,) = places
    if load_flow is not None:
        if scenario is not None:
            raise ValueError("give the scenario to the load flow")
        if load_flow.data.diagram != diagram:
            raise ValueError("the load flow is of another diagram")
    diagram = replace(diagram, components=tuple(map(_with_impedance, diagram.components)))
    data = sld_load_flow_network(diagram, scenario=scenario, generator_powers=False)
    # the open line is not part of the network in its own calculation
    data = replace(data, passive_indices=tuple(i for i in data.passive_indices if i != place))
    if load_flow is None:
        network = _nominal_network(data)
    else:
        flow = load_flow.load_flow
        network = _nominal_network(
            data,
            taps=load_flow.taps,
            load_admittances=[
                current / flow.bus_voltages[load.bus_id]
                for load, current in zip(load_flow.data.loads, flow.load_currents, strict=True)
            ],
            source_voltages=_load_flow_sources(load_flow.data, load_flow),
        )
    nodes = data._terminals(place)
    if nodes[0] == nodes[1]:
        raise SldError("both ends of the open line fault are on the same bus")
    # an earthed end has the last row, which is not one of the network
    buses = len(network.rows)
    size = buses + (0 in nodes)
    ends = [network.rows[node] if node else buses for node in nodes]
    matrices = np.zeros((3, size, size), dtype=complex)
    matrices[:, :buses, :buses] = network.matrices
    injected = np.zeros(size, dtype=complex)
    injected[:buses] = network.injected
    for row, sign in zip(ends, (1, -1), strict=True):
        matrices[:, row, row] += sign * (
            _EARTHED_END_ADMITTANCE if row == buses else _EARTH_ADMITTANCE
        )

    # 1 A from the first end to the second
    unit = np.zeros(size, dtype=complex)
    unit[ends] = -1, 1
    voltages = np.zeros((1, 3, size), dtype=complex)
    closed = slice(3 - open_lines)
    try:
        voltages[0, 0] = np.linalg.solve(matrices[0], injected)
        effects = np.linalg.solve(matrices, np.stack([unit[:, None]] * 3))[:, :, 0]
        drops = -effects @ unit  # voltage at the first end less that at the second
        loop = _TO_PHASES @ np.diag(drops) @ _TO_SEQUENCES
        across = _TO_PHASES[:, 0] * -(voltages[0, 0] @ unit)
        phases = np.zeros(3, dtype=complex)
        phases[closed] = np.linalg.solve(loop[closed, closed], -across[closed])
    except np.linalg.LinAlgError as exc:
        raise SldError("a part of the diagram has no connection to a source or to earth") from exc
    currents = _TO_SEQUENCES @ phases
    voltages[0] += effects * currents[:, None]
    voltages = voltages[:, :, :buses]
    into = network.currents(voltages)
    into[place] = {0: currents[None, :], 1: -currents[None, :]}
    return SldOpenLineFault(data, network.rows, voltages, into, open_lines)
