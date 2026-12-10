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

It also ports the self and feeder terms for one machine coupled to one feeder
(``FeederCoupledAsynchronousMachine``). Couplings to synchronous machines or
to other asynchronous machines, and phase shifts from D-Y transformers between
the machine and the feeder, are not ported.
Currents are phasors in amperes, positive into the machine, matching Elplek's
current-transformer exports for a CT oriented towards the machine.
"""

from __future__ import annotations

from cmath import exp
from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite, pi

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


def _clamped_derivative_impedance(impedance: complex) -> complex:
    """Apply RotorDQEquations' ``dVdICrit`` thresholds to the self term.

    ``impedance`` is ``-dV/dI``. The source zeroes a component whose magnitude
    is below the threshold and rejects negative resistance or capacitive
    reactance, for which it sets its ``NegRes``/``capacit`` flags.
    """
    magnitude = abs(impedance)
    critical = 0.0011 if magnitude < 0.1 else 0.011 * magnitude
    resistance = impedance.real if impedance.real > critical else 0.0
    reactance = impedance.imag if impedance.imag > critical else 0.0
    if impedance.real < -critical:
        raise AsynchronousMotorError("Negative resistance in the machine dV/dI")
    if impedance.imag < -critical:
        raise AsynchronousMotorError("Capacitive machine dV/dI cannot be handled")
    return complex(resistance, reactance)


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


def feeder_coupled_asynchronous_initial_current(
    model: FeederCoupledAsynchronousMachine,
) -> complex:
    """Initial machine current with one feeder coupling.

    Eliminating the feeder turns the decoupled expression into
    ``x = (Vth - j*(Xk*Io + 1.5*omega*Msr*J))/(Z - Zfm*Hfm - j*Xk)``, where
    ``Z - Zfm*Hfm`` is the machine impedance plus the network Thevenin
    impedance and ``Vth`` is the feeder's open-circuit voltage at the machine.
    This closed form was checked against Elplek's exports rather than derived
    term by term from ``ConstrCurrEq``.
    """
    machine = model.machine
    coupling = model.coupling
    parameters = machine.parameters
    omega = machine.network_angular_frequency
    rotor = asynchronous_machine_prefault_rotor_current(
        parameters, frequency_hz=omega / (2 * pi)
    ).phasor
    coupling_reactance = _mutual_coupling_reactance(machine)
    rotor_emf_factor = 1.5 * omega * parameters.mutual_inductance
    numerator = coupling.thevenin_voltage - 1j * (
        coupling_reactance * parameters.terminal_current + rotor_emf_factor * rotor
    )
    impedance = (
        machine.derivative_impedance
        - coupling.transfer_impedance * coupling.feeder_current_ratio
        - 1j * coupling_reactance
    )
    return numerator / impedance


def step_feeder_coupled_asynchronous_state(
    model: FeederCoupledAsynchronousMachine,
    state: complex,
    time: float,
    dt: float,
) -> complex:
    """Advance the rotor-frame state from ``time`` to ``time + dt``.

    ``RotorDQEquations`` adds the feeder entry ``C(t) = Zfm/omega*exp(-j*d*t)``
    with ``d = omegam - omega``:
    ``(Z/omega - j*K)*J1 - C(t1)*If1 = (a*Z/omega - j*K)*J0 - a*C(t0)*If0``,
    where ``If = Hff*Vf + Hfm*J*exp(j*d*t)`` is the feeder current.
    """
    if not isfinite(dt) or dt < 0:
        raise AsynchronousMotorError("dt must be finite and non-negative")
    machine = model.machine
    coupling = model.coupling
    parameters = machine.parameters
    omega = machine.network_angular_frequency
    offset = parameters.rotor_angular_speed - omega
    lr = parameters.rotor_inductance
    rr = parameters.rotor_resistance
    denominator = lr + rr * dt * 0.5
    k = 2.25 * parameters.mutual_inductance**2 / denominator
    decay = (lr - rr * dt * 0.5) / denominator
    self_term = _clamped_derivative_impedance(machine.derivative_impedance) / omega
    # For a source entry (jdir = -1) the dVdICrit test applies to +dV/dI, the
    # same thresholds as the machine's own -dV/dI.
    transfer = _clamped_derivative_impedance(coupling.transfer_impedance) / omega
    old_rotation = exp(-1j * offset * time)
    new_rotation = exp(-1j * offset * (time + dt))
    old_feeder = coupling.feeder_current(state / old_rotation)
    rhs = (
        (decay * self_term - 1j * k) * state
        - decay * transfer * old_rotation * old_feeder
        + transfer * new_rotation * coupling.feeder_admittance * coupling.feeder_voltage
    )
    return rhs / (self_term - 1j * k - transfer * coupling.feeder_current_ratio)


def simulate_feeder_coupled_asynchronous_fault(
    model: FeederCoupledAsynchronousMachine,
    times: Sequence[float],
    *,
    initial_state: complex | None = None,
) -> list[complex]:
    """Return the machine current (network frame) at each time in ``times``."""
    if not times or times[0] != 0:
        raise AsynchronousMotorError("times must start at zero")
    state = (
        feeder_coupled_asynchronous_initial_current(model)
        if initial_state is None
        else initial_state
    )
    parameters = model.machine.parameters
    limit = elplek_local_step_limit(parameters.slip)
    offset = parameters.rotor_angular_speed - model.machine.network_angular_frequency
    currents = [state]
    elapsed = 0.0
    for previous, current in zip(times, times[1:]):
        dt = current - previous
        if dt < 0:
            raise AsynchronousMotorError("times must increase")
        substeps = int(dt / limit) + 1 if dt > limit else 1
        local_dt = dt / substeps
        for _ in range(substeps):
            state = step_feeder_coupled_asynchronous_state(model, state, elapsed, local_dt)
            elapsed += local_dt
        currents.append(state * exp(1j * offset * elapsed))
    return currents
