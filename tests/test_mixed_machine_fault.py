from __future__ import annotations

import importlib.util
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from elplek.asynchronous_fault import (
    asynchronous_network_initial_currents,
    elplek_fault_time_grid,
    step_asynchronous_network_state,
)
from elplek.asynchronous_motor import AsynchronousMotorError
from elplek.mixed_machine_fault import (
    MixedMachineFault,
    mixed_fault_initial_state,
    simulate_mixed_machine_fault,
    step_mixed_fault_state,
)
from elplek.synchronous_machine import solve_synchronous_machine_parameters

COMPARATOR = (
    Path(__file__).resolve().parents[1]
    / "python-port"
    / "reference-cases"
    / "compare_asynchronous_sync_coupled_fault.py"
)


def _load_comparator():
    spec = importlib.util.spec_from_file_location(COMPARATOR.stem, COMPARATOR)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _decoupled_fault(comparator) -> MixedMachineFault:
    """The reference network with every machine-source coupling removed."""
    from elplek.asynchronous_fault import (
        NodalAsynchronousMachine,
        NodalFeeder,
        make_decoupled_asynchronous_machine,
        make_nodal_asynchronous_network,
    )
    from elplek.asynchronous_motor import (
        solve_asynchronous_machine_dynamic_parameters,
        solve_asynchronous_motor_equivalent,
    )

    equivalent = solve_asynchronous_motor_equivalent(**comparator.MOTOR)
    voltage = 0.95 * comparator.GENERATOR_VOLTAGE
    parameters = solve_asynchronous_machine_dynamic_parameters(
        equivalent,
        frequency_hz=50.0,
        terminal_voltage=voltage,
        terminal_current=voltage / equivalent.impedance,
    )
    motor = make_decoupled_asynchronous_machine(equivalent, parameters, frequency_hz=50.0)
    nodal = make_nodal_asynchronous_network(
        np.array([[1 / comparator.T1_IMPEDANCE]]),
        [NodalAsynchronousMachine(0, motor)],
        [NodalFeeder(0, comparator.GENERATOR_IMPEDANCE, comparator.GENERATOR_VOLTAGE)],
    )
    network = replace(
        nodal.network,
        feeder_transfer=np.zeros_like(nodal.network.feeder_transfer),
        feeder_current_ratio=np.zeros_like(nodal.network.feeder_current_ratio),
    )
    return MixedMachineFault(
        network=network,
        synchronous_index=0,
        machine=comparator.GENERATOR,
        physical=solve_synchronous_machine_parameters(comparator.GENERATOR),
        reference_voltage=comparator.GENERATOR_VOLTAGE,
        prefault_current=1000 - 800j,
    )


def test_sync_coupled_fault_matches_elplek_samples() -> None:
    comparator = _load_comparator()
    for label, (current_error, angle_error) in comparator.compare().items():
        current_limit, angle_limit = comparator.LIMITS[label]
        assert current_error <= current_limit, label
        assert angle_error <= angle_limit, label


def test_decoupled_asynchronous_rows_match_network_model() -> None:
    fault = _decoupled_fault(_load_comparator())
    state = mixed_fault_initial_state(fault)
    expected = asynchronous_network_initial_currents(fault.network)
    np.testing.assert_allclose(state.asynchronous_states, expected, rtol=1e-12)

    stepped = step_mixed_fault_state(fault, state, 0.01, 0.002)
    expected = step_asynchronous_network_state(
        fault.network, state.asynchronous_states, 0.01, 0.002
    )
    np.testing.assert_allclose(stepped.asynchronous_states, expected, rtol=1e-10)


def test_invalid_inputs_are_rejected() -> None:
    fault = _decoupled_fault(_load_comparator())
    with pytest.raises(AsynchronousMotorError):
        replace(fault, synchronous_index=1)
    with pytest.raises(AsynchronousMotorError):
        replace(fault, reference_voltage=0j)
    state = mixed_fault_initial_state(fault)
    with pytest.raises(AsynchronousMotorError):
        step_mixed_fault_state(fault, state, 0.0, 0.0)
    with pytest.raises(AsynchronousMotorError):
        simulate_mixed_machine_fault(fault, [0.001, 0.002])
    with pytest.raises(AsynchronousMotorError):
        simulate_mixed_machine_fault(fault, [0.0, 0.002, 0.001])


def test_simulation_returns_one_sample_per_time() -> None:
    fault = _decoupled_fault(_load_comparator())
    times = elplek_fault_time_grid()[:5]
    samples = simulate_mixed_machine_fault(fault, times)
    assert [item.time_s for item in samples] == pytest.approx(times)
    for item in samples:
        assert item.synchronous_current == item.feeder_currents[0]
