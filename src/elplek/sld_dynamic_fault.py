"""Elplek's dynamic faults directly from a single-line diagram.

`solve_sld_dynamic_fault` builds the three sequence networks of an ``.sld`` file
and runs `mixed_machine_fault` on them, for the three-phase fault
(``Shortcir.pas``) and the line-to-earth, line-to-line and line-to-line-to-earth
faults (``earthflt.pas``, ``twoshort.pas``). The fault starts, as in Elplek,

* without a load flow ("calculate initial st."), from the network solved with
  the given voltages of feeders and generators, the nominal impedances of the
  loads and the transformers at their tap parameters;
* from a load flow ("use old initial state"), from the internal voltages of its
  feeders and generators, the impedances V/I of its loads and its taps.

A synchronous motor is an impedance until the fault and then a machine like the
generators, with the internal voltage of its current before the fault (``SMotmat``,
``SMotRes``).

The positive-sequence network is the one of `sld_load_flow`. The others differ:

* Feeders have R2 + jX2 and R0 + jX0, with three times Rg + jXg (``FeedNeg``,
  ``Feedzero``). A feeder may have no impedance: as in ``Feedmat`` it is the equation
  V + Z I = E with its current as an unknown, its bus is held at 0 V in the negative
  sequence, and its zero sequence has 0.0001 ohm. A fault at its bus is refused.
* Generators have Rs + jX2, or X" when X2 is negative, and Rs + jX0 with three
  times the earthing impedance drawn at their neutral, or 1e6 + j1e6 ohm
  without one (``GeneratNeg2``, ``Generzero``). Elplek writes this zero sequence as an
  impedance, which may be 0; then the port holds the generator's bus at 0 V in the zero
  sequence, and its current is what the rest of the bus takes.
* A "Ground current trafo" whose second point is on the node of the earthing impedance of
  a generator or a terminating star carries its current, in all three sequences, in an
  earth fault (``grCTres``, ``FindGrCurrT``); in the others it has none.
* Transformers turn the negative sequence the other way. Their zero sequence is
  the one of `elplek_iec60909`, without the correction factors. This goes for
  three-winding, auto- and ideal Y-D transformers as well.
* Sequence impedances have R2 + jX2 and R0 + jX0 (``Z012Neg``, ``Z012Zero``).
* Lines have R0 + jX0 and the same susceptance in the zero sequence
  (``Trlinzero``). Impedances and capacitors are the same in all sequences.
* Lines with mutual impedances have them in the zero sequence only (``Mutualzero``).
* Loads and asynchronous machines carry no zero sequence; the machines have their
  equivalent circuit at the slip 2 - s in the negative one (``ASMotNeg``).
* Synchronous motors have Rs + j(X" + Xq")/2 in the negative sequence and carry no
  zero sequence (``SMotNeg2``, ``Smotzero``).

Refused are the components that `sld_load_flow` refuses. The reactances and time
constants of generators and synchronous motors that are out of order are replaced as in
Elplek (see `_machine`), which warns of them (`elplek.sld_warnings`).
"""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property
from math import inf

import numpy as np

from .asynchronous_fault import NodalFeeder, elplek_fault_time_grid
from .elplek_load_flow import elplek_nominal_load_admittance
from .elplek_prefault import (
    LoadFlowPrefaultState,
    PrefaultAsynchronousMachine,
    load_flow_three_phase_fault,
)
from .elplek_unbalanced_fault import (
    ELPLEK_UNGROUNDED_NEUTRAL,
    UnbalancedLoadFlowFault,
    asynchronous_negative_sequence_impedance,
    load_flow_sequence_fault,
)
from .mixed_machine_fault import (
    MixedFaultSample,
    MixedMachineFault,
    mixed_machine_fault_at,
)
from .model import AdmittanceBlock, Branch, Network
from .sequence import FaultType
from .sld import (
    SldComponent,
    SldDiagram,
    SldError,
    _current_transformer_side,
    _warn_reversed_secondary,
)
from .sld_iec60909 import (
    _GROUND_CURRENT,
    TerminatingStarWarning,
    _fault_bus,
    _feeder,
    _ground_current_transformers,
    _quadrature_subtransient,
    _transformer,
    _with_open_breakers,
)
from .sld_load_flow import (
    _MUTUAL,
    _STAR,
    _THREE_WINDING,
    _TRANSFORMERS,
    SldLoadFlowNetwork,
    SldLoadFlowResult,
    _clock,
    _earthing,
    _gives_out,
    _line_impedance,
    _line_parts,
    _line_susceptance,
    _motor_admittance,
    _motor_equivalent,
    _terminal_nodes,
    _three_winding,
    _value,
    sld_load_flow_network,
    warn_of_negative_loads,
)
from .sld_summing import SUMMING_TRANSFORMER, summed_currents
from .symmetrical_components import PhaseCurrents, sequence_to_phase_currents
from .synchronous_machine import AxisReactanceData, SynchronousMachineParameters
from .ybus import build_sequence_ybus, rows_apart

_FAULT_TYPES = (
    "three_phase",
    "single_line_to_ground",
    "line_to_line_ab",
    "double_line_to_ground_ab",
)
_LINE = "Transmission line/km"
_INDUCTION_MACHINE = "Asynchronous Motor or Generator"
_SYNCHRONOUS_MOTOR = "Synch.Motor"
_SHORTEST_MOTOR_TIME_CONSTANT = 0.01  # s, of T' (``GetSMotPar``)
_SHORTEST_GENERATOR_TIME_CONSTANT = 0.01  # s, ``Tmin`` of ``GetGenPar``
_MOTOR_SMALLEST_REACTANCE = 314.159 * 1e-6  # ohm, ``omega_nom*Lmin`` of ``ReadSMotReact``
_CURRENT_TRANSFORMERS = ("Current Transformer", "Sum Current Transformer", SUMMING_TRANSFORMER)
_NO_EARTH = 1e-9  # of the largest admittance, the least that a path to earth has
_APART_ADMITTANCE = 1e-7  # of the largest admittance, to earth in a part without a path
_BOLTED_ADMITTANCE = 1e9  # of the largest one, as in `load_flow_fault_network`
_NO_IMPEDANCE = 1e12  # S, in place of the admittance of a source without impedance
_FELT_CHANGE = 0.0025  # of the current before the fault, or A below 1 A


@dataclass(frozen=True)
class _Part:
    """The matrices of one passive component, at ``rows`` of the network's."""

    rows: tuple[int, ...]
    positive: np.ndarray
    negative: np.ndarray
    zero: np.ndarray | None
    block: AdmittanceBlock | None = None  # with a row for every terminal


def _ends(data: SldLoadFlowNetwork, place: int) -> tuple[int, ...]:
    """The nodes of a component's terminals, and of a line's middle."""
    kind = data.diagram.components[place].kind
    if kind == _LINE:
        return tuple(int(node or 0) for node in data.nodes[place])
    if kind == _GROUND_CURRENT:
        return tuple(int(node or 0) for node in data.nodes[place][:2])
    return data._terminals(place)


def _phases(values: np.ndarray) -> tuple[PhaseCurrents, ...]:
    return tuple(
        sequence_to_phase_currents(zero, positive, negative) for positive, negative, zero in values
    )


def _sequences(values: np.ndarray) -> tuple[PhaseCurrents, ...]:
    return tuple((complex(a), complex(b), complex(c)) for a, b, c in values)


class _ComponentResults:
    """The voltages and currents of components, by time and sequence."""

    data: SldLoadFlowNetwork
    _rows: dict[int, int]
    _voltages: np.ndarray
    _into: dict[int, dict[int, np.ndarray]]

    def _short_circuit(self, nodes: Sequence[Sequence[int | None]], side: set) -> np.ndarray:
        """The current into a fault on this side of a current transformer."""
        raise NotImplementedError

    def _find(self, label: str | int) -> int:
        """The place of a component by its label, or its place itself: labels may repeat."""
        if isinstance(label, int):
            return label
        components = self.data.diagram.components
        component = self.data.diagram.find(label)
        # `is`, because equal components may be drawn twice
        return next(i for i, c in enumerate(components) if c is component)

    def _terminals(self, place: int, terminal: int) -> tuple[int, ...]:
        if self.data.diagram.components[place].kind == _GROUND_CURRENT:
            nodes = _ends(self.data, place)
        else:
            nodes = self.data._terminals(place)
        if not 0 <= terminal < len(nodes):
            label = self.data.diagram.components[place].label
            raise KeyError(f"{label} has no terminal {terminal}")
        return nodes

    def _component_voltages(self, label: str | int, terminal: int) -> np.ndarray:
        place = self._find(label)
        if place not in self._into:
            raise KeyError(f"{label} has no voltage")
        node = self._terminals(place, terminal)[terminal]
        if node == 0:
            return np.zeros_like(self._voltages[:, :, 0])
        return self._voltages[:, :, self._rows[node]]

    def _component_currents(self, label: str | int, terminal: int) -> np.ndarray:
        place = self._find(label)
        component = self.data.diagram.components[place]
        if component.kind in _CURRENT_TRANSFORMERS and component.in_use:
            return self._measured(place)
        if place not in self._into:
            raise KeyError(f"{component.kind} {label} has no current")
        into = self._into[place]
        self._terminals(place, terminal)  # raises for a terminal that does not exist
        if terminal not in into:
            # an earthed end returns the current of the other one
            return into[1 - terminal] * (1 if terminal else -1)
        current = into[terminal]
        return -current if _gives_out(component, terminal) else current

    def _measured(self, place: int) -> np.ndarray:
        """The current that a current transformer measures, which may be a weighted sum."""
        diagram = self.data.diagram
        if diagram.components[place].kind != SUMMING_TRANSFORMER:
            return self._through(place)
        added = summed_currents(diagram, place)
        return sum(factor * self._through(other) for other, factor in added)

    def _through(self, place: int) -> np.ndarray:
        """The current through a current transformer, a plain wire in the network.

        It is the current that everything on its first side gives out, as far
        as other current transformers lead. Elplek reverses the secondary current
        of an autotransformer there (`AutoTrafoRes`), and so does this.
        """
        diagram = self.data.diagram
        label = diagram.components[place].label
        nodes, side = _current_transformer_side(diagram, place)
        total = -self._short_circuit(nodes, side)
        for other, values in self._into.items():
            ends = _ends(self.data, other)
            component = diagram.components[other]
            own = nodes[other]
            if component.kind == _MUTUAL:
                own = _terminal_nodes(component, own)
            at = [end for end in range(len(ends)) if own[end] in side]
            if at and component.kind == _STAR:
                warnings.warn(
                    f"{label} shows a current without that of the terminating star on its "
                    "first side, as in Elplek",
                    TerminatingStarWarning,
                    stacklevel=4,
                )
                continue
            for end in at:
                if ends.count(ends[end]) > 1 and component.kind != _MUTUAL:
                    raise SldError(f"{component.label} has two ends on the bus of {label}")
                if end in values:
                    if component.kind == "Autotrafo" and end == 1:
                        _warn_reversed_secondary(label)
                        total = total + values[end]
                    else:
                        total = total - values[end]
        return total


@dataclass(frozen=True)
class SldDynamicFault(_ComponentResults):
    """A dynamic fault of a diagram at ``times``, in seconds.

    The values are rms phase values in volts and amperes; `currents` and
    `voltages` give phases a, b and c and `sequence_currents` and
    `sequence_voltages` the positive, negative and zero sequences, all with one
    entry per time. ``fault_currents`` flow into the fault.
    ``internal_voltages`` has those of phase a of the feeders, which do not
    change, and of the generators, by their labels.
    """

    data: SldLoadFlowNetwork
    fault_type: FaultType
    fault_bus_id: int
    times: tuple[float, ...]
    internal_voltages: dict[str, tuple[complex, ...]]
    _fault_place: int = field(repr=False)
    _rows: dict[int, int] = field(repr=False)
    _voltages: np.ndarray = field(repr=False)  # time, sequence, row
    _into: dict[int, dict[int, np.ndarray]] = field(repr=False)  # place, end: time, sequence
    _fault: np.ndarray = field(repr=False)  # time, sequence
    _prefault: np.ndarray = field(repr=False)  # voltage of phase a, by row

    @property
    def fault_currents(self) -> tuple[PhaseCurrents, ...]:
        return _phases(self._fault)

    def currents(self, label: str, terminal: int = 0) -> tuple[PhaseCurrents, ...]:
        """Phase currents of a component, by its label.

        Feeders and generators give out current, loads and motors take it.
        Transformers, lines and other components with two or three terminals take
        it at ``terminal`` 0 and give it out at the others. A mutual impedance has
        three terminals for each line: the upstream end, which takes the current, the
        downstream end and the middle. A current transformer has the
        current from its first terminal to its second one.
        """
        return _phases(self._component_currents(label, terminal))

    def sequence_currents(self, label: str, terminal: int = 0) -> tuple[PhaseCurrents, ...]:
        return _sequences(self._component_currents(label, terminal))

    def voltages(self, label: str, terminal: int = 0) -> tuple[PhaseCurrents, ...]:
        """Voltages between the phases and earth at a component's terminal."""
        return _phases(self._component_voltages(label, terminal))

    def sequence_voltages(self, label: str, terminal: int = 0) -> tuple[PhaseCurrents, ...]:
        return _sequences(self._component_voltages(label, terminal))

    def _short_circuit(self, nodes: Sequence[Sequence[int | None]], side: set) -> np.ndarray:
        if nodes[self._fault_place][0] in side:
            return self._fault
        return np.zeros_like(self._fault)


def _line_zero(component: SldComponent, network: Network, nodes: Sequence[int]) -> np.ndarray:
    """`Trlinzero`: the line with R0 and X0 in place of R and X."""
    impedance = _line_impedance(component, "R0", "X0")
    susceptance = _line_susceptance(component)
    branches = [
        Branch(
            start,
            end,
            impedance.real * part,
            impedance.imag * part,
            shunt_admittance=1j * susceptance * part,
        )
        for start, end, part in _line_parts(component, nodes)
        if start or end
    ]
    return build_sequence_ybus(Network(buses=network.buses, branches=branches), "positive")


def _transformer_zero(component: SldComponent, size: int, tap: float) -> np.ndarray:
    """`Trafozero`, `TrfYDzero`, `TrfDYzero` and `TrfDDzero`, at the tap of `Trafoimp`."""
    try:
        unit = _transformer(component, (1, 2))
        scale = 1 + tap
        unit = replace(
            unit,
            from_voltage=unit.from_voltage / scale,
            impedance=unit.impedance / scale,
            zero=unit.zero / scale,
            no_load_current=unit.no_load_current / scale,
        )
        admittance = unit.group().admittance("zero", 1.0, False, True)
    except SldError:
        raise
    except ValueError as exc:
        raise SldError(f"{component.kind} {component.label}: {exc}") from exc
    # the point inside the transformer exists in the other sequences only
    result = np.eye(size, dtype=complex)
    result[:2, :2] = admittance
    return result


def _passive_part(
    data: SldLoadFlowNetwork, place: int, tap: float, rows: dict[int, int], earth: bool
) -> _Part:
    """A transformer, line, impedance, capacitor or asynchronous machine."""
    component = data.diagram.components[place]
    network = data.component_network(place, tap)
    if component.kind in _TRANSFORMERS:
        ends = data._terminals(place)
        if ends[0] == ends[1]:
            raise SldError(f"transformer {component.label} has both sides on one bus")
        # primary, secondary, internal bus
        order = {node: i for i, node in enumerate((*ends, data._internal_bus(place)))}
        network.buses.sort(key=lambda bus: order[bus.id])
    positive = build_sequence_ybus(network, "positive")
    negative = build_sequence_ybus(network, "negative")
    zero = positive
    if component.kind == _INDUCTION_MACHINE:
        equivalent = _motor_equivalent(component)
        negative = np.array([[1 / asynchronous_negative_sequence_impedance(equivalent)]])
        zero = np.zeros((1, 1), dtype=complex)
    elif earth and component.kind == _LINE:
        zero = _line_zero(component, network, _ends(data, place))
    elif earth and network.blocks:
        zero = build_sequence_ybus(network, "zero")
    elif earth and component.kind in _TRANSFORMERS:
        zero = _transformer_zero(component, len(network.buses), tap)
    return _Part(
        tuple(rows[bus.id] for bus in network.buses),
        positive,
        negative,
        zero if earth else None,
        network.blocks[0] if network.blocks else None,
    )


def _passive_parts(
    data: SldLoadFlowNetwork, taps: Sequence[float], rows: dict[int, int], earth: bool
) -> tuple[dict[int, _Part], np.ndarray]:
    """The parts by their places, and the matrices of the three sequences.

    Loads and machines that turn synchronously are not among them.
    """
    tap_of = dict(zip(data.transformer_indices, taps, strict=True))
    parts = {
        place: _passive_part(data, place, tap_of.get(place, 0.0), rows, earth)
        for place in (*data.transformer_indices, *data.passive_indices)
        if data.diagram.components[place].kind != _SYNCHRONOUS_MOTOR
    }
    matrices = np.zeros((3, len(rows), len(rows)), dtype=complex)
    for part in parts.values():
        at = np.ix_(part.rows, part.rows)
        for matrix, own in zip(matrices, (part.positive, part.negative, part.zero), strict=True):
            if own is not None:
                matrix[at] += own
    return parts, matrices


def _part_currents(
    data: SldLoadFlowNetwork, parts: dict[int, _Part], voltages: np.ndarray, rows: dict[int, int]
) -> dict[int, dict[int, np.ndarray]]:
    """The currents into the ends of the passive parts, by their places."""
    into: dict[int, dict[int, np.ndarray]] = {}
    for place, part in parts.items():
        if part.block is not None:
            into[place] = _block_currents(part.block, voltages, rows, part.zero is not None)
            continue
        currents = np.zeros((len(voltages), 3, len(part.rows)), dtype=complex)
        for sequence, matrix in enumerate((part.positive, part.negative, part.zero)):
            if matrix is not None:
                currents[:, sequence] = voltages[:, sequence][:, part.rows] @ matrix.T
        into[place] = {
            end: currents[:, :, part.rows.index(rows[node])]
            for end, node in enumerate(_ends(data, place))
            if node
        }
    return into


def _machine(
    component: SldComponent, units: float, frequency: float
) -> SynchronousMachineParameters:
    """`GetGenPar` and `GetSMotPar`, with their replacements for data out of order, of
    which `elplek.sld_warnings` gives Elplek's warnings.

    The reactances must be X > X' > X" (a generator: X" >= 0, a motor: X" >= 314.159e-6
    ohm), else X' is 1.5 X" and X is 1.5 X'. Xq' and Xq" must be 0 < Xq" < Xq' < X, else
    the one out of order is half the one before. T' of a generator must be positive, else
    0.02 s, and T" between 0 and T', else 0.01 s if not positive and T'/2 if not below T';
    T' of a motor is at least 0.01 s, and T" T'/2 if not between 0 and T'. Tq' is T' if it
    is not positive, and Tq" Tq'/2 if not between 0 and Tq'.

    Elplek also replaces X when X <= X', and the Rs of a motor when it is not positive
    (1e-4 ohm). Those are refused: the network before the fault has the machine's Rs + jX
    of the file, and the port's machine model needs the same impedance. A generator's
    X" <= 0, which Elplek takes as 0, is refused too: the model needs X" > 0.
    """
    is_motor = component.kind == _SYNCHRONOUS_MOTOR

    def value(name: str) -> float:
        return _value(component, name)

    subtransient = value('X"') / units
    smallest = _MOTOR_SMALLEST_REACTANCE if is_motor else 0.0
    subtransient = subtransient if subtransient >= smallest else smallest
    if subtransient <= 0:
        raise SldError(
            f"generator {component.label}: Elplek takes X\" <= 0 as 0, which the port's "
            "machine model does not"
        )
    transient = value("X'") / units
    transient = transient if transient > subtransient else 1.5 * subtransient
    reactance = value("Xd" if is_motor else "X") / units
    if reactance <= transient:
        raise SldError(
            f"{'motor' if is_motor else 'generator'} {component.label}: Elplek replaces "
            f"{'Xd' if is_motor else 'X'} <= X' by 1.5 X', which the port does not"
        )
    if is_motor:
        time = max(value("T'"), _SHORTEST_MOTOR_TIME_CONSTANT)
        sub_time = value('T"')
        sub_time = sub_time if 0 < sub_time < time else 0.5 * time
        resistance = value("Rs")
        if resistance <= 0:
            raise SldError(
                f"motor {component.label}: Elplek replaces Rs <= 0 by 1e-4 ohm, which the "
                "port does not"
            )
    else:
        time = value("T'") if value("T'") > 0 else 2 * _SHORTEST_GENERATOR_TIME_CONSTANT
        sub_time = value('T"')
        if sub_time >= time:
            sub_time = 0.5 * time
        elif sub_time <= 0:
            sub_time = _SHORTEST_GENERATOR_TIME_CONSTANT
        resistance = max(value("Rs") / units, 0.0)
    quadrature = value("Xq'") / units
    quadrature = quadrature if 0 < quadrature < reactance else 0.5 * reactance
    quadrature_sub = value('Xq"') / units
    quadrature_sub = quadrature_sub if 0 < quadrature_sub < quadrature else 0.5 * quadrature
    quadrature_time = value("Tq'") if value("Tq'") > 0 else time
    quadrature_sub_time = value('Tq"')
    if not 0 < quadrature_sub_time < quadrature_time:
        quadrature_sub_time = 0.5 * quadrature_time
    return SynchronousMachineParameters(
        stator_resistance=resistance,
        d_axis=AxisReactanceData(reactance, transient, subtransient, time, sub_time),
        q_axis=AxisReactanceData(
            reactance, quadrature, quadrature_sub, quadrature_time, quadrature_sub_time
        ),
        frequency_hz=frequency,
    )


def _generator_impedances(
    component: SldComponent, units: float, earthing: SldComponent | None
) -> tuple[complex, complex]:
    """`GeneratNeg2` and `Generzero`."""
    resistance = max(_value(component, "Rs"), 0.0)
    negative = _value(component, "X2")
    if negative < 0:
        negative = _value(component, 'X"')
    neutral = ELPLEK_UNGROUNDED_NEUTRAL
    if earthing is not None:
        neutral = _earthing(earthing, "R", "X") / units
    return (
        complex(resistance, negative) / units,
        complex(resistance, _value(component, "X0")) / units + 3 * neutral,
    )


def _synchronous_motors(data: SldLoadFlowNetwork) -> list[int]:
    components = data.diagram.components
    return [i for i in data.passive_indices if components[i].kind == _SYNCHRONOUS_MOTOR]


def _synchronous_motor_impedances(component: SldComponent) -> tuple[complex, complex]:
    """`SMotNeg2` and `Smotzero`: the neutral is not earthed."""
    subtransient = max(_value(component, 'X"'), _MOTOR_SMALLEST_REACTANCE)
    negative = (subtransient + _quadrature_subtransient(component, subtransient)) / 2
    return complex(max(_value(component, "Rs"), 0.0), negative), complex(inf)


def _hold_at_zero(matrix: np.ndarray, rows: Sequence[int]) -> None:
    """The equations of these nodes become V = 0: a feeder without impedance."""
    for row in rows:
        matrix[row, :] = 0
        matrix[:, row] = 0
        matrix[row, row] = 1


def _without_impedance(matrix: np.ndarray, held: Sequence[int], fault: int) -> None:
    """At the fault itself V = 0 is not enough: its current must find no impedance there."""
    if fault in held:
        matrix[fault, fault] = _NO_IMPEDANCE


def _ideal_feeder_buses(data: SldLoadFlowNetwork) -> list[int]:
    """The buses of the feeders without impedance in the positive or negative sequence."""
    components = data.diagram.components
    buses = []
    for place, (bus, _, impedance) in zip(data.feeder_indices, data.feeders, strict=True):
        negative = _feeder(components[place], bus).negative
        if impedance == 0 or negative == 0:
            buses.append(bus)
    return buses


def _source_impedances(data: SldLoadFlowNetwork) -> list[tuple[complex, complex]]:
    """Negative and zero sequence, of the feeders, the generators and the motors.

    A feeder may have no impedance in the negative sequence.
    """
    components = data.diagram.components
    earthings: dict[tuple[int, int], SldComponent] = {}
    for component in components:
        if component.in_use and component.kind == "Grounding Impedance":
            earthings.setdefault(component.points[0], component)
    result = []
    for place, (bus, _, _) in zip(data.feeder_indices, data.feeders, strict=True):
        feeder = _feeder(components[place], bus)
        result.append((feeder.negative, feeder.zero + 3 * feeder.neutral))
    for place in data.generator_indices:
        component = components[place]
        units = max(_value(component, "paral"), 1.0)
        result.append(_generator_impedances(component, units, earthings.get(component.points[2])))
    result += [_synchronous_motor_impedances(components[i]) for i in _synchronous_motors(data)]
    return result


def _nominal_sources(data: SldLoadFlowNetwork) -> list[complex]:
    """The given voltages of the feeders and of the generators."""
    return [voltage for _, voltage, _ in data.feeders] + [
        complex(g.voltage_magnitude * np.exp(1j * np.radians(g.angle_deg)))
        for g in data.generators
    ]


def _load_flow_sources(data: SldLoadFlowNetwork, load_flow: SldLoadFlowResult) -> list[complex]:
    """The internal voltages of the feeders and generators in a load flow.

    ``data`` gives the feeders' impedances; ``Feedmat`` and ``Genmat`` take these voltages
    with "use old initial state".
    """
    flow = load_flow.load_flow
    return [
        flow.bus_voltages[bus]
        + impedance * (flow.slack_powers[bus] / flow.bus_voltages[bus]).conjugate()
        for bus, _, impedance in data.feeders
    ] + [complex(voltage) for voltage in flow.generator_internal_voltages]


def _prefault_state(
    data: SldLoadFlowNetwork,
    load_flow: SldLoadFlowResult | None,
    admittance: np.ndarray,
    load_admittances: Sequence[complex],
    rows: dict[int, int],
) -> LoadFlowPrefaultState:
    """The sources and the asynchronous machines before the fault.

    ``admittance`` is without the synchronous motors. They are impedances until the
    fault and then sources like the generators, with the internal voltage of their
    current before the fault (``SMotRes``), after which Elplek's results are the same.
    """
    admittance = admittance.copy()
    for load, value in zip(data.loads, load_admittances, strict=True):
        admittance[rows[load.bus_id], rows[load.bus_id]] += value
    buses = [bus for bus, _, _ in data.feeders] + [g.bus_id for g in data.generators]
    impedances = [z for _, _, z in data.feeders] + [g.impedance for g in data.generators]
    internal = _nominal_sources(data) if load_flow is None else _load_flow_sources(data, load_flow)
    machines = tuple(
        PrefaultAsynchronousMachine(
            data._terminals(place)[0], _motor_equivalent(data.diagram.components[place])
        )
        for place in data.passive_indices
        if data.diagram.components[place].kind == _INDUCTION_MACHINE
    )
    state = LoadFlowPrefaultState(
        bus_index=rows,
        node_admittance=admittance,
        sources=tuple(
            NodalFeeder(rows[bus], complex(impedance), complex(voltage))
            for bus, impedance, voltage in zip(buses, impedances, internal, strict=True)
        ),
        source_currents=(),
        feeder_count=len(data.feeders),
        asynchronous=machines,
    )
    motors = []
    running = admittance.copy()
    for place in _synchronous_motors(data):
        component = data.diagram.components[place]
        (bus,) = data._terminals(place)
        steady = _motor_admittance(component)
        running[rows[bus], rows[bus]] += steady
        motors.append((bus, steady, complex(_value(component, "Rs"), _value(component, "Xd"))))
    if load_flow is None:
        voltages, solved = replace(state, node_admittance=running).solve()
    else:
        voltages = load_flow.load_flow.bus_voltages
        flow = load_flow.load_flow
        solved = tuple(
            (flow.slack_powers[bus] / flow.bus_voltages[bus]).conjugate()
            for bus, _, _ in data.feeders
        ) + tuple(flow.generator_currents)
    buses += [bus for bus, _, _ in motors]
    state = replace(
        state,
        sources=(
            *state.sources,
            *(
                NodalFeeder(
                    rows[bus], impedance, complex(voltages[bus] * (1 - impedance * steady))
                )
                for bus, steady, impedance in motors
            ),
        ),
    )
    return replace(
        state,
        source_currents=tuple(
            complex(
                (source.voltage - voltages[bus]) / source.impedance
                if source.impedance
                else solved[number]
            )
            for number, (source, bus) in enumerate(zip(state.sources, buses, strict=True))
        ),
        asynchronous_voltages=tuple(complex(voltages[m.bus_id]) for m in machines),
    )


def _phase_lags(component: SldComponent, terminals: tuple[int, ...]) -> tuple[int, ...]:
    """The lag of every terminal behind the first one, in steps of 30 degrees.

    Elplek does not count the ideal Y-D transformer and the delta tertiary of an
    autotransformer (``IsTrafo`` in `nodes.pas`); their shifts stay in the network.
    """
    if component.kind in _TRANSFORMERS:
        first, second = _TRANSFORMERS[component.kind]
        return (0, _clock(component) if first != second else 0)
    if component.kind == _THREE_WINDING:
        unit = _three_winding(component, terminals)
        return (0, 0, unit.clock if unit.connection == "Y-Y-D" else 0)
    return (0,) * len(terminals)


def _clocks(
    buses: dict[int, tuple[int, ...]], lags: dict[int, tuple[int, ...]]
) -> dict[int, int]:
    """``DetermineRelativePhase`` (``nodes.pas``): the lag of the buses, in 30 degrees.

    ``lags`` has the transformers, in the order of the file; everything else in ``buses``
    connects without a shift. A bus keeps the first lag it gets, which matters where
    transformers of different shifts are in one loop, as over an open breaker.
    """
    clocks: dict[int, int] = {}

    def pass_on(new: list[int]) -> None:
        while new:
            bus = new.pop()
            for place, ends in buses.items():
                if place not in lags and bus in ends:
                    found = [end for end in ends if end and end not in clocks]
                    clocks.update(dict.fromkeys(found, clocks[bus]))
                    new += found

    start, waiting = True, list(lags)
    while waiting:
        left = []
        for place in waiting:
            ends = [(bus, lag) for bus, lag in zip(buses[place], lags[place], strict=True) if bus]
            known = next(((bus, lag) for bus, lag in ends if bus in clocks), None)
            if known is None and not start:
                left.append(place)
                continue
            if known is None:
                start, origin = False, 0
            else:
                origin = clocks[known[0]] - known[1]
            new = [bus for bus, _ in ends if bus not in clocks]
            for bus, lag in ends:
                clocks.setdefault(bus, origin + lag)
            pass_on(new)
        start = len(left) == len(waiting)  # another network, with its own reference
        waiting = left
    return clocks


def _relative_phases(
    data: SldLoadFlowNetwork, parts: dict[int, _Part], rows: dict[int, int], fault_bus: int
) -> np.ndarray:
    """`DetermineRelativePhase`: the phase shifts of the transformers, as unit phasors.

    Elplek takes them out of the impedances between machines before it compares
    their signs with its limits (``RotorDQEquations``), and puts them in again
    afterwards. The fault's bus has the phase 0 here. Where transformers of different
    shifts are in one loop, the network keeps the rest of them, and the result depends
    on which bus gets which phase (`_clocks`).
    """
    components = data.diagram.components
    buses = {place: data._terminals(place) for place in sorted(parts)}
    lags = {
        place: _phase_lags(components[place], ends)
        for place, ends in buses.items()
        if components[place].kind in (*_TRANSFORMERS, _THREE_WINDING)
    }
    clocks = _clocks(_with_open_breakers(components, data.nodes, buses), lags)
    of_rows = {row: clocks.get(bus, 0) for bus, row in rows.items() if bus in clocks}
    for place, part in parts.items():
        # a point inside a component has the phase of its first side
        ends = zip(buses[place], lags.get(place, (0,) * len(buses[place])), strict=True)
        inside = next((clocks[bus] - lag for bus, lag in ends if bus in clocks), 0)
        for row in part.rows:
            of_rows.setdefault(row, inside)
    origin = of_rows.get(rows[fault_bus], 0)
    return np.array(
        [np.exp(-1j * np.pi / 6 * (of_rows.get(i, origin) - origin)) for i in range(len(rows))]
    )


def _unshifted(state: LoadFlowPrefaultState, phases: np.ndarray) -> LoadFlowPrefaultState:
    """The state with every bus turned back by its relative phase."""
    nodes = [source.node for source in state.sources]
    return replace(
        state,
        node_admittance=phases.conj()[:, None] * state.node_admittance * phases,
        sources=tuple(
            replace(source, voltage=source.voltage / phases[source.node])
            for source in state.sources
        ),
        source_currents=tuple(
            current / phases[node]
            for node, current in zip(nodes, state.source_currents, strict=True)
        ),
        asynchronous_voltages=tuple(
            voltage / phases[state.bus_index[machine.bus_id]]
            for machine, voltage in zip(
                state.asynchronous, state.asynchronous_voltages, strict=True
            )
        ),
    )


def _with_apart_earthed(
    state: LoadFlowPrefaultState, fault_row: int
) -> tuple[LoadFlowPrefaultState, LoadFlowPrefaultState]:
    """The state with an admittance to earth in the parts that need one apart from the fault,
    and the state before the fault, which has it only in the parts without voltage.

    A motor alone behind an open breaker has no path for a current, and the equations of
    the machines no solution. Elplek leaves such a motor out (``IsFaultFeltHere``). In a
    part whose machines have no voltage the admittance carries no current either.

    A part with voltage may have no path to earth but its machines, as a generator alone.
    Without the fault it keeps its state, but the equations of its machines have no solution
    either. The admittance for these is 1e-7 of the largest one, and that can be 1e6 S inside of
    an autotransformer. So the voltages of such a part are never those with it.
    """
    matrix = state.node_admittance
    passive = matrix.copy()
    voltages = np.zeros(len(matrix))
    for source in state.sources:
        voltages[source.node] = max(voltages[source.node], abs(source.voltage))
    for machine, voltage in zip(state.asynchronous, state.asynchronous_voltages, strict=True):
        row = state.bus_index[machine.bus_id]
        voltages[row] = max(voltages[row], abs(voltage))
        passive[row, row] -= 1 / machine.equivalent.impedance
    earthed, before = matrix.copy(), matrix.copy()
    waiting = set(range(len(matrix)))
    while waiting:
        first = min(waiting)
        part = waiting - set(rows_apart(matrix, first))
        inside = sorted(part)
        if not voltages[inside].any():
            earthed[first, first] += 1
            before[first, first] += 1
        elif fault_row not in part:
            block = passive[np.ix_(inside, inside)]
            largest = max(
                [np.abs(block).max()]
                + [1 / abs(s.impedance) for s in state.sources if s.node in part and s.impedance]
            )
            if np.linalg.svd(block, compute_uv=False)[-1] < _NO_EARTH * largest:
                earthed[first, first] += _APART_ADMITTANCE * largest
        waiting -= part
    return replace(state, node_admittance=earthed), replace(state, node_admittance=before)


def _with_apart_unchanged(
    state: LoadFlowPrefaultState, sample: MixedFaultSample, fault_row: int
) -> MixedFaultSample:
    """The sample with the currents before the fault in the parts that it does not reach.

    ``IsFaultFeltHere`` leaves their machines out of the equations, with constant currents.
    """
    apart = set(rows_apart(state.node_admittance, fault_row))
    if not apart:
        return sample
    sources = sample.feeder_currents.copy()
    internal = sample.synchronous_internal_voltages.copy()
    motors = sample.asynchronous_currents.copy()
    for number, source in enumerate(state.sources):
        if source.node in apart:
            sources[number] = state.source_currents[number]
            if number >= state.feeder_count:
                internal[number - state.feeder_count] = source.voltage
    for number, machine in enumerate(state.asynchronous):
        if state.bus_index[machine.bus_id] in apart:
            voltage = state.asynchronous_voltages[number]
            motors[number] = voltage / machine.equivalent.impedance
    return replace(
        sample,
        feeder_currents=sources,
        synchronous_currents=sources[state.feeder_count :],
        synchronous_internal_voltages=internal,
        asynchronous_currents=motors,
    )


def _is_felt(
    fault: MixedMachineFault, state: LoadFlowPrefaultState, sample: MixedFaultSample
) -> bool:
    """Whether the fault changes the current of any machine or feeder.

    ``IsFaultFeltHere`` with its limits: a machine is left out of the equations,
    with a constant current, when neither its current nor one that depends on it
    changes. Only the case in which none changes is ported, as for a fault behind
    an isolating impedance or a line-to-earth fault without an earthed network.
    """
    before = np.array(
        [*state.source_currents, *(m.terminal_current for m in fault.network.machines)]
    )
    after = np.array([*sample.feeder_currents, *sample.asynchronous_currents])
    size = np.abs(before)
    limits = _FELT_CHANGE * np.where(size > 1, size, 1)
    return bool((np.abs(after - before) > limits).any())


def _block_currents(
    block: AdmittanceBlock, voltages: np.ndarray, rows: dict[int, int], earth: bool
) -> dict[int, np.ndarray]:
    """The currents into every terminal; several may be on one bus."""
    at = np.zeros((*voltages.shape[:2], len(block.buses)), dtype=complex)
    for end, bus in enumerate(block.buses):
        if bus:
            at[:, :, end] = voltages[:, :, rows[bus]]
    currents = np.zeros_like(at)
    matrices = (block.positive, block.negative, block.zero)
    for sequence, matrix in enumerate(matrices if earth else matrices[:2]):
        currents[:, sequence] = at[:, sequence] @ np.asarray(matrix).T
    return {end: currents[:, :, end] for end in range(len(block.buses))}


def _results(
    data: SldLoadFlowNetwork,
    fault_type: FaultType,
    fault_bus: int,
    fault_place: int,
    parts: dict[int, _Part],
    sequences: Sequence[tuple[complex, complex]],
    load_admittances: Sequence[complex],
    state: LoadFlowPrefaultState,
    undisturbed: LoadFlowPrefaultState,
    phases: np.ndarray,
    unbalanced: UnbalancedLoadFlowFault | None,
    samples: Sequence[MixedFaultSample],
    passive: tuple[np.ndarray, np.ndarray],
) -> SldDynamicFault:
    """Node voltages and component currents of every sample.

    ``state`` and the samples are without the phase shifts; ``phases`` has them.
    ``undisturbed`` is the state before the fault.
    ``passive`` has the negative and zero sequences without the sources that have no
    impedance there; their currents are what the rest of their bus and a fault there take.
    """
    rows = state.bus_index
    count = len(samples)
    voltages = np.zeros((count, 3, len(rows)), dtype=complex)
    short = np.zeros((count, 3), dtype=complex)
    if unbalanced is None:
        faulted = state.node_admittance.copy()
        for machine in state.asynchronous:
            row = rows[machine.bus_id]
            faulted[row, row] -= 1 / machine.equivalent.impedance
        node = rows[fault_bus]
        bolted = _BOLTED_ADMITTANCE * max(
            [np.abs(faulted).max()]
            + [1 / abs(source.impedance) for source in state.sources if source.impedance]
        )
        faulted[node, node] += bolted
        inverse = np.linalg.inv(faulted)
    for time, sample in enumerate(samples):
        if unbalanced is None:
            injection = np.zeros(len(rows), dtype=complex)
            for source, current in zip(state.sources, sample.feeder_currents, strict=True):
                injection[source.node] += current
            for machine, current in zip(
                state.asynchronous, sample.asynchronous_currents, strict=True
            ):
                injection[rows[machine.bus_id]] -= current
            voltages[time, 0] = inverse @ injection
            short[time, 0] = bolted * voltages[time, 0, node]
        else:
            solved = unbalanced.sequence_state(sample)
            for bus, values in solved.voltages.items():
                voltages[time, :, rows[bus]] = values
            short[time] = (
                solved.fault.positive_current,
                solved.fault.negative_current,
                solved.fault.zero_current,
            )

    before = undisturbed.bus_voltages()
    prefault = np.array([before[bus] for bus in rows])
    apart = rows_apart(state.node_admittance, rows[fault_bus])
    voltages[:, 0, apart] = prefault[apart]
    voltages[:, 0] *= phases
    prefault = prefault * phases

    into = _part_currents(data, parts, voltages, rows)
    machines = [
        place
        for place in data.passive_indices
        if data.diagram.components[place].kind == _INDUCTION_MACHINE
    ]
    for number, place in enumerate(machines):
        (row,) = parts[place].rows
        into[place][0][:, 0] = [
            sample.asynchronous_currents[number] * phases[row] for sample in samples
        ]
    for place, load, admittance in zip(
        data.load_indices, data.loads, load_admittances, strict=True
    ):
        row = rows[load.bus_id]
        into[place] = {0: voltages[:, :, row] * np.array([admittance, admittance, 0])}
    places = (*data.feeder_indices, *data.generator_indices, *_synchronous_motors(data))
    for number, (place, source) in enumerate(zip(places, state.sources, strict=True)):
        current = np.zeros((count, 3), dtype=complex)
        turn = phases[source.node]
        current[:, 0] = [-sample.feeder_currents[number] * turn for sample in samples]
        for sequence, impedance in enumerate(sequences[number], start=1):
            if impedance:
                current[:, sequence] = voltages[:, sequence, source.node] / impedance
            else:
                rest = voltages[:, sequence] @ passive[sequence - 1].T
                current[:, sequence] = -rest[:, source.node]
                if source.node == rows[fault_bus]:
                    current[:, sequence] -= short[:, sequence]
        into[place] = {0: current}
    if fault_type in ("single_line_to_ground", "double_line_to_ground_ab"):
        # ``grCTres``: the host's current in each sequence, given out at the first point;
        # Elplek's variable is what a generator gives out and what a star takes
        components = data.diagram.components
        stars = [i for i, c in enumerate(components) if c.kind == _STAR and c.in_use]
        hosts = [*data.generator_indices, *stars]
        found = _ground_current_transformers(data.diagram, data.nodes, hosts)
        for place, host in found.items():
            given = -into[host][0] if components[host].kind == _STAR else into[host][0]
            into[place] = {0: given, 1: -given}
    internal = {}
    for number, (place, source) in enumerate(zip(places, state.sources, strict=True)):
        machine = number - state.feeder_count
        internal[data.diagram.components[place].label] = tuple(
            complex(
                (source.voltage if machine < 0 else sample.synchronous_internal_voltages[machine])
                * phases[source.node]
            )
            for sample in samples
        )
    return SldDynamicFault(
        data=data,
        fault_type=fault_type,
        fault_bus_id=fault_bus,
        times=tuple(sample.time_s for sample in samples),
        internal_voltages=internal,
        _fault_place=fault_place,
        _rows=rows,
        _voltages=voltages,
        _into=into,
        _fault=short,
        _prefault=prefault,
    )


def solve_sld_dynamic_fault(
    diagram: SldDiagram,
    fault_type: FaultType = "three_phase",
    *,
    load_flow: SldLoadFlowResult | None = None,
    fault_at: str | None = None,
    scenario: str | None = None,
    times: Sequence[float] | None = None,
) -> SldDynamicFault:
    """Calculate a dynamic fault of a diagram as Elplek does.

    ``load_flow`` is a result of `solve_sld_load_flow` for the same diagram, for
    "use old initial state"; without it the fault starts from the nominal state.
    The fault is at the diagram's only short circuit in use or, with
    ``fault_at``, on the bus of the component with that label. ``scenario`` is the
    load scenario "A", "B" or "C" of the nominal state; a load flow brings its own.
    ``times`` starts at zero; by default it is Elplek's grid of 28 times up to 11 s. The
    calculation always steps through that grid, so that the values at a time do not depend
    on the others. Between two of its times Elplek itself shows interpolated values.
    """
    if fault_type not in _FAULT_TYPES:
        raise ValueError(f"fault_type must be one of {', '.join(_FAULT_TYPES)}")
    if load_flow is None:
        data = sld_load_flow_network(diagram, scenario=scenario, generator_powers=False)
        taps: Sequence[float] = data.taps
        load_admittances = [elplek_nominal_load_admittance(load) for load in data.loads]
    else:
        if scenario is not None:
            raise ValueError("give the scenario to the load flow")
        data, taps = load_flow.data, load_flow.taps
        if data.diagram != diagram:
            raise ValueError("the load flow is of another diagram")
        load_admittances = load_flow.load_admittances
    warn_of_negative_loads(data)
    components = diagram.components
    if not (data.feeders or data.generators):
        raise SldError("the fault needs a feeder or a generator")
    fault_bus, fault_place = _fault_bus(diagram, data.nodes, fault_at)
    rows = {bus: row for row, bus in enumerate(data.buses)}
    if fault_bus not in rows:
        raise SldError("nothing in use is connected to the fault")
    if any(c.kind == _STAR and c.in_use and data.nodes[i][0] == fault_bus
           for i, c in enumerate(components)):  # fmt: skip
        raise SldError("the fault is at a terminating star, which is a short circuit itself")

    ideal = _ideal_feeder_buses(data)
    if fault_bus in ideal:
        raise SldError("the fault is at a feeder without impedance: its current has no limit")
    if len(set(ideal)) < len(ideal):
        raise SldError("two feeders without impedance on one bus are not ported")
    earth = fault_type in ("single_line_to_ground", "double_line_to_ground_ab")
    parts, (positive, negative, zero) = _passive_parts(data, taps, rows, earth)
    sequences = _source_impedances(data)
    try:
        state = _prefault_state(data, load_flow, positive, load_admittances, rows)
        phases = _relative_phases(data, parts, rows, fault_bus)
        state, undisturbed = _with_apart_earthed(_unshifted(state, phases), rows[fault_bus])
        for load, value in zip(data.loads, load_admittances, strict=True):
            negative[rows[load.bus_id], rows[load.bus_id]] += value
        for source, (second, earthed) in zip(state.sources, sequences, strict=True):
            if second:
                negative[source.node, source.node] += 1 / second
            if earth and earthed:
                zero[source.node, source.node] += 1 / earthed
        passive_negative, passive_zero = negative.copy(), zero.copy()
        held = [s.node for s, (z, _) in zip(state.sources, sequences) if not z]
        _hold_at_zero(negative, held)
        _without_impedance(negative, held, rows[fault_bus])
        if earth:
            held = [s.node for s, (_, z) in zip(state.sources, sequences) if not z]
            _hold_at_zero(zero, held)
            _without_impedance(zero, held, rows[fault_bus])
            # A part of the zero sequence without the fault has no voltage. It may also have
            # no earth, as a load behind an open breaker, and its equations no solution.
            _hold_at_zero(zero, rows_apart(zero, rows[fault_bus]))
        machines = [
            _machine(component, max(_value(component, "paral"), 1.0), diagram.frequency)
            for component in (components[place] for place in data.generator_indices)
        ] + [
            _machine(components[place], 1.0, diagram.frequency)
            for place in _synchronous_motors(data)
        ]
        options = {"frequency_hz": diagram.frequency}
        if fault_type == "three_phase":
            unbalanced = None
            fault = load_flow_three_phase_fault(state, fault_bus, machines, **options)
        else:
            unbalanced = load_flow_sequence_fault(
                state,
                fault_bus,
                machines,
                fault_type=fault_type,
                negative=negative,
                zero=zero if earth else None,
                **options,
            )
            fault = unbalanced.machines
        instants = list(elplek_fault_time_grid() if times is None else times)
        samples = mixed_machine_fault_at(fault, instants[:1])
        if _is_felt(fault, state, _with_apart_unchanged(state, samples[0], rows[fault_bus])):
            samples = mixed_machine_fault_at(fault, instants)
        else:
            samples = [replace(samples[0], time_s=time) for time in instants]
        samples = [_with_apart_unchanged(state, s, rows[fault_bus]) for s in samples]
    except np.linalg.LinAlgError as exc:
        raise SldError("a part of the diagram has no connection to a source or to earth") from exc
    return _results(
        data, fault_type, fault_bus, fault_place, parts, sequences, load_admittances,
        state, undisturbed, phases, unbalanced, samples, (passive_negative, passive_zero),
    )  # fmt: skip
