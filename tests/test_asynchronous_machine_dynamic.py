from __future__ import annotations

from cmath import isclose as cisclose
from math import isclose, sqrt

import pytest

from elplek.asynchronous_motor import (
    AsynchronousMotorError,
    asynchronous_machine_prefault_rotor_current,
    solve_asynchronous_machine_dynamic_parameters,
    solve_asynchronous_motor_equivalent,
)

PHASE_VOLTAGE = 5_200.0 / sqrt(3) * complex(0.6, 0.8)


def _equivalent(output_power: float):
    return solve_asynchronous_motor_equivalent(
        nominal_voltage_ll=5_200.0,
        nominal_power=5e6,
        nominal_slip=0.018,
        nominal_power_factor=0.8,
        efficiency=0.94,
        locked_rotor_current_ratio=5.0,
        output_power=output_power,
    )


def _dynamic(output_power: float, frequency_hz: float = 50.0):
    equivalent = _equivalent(output_power)
    current = PHASE_VOLTAGE / equivalent.impedance
    parameters = solve_asynchronous_machine_dynamic_parameters(
        equivalent,
        frequency_hz=frequency_hz,
        terminal_voltage=PHASE_VOLTAGE,
        terminal_current=current,
    )
    return equivalent, current, parameters


def test_calcasmotpar_inductances_speed_and_internal_voltage_for_motor() -> None:
    equivalent, current, parameters = _dynamic(5e6)

    omega = 2 * 3.141593 * 50
    x1 = equivalent.stator_reactance
    x3 = equivalent.magnetizing_reactance
    assert isclose(parameters.angular_frequency, omega)
    assert isclose(parameters.mutual_inductance, 2 * x3 / (3 * omega))
    assert isclose(parameters.stator_inductance, (x1 + x3) / omega)
    assert parameters.rotor_inductance == parameters.stator_inductance
    assert parameters.rotor_resistance == equivalent.rotor_resistance
    assert parameters.stator_resistance == equivalent.stator_resistance
    assert isclose(parameters.slip, 0.018, abs_tol=1e-10)
    assert isclose(parameters.rotor_angular_speed, omega * (1 - 0.018))
    expected_zint = complex(
        equivalent.stator_resistance,
        parameters.rotor_angular_speed * parameters.stator_inductance,
    )
    assert cisclose(parameters.internal_impedance, expected_zint)
    assert cisclose(
        parameters.internal_voltage, PHASE_VOLTAGE - expected_zint * current
    )


def test_calcasmotpar_induction_generator_runs_above_synchronous_speed() -> None:
    _, current, parameters = _dynamic(-2e6)

    assert parameters.slip < 0
    assert parameters.rotor_angular_speed > parameters.angular_frequency
    assert (PHASE_VOLTAGE * current.conjugate()).real < 0


def test_calcasmotpar_applies_the_source_frequency_floor() -> None:
    _, _, parameters = _dynamic(5e6, frequency_hz=0.05)

    assert isclose(parameters.angular_frequency, 2 * 3.141593 * 0.1)


@pytest.mark.parametrize("output_power", [5e6, 2e6, -2e6, -4.5e6])
def test_prefault_rotor_current_matches_equivalent_circuit_rotor_branch(
    output_power: float,
) -> None:
    equivalent, current, parameters = _dynamic(output_power)

    rotor = asynchronous_machine_prefault_rotor_current(parameters, frequency_hz=50.0)

    magnetizing = 1j * equivalent.magnetizing_reactance
    loaded_rotor = complex(
        equivalent.rotor_resistance + equivalent.load_resistance,
        equivalent.rotor_reactance,
    )
    rotor_branch_current = current * magnetizing / (loaded_rotor + magnetizing)
    # Elplek's arctan(...) + pi branch selects the opposite direction at these
    # operating points. The residual comes from CalcAsmotPar's 3.141593.
    assert cisclose(rotor.phasor, -rotor_branch_current, rel_tol=1e-6)
    assert cisclose(
        complex(rotor.phase_a, rotor.phase_a_plus_2b_over_sqrt3),
        -1j * rotor.phasor,
        rel_tol=1e-12,
    )


def test_dynamic_parameter_inputs_are_validated() -> None:
    equivalent = _equivalent(5e6)
    with pytest.raises(AsynchronousMotorError):
        solve_asynchronous_machine_dynamic_parameters(
            equivalent,
            frequency_hz=float("nan"),
            terminal_voltage=PHASE_VOLTAGE,
            terminal_current=1j,
        )
    _, _, parameters = _dynamic(5e6)
    with pytest.raises(AsynchronousMotorError):
        asynchronous_machine_prefault_rotor_current(parameters, frequency_hz=0.0)
