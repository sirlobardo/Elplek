"""Elplek's relay coordination calculator, for faults on transmission lines.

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
two faults: three-phase and line-line-earth, or two of one kind with a "Ground current trafo".
In the positive sequence the superposition has
the synchronous machines as Rs + jX", so the faults are calculated with Xq" = X" there. With
the method "Superpos" the two then differ only where asynchronous machines are near, by about
2e-5 of the current in ``beispiel.sld``.

Only the state without the old initial state is ported ("Yv=i", ``InitBut`` up), with the
negative sequence of the asynchronous machines at the slip 2 - s (``ASMotNeg`` with the
toolbar's "DYN").

The line may also be one of the lines of a "Mutual impedance" (``Fault2Box``,
``PutFaultOnMutualImpedanceLine``). Its lines share one parameter for the position of their
middle points (``gMutuStrt - 1``, ``GetLinePar`` and ``PutMiddlePar``), so the calculator
moves the middle points of all of them; the voltages before the fault and the line's R + jX
are those of the line where the fault is (``MutualRes``, ``GetLinePar``). Compared with
Elplek, the unsymmetrical faults on coupled lines agree and the three-phase one does not:
Elplek takes the capacitive currents of the state before the fault with the middle point
moved, while it solved that state with the middle point where the previous calculation
left it; see ``SOURCE_MAP.md``.

After "End of zone not found" Elplek offers the button "multi Z" (``MultiButClick``,
``IncreaseFaultImpedance``, ``FindFaultImpedance``): the fault goes to 0.001 of the line, or
0.999 if the reference current is larger there, and its impedance becomes x times the
line's R + jX (``GetLineImpedance``). x is doubled from 1 until the current at the
reference current transformer is below the setting, then halved between the last two values
20 times (`sld_relay_coordination_fault_impedance`). Compared with Elplek, the three-phase
fault agrees in ``beispiel.sld`` and the unsymmetrical ones do not; in
``lf_delta_wye_earthed_generator.sld`` all agree. See ``SOURCE_MAP.md``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np

from .delphi_format import general, single
from .elplek_load_flow import elplek_nominal_load_admittance
from .sld import SldComponent, SldDiagram, SldError, connect_sld
from .sld_all_buses import FAULTS, fault_currents
from .sld_dynamic_fault import solve_sld_dynamic_fault
from .sld_initial_state import solve_sld_initial_state
from .sld_load_flow import SldLoadFlowResult, sld_load_flow_network, solve_sld_load_flow
from .sld_sequence_impedances import _SubtransientNetworks
from .sld_symbols import SLD_PARAMETERS
from .symmetrical_components import PhaseCurrents, sequence_to_phase_currents

_LINE = "Transmission line/km"
_MUTUAL = "Mutual impedance"
_MUTUAL_NODES = 5  # up, down, middle and two for the currents, for each line
_MUTUAL_MIDDLE = SLD_PARAMETERS[_MUTUAL][0].index("p90")  # gMutuStrt - 1
_MUTUAL_FIRST_LINE = 91  # gMutuStrt: the first line's length, R and X
_MUTUAL_LINE_VALUES = 7  # gMutuNpar
_SHORT = "Short Circuit"
_SYNCHRONOUS = ("Generator", "Synch.Motor")
_GROUND_CURRENT = "Ground current trafo"
_TO_EARTH = ("single_line_to_ground", "double_line_to_ground_ab")
_S1 = SLD_PARAMETERS[_LINE][0].index("s1")
_NEAR = 1.0e-3  # gssmin of imagodef.pas
_FAR = single(0.999)  # gssmax
_ITERATIONS = 20
_LARGEST_ERROR = 1.0  # A, MaxErr of IterateFaultPosition
_A = np.exp(2j * np.pi / 3)
_DOUBLINGS = 20
_SMALLEST_LINE = 0.001  # ohm, Zmin of GetLineImpedance
_NO_END = "End of zone not found (Ikz > Isz)"
CURRENTS = ("positive", "negative", "zero", "phase_a", "largest")
# Elplek's List_Probl: SolvingLoadFlow, AdjustVolt, TapLoad and TapVolt
OLD_INITIAL_STATES = (
    "load_flow",
    "output_voltages",
    "load_flow_with_tap_changers",
    "output_voltages_with_tap_changers",
)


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


def _fault_line(diagram: SldDiagram) -> tuple[int, int, int]:
    """The places of the short circuit in use and of the line at whose middle it is, and
    which of the lines of a mutual impedance that is (0 for an ordinary line)."""
    shorts = [i for i, c in enumerate(diagram.components) if c.kind == _SHORT and c.in_use]
    if len(shorts) != 1:
        raise SldError(f"the diagram has {len(shorts)} short circuits in use, not one")
    nodes = connect_sld(diagram)
    node = nodes[shorts[0]][0]
    for place, component in enumerate(diagram.components):
        if component.kind == _LINE and len(nodes[place]) > 2 and nodes[place][2] == node:
            return shorts[0], place, 0
        if component.kind == _MUTUAL:
            middles = nodes[place][2::_MUTUAL_NODES]
            if node in middles:
                return shorts[0], place, middles.index(node)
    raise SldError("the short circuit is not at the middle of a transmission line")


def _at(diagram: SldDiagram, line: int, position: float) -> SldDiagram:
    component = diagram.components[line]
    values = list(component.parameters)
    values[_MUTUAL_MIDDLE if component.kind == _MUTUAL else _S1] = single(position)
    components = list(diagram.components)
    components[line] = replace(component, parameters=tuple(values))
    return replace(diagram, components=tuple(components))


def _without_saliency(diagram: SldDiagram) -> SldDiagram:
    """The diagram with Xq" = X" in its generators and synchronous motors: ``SolveNet`` with
    ``Superpos`` has them as Rs + jX" in the positive sequence. Xq' is then the X'
    of the dynamic fault, which puts reactances out of order right: it is above X", and at
    t = 0 it has no effect."""
    components = list(diagram.components)
    for place, component in enumerate(components):
        if component.kind in _SYNCHRONOUS:
            names = SLD_PARAMETERS[component.kind][0]
            values = dict(zip(names, component.parameters, strict=False))
            values['Xq"'] = values['X"']
            subtransient, transient = float(values['X"']), float(values["X'"])
            values["Xq'"] = transient if transient > subtransient else 1.5 * subtransient
            changed = (*values.values(), *component.parameters[len(values) :])
            if changed != component.parameters:
                components[place] = replace(component, parameters=changed)
    if all(new is old for new, old in zip(components, diagram.components, strict=True)):
        return diagram
    return replace(diagram, components=tuple(components))


def _has_ground_current(diagram: SldDiagram) -> bool:
    return any(c.kind == _GROUND_CURRENT and c.in_use for c in diagram.components)


def _shares(
    diagram: SldDiagram,
    labels: tuple[str, str],
    fault_type: str,
    load_flow: SldLoadFlowResult | None = None,
    before: list[np.ndarray] | None = None,
) -> list[np.ndarray]:
    """Each current transformer's current per ampere of fault current, by sequence: the
    differences of a three-phase and a line-line-earth fault at t = 0. With ``before``,
    its positive sequence current before the fault is put there.

    A "Ground current trafo" has the current of its generator or star in the earth faults only
    (``grCTres``), so with one the two faults are both to earth or both not, as ``fault_type``."""
    unsymmetrical, other = "double_line_to_ground_ab", "three_phase"
    if _has_ground_current(diagram):
        if fault_type in _TO_EARTH:
            other = "single_line_to_ground"
        else:
            unsymmetrical = "line_to_line_ab"
    both = solve_sld_dynamic_fault(diagram, unsymmetrical, load_flow=load_flow, times=[0.0])
    round_rotor, linear = _without_saliency(diagram), both
    if round_rotor is not diagram:  # the positive sequence with X" in both axes
        if load_flow is not None:
            load_flow = replace(load_flow, data=replace(load_flow.data, diagram=round_rotor))
        linear = solve_sld_dynamic_fault(
            round_rotor, unsymmetrical, load_flow=load_flow, times=[0.0]
        )
    three = solve_sld_dynamic_fault(round_rotor, other, load_flow=load_flow, times=[0.0])
    fault_three, fault_both, fault_linear = three._fault[0], both._fault[0], linear._fault[0]
    shares = []
    for label in labels:
        current_three = np.array(three.sequence_currents(label)[0])
        current_both = np.array(both.sequence_currents(label)[0])
        current_linear = linear.sequence_currents(label)[0]
        share = np.zeros(3, dtype=complex)
        share[0] = (current_three[0] - current_linear[0]) / (fault_three[0] - fault_linear[0])
        for sequence in (1, 2):
            if abs(fault_both[sequence]) > 1e-9:
                share[sequence] = current_both[sequence] / fault_both[sequence]
        shares.append(share)
        if before is not None:
            before.append(np.array([current_three[0] - share[0] * fault_three[0], 0, 0]))
    return shares


class _Faults:
    """The state before the fault, calculated once (``PrefaultState``), and faults by
    superposition on it (``CalculateCurrents``)."""

    def __init__(
        self,
        diagram: SldDiagram,
        reference: str,
        measurement: str,
        fault_type: str,
        fault_impedance: complex,
        scenario: str | None,
        old_initial_state: str | None = None,
    ) -> None:
        if fault_type not in FAULTS:
            raise ValueError(f"fault_type must be one of {', '.join(FAULTS)}")
        if old_initial_state is not None and old_initial_state not in OLD_INITIAL_STATES:
            raise ValueError(
                f"old_initial_state must be one of {', '.join(OLD_INITIAL_STATES)}"
            )
        for label in (reference, measurement):
            if "Current Transformer" not in diagram.find(label).kind:
                raise ValueError(f"{label} is not a current transformer")
        self.diagram, self.scenario = diagram, scenario
        self.labels = (reference, measurement)
        self.fault_type, self.fault_impedance = fault_type, fault_impedance
        self.old = old_initial_state
        if old_initial_state is None:
            self.state = solve_sld_initial_state(diagram, scenario=scenario)
            self.before = [
                np.array(self.state.sequence_currents(label)) for label in self.labels
            ]
            if fault_type != "three_phase":  # balanced, from phase a
                self.before = [
                    np.array([self.state.currents(label)[0], 0, 0]) for label in self.labels
                ]
            if fault_type in _TO_EARTH and _has_ground_current(diagram):
                self.before = []  # the state without a fault has none in the wire
                _shares(diagram, self.labels, fault_type, before=self.before)
        else:  # PrefaultState with "use old initial state": the calculation again
            self.flow = self._load_flow(diagram)
            self.before = []
            _shares(diagram, self.labels, fault_type, self.flow, self.before)

    def _load_flow(self, diagram: SldDiagram) -> SldLoadFlowResult:
        calculation, _, taps = (self.old or "").partition("_with_")
        return solve_sld_load_flow(
            diagram, tap_changers=bool(taps), calculation=calculation, scenario=self.scenario
        )

    def ends(self, line: int, index: int) -> tuple[complex, complex]:
        """The voltages before the fault at the ends of a line, as the line has them."""
        component = self.diagram.components[line]
        if self.old is None:
            first = 3 * index  # the terminals of a mutual impedance: three for each line
            return (
                self.state.voltages(component.label, first)[0],
                self.state.voltages(component.label, first + 1)[0],
            )
        nodes = connect_sld(self.diagram)[line]
        first = _MUTUAL_NODES * index if component.kind == _MUTUAL else 0
        voltages = self.flow.load_flow.bus_voltages
        return voltages[nodes[first]], voltages[nodes[first + 1]]

    def solve(
        self, diagram: SldDiagram, short: int, voltage: complex, position: float
    ) -> SldFaultOnLine:
        """The fault at the short circuit of ``diagram``, with ``voltage`` before it."""
        flow = None
        if self.old is None:
            data = sld_load_flow_network(
                diagram, scenario=self.scenario, generator_powers=False
            )
            admittances = [elplek_nominal_load_admittance(load) for load in data.loads]
            taps = data.taps
        else:  # the loads as the load flow has them
            flow = self._load_flow(diagram)
            data, taps = flow.data, flow.taps
            admittances = flow.load_admittances
        networks = _SubtransientNetworks.build(data, taps, admittances)
        bus = connect_sld(diagram)[short][0]
        phases = fault_currents(
            self.fault_type, voltage, *networks.impedances(bus), self.fault_impedance
        )
        a, b, c = phases
        sequences = np.array([a + _A * b + _A**2 * c, a + _A**2 * b + _A * c, a + b + c]) / 3
        currents = []
        shares = _shares(diagram, self.labels, self.fault_type, flow)
        for before, share in zip(self.before, shares, strict=True):
            positive, negative, zero = before + share * sequences
            currents.append(sequence_to_phase_currents(zero, positive, negative))
        return SldFaultOnLine(position, phases, currents[0], currents[1])


class _Calculator(_Faults):
    """The faults along the line at whose middle the short circuit is."""

    def __init__(
        self,
        diagram: SldDiagram,
        reference: str,
        measurement: str,
        fault_type: str,
        fault_impedance: complex,
        scenario: str | None,
        old_initial_state: str | None = None,
    ) -> None:
        super().__init__(
            diagram, reference, measurement, fault_type, fault_impedance, scenario,
            old_initial_state,
        )  # fmt: skip
        self.short, self.line, self.index = _fault_line(diagram)
        self.ends_of_line = self.ends(self.line, self.index)

    def fault(self, position: float) -> SldFaultOnLine:
        diagram = _at(self.diagram, self.line, position)
        s = single(position)
        voltage = (1 - s) * self.ends_of_line[0] + s * self.ends_of_line[1]
        return self.solve(diagram, self.short, voltage, float(s))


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
    old_initial_state: str | None = None,
) -> SldFaultOnLine:
    """One fault of the calculator: the short circuit at ``position`` on its line."""
    calculator = _Calculator(
        diagram, reference, measurement, fault_type, fault_impedance, scenario,
        old_initial_state,
    )  # fmt: skip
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
    old_initial_state: str | None = None,
) -> SldRelayCoordination:
    """The button "calculate 2": where on the line the current at ``reference`` is ``setting``.

    ``current`` is what the calculator compares in the unsymmetrical faults: the positive
    or negative sequence, three times the zero sequence, phase a or the largest phase.
    The three-phase fault compares phase a.

    ``old_initial_state`` is the calculator's "use old initial state" (``InitBut``): the
    state before the fault is then the calculation of `OLD_INITIAL_STATES` that was last
    made (Elplek's ``List_Probl``), a load flow or "Solve net with given generator OUTPUT
    voltage", with or without tap changers, made again on the diagram; the loads of the
    faults are those of that calculation.
    """
    if current not in CURRENTS:
        raise ValueError(f"current must be one of {', '.join(CURRENTS)}")
    calculator = _Calculator(
        diagram, reference, measurement, fault_type, fault_impedance, scenario,
        old_initial_state,
    )  # fmt: skip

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
        message = _NO_END if below is None else "current setting too large"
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


@dataclass(frozen=True)
class SldFaultImpedanceSearch:
    """The result of the button "multi Z".

    ``fault_impedance`` is ``multiplier`` times the line's impedance, and ``text`` is how
    Elplek shows it. ``position`` is that of the fault on the line, ``None`` after
    "calculate 1", whose fault is at the downstream bus. All the others are ``None``
    where no multiplier up to 2**20 brings the current at the reference current
    transformer below the setting: Elplek then shows nothing.
    """

    position: float | None
    multiplier: float | None
    fault_impedance: complex | None
    text: str | None
    reference_current: float | None
    measured_current: float | None


def _line_impedance(line: SldComponent, index: int) -> tuple[float, float]:
    """R and X times the length (``GetLineImpedance``), of line ``index`` of a mutual
    impedance."""
    if line.kind == _MUTUAL:
        first = _MUTUAL_FIRST_LINE + _MUTUAL_LINE_VALUES * index
        length, r, x = (float(line[f"p{first + i}"]) for i in range(3))
    else:
        length, r, x = line["len"], line["R"], line["X"]
    return single(r * length), single(x * length)


def _two_decimals_at_most(value: float) -> str:
    """``TwoDecimalsAtMost``: ``FloatToStr`` cut two characters after the decimal point."""
    text = general(single(value), 15)
    point = text.find(".")
    return text if point < 0 else text[: point + 3]


def sld_relay_coordination_fault_impedance(
    diagram: SldDiagram,
    reference: str,
    measurement: str,
    setting: float,
    fault_type: str = "three_phase",
    *,
    current: str = "positive",
    scenario: str | None = None,
    old_initial_state: str | None = None,
) -> SldFaultImpedanceSearch:
    """The button "multi Z", after "calculate 2" ended with "End of zone not found"."""
    search = solve_sld_relay_coordination(
        diagram, reference, measurement, setting, fault_type, current=current,
        scenario=scenario, old_initial_state=old_initial_state,
    )  # fmt: skip
    if search.message != _NO_END:
        raise SldError('"multi Z" is offered only after "End of zone not found"')
    calculator = _Calculator(
        diagram, reference, measurement, fault_type, 0j, scenario, old_initial_state
    )
    impedance = _smallest_line(
        *_line_impedance(diagram.components[calculator.line], calculator.index)
    )
    position = _NEAR if search.reversed else _FAR
    return _fault_impedance_search(
        calculator, lambda: calculator.fault(position), impedance, setting, current, position
    )


def _smallest_line(resistance: float, reactance: float) -> complex:
    """``GetLineImpedance``: j0.001 ohm when neither part is above 0.001 ohm."""
    if resistance <= _SMALLEST_LINE and reactance <= _SMALLEST_LINE:
        return complex(0.0, _SMALLEST_LINE)
    return complex(resistance, reactance)


def _fault_impedance_search(
    faults: _Faults,
    fault: Callable[[], SldFaultOnLine],
    line: complex,
    setting: float,
    current: str,
    position: float | None,
) -> SldFaultImpedanceSearch:
    """``FindFaultImpedance``: ``fault`` with the fault impedance x times ``line``."""
    fault_type = faults.fault_type

    def evaluate(multiplier: float) -> tuple[float, float, float]:
        faults.fault_impedance = complex(
            single(multiplier * line.real), single(multiplier * line.imag)
        )
        result = fault()
        at_reference = single(_seen(result.reference, fault_type, current))
        measured = single(_seen(result.measurement, fault_type, current))
        return single(at_reference - setting), at_reference, measured

    above, below = 0.0, None
    multiplier = 0.5
    for _ in range(_DOUBLINGS):
        multiplier = single(2 * multiplier)
        value, *_ = evaluate(multiplier)
        if value >= 0:
            above = multiplier
        else:
            below = multiplier
            break
    if below is None:
        return SldFaultImpedanceSearch(position, None, None, None, None, None)
    at_reference = measured = 0.0
    for _ in range(_ITERATIONS):
        multiplier = single(0.5 * (above + below))
        value, at_reference, measured = evaluate(multiplier)
        if value >= 0:
            above = multiplier
        else:
            below = multiplier
    impedance = faults.fault_impedance
    text = (
        f"Z = {_two_decimals_at_most(impedance.real)} + j "
        f"{_two_decimals_at_most(impedance.imag)}"
    )
    return SldFaultImpedanceSearch(
        position, multiplier, impedance, text, at_reference, measured
    )
