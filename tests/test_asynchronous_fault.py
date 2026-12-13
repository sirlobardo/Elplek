from __future__ import annotations

import importlib.util
from cmath import isclose as cisclose
from cmath import rect
from cmath import log
from math import isclose, radians, sqrt
from pathlib import Path

import pytest

from elplek.asynchronous_fault import (
    MachineCouplingWarning,
    _clamped_derivative_impedance,
    decoupled_asynchronous_initial_current,
    elplek_fault_time_grid,
    elplek_local_step_limit,
    make_decoupled_asynchronous_machine,
    simulate_decoupled_asynchronous_fault,
    step_decoupled_asynchronous_state,
)
from elplek.asynchronous_motor import (
    AsynchronousMotorError,
    solve_asynchronous_machine_dynamic_parameters,
    solve_asynchronous_motor_equivalent,
)

COMPARATOR = (
    Path(__file__).resolve().parents[1]
    / "python-port"
    / "reference-cases"
    / "compare_asynchronous_fault_dynamic.py"
)
MACHINE = {
    "nominal_voltage_ll": 6_000.0,
    "nominal_power": 2e6,
    "nominal_slip": 0.018,
    "nominal_power_factor": 0.8,
    "efficiency": 0.94,
    "locked_rotor_current_ratio": 5.0,
}


def _load_comparator():
    spec = importlib.util.spec_from_file_location("compare_asynchronous_fault", COMPARATOR)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _model(output_power: float, voltage: complex, current: complex | None = None):
    equivalent = solve_asynchronous_motor_equivalent(**MACHINE, output_power=output_power)
    if current is None:
        current = voltage / equivalent.impedance
    parameters = solve_asynchronous_machine_dynamic_parameters(
        equivalent, frequency_hz=50.0, terminal_voltage=voltage, terminal_current=current
    )
    return equivalent, make_decoupled_asynchronous_machine(
        equivalent, parameters, frequency_hz=50.0
    )


def test_elplek_time_grid_matches_exported_sample_times() -> None:
    grid = elplek_fault_time_grid()
    assert grid[:6] == pytest.approx([0.0, 0.001, 0.002, 0.005, 0.007, 0.010])
    assert len(grid) == 28
    assert grid[-1] == pytest.approx(11.032, abs=5e-4)


def test_local_step_limit_follows_signed_maximum_slip() -> None:
    assert isclose(elplek_local_step_limit(0.018), 1 / (0.018 * 800))
    assert elplek_local_step_limit(0.5) == 0.01
    assert elplek_local_step_limit(-0.013) == 0.1


def test_generator_equivalent_reproduces_elplek_prefault_current() -> None:
    # Elplek 0.995 "solve network as such" result for Asm1 at -1.5 MW.
    voltage = rect(5951.5 / sqrt(3), radians(0.6))
    equivalent = solve_asynchronous_motor_equivalent(**MACHINE, output_power=-1.5e6)
    current = voltage / equivalent.impedance
    assert isclose(abs(current), 201.1, abs_tol=0.1)


@pytest.mark.parametrize("output_power", [2e6, -1.5e6])
def test_initial_current_equals_voltage_behind_transient_impedance(
    output_power: float,
) -> None:
    voltage = rect(6_000 / sqrt(3), radians(-0.7))
    equivalent, model = _model(output_power, voltage)
    current = model.parameters.terminal_current
    transient = complex(
        equivalent.stator_resistance,
        equivalent.stator_reactance
        + equivalent.rotor_reactance
        * equivalent.magnetizing_reactance
        / (equivalent.rotor_reactance + equivalent.magnetizing_reactance),
    )
    expected = -(voltage - transient * current) / transient
    # The residual comes from CalcAsmotPar's 3.141593 versus omega_gm's pi.
    assert cisclose(decoupled_asynchronous_initial_current(model), expected, rel_tol=1e-5)


def test_small_steps_approach_the_transient_decay_rate() -> None:
    voltage = rect(6_000 / sqrt(3), 0.0)
    equivalent, model = _model(2e6, voltage)
    parameters = model.parameters
    dt = 1e-5
    state = step_decoupled_asynchronous_state(model, 1.0 + 0j, dt)
    rate = log(state) / dt
    impedance = model.derivative_impedance
    coupling = (
        2.25 * model.network_angular_frequency
        * parameters.mutual_inductance**2 / parameters.rotor_inductance
    )
    expected = -(parameters.rotor_resistance / parameters.rotor_inductance) * impedance / (
        impedance - 1j * coupling
    )
    assert cisclose(rate, expected, rel_tol=1e-4)
    assert expected.real < 0


@pytest.mark.parametrize(
    ("impedance", "expected", "message"),
    [
        (2 + 3j, 2 + 3j, None),
        (-2 + 3j, 3j, "Negative resistance"),
        (2 - 3j, 2 - 3j, "Capacitive"),
        (-0.03 + 3j, 3j, None),  # below 1.1 % of the magnitude
        (3 - 0.03j, 3, None),
    ],
)
def test_couplings_outside_the_equations_warn_and_go_on(impedance, expected, message) -> None:
    if message is None:
        assert _clamped_derivative_impedance(impedance) == expected
    else:
        with pytest.warns(MachineCouplingWarning, match=message):
            assert _clamped_derivative_impedance(impedance) == expected


def test_step_warns_about_a_capacitive_coupling() -> None:
    voltage = rect(6_000 / sqrt(3), 0.0)
    _, model = _model(2e6, voltage)
    capacitive = type(model)(model.parameters, complex(0.5, -30.0), model.network_angular_frequency)
    with pytest.warns(MachineCouplingWarning):
        step_decoupled_asynchronous_state(capacitive, 1.0 + 0j, 0.001)
    with pytest.raises(AsynchronousMotorError):
        simulate_decoupled_asynchronous_fault(model, [0.1, 0.2])


@pytest.mark.parametrize("case", ["motor", "generator"])
def test_decoupled_fault_matches_elplek_ctm_samples(case: str) -> None:
    comparator = _load_comparator()
    current_error, angle_error, feeder_error = comparator.compare_case(case)
    assert current_error <= comparator.MAX_CURRENT_ERROR_A
    assert angle_error <= comparator.MAX_ANGLE_ERROR_DEG
    assert feeder_error <= 10.0
