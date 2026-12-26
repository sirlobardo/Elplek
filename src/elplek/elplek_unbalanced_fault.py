"""Start an unbalanced dynamic fault from a solved load flow.

Elplek's ``EarthFault`` (``earthflt.pas``) and ``PhaseToPhaseShort``
(``twoshort.pas``) keep the negative- and zero-sequence networks fixed in time
and couple them to the positive-sequence network at the fault. Only the
positive-sequence network has sources, and only its currents drive the
machines. The sequence networks at the fault are therefore equivalent to a
fault impedance in the positive-sequence network, and the machine equations
are those of a three-phase fault (``mixed_machine_fault``):

* phase A to earth: ``Z2 + Z0 + 3*Zf``;
* phases A and B: ``Z2 + Zf``;
* phases A and B to earth: ``Z2`` in parallel with ``Z0 + 3*Zf``.

With "use old initial state" the positive-sequence network is the one of
``elplek_prefault``. The others are derived from it as Elplek does
(``PosToNegMat``, ``PosToZeroMat``):

* loads keep their load-flow impedance V/I in the negative sequence and carry
  no zero-sequence current;
* asynchronous machines have their equivalent circuit at the slip ``2 - s``
  (``Znegseq``) and carry no zero-sequence current;
* feeders and generators have their own negative- and zero-sequence
  impedances.

Elplek 0.995 has no fault impedance in these calculations; ``Zf`` is an
addition of the port.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

from .asynchronous_motor import AsynchronousMotorEquivalent
from .elplek_prefault import LoadFlowPrefaultState, load_flow_three_phase_fault
from .mixed_machine_fault import MixedFaultSample, MixedMachineFault
from .model import Network, Shunt
from .sequence import FaultType, SequenceFaultResult, solve_sequence_fault
from .synchronous_machine import SynchronousMachineParameters
from .ybus import build_sequence_ybus, build_ybus, solve_nearly_unearthed

ELPLEK_UNGROUNDED_NEUTRAL = complex(1e6, 1e6)
"""Neutral impedance Elplek gives a generator without one (``BigRes``), in ohms."""

_FAULT_TYPES = ("single_line_to_ground", "line_to_line_ab", "double_line_to_ground_ab")


def asynchronous_negative_sequence_impedance(equivalent: AsynchronousMotorEquivalent) -> complex:
    """Elplek's ``Znegseq``: the equivalent circuit at the slip ``2 - s``."""
    rotor = complex(
        equivalent.rotor_resistance / (2 - equivalent.slip), equivalent.rotor_reactance
    )
    magnetizing = 1j * equivalent.magnetizing_reactance
    return complex(equivalent.stator_resistance, equivalent.stator_reactance) + (
        rotor * magnetizing / (rotor + magnetizing)
    )


def asynchronous_machine_shunt(
    bus_id: int, equivalent: AsynchronousMotorEquivalent, name: str = ""
) -> Shunt:
    """The machine's constant impedances in the three sequence networks."""
    return Shunt(
        bus_id,
        1 / equivalent.impedance,
        name,
        negative_sequence_admittance=1 / asynchronous_negative_sequence_impedance(equivalent),
        zero_sequence_admittance=0j,
    )


@dataclass(frozen=True, slots=True)
class SourceSequenceImpedances:
    """Negative- and zero-sequence impedances of a feeder or generator.

    ``zero`` includes three times the neutral's impedance to earth; for an
    unearthed generator, Elplek uses three times ``ELPLEK_UNGROUNDED_NEUTRAL``.
    """

    negative: complex
    zero: complex

    def __post_init__(self) -> None:
        if complex(self.negative) == 0 or complex(self.zero) == 0:
            raise ValueError("Source sequence impedances must be nonzero")


@dataclass(frozen=True, slots=True)
class SequenceState:
    """Sequence values at one time, each as (positive, negative, zero).

    ``fault`` holds the currents into the fault and ``voltages`` the bus
    voltages. Phase values are ``sequence_to_phase_currents(zero, positive,
    negative)``.
    """

    fault: SequenceFaultResult
    voltages: dict[int, tuple[complex, complex, complex]]


@dataclass(frozen=True, slots=True)
class UnbalancedLoadFlowFault:
    """A fault for ``simulate_mixed_machine_fault`` and its sequence networks.

    Pass ``machines`` to ``simulate_mixed_machine_fault``; its samples hold
    positive-sequence currents. ``sequence_state`` completes each sample.
    """

    machines: MixedMachineFault
    fault_type: FaultType
    fault_bus_id: int
    fault_impedance: complex
    negative_impedance: complex
    zero_impedance: complex
    _state: LoadFlowPrefaultState = field(repr=False)
    _positive: np.ndarray = field(repr=False)
    _negative_transfer: np.ndarray = field(repr=False)
    _zero_transfer: np.ndarray = field(repr=False)

    def sequence_state(self, sample: MixedFaultSample) -> SequenceState:
        """Solve the three sequence networks for ``sample``."""
        state = self._state
        injection = np.zeros(len(state.bus_index), dtype=complex)
        for source, current in zip(state.sources, sample.feeder_currents, strict=True):
            injection[source.node] += current
        for machine, current in zip(
            state.asynchronous, sample.asynchronous_currents, strict=True
        ):
            injection[state.bus_index[machine.bus_id]] -= current
        positive = np.linalg.solve(self._positive, injection)
        fault = solve_sequence_fault(
            self.fault_type,
            phase_voltage=complex(positive[state.bus_index[self.fault_bus_id]]),
            z1=0j,
            z2=self.negative_impedance,
            z0=self.zero_impedance,
            fault_impedance=self.fault_impedance,
        )
        negative = -self._negative_transfer * fault.negative_current
        zero = -self._zero_transfer * fault.zero_current
        return SequenceState(
            fault,
            {
                bus_id: (complex(positive[i]), complex(negative[i]), complex(zero[i]))
                for bus_id, i in state.bus_index.items()
            },
        )


def load_flow_unbalanced_fault(
    state: LoadFlowPrefaultState,
    network: Network,
    fault_bus_id: int,
    machines: Sequence[SynchronousMachineParameters],
    *,
    fault_type: FaultType,
    source_impedances: Sequence[SourceSequenceImpedances],
    fault_impedance: complex = 0j,
) -> UnbalancedLoadFlowFault:
    """Build the unbalanced fault that starts from ``state``.

    ``network`` is the one ``state`` was made from, with zero-sequence data for
    its branches, transformers and shunts; enter asynchronous machines with
    ``asynchronous_machine_shunt``. ``source_impedances`` follows
    ``state.sources``: the feeders, then the generators. ``fault_type`` is
    ``single_line_to_ground`` (phase A), ``line_to_line_ab`` or
    ``double_line_to_ground_ab``, the phases Elplek uses.
    """
    if network.bus_index != state.bus_index:
        raise ValueError("network does not match the prefault state")
    if len(source_impedances) != len(state.sources):
        raise ValueError("One set of sequence impedances is required for each source")

    loads = state.node_admittance - build_ybus(network)
    negative = build_sequence_ybus(network, "negative") + loads
    zero = build_sequence_ybus(network, "zero").copy()
    for source, impedances in zip(state.sources, source_impedances, strict=True):
        negative[source.node, source.node] += 1 / complex(impedances.negative)
        zero[source.node, source.node] += 1 / complex(impedances.zero)
    return load_flow_sequence_fault(
        state,
        fault_bus_id,
        machines,
        fault_type=fault_type,
        negative=negative,
        zero=zero,
        fault_impedance=fault_impedance,
    )


def load_flow_sequence_fault(
    state: LoadFlowPrefaultState,
    fault_bus_id: int,
    machines: Sequence[SynchronousMachineParameters],
    *,
    fault_type: FaultType,
    negative: np.ndarray,
    zero: np.ndarray | None = None,
    fault_impedance: complex = 0j,
    frequency_hz: float | None = None,
) -> UnbalancedLoadFlowFault:
    """`load_flow_unbalanced_fault` with complete sequence matrices.

    ``negative`` and ``zero`` are ordered as ``state.bus_index`` and include the
    sources, the loads and the asynchronous machines. ``zero`` is not used for a
    fault without earth, and ``frequency_hz`` is needed only without generators.
    """
    if fault_type not in _FAULT_TYPES:
        raise ValueError(f"fault_type must be one of {', '.join(_FAULT_TYPES)}")
    if fault_bus_id not in state.bus_index:
        raise ValueError(f"Unknown fault bus id: {fault_bus_id}")
    if zero is None and fault_type != "line_to_line_ab":
        raise ValueError("An earth fault needs the zero-sequence matrix")

    node = state.bus_index[fault_bus_id]
    unit = np.zeros(len(state.bus_index), dtype=complex)
    unit[node] = 1
    negative_transfer = np.linalg.solve(negative, unit)
    z2 = complex(negative_transfer[node])
    zf = complex(fault_impedance)
    if fault_type == "line_to_line_ab":
        zero_transfer, z0 = np.zeros_like(unit), 0j
        equivalent = z2 + zf
    else:
        try:
            zero_transfer = solve_nearly_unearthed(zero, unit, node)
        except np.linalg.LinAlgError as exc:
            raise ValueError("Singular zero-sequence network") from exc
        z0 = complex(zero_transfer[node])
        earth = z0 + 3 * zf
        if fault_type == "single_line_to_ground":
            equivalent = z2 + earth
        else:
            equivalent = z2 * earth / (z2 + earth)

    positive = state.node_admittance.copy()
    for machine in state.asynchronous:
        i = state.bus_index[machine.bus_id]
        positive[i, i] -= 1 / machine.equivalent.impedance
    positive[node, node] += 1 / equivalent
    return UnbalancedLoadFlowFault(
        machines=load_flow_three_phase_fault(
            state,
            fault_bus_id,
            machines,
            fault_impedance=equivalent,
            frequency_hz=frequency_hz,
        ),
        fault_type=fault_type,
        fault_bus_id=fault_bus_id,
        fault_impedance=zf,
        negative_impedance=z2,
        zero_impedance=z0,
        _state=state,
        _positive=positive,
        _negative_transfer=negative_transfer,
        _zero_transfer=zero_transfer,
    )
