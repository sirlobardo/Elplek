"""Elplek's relay coordination calculator, for faults on ordinary lines.

This is the window "Relay coordination calculator" of the menu "Advanced" (``TRelayCalcForm``,
``relcalc.pas``). The fault is the diagram's short circuit, drawn at the middle of a
transmission line (``ToRelayCalc``); the button "calculate 2" moves it along the line, by the line's
parameter s1, until the current at a reference current transformer is the setting, and then
gives the current at a measuring current transformer (``CalcButClick``).

Each position is a fault calculated by superposition (``CalculateCurrents``): ``SolveNet``
with ``Superpos`` for the three-phase fault and ``AsymmFaults`` (``allshort.pas``) for the
others, with ``appl_op = 18``. Elplek then

* takes the network of the superposition at all buses (`sld_all_buses`), with the line cut at
  s1, and Z1, Z2 and Z0 at the fault;
* takes as the voltage before the fault (1 - s1) V1 + s1 V2, from the voltages at the
  line's ends in the state without a fault (``GetPrefVoltage``, ``PrefaultLineVoltages``),
  calculated once with the drawn s1 (``PrefaultState``);
* adds to the current of each current transformer before the fault its share of the fault
  currents. In the unsymmetrical faults the currents before the fault are the positive
  sequence of phase a (``GetPrefaultRefCTCurrent``).

The port takes each current transformer's share of the fault current of each sequence from
the dynamic fault at t = 0 (`solve_sld_dynamic_fault`), which is the same linear network, by
two faults: three-phase and line-line-earth. With the method "Superpos" the two differ only
where asynchronous machines are near, by about 2e-5 of the current in ``beispiel.sld``.

Only the state without the old initial state is ported ("Yv=i", ``InitBut`` up), with the
negative sequence of the asynchronous machines at the slip 2 - s (``ASMotNeg`` with the
toolbar's "DYN"). The buttons "multi Z" and the lines with mutual impedances are not ported.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .delphi_format import single
from .elplek_load_flow import elplek_nominal_load_admittance
from .sld import SldDiagram, SldError, connect_sld
from .sld_all_buses import FAULTS, fault_currents
from .sld_dynamic_fault import solve_sld_dynamic_fault
from .sld_initial_state import solve_sld_initial_state
from .sld_load_flow import sld_load_flow_network
from .sld_sequence_impedances import _SubtransientNetworks
from .sld_symbols import SLD_PARAMETERS
from .symmetrical_components import PhaseCurrents, sequence_to_phase_currents

_LINE = "Transmission line/km"
_SHORT = "Short Circuit"
_S1 = SLD_PARAMETERS[_LINE][0].index("s1")
_NEAR = 1.0e-3  # gssmin of imagodef.pas
_FAR = single(0.999)  # gssmax
_ITERATIONS = 20
_LARGEST_ERROR = 1.0  # A, MaxErr of IterateFaultPosition
_A = np.exp(2j * np.pi / 3)
CURRENTS = ("positive", "negative", "zero", "phase_a", "largest")


@dataclass(frozen=True)
class SldFaultOnLine:
    """The phase currents of the two current transformers with the fault at ``position``."""

    position: float
    fault: PhaseCurrents
    reference: PhaseCurrents
    measurement: PhaseCurrents


@dataclass(frozen=True)
class SldRelayCoordination:
    """The result of the button "calculate 2".

    ``position`` is the relative position of the fault on the line, from its first end, and
    ``measured_current`` the current at the measuring current transformer there. Without
    a position, ``message`` has Elplek's text: the measured current then increases towards
    the reference one (``measured_current`` is the larger one), or the end of the zone was
    not found (the reference current is above the setting everywhere), or the setting is too
    large. ``reversed`` is Elplek's finding that the reference current is larger with the
    fault at the line's second end. ``converged`` is false where Elplek shows "Solution NOT
    found".
    """

    position: float | None
    reference_current: float | None
    measured_current: float | None
    reversed: bool
    converged: bool
    message: str


def _fault_line(diagram: SldDiagram) -> tuple[int, int]:
    """The places of the short circuit in use and of the line at whose middle it is."""
    shorts = [i for i, c in enumerate(diagram.components) if c.kind == _SHORT and c.in_use]
    if len(shorts) != 1:
        raise SldError(f"the diagram has {len(shorts)} short circuits in use, not one")
    nodes = connect_sld(diagram)
    node = nodes[shorts[0]][0]
    for place, component in enumerate(diagram.components):
        if component.kind == _LINE and len(nodes[place]) > 2 and nodes[place][2] == node:
            return shorts[0], place
    raise SldError("the short circuit is not at the middle of a transmission line")


def _at(diagram: SldDiagram, line: int, position: float) -> SldDiagram:
    component = diagram.components[line]
    values = list(component.parameters)
    values[_S1] = single(position)
    components = list(diagram.components)
    components[line] = replace(component, parameters=tuple(values))
    return replace(diagram, components=tuple(components))


def _shares(diagram: SldDiagram, labels: tuple[str, str]) -> list[np.ndarray]:
    """Each current transformer's current per ampere of fault current, by sequence: the
    differences of a three-phase and a line-line-earth fault at t = 0."""
    three = solve_sld_dynamic_fault(diagram, "three_phase", times=[0.0])
    both = solve_sld_dynamic_fault(diagram, "double_line_to_ground_ab", times=[0.0])
    fault_three, fault_both = three._fault[0], both._fault[0]
    shares = []
    for label in labels:
        current_three = np.array(three.sequence_currents(label)[0])
        current_both = np.array(both.sequence_currents(label)[0])
        share = np.zeros(3, dtype=complex)
        share[0] = (current_three[0] - current_both[0]) / (fault_three[0] - fault_both[0])
        for sequence in (1, 2):
            if abs(fault_both[sequence]) > 1e-9:
                share[sequence] = current_both[sequence] / fault_both[sequence]
        shares.append(share)
    return shares


class _Calculator:
    """The state before the fault, calculated once, and the faults along the line."""

    def __init__(
        self,
        diagram: SldDiagram,
        reference: str,
        measurement: str,
        fault_type: str,
        fault_impedance: complex,
        scenario: str | None,
    ) -> None:
        if fault_type not in FAULTS:
            raise ValueError(f"fault_type must be one of {', '.join(FAULTS)}")
        for label in (reference, measurement):
            if "Current Transformer" not in diagram.find(label).kind:
                raise ValueError(f"{label} is not a current transformer")
        self.diagram, self.scenario = diagram, scenario
        self.labels = (reference, measurement)
        self.fault_type, self.fault_impedance = fault_type, fault_impedance
        self.short, self.line = _fault_line(diagram)
        state = solve_sld_initial_state(diagram, scenario=scenario)
        line = diagram.components[self.line].label
        self.ends = state.voltages(line, 0)[0], state.voltages(line, 1)[0]
        self.before = [np.array(state.sequence_currents(label)) for label in self.labels]
        if fault_type != "three_phase":  # balanced, from phase a
            self.before = [
                np.array([state.currents(label)[0], 0, 0]) for label in self.labels
            ]

    def fault(self, position: float) -> SldFaultOnLine:
        diagram = _at(self.diagram, self.line, position)
        data = sld_load_flow_network(diagram, scenario=self.scenario, generator_powers=False)
        admittances = [elplek_nominal_load_admittance(load) for load in data.loads]
        networks = _SubtransientNetworks.build(data, data.taps, admittances)
        bus = connect_sld(diagram)[self.short][0]
        s = single(position)
        voltage = (1 - s) * self.ends[0] + s * self.ends[1]
        phases = fault_currents(
            self.fault_type, voltage, *networks.impedances(bus), self.fault_impedance
        )
        a, b, c = phases
        sequences = np.array([a + _A * b + _A**2 * c, a + _A**2 * b + _A * c, a + b + c]) / 3
        currents = []
        for before, share in zip(self.before, _shares(diagram, self.labels), strict=True):
            positive, negative, zero = before + share * sequences
            currents.append(sequence_to_phase_currents(zero, positive, negative))
        return SldFaultOnLine(float(s), phases, currents[0], currents[1])


def _seen(currents: PhaseCurrents, fault_type: str, current: str) -> float:
    """The size of the current that the calculator compares (``SequenceCurrent``)."""
    a, b, c = currents
    if fault_type == "three_phase" or current == "phase_a":
        return abs(a)
    if current == "largest":
        return max(abs(a), abs(b), abs(c))
    positive, negative, zero = (
        (a + _A * b + _A**2 * c) / 3,
        (a + _A**2 * b + _A * c) / 3,
        (a + b + c) / 3,
    )
    return abs({"positive": positive, "negative": negative, "zero": 3 * zero}[current])


def sld_fault_on_line(
    diagram: SldDiagram,
    reference: str,
    measurement: str,
    position: float,
    fault_type: str = "three_phase",
    *,
    fault_impedance: complex = 0j,
    scenario: str | None = None,
) -> SldFaultOnLine:
    """One fault of the calculator: the short circuit at ``position`` on its line."""
    calculator = _Calculator(
        diagram, reference, measurement, fault_type, fault_impedance, scenario
    )
    return calculator.fault(position)


def solve_sld_relay_coordination(
    diagram: SldDiagram,
    reference: str,
    measurement: str,
    setting: float,
    fault_type: str = "three_phase",
    *,
    current: str = "positive",
    fault_impedance: complex = 0j,
    scenario: str | None = None,
) -> SldRelayCoordination:
    """The button "calculate 2": where on the line the current at ``reference`` is ``setting``.

    ``current`` is what the calculator compares in the unsymmetrical faults: the positive
    or negative sequence, three times the zero sequence, phase a or the largest phase.
    The three-phase fault compares phase a.
    """
    if current not in CURRENTS:
        raise ValueError(f"current must be one of {', '.join(CURRENTS)}")
    calculator = _Calculator(
        diagram, reference, measurement, fault_type, fault_impedance, scenario
    )

    def evaluate(position: float) -> tuple[float, float]:
        fault = calculator.fault(position)
        return (
            single(_seen(fault.reference, fault_type, current)),
            single(_seen(fault.measurement, fault_type, current)),
        )

    below = above = None  # (position, function value) of the brackets: xm, xp
    ends = []
    for position in (_NEAR, _FAR):
        at_reference, measured = evaluate(position)
        value = single(at_reference - setting)
        if value >= 0:
            above = position, value
        else:
            below = position, value
        ends.append((at_reference, measured))
    (reference_near, measured_near), (reference_far, measured_far) = ends
    reverse = reference_far > reference_near
    upstream, downstream = (
        (measured_far, measured_near) if reverse else (measured_near, measured_far)
    )
    if upstream <= downstream:
        return SldRelayCoordination(
            None, None, downstream, reverse, False,
            "current increases in the measuring and decreases in the reference CT",
        )  # fmt: skip
    if below is None or above is None:
        message = (
            "End of zone not found (Ikz > Isz)" if below is None else "current setting too large"
        )
        return SldRelayCoordination(None, None, None, reverse, False, message)
    position = at_reference = measured = 0.0
    for _ in range(_ITERATIONS):
        position = single(0.5 * (above[0] + below[0]))
        at_reference, measured = evaluate(position)
        value = single(at_reference - setting)
        if value >= 0:
            above = position, value
        else:
            below = position, value
    converged = abs(below[1]) <= _LARGEST_ERROR and abs(above[1]) <= _LARGEST_ERROR
    return SldRelayCoordination(position, at_reference, measured, reverse, converged, "")
