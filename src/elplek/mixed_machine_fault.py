"""Dynamic fault of synchronous machines coupled to asynchronous machines.

This ports the coupled part of Elplek's ``Shortcir.pas`` time-domain fault
for any number of synchronous machines, asynchronous machines and feeders.
Each synchronous machine keeps the four rotor windings of
``synchronous_machine``; the asynchronous machines keep the rotor-frame state
of ``asynchronous_fault``. Elplek solves all of them in one linear system per
step (``TGenMot.RotorDQEquations``):

* synchronous rows of machine ``k``:
  ``(L + R*dt/2)*i1 + G(Ik1) = (L - R*dt/2)*i0 + G(Ik0) + Ef*dt``
  with ``G(I) = 1.5*sqrt(2)*(-Mf*Im I, -Md*Im I, Mq*Re I, Mp*Re I)``, ``I`` in
  machine ``k``'s frame, and the machine current
  ``Ik = sum_j Hkj*Vj(ij) + Hkf*Vf + Hka*Ia`` from the hybrid ``dI/dIV``
  entries (``GetdIdIVp`` and ``GetdIdI``; ``GetdIdV`` is the same without
  asynchronous machines), ``Vj(ij)`` the internal voltage of machine ``j``'s
  rotor currents. ``GetdIdI`` (``_asynchronous_current_ratio``) is not the
  hybrid entry when there is more than one asynchronous machine;
* asynchronous rows: the self, machine and feeder terms of
  ``asynchronous_fault.step_asynchronous_network_state``, with each
  synchronous machine entered as a source (``jdir = -1``) whose current is
  ``Ik``.

Every synchronous machine has its D/Q frame along its prefault internal
voltage. ``Find_dIdV`` perturbs machine ``j``'s voltage along that direction
and projects machine ``k``'s current onto its own, so the machine-frame
entries are ``Hkj*u_j*conj(u_k)`` with ``u`` the unit internal voltage; the
port forms the same products by rotating network-frame currents and
voltages.

The synchronous machines are sources among the network's voltage-specified
sources (``feeder_*`` entries of ``AsynchronousFaultNetwork``), each named by
its ``index``; their listed voltages are ignored. The network may have no
machines of one kind, or only feeders.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite, pi, sqrt

import numpy as np

from .asynchronous_fault import (
    AsynchronousFaultNetwork,
    _clamped_derivative_impedances,
    elplek_fault_time_grid,
    elplek_local_step_limit,
)
from .asynchronous_motor import (
    AsynchronousMotorError,
    asynchronous_machine_prefault_rotor_current,
)
from .synchronous_machine import (
    ELPLEK_MAX_LOCAL_STEP_S,
    RotorCurrentState,
    SynchronousMachineParameters,
    SynchronousMachinePhysicalParameters,
    field_winding_voltage_for_prefault_state,
    initialize_rotor_state,
)


@dataclass(frozen=True, slots=True)
class SynchronousSource:
    """A synchronous machine entered as voltage source ``index`` of the network.

    ``reference_voltage`` is the machine's prefault internal voltage
    (``Vnf``); its angle defines the machine D/Q frame, as in
    ``synchronous_machine.internal_voltage_from_rotor_state``.
    ``prefault_current`` is the machine's prefault current, positive out of
    the machine. A motor without supply, as behind an open breaker, has neither;
    its D axis is then at zero degrees, as in ``InitialRotorCurrents``.
    """

    index: int
    machine: SynchronousMachineParameters
    physical: SynchronousMachinePhysicalParameters
    reference_voltage: complex
    prefault_current: complex

    @property
    def unit(self) -> complex:
        size = abs(self.reference_voltage)
        return self.reference_voltage / size if size else 1 + 0j

    @property
    def field_voltage(self) -> float:
        return field_winding_voltage_for_prefault_state(self.physical, self.reference_voltage)


@dataclass(frozen=True, slots=True)
class MixedMachineFault:
    """Synchronous machines, asynchronous machines and feeders in a fault."""

    network: AsynchronousFaultNetwork
    synchronous: tuple[SynchronousSource, ...]

    def __post_init__(self) -> None:
        indices = [item.index for item in self.synchronous]
        if len(set(indices)) != len(indices):
            raise AsynchronousMotorError("synchronous indices must be distinct")
        for item in self.synchronous:
            if not 0 <= item.index < len(self.network.feeder_voltage):
                raise AsynchronousMotorError("synchronous index outside the voltage sources")
            if abs(self.network.network_angular_frequency - item.physical.angular_frequency) > 1e-3:
                raise AsynchronousMotorError("machines must share the network frequency")


@dataclass(frozen=True, slots=True)
class MixedFaultState:
    """Rotor currents of the synchronous machines and asynchronous states."""

    rotors: tuple[RotorCurrentState, ...]
    asynchronous_states: np.ndarray


@dataclass(frozen=True, slots=True)
class MixedFaultSample:
    """Currents in the network frame at one time.

    ``synchronous_currents`` are positive out of the machines (in the order
    of ``MixedMachineFault.synchronous``), ``asynchronous_currents`` positive
    into the machines and ``feeder_currents`` positive out of every voltage
    source, the synchronous machines' entries included.
    """

    time_s: float
    state: MixedFaultState
    synchronous_internal_voltages: np.ndarray
    synchronous_currents: np.ndarray
    asynchronous_currents: np.ndarray
    feeder_currents: np.ndarray


def _complex_matrix(value: complex) -> np.ndarray:
    return np.array([[value.real, -value.imag], [value.imag, value.real]])


def _real_and_imaginary(values: np.ndarray) -> np.ndarray:
    """Columns for the real and the imaginary part of what each column of ``values`` multiplies."""
    return np.stack([values, 1j * values], axis=-1).reshape(len(values), 2 * values.shape[1])


def _voltage_rows(source: SynchronousSource) -> np.ndarray:
    """2x4 rows giving the internal voltage's D and Q components from rotor currents."""
    d, q = source.physical.d_axis, source.physical.q_axis
    scale = -source.physical.angular_frequency / sqrt(2)
    return scale * np.array(
        [
            [d.main_to_stator_mutual, d.damping_to_stator_mutual, 0.0, 0.0],
            [0.0, 0.0, q.main_to_stator_mutual, q.damping_to_stator_mutual],
        ]
    )


def _internal_voltage(source: SynchronousSource, rotor: np.ndarray) -> complex:
    d_value, q_value = _voltage_rows(source) @ rotor
    return complex(d_value, q_value) * source.unit


def _source_voltages(fault: MixedMachineFault, synchronous_voltages: Sequence[complex]) -> np.ndarray:
    voltages = np.array(fault.network.feeder_voltage, dtype=complex)
    for item, voltage in zip(fault.synchronous, synchronous_voltages, strict=True):
        voltages[item.index] = voltage
    return voltages


def _reactance_changes(source: SynchronousSource) -> tuple[float, float]:
    machine = source.machine
    return (
        machine.d_axis.synchronous_reactance - machine.d_axis.subtransient_reactance,
        machine.d_axis.synchronous_reactance - machine.q_axis.subtransient_reactance,
    )


def _asynchronous_constants(network: AsynchronousFaultNetwork):
    omega = network.network_angular_frequency
    coupling = np.array(
        [2.25 * omega * p.mutual_inductance**2 / p.rotor_inductance for p in network.machines]
    )
    rotor = np.array(
        [
            asynchronous_machine_prefault_rotor_current(p, frequency_hz=omega / (2 * pi)).phasor
            for p in network.machines
        ],
        dtype=complex,
    )
    emf = np.array([1.5 * omega * p.mutual_inductance for p in network.machines])
    prefault = np.array([p.terminal_current for p in network.machines], dtype=complex)
    return coupling, rotor, emf, prefault


def _admittance_at_fixed_machine_voltages(network: AsynchronousFaultNetwork) -> np.ndarray:
    """``GetdIdV`` between the sources: the asynchronous machines keep their voltages.

    ``feeder_admittance`` has the hybrid ``GetdIdIV`` entries instead, for which the
    asynchronous machines keep their currents.
    """
    if not len(network.machines):
        return network.feeder_admittance
    machine_response = np.linalg.solve(network.impedance, network.feeder_transfer)
    feedback = np.eye(len(network.feeder_voltage)) - network.feeder_current_ratio @ machine_response
    return np.linalg.solve(feedback, network.feeder_admittance)


def _asynchronous_current_ratio(network: AsynchronousFaultNetwork) -> np.ndarray:
    """``GetdIdI`` of the sources' currents to the asynchronous machines' currents.

    Elplek changes the voltage of one asynchronous machine and divides the change
    of a source's current by the change of that machine's own current. The other
    asynchronous machines keep their voltages meanwhile, not their currents, so
    with more than one machine this is not ``feeder_current_ratio``, the hybrid
    ``GetdIdIV``.
    """
    if not len(network.machines):
        return network.feeder_current_ratio
    admittance = np.linalg.inv(
        network.impedance - network.feeder_transfer @ network.feeder_current_ratio
    )
    return network.feeder_current_ratio @ admittance / np.diag(admittance)


def _steady_asynchronous_currents(
    network: AsynchronousFaultNetwork, source_currents: np.ndarray
) -> np.ndarray:
    """Steady-state fault currents with the machines as their prefault impedances (`Zapp`).

    In ``network.impedance`` each machine is `Zint = Z1 + Z3` of `ASMotmat`, at the frequency
    of the network, which is exchanged for that impedance here. ``internal_impedance``
    (`AP.Zint`) is another one, at the speed of the rotor.

    ``source_currents`` are the sources' currents without asynchronous currents. A machine
    without current before the fault, as behind an open breaker, has no such impedance. No
    source reaches it, so that its current stays zero with any; Elplek leaves it out of the
    equations (``IsFaultFeltHere``).
    """
    load = np.array(
        [
            p.terminal_voltage / p.terminal_current
            - complex(p.stator_resistance, p.angular_frequency * p.stator_inductance)
            if p.terminal_current
            else 0
            for p in network.machines
        ]
    )
    return np.linalg.solve(
        network.impedance
        - network.feeder_transfer @ network.feeder_current_ratio
        + np.diag(load),
        network.feeder_transfer @ source_currents,
    )


def mixed_fault_initial_state(fault: MixedMachineFault) -> MixedFaultState:
    """Initial synchronous voltage changes and asynchronous currents.

    The synchronous rows are Elplek's ``ConstrVoltEq``, including the
    machine-to-machine ``dIdV`` and the asynchronous ``dIdI`` terms:
    ``dVd = -(Xd - Xd'')*Im(I - Ild)`` and ``dVq = (Xd - Xq'')*Re(I - Ild)`` in
    each machine's frame. In the faulted currents ``I``, and in the sources'
    currents of the asynchronous rows, Elplek multiplies the voltage changes by
    ``GetdIdV``, the asynchronous machines at constant voltage, but adds the
    changes of their currents as well. The entries that belong together,
    ``GetdIdIV``, are commented out beside it in ``ConstrVoltEq`` and
    ``ConstrCurrEq``; the steps after the first instant use them. This mixture
    is kept, because Elplek's values show it. In the synchronous rows the
    asynchronous currents count by their change from the steady-state fault, times
    ``GetdIdI`` (``_asynchronous_current_ratio``). The asynchronous rows extend
    ``asynchronous_network_initial_currents`` with the synchronous machines as
    sources, ``(Z - j*Xk)*x - Zav*Iv = -j*(Xk*Io + 1.5*omega*Msr*J)``. All are
    solved together. The asynchronous rows were checked against Elplek's exports,
    and the solution also satisfies ``ConstrCurrEq`` written term by term
    (``tests/test_sld_beispiel.py``).
    """
    network = fault.network
    n = len(network.machines)
    m = len(network.feeder_voltage)
    k = len(fault.synchronous)
    coupling, rotor, emf, prefault = _asynchronous_constants(network)
    fixed_voltages = _source_voltages(fault, [item.reference_voltage for item in fault.synchronous])

    # Unknowns (real): dVd, dVq of every synchronous machine (its own frame), then x (re, im).
    size = 2 * k + 2 * n
    # Voltage-source currents Iv = Iv_fixed + rows @ unknowns.
    iv_fixed = network.feeder_admittance @ fixed_voltages
    # not the admittance of the line above: see the docstring
    voltage_admittance = _admittance_at_fixed_machine_voltages(network)
    iv_rows = np.zeros((m, 2, size))
    for v in range(m):
        for s, item in enumerate(fault.synchronous):
            iv_rows[v, :, 2 * s : 2 * s + 2] = _complex_matrix(
                voltage_admittance[v, item.index] * item.unit
            )
        for j in range(n):
            iv_rows[v, :, 2 * k + 2 * j : 2 * k + 2 * j + 2] = _complex_matrix(
                network.feeder_current_ratio[v, j]
            )

    # The synchronous rows start from the steady-state fault and use GetdIdI.
    ratio = _asynchronous_current_ratio(network)
    iv_steady = iv_fixed
    if n and k:
        steady = _steady_asynchronous_currents(network, iv_fixed)
        iv_steady = iv_fixed + (network.feeder_current_ratio - ratio) @ steady

    matrix = np.zeros((size, size))
    rhs = np.zeros(size)
    for s, item in enumerate(fault.synchronous):
        d_reactance, q_reactance = _reactance_changes(item)
        if d_reactance <= 0 or q_reactance <= 0:
            raise AsynchronousMotorError("Initial state requires positive Xd-Xd'' and Xd-Xq''")
        to_machine = _complex_matrix(item.unit.conjugate())
        current_rows = iv_rows[item.index].copy()
        for j in range(n):
            current_rows[:, 2 * k + 2 * j : 2 * k + 2 * j + 2] = _complex_matrix(
                ratio[item.index, j]
            )
        rows = to_machine @ current_rows
        fixed = (iv_steady[item.index] - item.prefault_current) * item.unit.conjugate()
        # dVd + dX*Im(I - Ild) = 0 ; dVq - dXq*Re(I - Ild) = 0
        matrix[2 * s] = d_reactance * rows[1]
        matrix[2 * s, 2 * s] += 1.0
        rhs[2 * s] = -d_reactance * fixed.imag
        matrix[2 * s + 1] = -q_reactance * rows[0]
        matrix[2 * s + 1, 2 * s + 1] += 1.0
        rhs[2 * s + 1] = q_reactance * fixed.real

    for a in range(n):
        row = slice(2 * k + 2 * a, 2 * k + 2 * a + 2)
        matrix[row, 2 * k + 2 * a : 2 * k + 2 * a + 2] += _complex_matrix(-1j * coupling[a])
        for j in range(n):
            matrix[row, 2 * k + 2 * j : 2 * k + 2 * j + 2] += _complex_matrix(
                network.impedance[a, j]
            )
        source_term = -1j * (coupling[a] * prefault[a] + emf[a] * rotor[a])
        for v in range(m):
            matrix[row] -= _complex_matrix(network.feeder_transfer[a, v]) @ iv_rows[v]
            source_term += network.feeder_transfer[a, v] * iv_fixed[v]
        rhs[row] = (source_term.real, source_term.imag)

    solution = np.linalg.solve(matrix, rhs)
    rotors = tuple(
        initialize_rotor_state(
            item.machine,
            item.physical,
            item.reference_voltage,
            d_axis_voltage_change_v=float(solution[2 * s]),
            q_axis_voltage_change_v=float(solution[2 * s + 1]),
        ).rotor_state
        for s, item in enumerate(fault.synchronous)
    )
    states = solution[2 * k :: 2] + 1j * solution[2 * k + 1 :: 2]
    return MixedFaultState(rotors, states.astype(complex))


def _sample(fault: MixedMachineFault, time_s: float, state: MixedFaultState) -> MixedFaultSample:
    network = fault.network
    offsets = np.array(
        [p.rotor_angular_speed - network.network_angular_frequency for p in network.machines]
    )
    machine_currents = np.asarray(state.asynchronous_states, dtype=complex) * np.exp(
        1j * offsets * time_s
    )
    voltages = np.array(
        [
            _internal_voltage(item, rotor.as_array())
            for item, rotor in zip(fault.synchronous, state.rotors, strict=True)
        ],
        dtype=complex,
    )
    sources = network.feeder_admittance @ _source_voltages(fault, voltages) + (
        network.feeder_current_ratio @ machine_currents
    )
    return MixedFaultSample(
        time_s=time_s,
        state=state,
        synchronous_internal_voltages=voltages,
        synchronous_currents=np.array([sources[item.index] for item in fault.synchronous]),
        asynchronous_currents=machine_currents,
        feeder_currents=sources,
    )


def _rotor_matrices(source: SynchronousSource) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    d, q = source.physical.d_axis, source.physical.q_axis
    inductance = np.array(
        [
            [d.main_inductance, d.mutual_inductance, 0.0, 0.0],
            [d.mutual_inductance, d.damping_inductance, 0.0, 0.0],
            [0.0, 0.0, q.main_inductance, q.mutual_inductance],
            [0.0, 0.0, q.mutual_inductance, q.damping_inductance],
        ]
    )
    resistance = np.diag(
        [d.main_resistance, d.damping_resistance, q.main_resistance, q.damping_resistance]
    )
    mutual = np.array(
        [
            d.main_to_stator_mutual,
            d.damping_to_stator_mutual,
            q.main_to_stator_mutual,
            q.damping_to_stator_mutual,
        ]
    )
    return inductance, resistance, mutual


def _flux_rows(mutual: np.ndarray, real_part, imag_part):
    """``G(I)`` for ``I`` given by its real and imaginary parts (scalars or rows)."""
    flux = 1.5 * sqrt(2)
    return flux * np.array(
        [-mutual[0] * imag_part, -mutual[1] * imag_part, mutual[2] * real_part, mutual[3] * real_part]
    )


def step_mixed_fault_state(
    fault: MixedMachineFault,
    state: MixedFaultState,
    time: float,
    dt: float,
) -> MixedFaultState:
    """Advance the coupled synchronous/asynchronous system by one step."""
    if not isfinite(dt) or dt <= 0:
        raise AsynchronousMotorError("dt must be finite and positive")
    network = fault.network
    omega = network.network_angular_frequency
    n = len(network.machines)
    m = len(network.feeder_voltage)
    k = len(fault.synchronous)
    offsets = np.array([p.rotor_angular_speed - omega for p in network.machines])
    old_rotation = np.exp(-1j * offsets * time)
    new_rotation = np.exp(-1j * offsets * (time + dt))
    machine_terms = _clamped_derivative_impedances(network.impedance) / omega
    source_terms = _clamped_derivative_impedances(network.feeder_transfer) / omega
    lr = np.array([p.rotor_inductance for p in network.machines])
    rr = np.array([p.rotor_resistance for p in network.machines])
    msr = np.array([p.mutual_inductance for p in network.machines])
    denominator = lr + rr * dt * 0.5
    coupling = 2.25 * msr**2 / denominator if n else lr
    decay = (lr - rr * dt * 0.5) / denominator if n else lr

    # Voltage-source currents at the new time, linear in
    # u = [i_1 (4), ..., i_k (4), J (re, im) ...]:
    # Iv = Hvv*V_fixed + sum_s Hvs*Vs(is) + Hva*J/new_rotation.
    # A complex row holds the two real ones of a real and an imaginary part.
    size = 4 * k + 2 * n
    iv_fixed = network.feeder_admittance @ _source_voltages(fault, [0j] * k)
    iv_rows = np.zeros((m, size), dtype=complex)
    for s, item in enumerate(fault.synchronous):
        d_row, q_row = _voltage_rows(item)
        iv_rows[:, 4 * s : 4 * s + 4] = np.outer(
            network.feeder_admittance[:, item.index] * item.unit, d_row + 1j * q_row
        )
    iv_rows[:, 4 * k :] = _real_and_imaginary(network.feeder_current_ratio / new_rotation)

    old_sources = _sample(fault, time, state).feeder_currents
    # The synchronous rows count the asynchronous currents by GetdIdI.
    ratio = _asynchronous_current_ratio(network)
    old_machine_currents = np.asarray(state.asynchronous_states) / old_rotation
    old_for_synchronous = old_sources + (
        (ratio - network.feeder_current_ratio) @ old_machine_currents
    )
    matrix = np.zeros((size, size))
    rhs = np.zeros(size)
    synchronous_columns = _real_and_imaginary(ratio / new_rotation)

    for s, item in enumerate(fault.synchronous):
        inductance, resistance, mutual = _rotor_matrices(item)
        rows = slice(4 * s, 4 * s + 4)
        to_machine = item.unit.conjugate()
        current_row = iv_rows[item.index].copy()
        current_row[4 * k :] = synchronous_columns[item.index]
        current_row *= to_machine
        fixed = iv_fixed[item.index] * to_machine
        old = old_for_synchronous[item.index] * to_machine
        matrix[rows] = _flux_rows(mutual, current_row.real, current_row.imag)
        matrix[rows, rows] += inductance + resistance * dt / 2
        rhs[rows] = (
            (inductance - resistance * dt / 2) @ state.rotors[s].as_array()
            + _flux_rows(mutual, old.real, old.imag)
            - _flux_rows(mutual, fixed.real, fixed.imag)
        )
        rhs[4 * s] += item.field_voltage * dt

    if n:
        old_states = np.asarray(state.asynchronous_states)
        coefficients = machine_terms * np.divide.outer(new_rotation, new_rotation)
        coefficients = coefficients - 1j * np.diag(coupling)
        sources_now = source_terms * new_rotation[:, None]
        rows = -sources_now @ iv_rows
        rows[:, 4 * k :] += _real_and_imaginary(coefficients)
        matrix[4 * k :: 2], matrix[4 * k + 1 :: 2] = rows.real, rows.imag
        old_values = (
            -1j * coupling * old_states
            + decay * old_rotation * (machine_terms @ (old_states / old_rotation))
            + sources_now @ iv_fixed
            - decay * old_rotation * (source_terms @ old_sources)
        )
        rhs[4 * k :: 2], rhs[4 * k + 1 :: 2] = old_values.real, old_values.imag

    solution = np.linalg.solve(matrix, rhs)
    rotors = tuple(
        RotorCurrentState(*map(float, solution[4 * s : 4 * s + 4])) for s in range(k)
    )
    states = solution[4 * k :: 2] + 1j * solution[4 * k + 1 :: 2]
    return MixedFaultState(rotors, states.astype(complex))


_LONGEST_FAULT_S = 3600.0  # nothing changes any more long before, and each step takes time


def _step_limit(fault: MixedMachineFault) -> float:
    """``TraFDQPVolt``'s longest local time step."""
    machines = fault.network.machines
    if not machines:
        return ELPLEK_MAX_LOCAL_STEP_S
    return elplek_local_step_limit(max(p.slip for p in machines))


def _advance(
    fault: MixedMachineFault, state: MixedFaultState, start: float, dt: float, limit: float
) -> tuple[MixedFaultState, float]:
    """The state ``dt`` after ``start`` and its time, in equal steps up to ``limit``."""
    if dt <= 0:
        raise AsynchronousMotorError("times must increase")
    substeps = int(dt / limit) + 1 if dt > limit else 1
    local_dt = dt / substeps
    for _ in range(substeps):
        state = step_mixed_fault_state(fault, state, start, local_dt)
        start += local_dt
    return state, start


def simulate_mixed_machine_fault(
    fault: MixedMachineFault,
    times: Sequence[float],
    *,
    initial_state: MixedFaultState | None = None,
) -> list[MixedFaultSample]:
    """Return the coupled currents at each time in ``times``.

    Intervals longer than ``TraFDQPVolt``'s local step limit are split into
    equal local steps. With asynchronous machines the limit comes from their
    largest slip; without them it is ``maxalldt = 0.1`` s.

    The steps are those of ``times``, so that a long first interval misses the fast start
    of the fault. `mixed_machine_fault_at` steps through Elplek's own times instead.
    """
    if not times or times[0] != 0:
        raise AsynchronousMotorError("times must start at zero")
    state = mixed_fault_initial_state(fault) if initial_state is None else initial_state
    limit = _step_limit(fault)
    samples = [_sample(fault, 0.0, state)]
    elapsed = 0.0
    for previous, current in zip(times, times[1:]):
        # the interval as given; `elapsed` differs from it by rounding
        state, elapsed = _advance(fault, state, elapsed, current - previous, limit)
        samples.append(_sample(fault, elapsed, state))
    return samples


def mixed_machine_fault_at(
    fault: MixedMachineFault, times: Sequence[float]
) -> list[MixedFaultSample]:
    """Return the coupled currents at each time in ``times``, in Elplek's steps.

    Elplek calculates at its own times (`elplek_fault_time_grid`), whose first steps are of
    1 ms, whatever time is shown. So does this. A time between two of them is reached from
    the one before it, and its values do not depend on the other times asked for.
    """
    if not times or times[0] != 0:
        raise AsynchronousMotorError("times must start at zero")
    if not all(isfinite(time) for time in times):
        raise AsynchronousMotorError("times must be finite")
    if any(after <= before for before, after in zip(times, times[1:])):
        raise AsynchronousMotorError("times must increase")
    if times[-1] > _LONGEST_FAULT_S:
        raise AsynchronousMotorError(f"times above {_LONGEST_FAULT_S:g} s are not calculated")
    count = 1
    while elplek_fault_time_grid(count)[-1] < times[-1]:
        count += 1
    grid = elplek_fault_time_grid(count)
    limit = _step_limit(fault)
    state, elapsed, reached = mixed_fault_initial_state(fault), 0.0, 0
    samples = []
    for time in times:
        while reached + 1 < len(grid) and grid[reached + 1] <= time:
            interval = grid[reached + 1] - grid[reached]
            state, elapsed = _advance(fault, state, elapsed, interval, limit)
            reached += 1
        shown = state
        if time > grid[reached]:
            shown, _ = _advance(fault, state, elapsed, time - grid[reached], limit)
        samples.append(_sample(fault, time, shown))
    return samples
