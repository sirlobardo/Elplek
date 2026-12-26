"""Starting an unbalanced dynamic fault from a load flow."""
from __future__ import annotations

from math import sqrt

import numpy as np
import pytest

from elplek.asynchronous_motor import solve_asynchronous_motor_equivalent
from elplek.elplek_load_flow import ElplekGenerator, ElplekLoad, solve_elplek_load_flow
from elplek.elplek_prefault import PrefaultAsynchronousMachine, load_flow_prefault_state
from elplek.elplek_unbalanced_fault import (
    ELPLEK_UNGROUNDED_NEUTRAL,
    SourceSequenceImpedances,
    asynchronous_machine_shunt,
    asynchronous_negative_sequence_impedance,
    load_flow_unbalanced_fault,
)
from elplek.mixed_machine_fault import simulate_mixed_machine_fault
from elplek.model import Branch, Bus, Network
from elplek.symmetrical_components import sequence_to_phase_currents
from elplek.synchronous_machine import AxisReactanceData, SynchronousMachineParameters

FEEDER = 20_000 / sqrt(3)
MACHINE = SynchronousMachineParameters(
    stator_resistance=0.02,
    d_axis=AxisReactanceData(10.0, 1.5, 1.1, 1.0, 0.03),
    q_axis=AxisReactanceData(10.0, 2.2, 1.1, 0.15, 0.025),
    frequency_hz=50.0,
)
GENERATORS = [ElplekGenerator(2, 1e6, FEEDER, complex(0.02, 10.0))]
LOADS = [ElplekLoad(2, complex(6e5, 4e5), 0.9 * FEEDER)]
MOTOR = solve_asynchronous_motor_equivalent(
    nominal_voltage_ll=21_000,
    nominal_power=1e6,
    nominal_slip=0.01,
    nominal_power_factor=0.88,
    efficiency=0.95,
    locked_rotor_current_ratio=5.5,
    output_power=8e5,
)
SOURCE_IMPEDANCES = [
    SourceSequenceImpedances(complex(0.04, 0.4), complex(0.16, 1.6)),
    SourceSequenceImpedances(complex(0.02, 1.1), 0.02 + 3 * ELPLEK_UNGROUNDED_NEUTRAL),
]
LINE, LINE_ZERO = complex(0.5, 4.0), complex(1.5, 12.0)


def _fault(fault_type: str, fault_impedance: complex = 0j, bus_id: int = 2):
    network = Network()
    for item in (1, 2):
        network.add_bus(Bus(item))
    network.add_branch(Branch(1, 2, LINE.real, LINE.imag, zero_sequence_impedance=LINE_ZERO))
    network.shunts.append(asynchronous_machine_shunt(2, MOTOR))
    flow = solve_elplek_load_flow(
        network, slack_voltages={1: FEEDER}, generators=GENERATORS, loads=LOADS
    )
    state = load_flow_prefault_state(
        network,
        flow,
        feeder_impedances={1: complex(0.04, 0.4)},
        generators=GENERATORS,
        loads=LOADS,
        asynchronous=[PrefaultAsynchronousMachine(2, MOTOR)],
    )
    fault = load_flow_unbalanced_fault(
        state,
        network,
        bus_id,
        [MACHINE],
        fault_type=fault_type,
        source_impedances=SOURCE_IMPEDANCES,
        fault_impedance=fault_impedance,
    )
    samples = simulate_mixed_machine_fault(fault.machines, [0.0, 0.01, 0.2, 2.0])
    return flow, fault, [(sample, fault.sequence_state(sample)) for sample in samples]


def _phases(values):
    positive, negative, zero = values
    return np.array(sequence_to_phase_currents(zero, positive, negative))


@pytest.mark.parametrize("bus_id", [1, 2])
def test_faulted_phases_meet_the_fault_conditions(bus_id: int) -> None:
    for fault_type, faulted in (
        ("single_line_to_ground", [0]),
        ("line_to_line_ab", [0, 1]),
        ("double_line_to_ground_ab", [0, 1]),
    ):
        _, _, results = _fault(fault_type, bus_id=bus_id)
        for _, sequence in results:
            voltages = _phases(sequence.voltages[bus_id])
            currents = np.array(sequence.fault.phase_currents)
            scale = abs(currents).max()
            healthy = [phase for phase in range(3) if phase not in faulted]
            assert abs(currents[healthy]).max() < 1e-9 * scale
            if fault_type == "line_to_line_ab":
                assert abs(voltages[0] - voltages[1]) < 1e-6 * FEEDER
                assert abs(currents.sum()) < 1e-9 * scale
            else:
                assert abs(voltages[faulted]).max() < 1e-6 * FEEDER


def test_feeder_phase_currents_balance_at_its_bus() -> None:
    _, _, results = _fault("single_line_to_ground")
    for sample, sequence in results:
        near, far = np.array(sequence.voltages[1]), np.array(sequence.voltages[2])
        line = (near - far) / np.array([LINE, LINE, LINE_ZERO])
        feeder = np.array(
            [
                sample.feeder_currents[0],
                -near[1] / SOURCE_IMPEDANCES[0].negative,
                -near[2] / SOURCE_IMPEDANCES[0].zero,
            ]
        )
        assert line == pytest.approx(feeder, rel=1e-6)


def test_earth_current_returns_through_the_feeder_only() -> None:
    _, fault, _ = _fault("single_line_to_ground")
    assert fault.zero_impedance == pytest.approx(LINE_ZERO + complex(0.16, 1.6), rel=1e-4)


def test_negligible_fault_keeps_the_load_flow() -> None:
    flow, _, results = _fault("single_line_to_ground", fault_impedance=1e9)
    for sample, sequence in results:
        # After t = 0 the machine equations drift, whatever the fault impedance
        limits = (1e-6, 1e-7) if sample.time_s == 0 else (1e-3, 1e-4)
        assert sample.synchronous_currents == pytest.approx(
            flow.generator_currents, rel=limits[0]
        )
        assert sequence.voltages[2][0] == pytest.approx(flow.bus_voltages[2], rel=limits[1])


def test_negative_sequence_motor_impedance_follows_elplek() -> None:
    # Znegseq of twoshort.pas, written out
    slip, r2, x2, x3 = 2 - MOTOR.slip, MOTOR.rotor_resistance, MOTOR.rotor_reactance, (
        MOTOR.magnetizing_reactance
    )
    divisor = slip**2 * (x2 + x3) ** 2 + r2**2
    expected = complex(
        slip * x3**2 * r2 / divisor + MOTOR.stator_resistance,
        -(slip**2) * x3**2 * (x2 + x3) / divisor + MOTOR.stator_reactance + x3,
    )
    assert asynchronous_negative_sequence_impedance(MOTOR) == pytest.approx(expected)


def test_invalid_input_is_rejected() -> None:
    with pytest.raises(ValueError, match="fault_type"):
        _fault("line_to_line_bc")
    with pytest.raises(ValueError, match="Unknown fault bus"):
        _fault("single_line_to_ground", bus_id=9)
    with pytest.raises(ValueError, match="nonzero"):
        SourceSequenceImpedances(0j, 1j)
