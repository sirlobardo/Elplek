from __future__ import annotations

import importlib.util
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from elplek.asynchronous_fault import (
    NodalFeeder,
    asynchronous_network_initial_currents,
    elplek_fault_time_grid,
    make_nodal_asynchronous_network,
    simulate_asynchronous_network_fault,
    step_asynchronous_network_state,
)
from elplek.asynchronous_motor import AsynchronousMotorError
from elplek.mixed_machine_fault import (
    _admittance_at_fixed_machine_voltages,
    MixedMachineFault,
    SynchronousSource,
    mixed_fault_initial_state,
    mixed_machine_fault_at,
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
TWO_GENERATOR_COMPARATOR = COMPARATOR.with_name("compare_sync_two_generator_fault.py")
TWO_GENERATOR_ASM_COMPARATOR = COMPARATOR.with_name("compare_sync_two_generator_asm_fault.py")
YD_GENERATOR_COMPARATOR = COMPARATOR.with_name("compare_sync_yd_generator_fault.py")


def _load_comparator(path: Path = COMPARATOR):
    if str(path.parent) not in sys.path:  # comparators import their siblings
        sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(path.stem, path)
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
    generator = SynchronousSource(
        index=0,
        machine=comparator.GENERATOR,
        physical=solve_synchronous_machine_parameters(comparator.GENERATOR),
        reference_voltage=comparator.GENERATOR_VOLTAGE,
        prefault_current=1000 - 800j,
    )
    return MixedMachineFault(network, (generator,))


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


def test_network_without_synchronous_machines() -> None:
    """It is then the simulation of the asynchronous machines alone."""
    fault = replace(_decoupled_fault(_load_comparator()), synchronous=())
    times = [0.0, 0.01, 0.05, 1.0]
    expected = simulate_asynchronous_network_fault(fault.network, times)
    samples = simulate_mixed_machine_fault(fault, times)
    for sample, currents in zip(samples, expected, strict=True):
        np.testing.assert_allclose(sample.asynchronous_currents, currents, rtol=1e-9)


def test_invalid_inputs_are_rejected() -> None:
    fault = _decoupled_fault(_load_comparator())
    generator = fault.synchronous[0]
    with pytest.raises(AsynchronousMotorError):
        replace(fault, synchronous=(replace(generator, index=1),))
    with pytest.raises(AsynchronousMotorError):
        replace(fault, synchronous=(replace(generator, reference_voltage=0j),))
    with pytest.raises(AsynchronousMotorError):
        replace(fault, synchronous=(generator, generator))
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
        assert item.synchronous_currents[0] == item.feeder_currents[0]



def test_admittance_at_fixed_machine_voltages() -> None:
    """`GetdIdV` has everything at constant voltage, `GetdIdIV` the motors at constant current."""
    network = _load_comparator(TWO_GENERATOR_ASM_COMPARATOR).build_fault().network
    impedance = np.block(
        [
            [network.impedance, network.feeder_transfer],
            [
                np.linalg.solve(network.feeder_admittance, network.feeder_current_ratio),
                np.linalg.inv(network.feeder_admittance),
            ],
        ]
    )
    machines = len(network.machines)
    expected = np.linalg.inv(impedance)[machines:, machines:]
    admittance = _admittance_at_fixed_machine_voltages(network)
    np.testing.assert_allclose(admittance, expected, rtol=1e-9)
    assert not np.allclose(admittance, network.feeder_admittance, rtol=1e-5, atol=0)


def test_two_generator_fault_matches_elplek_samples() -> None:
    comparator = _load_comparator(TWO_GENERATOR_COMPARATOR)
    for label, (current_error, angle_error) in comparator.compare().items():
        current_limit, angle_limit = comparator.LIMITS[label]
        assert current_error <= current_limit, label
        assert angle_error <= angle_limit, label


def test_two_generators_with_induction_motor_match_elplek_samples() -> None:
    comparator = _load_comparator(TWO_GENERATOR_ASM_COMPARATOR)
    fault = comparator.build_fault()
    assert len(fault.synchronous) == 2 and len(fault.network.machines) == 1
    for label, (current_error, angle_error) in comparator.compare().items():
        current_limit, angle_limit = comparator.LIMITS[label]
        assert current_error <= current_limit, label
        assert angle_error <= angle_limit, label


def test_generator_behind_yd_transformer_matches_elplek_samples() -> None:
    comparator = _load_comparator(YD_GENERATOR_COMPARATOR)
    for label, (current_error, angle_error) in comparator.compare().items():
        current_limit, angle_limit = comparator.LIMITS[label]
        assert current_error <= current_limit, label
        assert angle_error <= angle_limit, label


def test_generators_without_asynchronous_machines_use_tenth_second_steps() -> None:
    comparator = _load_comparator(TWO_GENERATOR_COMPARATOR)
    fault = comparator.build_fault()
    assert fault.network.machines == ()
    whole = simulate_mixed_machine_fault(fault, [0.0, 0.25])[-1]
    state = mixed_fault_initial_state(fault)
    for k in range(3):  # int(0.25/0.1) + 1 local steps
        state = step_mixed_fault_state(fault, state, k * 0.25 / 3, 0.25 / 3)
    for expected, actual in zip(state.rotors, whole.state.rotors, strict=True):
        np.testing.assert_allclose(actual.as_array(), expected.as_array(), rtol=1e-12)


def _currents(sample) -> list[complex]:
    return [*sample.feeder_currents, *sample.asynchronous_currents]


def _generators_and_motor() -> MixedMachineFault:
    return _load_comparator(TWO_GENERATOR_ASM_COMPARATOR).build_fault()


def test_the_calculation_steps_through_elplek_times() -> None:
    fault = _generators_and_motor()
    grid = elplek_fault_time_grid(33)
    assert grid[-1] > 30
    every = simulate_mixed_machine_fault(fault, grid)
    chosen = [0, 1, 9, 20, 32]
    samples = mixed_machine_fault_at(fault, [grid[n] for n in chosen])
    assert [sample.time_s for sample in samples] == [grid[n] for n in chosen]
    for n, sample in zip(chosen, samples, strict=True):
        np.testing.assert_allclose(_currents(sample), _currents(every[n]), rtol=1e-9)


def test_the_values_do_not_depend_on_the_other_times() -> None:
    fault = _generators_and_motor()
    alone = mixed_machine_fault_at(fault, [0.0, 0.1])[-1]
    among = mixed_machine_fault_at(fault, [0.0, 0.0005, 0.04, 0.095, 0.1, 0.5])[4]
    assert among.time_s == alone.time_s == 0.1
    assert _currents(among) == _currents(alone)


@pytest.mark.parametrize("time", [0.02, 0.1, 1.0])
def test_a_time_between_those_of_elplek_agrees_with_fine_steps(time) -> None:
    fault = _generators_and_motor()
    fine = _currents(simulate_mixed_machine_fault(fault, list(np.linspace(0, time, 1001)))[-1])
    own = _currents(mixed_machine_fault_at(fault, [0.0, time])[-1])
    largest = max(map(abs, fine))
    np.testing.assert_allclose(own, fine, rtol=0, atol=1e-3 * largest)


@pytest.mark.parametrize(
    "times", [[], [0.001, 0.002], [0.0, 0.002, 0.001], [0.0, 0.1, 0.1], [0.0, float("inf")]]
)
def test_times_out_of_order_are_refused(times) -> None:
    with pytest.raises(AsynchronousMotorError):
        mixed_machine_fault_at(_generators_and_motor(), times)


def test_feeder_only_nodal_network_needs_a_frequency() -> None:
    feeder = NodalFeeder(0, 1j, 100.0)
    with pytest.raises(AsynchronousMotorError):
        make_nodal_asynchronous_network(np.array([[1.0]]), [], [feeder])
    nodal = make_nodal_asynchronous_network(
        np.array([[1.0]]), [], [feeder], network_angular_frequency=314.0
    )
    np.testing.assert_allclose(nodal.network.feeder_admittance, [[1 / (1j + 1.0)]])
    with pytest.raises(AsynchronousMotorError):
        simulate_asynchronous_network_fault(nodal.network, [0.0, 0.01])
