"""Dynamic fault of one synchronous machine coupled to asynchronous machines.

This ports the coupled part of Elplek's ``Shortcir.pas`` time-domain fault
for one synchronous machine and any number of asynchronous machines and
feeders. The synchronous machine keeps the four rotor windings of
``synchronous_machine``; the asynchronous machines keep the rotor-frame state
of ``asynchronous_fault``. Elplek solves both in one linear system per step
(``TGenMot.RotorDQEquations``):

* synchronous rows: ``(L + R*dt/2)*i1 + G(Is1) = (L - R*dt/2)*i0 + G(Is0) + Ef*dt``
  with ``G(I) = 1.5*sqrt(2)*(-Mf*Im I, -Md*Im I, Mq*Re I, Mp*Re I)``, ``I`` in
  the machine frame, and the machine current
  ``Is = Hss*V(i) + Hsf*Vf + Hsa*Ia`` from the hybrid ``dI/dIV`` entries
  (``GetdIdIVp`` and ``GetdIdI``), ``V(i)`` the internal voltage of the rotor
  currents;
* asynchronous rows: the self, machine and feeder terms of
  ``asynchronous_fault.step_asynchronous_network_state``, with the
  synchronous machine entered as a source (``jdir = -1``) whose current is
  ``Is``.

The synchronous machine is the source with index ``synchronous_index`` among
the network's voltage-specified sources (``feeder_*`` entries of
``AsynchronousFaultNetwork``); its listed voltage is ignored.

Only one synchronous machine is supported, as in ``synchronous_machine``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite, pi, sqrt

import numpy as np

from .asynchronous_fault import (
    AsynchronousFaultNetwork,
    _clamped_derivative_impedance,
    elplek_local_step_limit,
)
from .asynchronous_motor import (
    AsynchronousMotorError,
    asynchronous_machine_prefault_rotor_current,
)
from .synchronous_machine import (
    RotorCurrentState,
    SynchronousMachineParameters,
    SynchronousMachinePhysicalParameters,
    field_winding_voltage_for_prefault_state,
    initialize_rotor_state,
)


@dataclass(frozen=True, slots=True)
class MixedMachineFault:
    """One synchronous machine, asynchronous machines and feeders in a fault.

    ``reference_voltage`` is the synchronous machine's prefault internal
    voltage (``Vnf``); its angle defines the machine D/Q frame, as in
    ``synchronous_machine.internal_voltage_from_rotor_state``.
    ``prefault_current`` is the machine's prefault current, positive out of
    the machine.
    """

    network: AsynchronousFaultNetwork
    synchronous_index: int
    machine: SynchronousMachineParameters
    physical: SynchronousMachinePhysicalParameters
    reference_voltage: complex
    prefault_current: complex

    def __post_init__(self) -> None:
        if not 0 <= self.synchronous_index < len(self.network.feeder_voltage):
            raise AsynchronousMotorError("synchronous_index outside the voltage sources")
        if abs(self.reference_voltage) == 0:
            raise AsynchronousMotorError("reference_voltage must be nonzero")
        if abs(self.network.network_angular_frequency - self.physical.angular_frequency) > 1e-3:
            raise AsynchronousMotorError("machines must share the network frequency")

    @property
    def unit(self) -> complex:
        return self.reference_voltage / abs(self.reference_voltage)

    @property
    def field_voltage(self) -> float:
        return field_winding_voltage_for_prefault_state(self.physical, self.reference_voltage)


@dataclass(frozen=True, slots=True)
class MixedFaultState:
    """Rotor currents of the synchronous machine and asynchronous states."""

    rotor: RotorCurrentState
    asynchronous_states: np.ndarray


@dataclass(frozen=True, slots=True)
class MixedFaultSample:
    """Currents in the network frame at one time.

    ``synchronous_current`` is positive out of the machine,
    ``asynchronous_currents`` positive into the machines and
    ``feeder_currents`` positive out of the feeders (the synchronous machine's
    entry included).
    """

    time_s: float
    state: MixedFaultState
    synchronous_internal_voltage: complex
    synchronous_current: complex
    asynchronous_currents: np.ndarray
    feeder_currents: np.ndarray


def _voltage_rows(fault: MixedMachineFault) -> tuple[np.ndarray, np.ndarray]:
    """Rows giving the internal voltage's D and Q components from rotor currents."""
    d, q = fault.physical.d_axis, fault.physical.q_axis
    scale = -fault.physical.angular_frequency / sqrt(2)
    return (
        scale * np.array([d.main_to_stator_mutual, d.damping_to_stator_mutual, 0.0, 0.0]),
        scale * np.array([0.0, 0.0, q.main_to_stator_mutual, q.damping_to_stator_mutual]),
    )


def _internal_voltage(fault: MixedMachineFault, rotor: np.ndarray) -> complex:
    d_row, q_row = _voltage_rows(fault)
    return complex(d_row @ rotor, q_row @ rotor) * fault.unit


def _source_voltages(fault: MixedMachineFault, synchronous_voltage: complex) -> np.ndarray:
    voltages = np.array(fault.network.feeder_voltage, dtype=complex)
    voltages[fault.synchronous_index] = synchronous_voltage
    return voltages


def _complex_matrix(value: complex) -> np.ndarray:
    return np.array([[value.real, -value.imag], [value.imag, value.real]])


def mixed_fault_initial_state(fault: MixedMachineFault) -> MixedFaultState:
    """Initial synchronous voltage change and asynchronous currents.

    The synchronous rows are Elplek's ``ConstrVoltEq`` with the asynchronous
    terms (``dIdI``): ``dVd = -(Xd - Xd'')*Im(I - Ild)`` and
    ``dVq = (Xd - Xq'')*Re(I - Ild)`` in the machine frame, with the faulted
    current ``I`` from the hybrid entries. The asynchronous rows extend
    ``asynchronous_network_initial_currents`` with the synchronous machine as
    a source, ``(Z - j*Xk)*x - Zav*Iv = -j*(Xk*Io + 1.5*omega*Msr*J)``. Both
    are solved together. Like the asynchronous initial currents, this
    combination was checked against Elplek's exports rather than derived term
    by term from ``ConstrCurrEq``.
    """
    network = fault.network
    omega = network.network_angular_frequency
    n = len(network.machines)
    s = fault.synchronous_index
    unit = fault.unit
    d_reactance = (
        fault.machine.d_axis.synchronous_reactance - fault.machine.d_axis.subtransient_reactance
    )
    q_reactance = (
        fault.machine.d_axis.synchronous_reactance - fault.machine.q_axis.subtransient_reactance
    )
    coupling = np.array(
        [2.25 * omega * p.mutual_inductance**2 / p.rotor_inductance for p in network.machines]
    )
    rotor = np.array(
        [
            asynchronous_machine_prefault_rotor_current(p, frequency_hz=omega / (2 * pi)).phasor
            for p in network.machines
        ]
    )
    emf = np.array([1.5 * omega * p.mutual_inductance for p in network.machines])
    prefault = np.array([p.terminal_current for p in network.machines])
    fixed_voltages = _source_voltages(fault, fault.reference_voltage)

    # Unknowns (real): dVd, dVq (machine frame), then x_k (re, im).
    size = 2 + 2 * n
    matrix = np.zeros((size, size))
    rhs = np.zeros(size)
    # Synchronous current, linear in the unknowns: Is = Is_fixed + Is_dv*dV + Hsa*x.
    hss = network.feeder_admittance[s, s]
    is_fixed = network.feeder_admittance[s] @ fixed_voltages
    is_rows = np.zeros((2, size))
    is_rows[:, :2] = _complex_matrix(hss * unit)  # dV = (dVd + j dVq)*unit
    for k in range(n):
        is_rows[:, 2 + 2 * k : 4 + 2 * k] = _complex_matrix(network.feeder_current_ratio[s, k])
    to_machine = _complex_matrix(unit.conjugate())
    is_machine_rows = to_machine @ is_rows
    is_machine_fixed = (is_fixed - fault.prefault_current) * unit.conjugate()
    # dVd + dX*Im(I - Ild) = 0 ; dVq - dXq*Re(I - Ild) = 0
    matrix[0] = d_reactance * is_machine_rows[1]
    matrix[0, 0] += 1.0
    rhs[0] = -d_reactance * is_machine_fixed.imag
    matrix[1] = -q_reactance * is_machine_rows[0]
    matrix[1, 1] += 1.0
    rhs[1] = q_reactance * is_machine_fixed.real

    # Voltage-source currents Iv = Hvv*V + Hva*x, linear in the unknowns.
    m = len(network.feeder_voltage)
    iv_fixed = network.feeder_admittance @ fixed_voltages
    for k in range(n):
        row = slice(2 + 2 * k, 4 + 2 * k)
        for j in range(n):
            value = network.impedance[k, j] - (1j * coupling[k] if j == k else 0)
            for v in range(m):
                value -= network.feeder_transfer[k, v] * network.feeder_current_ratio[v, j]
            matrix[row, 2 + 2 * j : 4 + 2 * j] = _complex_matrix(value)
        dv_term = sum(
            network.feeder_transfer[k, v] * network.feeder_admittance[v, s] for v in range(m)
        )
        matrix[row, :2] = -_complex_matrix(dv_term * unit)
        source_term = network.feeder_transfer[k] @ iv_fixed - 1j * (
            coupling[k] * prefault[k] + emf[k] * rotor[k]
        )
        rhs[row] = (source_term.real, source_term.imag)
    solution = np.linalg.solve(matrix, rhs)
    initial = initialize_rotor_state(
        fault.machine,
        fault.physical,
        fault.reference_voltage,
        d_axis_voltage_change_v=float(solution[0]),
        q_axis_voltage_change_v=float(solution[1]),
    )
    states = solution[2::2] + 1j * solution[3::2]
    return MixedFaultState(initial.rotor_state, states.astype(complex))


def _sample(fault: MixedMachineFault, time_s: float, state: MixedFaultState) -> MixedFaultSample:
    network = fault.network
    offsets = np.array(
        [p.rotor_angular_speed - network.network_angular_frequency for p in network.machines]
    )
    machine_currents = state.asynchronous_states * np.exp(1j * offsets * time_s)
    voltage = _internal_voltage(fault, state.rotor.as_array())
    sources = network.feeder_admittance @ _source_voltages(fault, voltage) + (
        network.feeder_current_ratio @ machine_currents
    )
    return MixedFaultSample(
        time_s=time_s,
        state=state,
        synchronous_internal_voltage=voltage,
        synchronous_current=complex(sources[fault.synchronous_index]),
        asynchronous_currents=machine_currents,
        feeder_currents=sources,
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
    s = fault.synchronous_index
    unit = fault.unit
    physical = fault.physical
    d, q = physical.d_axis, physical.q_axis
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
    flux = 1.5 * sqrt(2)
    d_row, q_row = _voltage_rows(fault)
    offsets = np.array([p.rotor_angular_speed - omega for p in network.machines])
    old_rotation = np.exp(-1j * offsets * time)
    new_rotation = np.exp(-1j * offsets * (time + dt))
    clamp = np.vectorize(_clamped_derivative_impedance, otypes=[complex])
    machine_terms = clamp(network.impedance) / omega
    source_terms = clamp(network.feeder_transfer) / omega
    lr = np.array([p.rotor_inductance for p in network.machines])
    rr = np.array([p.rotor_resistance for p in network.machines])
    msr = np.array([p.mutual_inductance for p in network.machines])
    denominator = lr + rr * dt * 0.5
    k = 2.25 * msr**2 / denominator
    decay = (lr - rr * dt * 0.5) / denominator

    # Voltage-source currents at the new time, linear in u = [i (4), J (re, im) ...]:
    # Iv = Hvv*V_fixed + Hvs*V(i) + Hva*J/new_rotation.
    size = 4 + 2 * n
    fixed_voltages = _source_voltages(fault, 0j)
    iv_fixed = network.feeder_admittance @ fixed_voltages
    iv_rows = []
    for v in range(m):
        rows = np.zeros((2, size))
        rows[:, :4] = _complex_matrix(network.feeder_admittance[v, s] * unit) @ np.vstack(
            [d_row, q_row]
        )
        for j in range(n):
            rows[:, 4 + 2 * j : 6 + 2 * j] = _complex_matrix(
                network.feeder_current_ratio[v, j] / new_rotation[j]
            )
        iv_rows.append(rows)

    previous = state.rotor.as_array()
    old = _sample(fault, time, state)
    old_sources = old.feeder_currents
    matrix = np.zeros((size, size))
    rhs = np.zeros(size)

    # Synchronous rows.
    sync_rows = _complex_matrix(unit.conjugate()) @ iv_rows[s]
    sync_fixed = iv_fixed[s] * unit.conjugate()
    g_rows = flux * np.vstack(
        [
            -mutual[0] * sync_rows[1],
            -mutual[1] * sync_rows[1],
            mutual[2] * sync_rows[0],
            mutual[3] * sync_rows[0],
        ]
    )
    g_fixed = flux * np.array(
        [-mutual[0] * sync_fixed.imag, -mutual[1] * sync_fixed.imag,
         mutual[2] * sync_fixed.real, mutual[3] * sync_fixed.real]
    )
    old_sync = old_sources[s] * unit.conjugate()
    g_old = flux * np.array(
        [-mutual[0] * old_sync.imag, -mutual[1] * old_sync.imag,
         mutual[2] * old_sync.real, mutual[3] * old_sync.real]
    )
    matrix[:4] = g_rows
    matrix[:4, :4] += inductance + resistance * dt / 2
    rhs[:4] = (inductance - resistance * dt / 2) @ previous + g_old - g_fixed
    rhs[0] += fault.field_voltage * dt

    # Asynchronous rows.
    for a in range(n):
        row = slice(4 + 2 * a, 6 + 2 * a)
        for j in range(n):
            coefficient = machine_terms[a, j] * new_rotation[a] / new_rotation[j]
            if j == a:
                coefficient -= 1j * k[a]
            matrix[row, 4 + 2 * j : 6 + 2 * j] += _complex_matrix(coefficient)
        old_value = -1j * k[a] * state.asynchronous_states[a]
        for j in range(n):
            old_value += decay[a] * machine_terms[a, j] * old_rotation[a] / old_rotation[j] * (
                state.asynchronous_states[j]
            )
        for v in range(m):
            term = source_terms[a, v]
            matrix[row] -= _complex_matrix(term * new_rotation[a]) @ iv_rows[v]
            fixed = term * new_rotation[a] * iv_fixed[v]
            old_value += fixed - decay[a] * term * old_rotation[a] * old_sources[v]
        rhs[row] = (old_value.real, old_value.imag)

    solution = np.linalg.solve(matrix, rhs)
    states = solution[4::2] + 1j * solution[5::2]
    return MixedFaultState(RotorCurrentState(*map(float, solution[:4])), states.astype(complex))


def simulate_mixed_machine_fault(
    fault: MixedMachineFault,
    times: Sequence[float],
    *,
    initial_state: MixedFaultState | None = None,
) -> list[MixedFaultSample]:
    """Return the coupled currents at each time in ``times``.

    Intervals longer than the asynchronous machines' ``TraFDQPVolt`` limit are
    split into equal local steps.
    """
    if not times or times[0] != 0:
        raise AsynchronousMotorError("times must start at zero")
    state = mixed_fault_initial_state(fault) if initial_state is None else initial_state
    limit = elplek_local_step_limit(max(p.slip for p in fault.network.machines))
    samples = [_sample(fault, 0.0, state)]
    elapsed = 0.0
    for previous, current in zip(times, times[1:]):
        dt = current - previous
        if dt <= 0:
            raise AsynchronousMotorError("times must increase")
        substeps = int(dt / limit) + 1 if dt > limit else 1
        local_dt = dt / substeps
        for _ in range(substeps):
            state = step_mixed_fault_state(fault, state, elapsed, local_dt)
            elapsed += local_dt
        samples.append(_sample(fault, elapsed, state))
    return samples
