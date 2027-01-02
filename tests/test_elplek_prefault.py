"""Starting a dynamic fault from a load flow."""
from __future__ import annotations

from dataclasses import replace
from math import sqrt

import pytest

from elplek.asynchronous_fault import simulate_asynchronous_network_fault
from elplek.asynchronous_motor import solve_asynchronous_motor_equivalent
from elplek.elplek_load_flow import ElplekGenerator, ElplekLoad, solve_elplek_load_flow
from elplek.elplek_prefault import (
    PrefaultAsynchronousMachine,
    load_flow_fault_network,
    load_flow_prefault_state,
    load_flow_three_phase_fault,
)
from elplek.mixed_machine_fault import simulate_mixed_machine_fault
from elplek.model import Branch, Bus, Network, Shunt
from elplek.synchronous_machine import AxisReactanceData, SynchronousMachineParameters

FEEDER = 20_000 / sqrt(3)
MACHINE = SynchronousMachineParameters(
    stator_resistance=0.02,
    d_axis=AxisReactanceData(10.0, 1.5, 1.1, 1.0, 0.03),
    q_axis=AxisReactanceData(10.0, 2.2, 1.1, 0.15, 0.025),
    frequency_hz=50.0,
)
GENERATORS = [
    ElplekGenerator(2, 1e6, FEEDER, complex(0.02, 10.0)),
    ElplekGenerator(3, 5e5, FEEDER, complex(0.02, 10.0)),
]
# The nominal voltage differs from the solved one, so V/I is not the nominal impedance.
LOADS = [ElplekLoad(1, complex(1.5e6, 7e5), FEEDER), ElplekLoad(3, complex(6e5, 4e5), 0.9 * FEEDER)]
FEEDER_IMPEDANCE = complex(0.04, 0.4)
MOTOR = PrefaultAsynchronousMachine(
    3,
    solve_asynchronous_motor_equivalent(
        nominal_voltage_ll=21_000,
        nominal_power=1e6,
        nominal_slip=0.01,
        nominal_power_factor=0.88,
        efficiency=0.95,
        locked_rotor_current_ratio=5.5,
        output_power=8e5,
    ),
)


def _case(generators=GENERATORS, motors=()):
    network = Network()
    for bus_id in (1, 2, 3):
        network.add_bus(Bus(bus_id))
    network.add_branch(Branch(1, 2, 0.5, 4.0))
    network.add_branch(Branch(2, 3, 0.4, 3.0))
    for motor in motors:
        network.shunts.append(Shunt(motor.bus_id, 1 / motor.equivalent.impedance))
    flow = solve_elplek_load_flow(
        network, slack_voltages={1: FEEDER}, generators=generators, loads=LOADS
    )
    state = load_flow_prefault_state(
        network,
        flow,
        feeder_impedances={1: FEEDER_IMPEDANCE},
        generators=generators,
        loads=LOADS,
        asynchronous=motors,
    )
    return network, flow, state


def test_linear_prefault_network_reproduces_the_load_flow() -> None:
    _, flow, state = _case()
    for bus_id, voltage in state.bus_voltages().items():
        assert voltage == pytest.approx(flow.bus_voltages[bus_id], rel=1e-9)
    assert state.source_currents[1:] == pytest.approx(flow.generator_currents)
    assert state.sources[1].voltage == flow.generator_internal_voltages[0]


def test_negligible_fault_keeps_the_machines_at_the_load_flow() -> None:
    _, flow, state = _case()
    fault = load_flow_three_phase_fault(state, 2, [MACHINE, MACHINE], fault_impedance=1e9)
    for sample in simulate_mixed_machine_fault(fault, [0.0, 0.05, 0.5, 2.0]):
        assert sample.synchronous_currents == pytest.approx(flow.generator_currents, rel=1e-3)


def test_bolted_fault_isolates_a_source_on_the_faulted_bus() -> None:
    _, _, state = _case()
    fault = load_flow_three_phase_fault(state, 1, [MACHINE, MACHINE])
    sample = simulate_mixed_machine_fault(fault, [0.0])[0]
    assert sample.feeder_currents[0] == pytest.approx(
        state.sources[0].voltage / FEEDER_IMPEDANCE, rel=1e-6
    )


def test_inconsistent_input_is_rejected() -> None:
    network, flow, state = _case()
    arguments = dict(generators=GENERATORS, loads=LOADS)
    with pytest.raises(ValueError, match="slack buses"):
        load_flow_prefault_state(network, flow, feeder_impedances={2: 1j}, **arguments)
    with pytest.raises(ValueError, match="nonzero"):
        load_flow_prefault_state(network, flow, feeder_impedances={1: 0j}, **arguments)
    with pytest.raises(ValueError, match="loads do not match"):
        load_flow_prefault_state(
            network, flow, feeder_impedances={1: 1j}, generators=GENERATORS, loads=LOADS[:1]
        )
    with pytest.raises(ValueError, match="Unknown fault bus"):
        load_flow_three_phase_fault(state, 9, [MACHINE, MACHINE])
    with pytest.raises(ValueError, match="One set"):
        load_flow_three_phase_fault(state, 2, [MACHINE])
    with pytest.raises(ValueError, match="Rs"):
        load_flow_three_phase_fault(state, 2, [MACHINE, replace(MACHINE, stator_resistance=1.0)])


def test_negligible_fault_keeps_an_asynchronous_machine_near_the_load_flow() -> None:
    _, flow, state = _case(motors=[MOTOR])
    for bus_id, voltage in state.bus_voltages().items():
        assert voltage == pytest.approx(flow.bus_voltages[bus_id], rel=1e-9)
    fault = load_flow_three_phase_fault(state, 2, [MACHINE, MACHINE], fault_impedance=1e9)
    expected = flow.bus_voltages[3] / MOTOR.equivalent.impedance
    for sample in simulate_mixed_machine_fault(fault, [0.0, 0.05, 0.5]):
        assert sample.asynchronous_currents[0] == pytest.approx(expected, rel=0.03)
        assert sample.synchronous_currents == pytest.approx(flow.generator_currents, rel=0.03)


def test_asynchronous_machine_starts_from_the_load_flow_voltage() -> None:
    _, flow, state = _case(generators=[], motors=[MOTOR])
    (parameters,) = load_flow_fault_network(state, 2, frequency_hz=50.0).network.machines
    assert parameters.terminal_voltage == flow.bus_voltages[3]
    assert parameters.terminal_current == pytest.approx(
        flow.bus_voltages[3] / MOTOR.equivalent.impedance
    )
    assert parameters.slip == MOTOR.equivalent.slip


def test_asynchronous_machine_current_decays_without_generators() -> None:
    _, _, state = _case(generators=[], motors=[MOTOR])
    network = load_flow_fault_network(state, 3, frequency_hz=50.0).network
    currents = [abs(i[0]) for i in simulate_asynchronous_network_fault(network, [0.0, 0.1, 2.0])]
    assert currents[0] > currents[1] > currents[2]
    assert currents[2] < 0.01 * currents[0]


def test_unknown_asynchronous_machine_bus_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown asynchronous machine bus"):
        network, flow, _ = _case()
        load_flow_prefault_state(
            network,
            flow,
            feeder_impedances={1: FEEDER_IMPEDANCE},
            generators=GENERATORS,
            loads=LOADS,
            asynchronous=[replace(MOTOR, bus_id=9)],
        )
