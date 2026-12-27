"""Dynamic short-circuit contribution of one decoupled Elplek induction machine.

This ports the parts of Elplek's ``Shortcir.pas`` asynchronous-machine path
that remain when a fault decouples the machine from every synchronous machine
and feeder, i.e. when the machine's ``dV/dI`` entries with respect to those
sources are zero. A bolted fault between the sources and the machine is such
a case. Under that condition:

* ``TGenMot.ConstrCurrEq`` reduces to one complex equation for the initial
  machine current (the ``dImotors_dIsources``, feeder and synchronous-machine
  terms vanish);
* ``TGenMot.RotorDQEquations`` keeps only the machine's self term; and
* ``TGenMot.VoltAtTt`` rotates the machine state by ``exp(j*(omegam-omega)*t)``
  and injects it as the machine current.

It also ports the machine-to-machine and feeder terms for several machines
coupled to each other and to feeders (``AsynchronousFaultNetwork``), with
``FeederCoupledAsynchronousMachine`` as the one-machine, one-feeder case.
``make_nodal_asynchronous_network`` derives the coupling entries from a faulted
nodal network. D-Y transformer phase shifts are handled by referring
quantities through the transformer as a rotation (validated for one machine
and one feeder). Couplings to synchronous machines are not ported.
Currents are phasors in amperes, positive into the machine, matching Elplek's
current-transformer exports for a CT oriented towards the machine.
"""

from __future__ import annotations

import warnings
from cmath import exp
from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite, pi

import numpy as np

from .asynchronous_motor import (
    AsynchronousMachineDynamicParameters,
    AsynchronousMotorEquivalent,
    AsynchronousMotorError,
    asynchronous_machine_prefault_rotor_current,
)

# TraFDQPVolt bounds on the local time step used with asynchronous machines.
_MIN_ALL_DT = 0.01
_MAX_ALL_DT = 0.1

# GetAndSaveTime constants: dtg and tmultg.
_ELPLEK_FIRST_STEP = 0.001
_ELPLEK_STEP_MULTIPLIER = 1.375


def elplek_fault_time_grid(count: int = 28) -> list[float]:
    """Return Elplek's ``GetAndSaveTime`` sample times in seconds."""
    if count < 1:
        raise ValueError("count must be positive")
    times = [0.0, 1, 2, 5, 7, 10]
    times = [0.0] + [_ELPLEK_FIRST_STEP * value for value in times[1:]]
    while len(times) < count:
        previous = times[-1]
        if previous < 14:
            times.append(previous * _ELPLEK_STEP_MULTIPLIER)
        else:
            times.append(previous * (1 + 0.5 * (_ELPLEK_STEP_MULTIPLIER - 1)))
    return times[:count]


@dataclass(frozen=True, slots=True)
class DecoupledAsynchronousMachine:
    """Inputs of the decoupled dynamic model.

    ``derivative_impedance`` is ``-dV/dI`` of the machine with respect to its own
    current in Elplek's ``Derivates`` network, where the machine is a voltage
    source behind ``Z1 + Z3``. For a bolted fault at the machine terminals it is
    ``Rs + j*(X1 + X3)``; an impedance between the terminals and the fault adds
    to it.
    """

    parameters: AsynchronousMachineDynamicParameters
    derivative_impedance: complex
    network_angular_frequency: float


def make_decoupled_asynchronous_machine(
    equivalent: AsynchronousMotorEquivalent,
    parameters: AsynchronousMachineDynamicParameters,
    *,
    frequency_hz: float,
    external_fault_impedance: complex = 0j,
) -> DecoupledAsynchronousMachine:
    """Build the decoupled model, using ``ASMotmat``'s ``Zint = Z1 + Z3``."""
    if not isfinite(frequency_hz) or frequency_hz <= 0:
        raise AsynchronousMotorError("frequency_hz must be positive and finite")
    internal = complex(
        equivalent.stator_resistance,
        equivalent.stator_reactance + equivalent.magnetizing_reactance,
    )
    return DecoupledAsynchronousMachine(
        parameters=parameters,
        derivative_impedance=internal + external_fault_impedance,
        network_angular_frequency=2 * pi * frequency_hz,
    )


class MachineCouplingWarning(UserWarning):
    """A ``dV/dI`` entry is outside what the equations are meant for.

    Elplek shows "negative resistance !?" or "capacitive impedance !?" and goes
    on, so the port does too. The first instant does not use these entries; the
    later decay does.
    """


def _clamped_derivative_impedances(impedances: np.ndarray) -> np.ndarray:
    """Apply RotorDQEquations' ``dVdICrit`` thresholds to each entry.

    ``impedances`` are ``-dV/dI``. The source zeroes a component whose magnitude
    is below the threshold. It also zeroes a negative resistance and keeps a
    capacitive reactance, and tells the user (``NegRes``, ``capacit``).
    """
    impedances = np.asarray(impedances, dtype=complex)
    resistances, reactances = impedances.real, impedances.imag
    magnitudes = np.abs(impedances)
    critical = np.where(magnitudes < 0.1, 0.0011, 0.011 * magnitudes)
    if (resistances < -critical).any():
        warnings.warn(
            "Negative resistance in the machine dV/dI, taken as zero",
            MachineCouplingWarning,
        )
    if (reactances < -critical).any():
        warnings.warn("Capacitive machine dV/dI", MachineCouplingWarning)
    return (
        np.where(resistances > critical, resistances, 0.0)
        + 1j * np.where(np.abs(reactances) > critical, reactances, 0.0)
    )


def _clamped_derivative_impedance(impedance: complex) -> complex:
    """`_clamped_derivative_impedances` of one entry."""
    return complex(_clamped_derivative_impedances(np.array(impedance)))


def _mutual_coupling_reactance(model: DecoupledAsynchronousMachine) -> float:
    parameters = model.parameters
    return (
        2.25
        * model.network_angular_frequency
        * parameters.mutual_inductance**2
        / parameters.rotor_inductance
    )


def decoupled_asynchronous_initial_current(
    model: DecoupledAsynchronousMachine,
) -> complex:
    """Port ``ConstrCurrEq`` for one machine without source couplings.

    With ``Z = -dV/dI``, ``Xk = 2.25*omega*Msr**2/Lr`` (``CompleteMotMotMatrix``),
    the prefault stator current ``Io`` and the rotor current ``J`` from
    ``GetAsMotSteadyCurrents``, the equations reduce to
    ``x = -j*(Xk*Io + 1.5*omega*Msr*J)/(Z - j*Xk)``.
    """
    parameters = model.parameters
    omega = model.network_angular_frequency
    rotor = asynchronous_machine_prefault_rotor_current(
        parameters, frequency_hz=omega / (2 * pi)
    ).phasor
    coupling = _mutual_coupling_reactance(model)
    rotor_emf_factor = 1.5 * omega * parameters.mutual_inductance
    impedance = model.derivative_impedance
    return -1j * (coupling * parameters.terminal_current + rotor_emf_factor * rotor) / (
        impedance - 1j * coupling
    )


def step_decoupled_asynchronous_state(
    model: DecoupledAsynchronousMachine,
    state: complex,
    dt: float,
) -> complex:
    """Advance the rotor-frame state by one ``RotorDQEquations`` self-term step.

    The trapezoidal equations are
    ``(Z/omega - j*K)*J_new = (a*Z/omega - j*K)*J_old`` with
    ``K = 2.25*Msr**2/(Lr + Rr*dt/2)`` and ``a = (Lr - Rr*dt/2)/(Lr + Rr*dt/2)``.
    """
    if not isfinite(dt) or dt < 0:
        raise AsynchronousMotorError("dt must be finite and non-negative")
    parameters = model.parameters
    lr = parameters.rotor_inductance
    rr = parameters.rotor_resistance
    denominator = lr + rr * dt * 0.5
    coupling = 2.25 * parameters.mutual_inductance**2 / denominator
    decay = (lr - rr * dt * 0.5) / denominator
    impedance = _clamped_derivative_impedance(model.derivative_impedance)
    scaled = impedance / model.network_angular_frequency
    return (decay * scaled - 1j * coupling) * state / (scaled - 1j * coupling)


def elplek_local_step_limit(slip: float) -> float:
    """``TraFDQPVolt`` local step limit from the largest (signed) slip."""
    if slip > 0:
        return min(max(1 / (slip * 800), _MIN_ALL_DT), _MAX_ALL_DT)
    return _MAX_ALL_DT


def simulate_decoupled_asynchronous_fault(
    model: DecoupledAsynchronousMachine,
    times: Sequence[float],
    *,
    initial_state: complex | None = None,
) -> list[complex]:
    """Return the machine current injected at each time (Elplek ``VoltAtTt``).

    ``times`` must start at zero and increase. Intervals longer than the
    ``TraFDQPVolt`` limit are split into equal local steps. The state is
    rotated by ``exp(j*(omegam - omega)*t)`` before it is returned.
    """
    if not times or times[0] != 0:
        raise AsynchronousMotorError("times must start at zero")
    state = (
        decoupled_asynchronous_initial_current(model)
        if initial_state is None
        else initial_state
    )
    parameters = model.parameters
    limit = elplek_local_step_limit(parameters.slip)
    frequency_offset = parameters.rotor_angular_speed - model.network_angular_frequency
    currents = [state]
    elapsed = 0.0
    for previous, current in zip(times, times[1:]):
        dt = current - previous
        if dt < 0:
            raise AsynchronousMotorError("times must increase")
        substeps = int(dt / limit) + 1 if dt > limit else 1
        local_dt = dt / substeps
        for _ in range(substeps):
            state = step_decoupled_asynchronous_state(model, state, local_dt)
            elapsed += local_dt
        currents.append(state * exp(1j * frequency_offset * elapsed))
    return currents


@dataclass(frozen=True, slots=True)
class FeederCoupling:
    """``dV/dI`` and hybrid ``dI/dIV`` entries coupling one machine to one feeder.

    Elplek keeps feeder internal voltages constant and treats machine currents
    as unknowns, so the network is used in hybrid form:

    * ``transfer_impedance`` is ``dV(machine)/dI(feeder)`` (``GetdVdI``), with
      the feeder current positive out of the feeder;
    * ``feeder_admittance`` is ``dI(feeder)/dV(feeder)`` and
      ``feeder_current_ratio`` is ``dI(feeder)/dI(machine)`` (``getdIdIV``);
    * ``feeder_voltage`` is the feeder's phase internal voltage (``getVin``).
    """

    transfer_impedance: complex
    feeder_admittance: complex
    feeder_current_ratio: complex
    feeder_voltage: complex

    def feeder_current(self, machine_current: complex) -> complex:
        """Feeder current for a machine current in the network frame."""
        return (
            self.feeder_admittance * self.feeder_voltage
            + self.feeder_current_ratio * machine_current
        )

    @property
    def thevenin_voltage(self) -> complex:
        """Machine-side open-circuit voltage from the feeder alone."""
        return self.transfer_impedance * self.feeder_admittance * self.feeder_voltage


@dataclass(frozen=True, slots=True)
class FeederCoupledAsynchronousMachine:
    """One asynchronous machine and one feeder that both feed the fault.

    ``machine.derivative_impedance`` is the machine's own ``-dV/dI``, i.e. its
    internal impedance plus the impedance it shares with the feeder.
    """

    machine: DecoupledAsynchronousMachine
    coupling: FeederCoupling


def make_shared_bus_feeder_coupling(
    machine: DecoupledAsynchronousMachine,
    *,
    feeder_impedance: complex,
    shared_impedance: complex,
    feeder_voltage: complex,
) -> FeederCoupledAsynchronousMachine:
    """Couple a machine to a feeder on the same bus, ``shared_impedance`` from the fault.

    ``machine`` must have been built for a bolted terminal fault (no external
    impedance). The ``Derivates`` network then gives
    ``-dV(m)/dI(m) = Zint + Zs``, ``dV(m)/dI(f) = Zs``,
    ``dI(f)/dV(f) = 1/(Zf + Zs)`` and ``dI(f)/dI(m) = Zs/(Zf + Zs)``.
    """
    loop = feeder_impedance + shared_impedance
    if loop == 0:
        raise AsynchronousMotorError("feeder and shared impedances sum to zero")
    return FeederCoupledAsynchronousMachine(
        machine=DecoupledAsynchronousMachine(
            parameters=machine.parameters,
            derivative_impedance=machine.derivative_impedance + shared_impedance,
            network_angular_frequency=machine.network_angular_frequency,
        ),
        coupling=FeederCoupling(
            transfer_impedance=shared_impedance,
            feeder_admittance=1 / loop,
            feeder_current_ratio=shared_impedance / loop,
            feeder_voltage=feeder_voltage,
        ),
    )


@dataclass(frozen=True, slots=True)
class AsynchronousFaultNetwork:
    """Several asynchronous machines coupled to each other and to feeders.

    For ``n`` machines and ``m`` feeders:

    * ``impedance`` (``n x n``) is ``-dV(machine)/dI(machine)`` in Elplek's
      ``Derivates`` network, machine currents positive into the machines;
    * ``feeder_transfer`` (``n x m``) is ``dV(machine)/dI(feeder)``, feeder
      currents positive out of the feeders;
    * ``feeder_admittance`` (``m x m``) is ``dI(feeder)/dV(feeder)`` and
      ``feeder_current_ratio`` (``m x n``) is ``dI(feeder)/dI(machine)``;
    * ``feeder_voltage`` (``m``) holds the constant feeder internal voltages.
    """

    machines: tuple[AsynchronousMachineDynamicParameters, ...]
    impedance: np.ndarray
    network_angular_frequency: float
    feeder_transfer: np.ndarray
    feeder_admittance: np.ndarray
    feeder_current_ratio: np.ndarray
    feeder_voltage: np.ndarray

    def __post_init__(self) -> None:
        n = len(self.machines)
        m = len(self.feeder_voltage)
        shapes = {
            "impedance": (self.impedance, (n, n)),
            "feeder_transfer": (self.feeder_transfer, (n, m)),
            "feeder_admittance": (self.feeder_admittance, (m, m)),
            "feeder_current_ratio": (self.feeder_current_ratio, (m, n)),
        }
        if n == 0 and m == 0:
            raise AsynchronousMotorError("at least one machine or feeder is required")
        for name, (array, shape) in shapes.items():
            if np.shape(array) != shape:
                raise AsynchronousMotorError(f"{name} must have shape {shape}")

    def feeder_currents(self, machine_currents: np.ndarray) -> np.ndarray:
        """Feeder currents for machine currents in the network frame."""
        return (
            self.feeder_admittance @ self.feeder_voltage
            + self.feeder_current_ratio @ machine_currents
        )


def make_shared_bus_asynchronous_network(
    machines: Sequence[DecoupledAsynchronousMachine],
    *,
    feeder_impedance: complex,
    shared_impedance: complex,
    feeder_voltage: complex,
) -> AsynchronousFaultNetwork:
    """Machines and one feeder on one bus, ``shared_impedance`` from the fault.

    Each machine must have been built for a bolted terminal fault, so its
    ``derivative_impedance`` is its internal impedance. Every machine-machine
    and machine-feeder ``dV/dI`` entry is then ``Zs``, the self entries add
    ``Zs`` to the internal impedances, ``dI(f)/dV(f) = 1/(Zf + Zs)`` and
    ``dI(f)/dI(m) = Zs/(Zf + Zs)``.
    """
    if not machines:
        raise AsynchronousMotorError("at least one machine is required")
    frequencies = {machine.network_angular_frequency for machine in machines}
    if len(frequencies) != 1:
        raise AsynchronousMotorError("machines must share the network frequency")
    loop = feeder_impedance + shared_impedance
    if loop == 0:
        raise AsynchronousMotorError("feeder and shared impedances sum to zero")
    n = len(machines)
    impedance = np.full((n, n), shared_impedance, dtype=complex)
    impedance += np.diag([machine.derivative_impedance for machine in machines])
    return AsynchronousFaultNetwork(
        machines=tuple(machine.parameters for machine in machines),
        impedance=impedance,
        network_angular_frequency=frequencies.pop(),
        feeder_transfer=np.full((n, 1), shared_impedance, dtype=complex),
        feeder_admittance=np.array([[1 / loop]], dtype=complex),
        feeder_current_ratio=np.full((1, n), shared_impedance / loop, dtype=complex),
        feeder_voltage=np.array([feeder_voltage], dtype=complex),
    )


def asynchronous_network_initial_currents(network: AsynchronousFaultNetwork) -> np.ndarray:
    """Initial machine currents with the feeders eliminated.

    Solves ``(Z - Zfm*Hfm - j*diag(Xk))*x = Zfm*Hff*Vf - j*(Xk*Io + 1.5*omega*Msr*J)``,
    the decoupled expression of every machine extended with the network's
    Thevenin impedances and the feeders' open-circuit voltages. This closed
    form was checked against Elplek's exports rather than derived term by term
    from ``ConstrCurrEq``.
    """
    omega = network.network_angular_frequency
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
    matrix = (
        network.impedance
        - network.feeder_transfer @ network.feeder_current_ratio
        - 1j * np.diag(coupling)
    )
    rhs = network.feeder_transfer @ (
        network.feeder_admittance @ network.feeder_voltage
    ) - 1j * (coupling * prefault + emf * rotor)
    return np.linalg.solve(matrix, rhs)


def _rotor_frame_offsets(network: AsynchronousFaultNetwork) -> np.ndarray:
    omega = network.network_angular_frequency
    return np.array([p.rotor_angular_speed - omega for p in network.machines])


def step_asynchronous_network_state(
    network: AsynchronousFaultNetwork,
    states: np.ndarray,
    time: float,
    dt: float,
) -> np.ndarray:
    """Advance every machine's rotor-frame state from ``time`` to ``time + dt``.

    Row ``i`` of ``RotorDQEquations`` is
    ``sum_j C_ij(t1)*J_j1 - j*K_i*J_i1 - D_i(t1)*If1 =
    a_i*sum_j C_ij(t0)*J_j0 - j*K_i*J_i0 - a_i*D_i(t0)*If0``, with
    ``C_ij(t) = Z_ij/omega*exp(j*(omegam_j - omegam_i)*t)`` for machine
    entries (``jdir = 1``), ``D_i(t) = Zfm_i/omega*exp(-j*(omegam_i - omega)*t)``
    for feeder entries (``jdir = -1``), each ``dV/dI`` entry passed through the
    ``dVdICrit`` thresholds, and ``If = Hff*Vf + Hfm*I`` the feeder currents.
    """
    if not isfinite(dt) or dt < 0:
        raise AsynchronousMotorError("dt must be finite and non-negative")
    omega = network.network_angular_frequency
    states = np.asarray(states, dtype=complex)
    machine_terms = _clamped_derivative_impedances(network.impedance) / omega
    feeder_terms = _clamped_derivative_impedances(network.feeder_transfer) / omega
    lr = np.array([p.rotor_inductance for p in network.machines])
    rr = np.array([p.rotor_resistance for p in network.machines])
    msr = np.array([p.mutual_inductance for p in network.machines])
    denominator = lr + rr * dt * 0.5
    k = 2.25 * msr**2 / denominator
    decay = (lr - rr * dt * 0.5) / denominator
    offsets = _rotor_frame_offsets(network)
    old_rotation = np.exp(-1j * offsets * time)
    new_rotation = np.exp(-1j * offsets * (time + dt))
    old_coupling = machine_terms * np.outer(old_rotation, 1 / old_rotation)
    new_coupling = machine_terms * np.outer(new_rotation, 1 / new_rotation)
    old_feeder = network.feeder_currents(states / old_rotation)
    lhs = (
        new_coupling
        - 1j * np.diag(k)
        - (new_rotation[:, None] * feeder_terms)
        @ network.feeder_current_ratio
        * (1 / new_rotation)[None, :]
    )
    rhs = (
        decay * (old_coupling @ states)
        - 1j * k * states
        - decay * old_rotation * (feeder_terms @ old_feeder)
        + new_rotation
        * (feeder_terms @ (network.feeder_admittance @ network.feeder_voltage))
    )
    return np.linalg.solve(lhs, rhs)


def simulate_asynchronous_network_fault(
    network: AsynchronousFaultNetwork,
    times: Sequence[float],
    *,
    initial_states: Sequence[complex] | None = None,
) -> list[np.ndarray]:
    """Return the machine currents (network frame) at each time in ``times``.

    The local step limit uses the largest signed slip of all machines.
    """
    if not times or times[0] != 0:
        raise AsynchronousMotorError("times must start at zero")
    if not network.machines:
        raise AsynchronousMotorError("at least one machine is required")
    states = (
        asynchronous_network_initial_currents(network)
        if initial_states is None
        else np.asarray(initial_states, dtype=complex)
    )
    limit = elplek_local_step_limit(max(p.slip for p in network.machines))
    offsets = _rotor_frame_offsets(network)
    currents = [states.copy()]
    elapsed = 0.0
    for previous, current in zip(times, times[1:]):
        dt = current - previous
        if dt < 0:
            raise AsynchronousMotorError("times must increase")
        substeps = int(dt / limit) + 1 if dt > limit else 1
        local_dt = dt / substeps
        for _ in range(substeps):
            states = step_asynchronous_network_state(network, states, elapsed, local_dt)
            elapsed += local_dt
        currents.append(states * np.exp(1j * offsets * elapsed))
    return currents


def _network_from_feeder_model(model: FeederCoupledAsynchronousMachine) -> AsynchronousFaultNetwork:
    machine = model.machine
    coupling = model.coupling
    return AsynchronousFaultNetwork(
        machines=(machine.parameters,),
        impedance=np.array([[machine.derivative_impedance]], dtype=complex),
        network_angular_frequency=machine.network_angular_frequency,
        feeder_transfer=np.array([[coupling.transfer_impedance]], dtype=complex),
        feeder_admittance=np.array([[coupling.feeder_admittance]], dtype=complex),
        feeder_current_ratio=np.array([[coupling.feeder_current_ratio]], dtype=complex),
        feeder_voltage=np.array([coupling.feeder_voltage], dtype=complex),
    )


def feeder_coupled_asynchronous_initial_current(
    model: FeederCoupledAsynchronousMachine,
) -> complex:
    """Initial current of one machine coupled to one feeder.

    This is ``asynchronous_network_initial_currents`` for one machine:
    ``x = (Vth - j*(Xk*Io + 1.5*omega*Msr*J))/(Z - Zfm*Hfm - j*Xk)``.
    """
    return complex(asynchronous_network_initial_currents(_network_from_feeder_model(model))[0])


def step_feeder_coupled_asynchronous_state(
    model: FeederCoupledAsynchronousMachine,
    state: complex,
    time: float,
    dt: float,
) -> complex:
    """Advance one feeder-coupled machine (see ``step_asynchronous_network_state``)."""
    network = _network_from_feeder_model(model)
    return complex(step_asynchronous_network_state(network, np.array([state]), time, dt)[0])


def simulate_feeder_coupled_asynchronous_fault(
    model: FeederCoupledAsynchronousMachine,
    times: Sequence[float],
    *,
    initial_state: complex | None = None,
) -> list[complex]:
    """Return the machine current (network frame) at each time in ``times``."""
    currents = simulate_asynchronous_network_fault(
        _network_from_feeder_model(model),
        times,
        initial_states=None if initial_state is None else [initial_state],
    )
    return [complex(value[0]) for value in currents]


@dataclass(frozen=True, slots=True)
class NodalAsynchronousMachine:
    """A machine connected at ``node`` of a nodal network.

    ``machine.derivative_impedance`` must be the machine's own ``Derivates``
    impedance ``Z1 + Z3`` (a model built for a bolted terminal fault); the
    network supplies every other impedance.
    """

    node: int
    machine: DecoupledAsynchronousMachine


@dataclass(frozen=True, slots=True)
class NodalFeeder:
    """A feeder: constant internal ``voltage`` behind ``impedance`` at ``node``.

    ``impedance`` may be zero: like ``Feedmat``, the feeder is the equation
    ``V + Z I = E`` with its current ``I`` as an unknown, see `solve_with_feeders`.
    """

    node: int
    impedance: complex
    voltage: complex


def _with_feeders(
    node_admittance: np.ndarray, nodes: Sequence[int], impedances: Sequence[complex]
) -> np.ndarray:
    """The extended matrix of ``Feedmat``: ``Y V - I = J`` and ``V + Z I = E`` per source.

    The unknowns are the node voltages and then the currents out of the sources.
    """
    size, count = len(node_admittance), len(nodes)
    matrix = np.zeros((size + count, size + count), dtype=complex)
    matrix[:size, :size] = node_admittance
    for number, (node, impedance) in enumerate(zip(nodes, impedances, strict=True)):
        matrix[node, size + number] = -1
        matrix[size + number, node] = 1
        matrix[size + number, size + number] = impedance
    return matrix


def solve_with_feeders(
    node_admittance: np.ndarray,
    feeders: Sequence[NodalFeeder],
    injection: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Node voltages and the currents out of ``feeders``, also those without impedance.

    ``node_admittance`` holds the network without the feeders and ``injection`` the
    other currents into the nodes.
    """
    size = len(node_admittance)
    matrix = _with_feeders(
        np.asarray(node_admittance, dtype=complex),
        [item.node for item in feeders],
        [complex(item.impedance) for item in feeders],
    )
    rhs = np.zeros(len(matrix), dtype=complex)
    if injection is not None:
        rhs[:size] = injection
    rhs[size:] = [item.voltage for item in feeders]
    solution = np.linalg.solve(matrix, rhs)
    return solution[:size], solution[size:]


@dataclass(frozen=True, slots=True)
class NodalAsynchronousNetwork:
    """``AsynchronousFaultNetwork`` derived from a faulted nodal network.

    ``node_voltages`` gives every node voltage for given machine currents, so
    currents through any branch (such as a current transformer between a bus
    and a transformer's magnetizing branch) can be formed.
    """

    network: AsynchronousFaultNetwork
    voltage_from_feeders: np.ndarray
    voltage_per_machine_current: np.ndarray

    def node_voltages(self, machine_currents: np.ndarray) -> np.ndarray:
        return self.voltage_from_feeders + self.voltage_per_machine_current @ np.asarray(
            machine_currents, dtype=complex
        )


def make_nodal_asynchronous_network(
    node_admittance: np.ndarray,
    machines: Sequence[NodalAsynchronousMachine],
    feeders: Sequence[NodalFeeder],
    *,
    network_angular_frequency: float | None = None,
) -> NodalAsynchronousNetwork:
    """Derive the machine and feeder ``dV/dI`` entries as ``Find_dIdV``/``Calc_dVdI`` do.

    ``node_admittance`` is the passive faulted network (branches, shunts such
    as transformer magnetizing branches, and the fault itself) in one
    impedance base. In Elplek's ``Derivates`` network every machine is a
    voltage source behind its ``Z1 + Z3`` and every feeder a voltage source
    behind its impedance. The source admittance matrix
    ``dI_a/dV_b = (delta_ab - Zn[a, b]/Z_b)/Z_a``, with ``Zn`` the inverse of
    the nodal matrix including the source impedances, is inverted to ``dV/dI``
    and split into the machine and hybrid feeder entries. The sources are solved as
    ``V + Z I = E`` with their currents as unknowns, so a feeder may have no
    impedance; ``dI/dE`` is then the block of the currents.

    Phase shifts of D-Y transformers are not represented: quantities on the
    far side of such a transformer must be referred through it as a pure
    rotation, which reproduced Elplek in the Y-D reference case.

    ``network_angular_frequency`` is needed only without asynchronous
    machines (for example, synchronous machines entered as feeders for
    ``mixed_machine_fault``); otherwise it must match the machines'.
    """
    admittance = np.array(node_admittance, dtype=complex)
    size = admittance.shape[0]
    if admittance.shape != (size, size):
        raise AsynchronousMotorError("node_admittance must be square")
    if not machines and not feeders:
        raise AsynchronousMotorError("at least one machine or feeder is required")
    frequencies = {item.machine.network_angular_frequency for item in machines}
    if network_angular_frequency is not None:
        frequencies.add(network_angular_frequency)
    if len(frequencies) != 1:
        raise AsynchronousMotorError(
            "machines must share the network frequency, which is required without machines"
        )
    nodes = [item.node for item in machines] + [item.node for item in feeders]
    if any(node < 0 or node >= size for node in nodes):
        raise AsynchronousMotorError("source node outside the network")
    impedances = [item.machine.derivative_impedance for item in machines] + [
        item.impedance for item in feeders
    ]
    if any(impedance == 0 for impedance in impedances[: len(machines)]):
        raise AsynchronousMotorError("machine impedances must be nonzero")

    source_admittance = np.linalg.inv(_with_feeders(admittance, nodes, impedances))[
        size:, size:
    ]  # dI/dE, currents out of the sources
    impedance = np.linalg.inv(source_admittance)  # V = Z*I, currents out of sources
    n = len(machines)
    feeder_block = impedance[n:, n:]
    feeder_inverse = np.linalg.inv(feeder_block) if feeders else feeder_block
    feeder_voltage = np.array([item.voltage for item in feeders], dtype=complex)
    network = AsynchronousFaultNetwork(
        machines=tuple(item.machine.parameters for item in machines),
        impedance=impedance[:n, :n],
        network_angular_frequency=frequencies.pop(),
        feeder_transfer=impedance[:n, n:],
        feeder_admittance=feeder_inverse,
        feeder_current_ratio=feeder_inverse @ impedance[n:, :n],
        feeder_voltage=feeder_voltage,
    )

    # Transient network: machines are current sinks, feeders stay sources.
    faulted_inverse = np.linalg.inv(
        _with_feeders(admittance, [item.node for item in feeders], impedances[n:])
    )
    per_machine = -faulted_inverse[:size, [item.node for item in machines]]
    return NodalAsynchronousNetwork(
        network=network,
        voltage_from_feeders=faulted_inverse[:size, size:] @ feeder_voltage,
        voltage_per_machine_current=per_machine,
    )
