from __future__ import annotations

import importlib.util
import sys
from cmath import isclose as cisclose
from cmath import rect
from math import radians, sqrt
from pathlib import Path

import pytest

import numpy as np

from elplek.asynchronous_fault import (
    AsynchronousFaultNetwork,
    NodalAsynchronousMachine,
    NodalFeeder,
    make_nodal_asynchronous_network,
    make_shared_bus_asynchronous_network,
    simulate_asynchronous_network_fault,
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


TWO_MACHINE_COMPARATOR = COMPARATOR.with_name("compare_asynchronous_two_machine_fault.py")
YD_COMPARATOR = COMPARATOR.with_name("compare_asynchronous_yd_coupled_fault.py")
TWO_FEEDER_COMPARATOR = COMPARATOR.with_name("compare_asynchronous_two_feeder_fault.py")
YD_TWO_MACHINE_COMPARATOR = COMPARATOR.with_name("compare_asynchronous_yd_two_machine_fault.py")
GENERATOR = {
    "nominal_voltage_ll": 20_000.0,
    "nominal_power": 1.5e6,
    "nominal_slip": 0.015,
    "nominal_power_factor": 0.85,
    "efficiency": 0.95,
    "locked_rotor_current_ratio": 6.0,
}


def _load_comparator(path: Path = COMPARATOR):
    if str(path.parent) not in sys.path:  # comparators import their siblings
        sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _machine(output_power: float = 2e6, data: dict | None = None):
    equivalent = solve_asynchronous_motor_equivalent(
        **(MACHINE if data is None else data), output_power=output_power
    )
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


def test_network_without_couplings_runs_each_machine_alone() -> None:
    machines = [_machine()[1], _machine(-1.2e6, GENERATOR)[1]]
    network = AsynchronousFaultNetwork(
        machines=tuple(machine.parameters for machine in machines),
        impedance=np.diag([machine.derivative_impedance for machine in machines]),
        network_angular_frequency=machines[0].network_angular_frequency,
        feeder_transfer=np.zeros((2, 0), dtype=complex),
        feeder_admittance=np.zeros((0, 0), dtype=complex),
        feeder_current_ratio=np.zeros((0, 2), dtype=complex),
        feeder_voltage=np.zeros(0, dtype=complex),
    )
    times = elplek_fault_time_grid()
    together = simulate_asynchronous_network_fault(network, times)
    # The shared local step limit follows the motor's slip; the generator
    # alone would use 0.1 s steps, so compare it on the samples before 0.1 s.
    motor = simulate_decoupled_asynchronous_fault(machines[0], times)
    for values, alone in zip(together, motor, strict=True):
        assert cisclose(complex(values[0]), alone, rel_tol=1e-9, abs_tol=1e-12)
    early = [time for time in times if time <= 0.1]
    generator = simulate_decoupled_asynchronous_fault(machines[1], early)
    for values, alone in zip(together, generator):
        assert cisclose(complex(values[1]), alone, rel_tol=1e-9, abs_tol=1e-12)


def test_shared_bus_network_with_one_machine_matches_feeder_coupling() -> None:
    _, machine = _machine()
    network = make_shared_bus_asynchronous_network(
        [machine], feeder_impedance=FEEDER, shared_impedance=SHARED, feeder_voltage=SOURCE
    )
    single = make_shared_bus_feeder_coupling(
        machine, feeder_impedance=FEEDER, shared_impedance=SHARED, feeder_voltage=SOURCE
    )
    times = elplek_fault_time_grid()
    for values, alone in zip(
        simulate_asynchronous_network_fault(network, times),
        simulate_feeder_coupled_asynchronous_fault(single, times),
        strict=True,
    ):
        assert cisclose(complex(values[0]), alone, rel_tol=1e-12)


def test_network_rejects_inconsistent_shapes() -> None:
    _, machine = _machine()
    with pytest.raises(AsynchronousMotorError):
        AsynchronousFaultNetwork(
            machines=(machine.parameters,),
            impedance=np.zeros((2, 2), dtype=complex),
            network_angular_frequency=machine.network_angular_frequency,
            feeder_transfer=np.zeros((1, 0), dtype=complex),
            feeder_admittance=np.zeros((0, 0), dtype=complex),
            feeder_current_ratio=np.zeros((0, 1), dtype=complex),
            feeder_voltage=np.zeros(0, dtype=complex),
        )
    with pytest.raises(AsynchronousMotorError):
        make_shared_bus_asynchronous_network(
            [], feeder_impedance=FEEDER, shared_impedance=SHARED, feeder_voltage=SOURCE
        )


def test_two_machine_fault_matches_elplek_ctm_ctg_and_ct1_samples() -> None:
    comparator = _load_comparator(TWO_MACHINE_COMPARATOR)
    for label, (current_error, angle_error) in comparator.compare().items():
        limit = (
            comparator.MAX_FAULT_CURRENT_ERROR_A
            if label == "CT1"
            else comparator.MAX_CURRENT_ERROR_A
        )
        assert current_error <= limit, label
        assert angle_error <= comparator.MAX_ANGLE_ERROR_DEG, label


def test_nodal_network_reproduces_the_shared_bus_entries() -> None:
    machines = [_machine()[1], _machine(-1.2e6, GENERATOR)[1]]
    shared = make_shared_bus_asynchronous_network(
        machines, feeder_impedance=FEEDER, shared_impedance=SHARED, feeder_voltage=SOURCE
    )
    # One node: the common bus, with the fault branch to ground.
    nodal = make_nodal_asynchronous_network(
        np.array([[1 / SHARED]]),
        [NodalAsynchronousMachine(0, machine) for machine in machines],
        [NodalFeeder(0, FEEDER, SOURCE)],
    )
    network = nodal.network
    for name in (
        "impedance",
        "feeder_transfer",
        "feeder_admittance",
        "feeder_current_ratio",
        "feeder_voltage",
    ):
        assert np.allclose(getattr(network, name), getattr(shared, name), rtol=1e-10), name
    # The bus voltage is the fault current through the shared impedance.
    currents = np.array([10 + 5j, -3 + 2j])
    bus = nodal.node_voltages(currents)[0]
    fault = shared.feeder_currents(currents)[0] - currents.sum()
    assert cisclose(bus, fault * SHARED, rel_tol=1e-10)


def test_nodal_network_rejects_bad_inputs() -> None:
    _, machine = _machine()
    with pytest.raises(AsynchronousMotorError):
        make_nodal_asynchronous_network(
            np.zeros((1, 2)), [NodalAsynchronousMachine(0, machine)], []
        )
    with pytest.raises(AsynchronousMotorError):
        make_nodal_asynchronous_network(np.ones((1, 1)), [], [])
    with pytest.raises(AsynchronousMotorError):
        make_nodal_asynchronous_network(
            np.ones((1, 1)), [NodalAsynchronousMachine(1, machine)], []
        )


def test_nodal_network_without_feeders_matches_the_decoupled_model() -> None:
    equivalent, machine = _machine()
    nodal = make_nodal_asynchronous_network(
        np.array([[1 / SHARED]]), [NodalAsynchronousMachine(0, machine)], []
    )
    alone = make_decoupled_asynchronous_machine(
        equivalent, machine.parameters, frequency_hz=50.0, external_fault_impedance=SHARED
    )
    times = elplek_fault_time_grid()
    for values, single in zip(
        simulate_asynchronous_network_fault(nodal.network, times),
        simulate_decoupled_asynchronous_fault(alone, times),
        strict=True,
    ):
        assert cisclose(complex(values[0]), single, rel_tol=1e-9, abs_tol=1e-12)


def test_yd_coupled_fault_matches_elplek_ctm_and_ct1_samples() -> None:
    comparator = _load_comparator(YD_COMPARATOR)
    for label, (current_error, angle_error) in comparator.compare().items():
        limit = (
            comparator.MAX_FAULT_CURRENT_ERROR_A
            if label == "CT1"
            else comparator.MAX_CURRENT_ERROR_A
        )
        assert current_error <= limit, label
        assert angle_error <= comparator.MAX_ANGLE_ERROR_DEG, label


def test_two_feeder_fault_matches_elplek_samples() -> None:
    comparator = _load_comparator(TWO_FEEDER_COMPARATOR)
    for label, (current_error, angle_error) in comparator.compare().items():
        current_limit, angle_limit = comparator.LIMITS[label]
        assert current_error <= current_limit, label
        assert angle_error <= angle_limit, label


def test_machines_on_both_sides_of_yd_transformer_match_elplek_samples() -> None:
    comparator = _load_comparator(YD_TWO_MACHINE_COMPARATOR)
    for label, (current_error, angle_error) in comparator.compare().items():
        current_limit, angle_limit = comparator.LIMITS[label]
        assert current_error <= current_limit, label
        assert angle_error <= angle_limit, label
