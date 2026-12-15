"""Elplek's faults and sequence impedances at all buses, by superposition and "Z012".

These are the methods "Superpos" and "Z012" of the menu item "Short Circuit all buses"
(``TAllShortForm``, ``allshort.pas``); its IEC method is `sld_iec_all_buses`. The network is
that of ``ConstrMatr`` with ``Superpos`` (``elplex.pas``), built once:

* generators have Rs + jX", synchronous motors Rs + jX" with X" at least 0.001 ohm and
  asynchronous machines R1 + j(X1 + X2 X3/(X2 + X3)) (``Zdd``), all without correction
  factors (``Generatmat``, ``SMotmat``, ``ASMotmat``);
* feeders, transformers at their taps, loads, lines with their capacitance and terminating
  stars are those of the calculation without a fault (``Feedmat``, ``Trafoimp``,
  ``Loadmat``, ``TrSmat``, ``Starmat``); the negative and zero sequences follow from it as
  in the dynamic faults, except that "Z012" leaves the asynchronous machines at ``Zdd`` in
  the negative sequence (``ASMotNeg``).

This is the network of Elplek's button "Z012" (`sld_sequence_impedances`) for its
subtransient impedances, except that the terminating stars stay in.

Without the old initial state the loads have their nominal impedance and the transformers
their tap parameters, and the voltage before the fault is that of "Yv=i"
(`solve_sld_initial_state`, ``SolveNet``). With the old initial state of a load flow, the
loads have V/I, the transformers its taps and the voltage is the load flow's.

A test current at each place in turn gives Z1, Z2 and Z0 there (``SolveNet`` with
``appl_op = 14``, ``AsymmFaults``). "Z012" keeps them, with parts below 0.0005 ohm set to
0. "Superpos" gives the phase currents with the voltage V before the fault and the fault
impedance Zf, as complex values; the fault types are those of `sld_iec_all_buses`.
"""

from __future__ import annotations

from cmath import exp, pi
from collections.abc import Sequence
from dataclasses import dataclass

from .elplek_load_flow import elplek_nominal_load_admittance
from .sld import SldDiagram, SldError
from .sld_iec60909 import _fault_bus
from .sld_initial_state import solve_sld_initial_state
from .sld_load_flow import SldLoadFlowResult, sld_load_flow_network
from .sld_sequence_impedances import _SubtransientNetworks

_A = exp(2j * pi / 3)
_INJECTED = 1000.0
_SMALLEST = 0.0005  # ohm, smaller parts of the impedances are 0 in ``AsymmFaults``
FAULTS = (
    "three_phase",
    "line_to_line_ab",
    "single_line_to_ground",
    "double_line_to_ground_ab",
)
_PLACES = {"buses": ("bus",), "voltmeters": ("Voltmeter",), "both": ("bus", "Voltmeter")}


@dataclass(frozen=True)
class SldAllBuses:
    """Values by the places of the components in ``diagram.components``: the complex
    currents of phases a, b and c in amperes, or Z1, Z2 and Z0 in ohm."""

    diagram: SldDiagram
    values: dict[int, tuple[complex, complex, complex]]

    def __getitem__(self, label: str) -> tuple[complex, complex, complex]:
        """The values at the component with this label."""
        component = self.diagram.find(label)
        return next(
            values
            for place, values in self.values.items()
            if self.diagram.components[place] is component
        )


def _changes(currents: tuple[complex, complex, complex], z1: complex, z2: complex, z0: complex):
    """Phase voltage changes for phase currents injected at the fault (V = Z I)."""
    a, b, c = currents
    positive = z1 * (a + _A * b + _A**2 * c) / 3
    negative = z2 * (a + _A**2 * b + _A * c) / 3
    zero = z0 * (a + b + c) / 3
    return (
        positive + negative + zero,
        _A**2 * positive + _A * negative + zero,
        _A * positive + _A**2 * negative + zero,
    )


def fault_currents(
    fault_type: str, voltage: complex, z1: complex, z2: complex, z0: complex, zf: complex
) -> tuple[complex, complex, complex]:
    """``SolveNet`` and ``AsymmFaults`` at one place; ``voltage`` is that of phase a."""
    behind = _A**2 * voltage  # phase b, ``emifii``
    if fault_type == "three_phase":
        current = voltage / (z1 + zf)
        return current, _A**2 * current, _A * current
    if fault_type == "line_to_line_ab":
        drop_a, drop_b, _ = _changes((_INJECTED, -_INJECTED, 0), z1, z2, z0)
        current = (voltage - behind) / (zf - (drop_a - drop_b) / -_INJECTED)
        return current, -current, 0j
    if fault_type == "single_line_to_ground":
        drop_a, _, _ = _changes((-_INJECTED, 0, 0), z1, z2, z0)
        return voltage / (drop_a / -_INJECTED + zf), 0j, 0j
    first = _changes((-_INJECTED, 0, 0), z1, z2, z0)
    second = _changes((_INJECTED, -_INJECTED, 0), z1, z2, z0)
    aa = first[0] / -_INJECTED + zf
    ba = first[1] / -_INJECTED + zf
    ab = second[0] / -_INJECTED
    bb = second[1] / -_INJECTED
    determinant = aa * bb - ba * ab
    if abs(determinant) <= 1e-5:
        return 0j, 0j, 0j
    in_b = (aa * behind - ba * voltage) / determinant
    return (bb * voltage - ab * behind) / determinant - in_b, in_b, 0j


def places_of_faults(diagram: SldDiagram, places: str) -> list[int]:
    """The buses, voltmeters or both, and the short circuits in use."""
    if places not in _PLACES:
        raise ValueError(f"places must be one of {', '.join(_PLACES)}")
    kinds = (*_PLACES[places], "Short Circuit")
    found = [i for i, c in enumerate(diagram.components) if c.in_use and c.kind in kinds]
    if not found:
        raise SldError("the diagram has no place for a fault")
    return found


def _state(
    diagram: SldDiagram, load_flow: SldLoadFlowResult | None, scenario: str | None
) -> tuple[_SubtransientNetworks, dict[int, complex]]:
    """The networks and the phase-a voltages of the buses before the fault."""
    if load_flow is None:
        data = sld_load_flow_network(diagram, scenario=scenario, generator_powers=False)
        admittances = [elplek_nominal_load_admittance(load) for load in data.loads]
        networks = _SubtransientNetworks.build(data, data.taps, admittances)
        state = solve_sld_initial_state(diagram, scenario=scenario)
        voltages = {bus: complex(state._voltages[0, 0, row]) for bus, row in state._rows.items()}
        return networks, voltages
    if scenario is not None:
        raise ValueError("give the scenario to the load flow")
    data = load_flow.data
    if data.diagram != diagram:
        raise ValueError("the load flow is of another diagram")
    voltages = dict(load_flow.load_flow.bus_voltages)
    admittances = [
        current / voltages[load.bus_id]
        for load, current in zip(data.loads, load_flow.load_flow.load_currents, strict=True)
    ]
    return _SubtransientNetworks.build(data, load_flow.taps, admittances), voltages


def _impedances(
    networks: _SubtransientNetworks,
    diagram: SldDiagram,
    places: Sequence[int],
    unturned: bool = False,
) -> dict[int, tuple[int, tuple[complex, complex, complex]]]:
    """The bus and Z1, Z2 and Z0 of each place."""
    found = {}
    for place in places:
        bus, _ = _fault_bus(diagram, networks.data.nodes, place)
        found[place] = bus, networks.impedances(bus, unturned)
    return found


def solve_sld_superposition_all_buses(
    diagram: SldDiagram,
    fault_type: str = "three_phase",
    *,
    fault_impedance: complex = 0j,
    places: str = "buses",
    load_flow: SldLoadFlowResult | None = None,
    scenario: str | None = None,
) -> SldAllBuses:
    """Calculate a fault at every bus of a diagram by superposition, one after another.

    ``fault_type`` and ``places`` are as in `solve_sld_iec_all_buses`. ``load_flow`` is a
    result of `solve_sld_load_flow` for the same diagram, Elplek's "old init.state";
    ``scenario`` is the load scenario without it.
    """
    if fault_type not in FAULTS:
        raise ValueError(f"fault_type must be one of {', '.join(FAULTS)}")
    found = places_of_faults(diagram, places)
    networks, voltages = _state(diagram, load_flow, scenario)
    values = {}
    for place, (bus, impedances) in _impedances(networks, diagram, found).items():
        if impedances[0] == 0:
            component = diagram.components[place]
            raise SldError(
                f"{component.kind} {component.label} is at a feeder without impedance: its "
                "current has no limit"
            )
        values[place] = fault_currents(fault_type, voltages[bus], *impedances, fault_impedance)
    return SldAllBuses(diagram, values)


def solve_sld_sequence_impedances_all_buses(
    diagram: SldDiagram,
    *,
    places: str = "buses",
    load_flow: SldLoadFlowResult | None = None,
    scenario: str | None = None,
) -> SldAllBuses:
    """The subtransient Z1, Z2 and Z0 at every bus of a diagram, as the method "Z012" of
    "Short Circuit all buses" gives them. The arguments are those of
    `solve_sld_superposition_all_buses`."""
    found = places_of_faults(diagram, places)
    networks, _ = _state(diagram, load_flow, scenario)

    def shown(value: complex) -> complex:
        return complex(
            0 if abs(value.real) < _SMALLEST else value.real,
            0 if abs(value.imag) < _SMALLEST else value.imag,
        )

    return SldAllBuses(diagram, {
        place: tuple(shown(value) for value in impedances)
        for place, (_, impedances) in _impedances(networks, diagram, found, True).items()
    })  # fmt: skip
