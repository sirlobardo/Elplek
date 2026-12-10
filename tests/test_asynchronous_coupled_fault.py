from __future__ import annotations

import importlib.util
from cmath import isclose as cisclose
from cmath import rect
from math import radians, sqrt
from pathlib import Path

import pytest

from elplek.asynchronous_fault import (
    FeederCoupledAsynchronousMachine,
    FeederCoupling,
    decoupled_asynchronous_initial_current,
    elplek_fault_time_grid,
    feeder_coupled_asynchronous_initial_current,
    make_decoupled_asynchronous_machine,
    make_shared_bus_feeder_coupling,
    simulate_decoupled_asynchronous_fault,
    simulate_feeder_coupled_asynchronous_fault,
    step_decoupled_asynchronous_state,
    step_feeder_coupled_asynchronous_state,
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
    / "compare_asynchronous_coupled_fault.py"
)
MACHINE = {
    "nominal_voltage_ll": 20_000.0,
    "nominal_power": 2e6,
    "nominal_slip": 0.018,
    "nominal_power_factor": 0.8,
    "efficiency": 0.94,
    "locked_rotor_current_ratio": 5.0,
}
FEEDER = complex(0.04, 0.4)
SHARED = complex(0.2, 2.0)
SOURCE = 20_000 / sqrt(3)


def _load_comparator():
    spec = importlib.util.spec_from_file_location("compare_asynchronous_coupled", COMPARATOR)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _machine(output_power: float = 2e6):
    equivalent = solve_asynchronous_motor_equivalent(**MACHINE, output_power=output_power)
    current = SOURCE / (FEEDER + equivalent.impedance)
    parameters = solve_asynchronous_machine_dynamic_parameters(
        equivalent,
        frequency_hz=50.0,
        terminal_voltage=SOURCE - FEEDER * current,
        terminal_current=current,
    )
    return equivalent, make_decoupled_asynchronous_machine(
        equivalent, parameters, frequency_hz=50.0
    )


def test_zero_coupling_reduces_to_the_decoupled_model() -> None:
    _, machine = _machine()
    model = FeederCoupledAsynchronousMachine(machine, FeederCoupling(0j, 0j, 0j, 0j))
    assert cisclose(
        feeder_coupled_asynchronous_initial_current(model),
        decoupled_asynchronous_initial_current(machine),
        rel_tol=1e-12,
    )
    state = rect(50.0, radians(20))
    assert cisclose(
        step_feeder_coupled_asynchronous_state(model, state, 0.3, 0.01),
        step_decoupled_asynchronous_state(machine, state, 0.01),
        rel_tol=1e-12,
    )
    times = elplek_fault_time_grid()
    for coupled, decoupled in zip(
        simulate_feeder_coupled_asynchronous_fault(model, times),
        simulate_decoupled_asynchronous_fault(machine, times),
        strict=True,
    ):
        assert cisclose(coupled, decoupled, rel_tol=1e-9)


def test_shared_bus_coupling_is_the_feeder_thevenin_equivalent() -> None:
    equivalent, machine = _machine()
    model = make_shared_bus_feeder_coupling(
        machine, feeder_impedance=FEEDER, shared_impedance=SHARED, feeder_voltage=SOURCE
    )
    coupling = model.coupling
    assert cisclose(coupling.thevenin_voltage, SOURCE * SHARED / (FEEDER + SHARED))
    internal = complex(
        equivalent.stator_resistance,
        equivalent.stator_reactance + equivalent.magnetizing_reactance,
    )
    effective = (
        model.machine.derivative_impedance
        - coupling.transfer_impedance * coupling.feeder_current_ratio
    )
    assert cisclose(effective, internal + FEEDER * SHARED / (FEEDER + SHARED))
    # With no machine current the feeder drives the fault alone.
    assert cisclose(coupling.feeder_current(0j), SOURCE / (FEEDER + SHARED))


def test_shared_bus_coupling_rejects_zero_loop_impedance() -> None:
    _, machine = _machine()
    with pytest.raises(AsynchronousMotorError):
        make_shared_bus_feeder_coupling(
            machine, feeder_impedance=1j, shared_impedance=-1j, feeder_voltage=SOURCE
        )


def test_coupled_simulation_validates_times() -> None:
    _, machine = _machine()
    model = make_shared_bus_feeder_coupling(
        machine, feeder_impedance=FEEDER, shared_impedance=SHARED, feeder_voltage=SOURCE
    )
    with pytest.raises(AsynchronousMotorError):
        simulate_feeder_coupled_asynchronous_fault(model, [0.1, 0.2])
    with pytest.raises(AsynchronousMotorError):
        step_feeder_coupled_asynchronous_state(model, 1j, 0.0, -0.1)


@pytest.mark.parametrize("case", ["motor", "generator"])
def test_coupled_fault_matches_elplek_ctm_and_ct1_samples(case: str) -> None:
    comparator = _load_comparator()
    current_error, angle_error, fault_error, fault_angle = comparator.compare_case(case)
    assert current_error <= comparator.MAX_CURRENT_ERROR_A
    assert angle_error <= comparator.MAX_ANGLE_ERROR_DEG
    assert fault_error <= comparator.MAX_FAULT_CURRENT_ERROR_A
    assert fault_angle <= comparator.MAX_ANGLE_ERROR_DEG
