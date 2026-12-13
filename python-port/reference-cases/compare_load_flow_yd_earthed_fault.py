"""Compare unbalanced faults across a Y-D transformer with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_yd_earthed_fault.py

The network is the one of `compare_load_flow_unbalanced_fault.py` with T1
replaced by an earthed-wye/delta transformer and G1 earthed through
0.4 + j0.2 ohm. Elplek 0.995 ran "Load Flow calculation" and then, in dynamic
(DYN) mode with "use old initial state", its line-to-earth,
line-to-line-to-earth and line-to-line faults, first with the short on B3
(20 kV, the wye side) and then on B1 (6 kV, the delta side).

The diagram was built on screen in Elplek by editing
`sld/lf_asm_prefault_fault.sld`. `sld/lf_yd_earthed_fault.sld` holds the same
parameters but was written by a script and has not been opened in Elplek.

Values are compared as vectors, as in the Y-Y case. "neutral" is the box of
G1's earthing impedance and "fault" the box of the short circuit, which Elplek
fills in here only for the short on B1; the port's fault current had not been
compared from a load flow before.

Beyond the 0.05 degrees of the displayed angles, the fault, neutral and 20 kV
voltage values leave nothing. At t = 0 G1 differs by up to 5.9 A, CT1 by 3.2 A,
F1 and CT7 by 2.3 A, the motor by 1.7 A and G1's voltage by 0.4 V. Unlike in
the Y-Y case, the line-to-earth fault on B1 keeps a difference later: 1.7 A at
the motor at 0.049 s and 1.1 A at 8 s. It is in the motor's positive-sequence
current. The one at 8 s comes from T1's phase shift, which this network keeps in
the impedances between machines; `compare_sld_dynamic_fault.py` takes it out as
Elplek does and leaves 0.05 A. The cause of the one at first is not identified.
"""
from __future__ import annotations

import sys
from cmath import rect
from dataclasses import replace
from math import radians, sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_load_flow_asm_prefault_fault import MOTOR  # noqa: E402
from compare_load_flow_prefault_fault import (  # noqa: E402
    _LEAD,
    B1,
    B3,
    FEEDER_IMPEDANCE,
    FEEDER_PHASE,
    GENERATORS,
    LOADS,
    MAGNETIZING,
    RATIO,
)
from compare_load_flow_unbalanced_fault import COMPONENTS, FEEDER  # noqa: E402
from compare_sync_yd_generator_fault import GENERATOR  # noqa: E402
from elplek.asynchronous_fault import elplek_fault_time_grid  # noqa: E402
from elplek.elplek_load_flow import solve_elplek_load_flow  # noqa: E402
from elplek.elplek_prefault import load_flow_prefault_state  # noqa: E402
from elplek.elplek_unbalanced_fault import (  # noqa: E402
    SourceSequenceImpedances,
    asynchronous_machine_shunt,
    asynchronous_negative_sequence_impedance,
    load_flow_unbalanced_fault,
)
from elplek.mixed_machine_fault import simulate_mixed_machine_fault  # noqa: E402
from elplek.model import Branch, Bus, Network, Shunt, Transformer  # noqa: E402
from elplek.symmetrical_components import sequence_to_phase_currents  # noqa: E402

# T1 in ohms of the 20 kV side: X 2, R 0.2, X0 1.6, R0 0.3, neutral 0.5 + j0.5,
# no-load current 1 A.
_R, _X, _R0, _X0, _NEUTRAL = 0.2, 2.0, 0.3, 1.6, 0.5 + 0.5j
_NO_LOAD_REACTANCE = 20000 / sqrt(3) / 1.0
EARTHING = 0.4 + 0.2j
EARTHED_GENERATOR = SourceSequenceImpedances(
    negative=0.002 + 0.11j, zero=0.002 + 0.05j + 3 * EARTHING
)
# G1 is set to -30 degrees, the shift of T1's delta side.
YD_GENERATORS = [replace(GENERATORS[0], angle_deg=-30.0)]

LOAD_FLOW_BOXES = {
    "G1 V": (6000.0, -120.6), "G1 E": (6395.8, -119.1), "G1": (246.6, 142.4),
    "F1": (199.5, -136.8), "CT7": (61.32, -115.1), "CT1": (204.7, -144.1),
    "motor": (170.5, 178.1),
}

_Boxes = dict[tuple[float, str], dict[str, tuple[float, float]]]
# (faulted bus, fault type) -> (time, component) -> quantity -> (magnitude, angle)
FAULT_BOXES: dict[tuple[str, str], _Boxes] = {
    (B3, "single_line_to_ground"): {
        (0, "a"): {
            "G1 V": (5152.9, -1.9), "G1": (4137.9, -82.8),
            "F1 V": (14240.8, 41.7), "F1": (15590.3, -81.2),
            "CT7": (3328.5, 108.6), "CT1": (3946.6, 96.3), "motor": (37.15, -26.2),
        },
        (0, "b"): {
            "G1 V": (5749.1, -117.2), "G1": (4079.5, 100.6),
            "F1 V": (20000.7, -90.0), "F1": (1300.2, 135.0),
            "CT7": (1305.3, 129.2), "CT1": (4152.2, -83.7), "motor": (179.0, -133.3),
        },
        (0, "c"): {
            "G1 V": (5852.2, 115.5), "G1": (250.0, 22.4),
            "F1 V": (14972.9, 135.3), "F1": (1496.4, 123.3),
            "CT7": (1395.7, 126.8), "CT1": (205.6, 96.9), "motor": (171.8, 58.6),
        },
        (0, "pos"): {
            "G1 V": (5576.8, -1.2), "G1": (2492.8, -110.5),
            "F1 V": (16146.1, 28.9), "F1": (5650.6, -77.9),
            "CT7": (701.5, 93.8), "CT1": (2341.2, 63.8), "motor": (119.0, -35.7),
        },
        (0, "neg"): {
            "G1 V": (428.7, -172.9), "G1": (2249.8, -51.9),
            "F1 V": (3869.9, 154.6), "F1": (5558.1, -79.7),
            "CT7": (701.9, 98.8), "CT1": (2339.2, 128.8), "motor": (82.57, 140.0),
        },
        (0, "zero"): {
            "G1": (0, 0), "F1": (4416.7, -87.2), "CT7": (1981.3, 117.3),
            "CT1": (0, 0), "motor": (0, 0), "neutral": (0, 0),
        },
        (0.049149, "a"): {
            "CT7": (3251.8, 108.5), "CT1": (3713.1, 97.1), "motor": (58.34, -60.2),
        },
        (8.023367, "a"): {
            "CT7": (2788.7, 110.3), "CT1": (2540.4, 113.5), "motor": (73.96, -88.1),
        },
    },
    (B3, "double_line_to_ground_ab"): {
        (0, "a"): {
            "G1 V": (4400.7, -12.9), "G1": (6346.9, -70.4),
            "F1 V": (0, 0), "F1": (25675.6, -65.3),
            "CT7": (4042.9, 101.5), "CT1": (6224.5, 110.0), "motor": (51.42, 132.5),
        },
        (0, "b"): {
            "G1 V": (4300.8, -110.9),
            "F1 V": (14982.6, -61.0), "F1": (25236.0, 137.7),
            "CT7": (2947.1, -26.1), "CT1": (12107.2, -56.7), "motor": (325.5, -66.5),
        },
        (0, "c"): {
            "G1 V": (5706.5, 118.9),
            "F1 V": (14982.6, 119.0), "F1": (1089.1, 74.2),
            "CT7": (971.8, 71.9), "CT1": (6215.4, 136.5), "motor": (277.4, 110.0),
        },
    },
    (B3, "line_to_line_ab"): {
        (0, "b"): {
            "G1 V": (4378.1, -109.2),
            "F1 V": (17322.0, -60.0), "F1": (24850.3, 126.2),
            "CT7": (3176.0, -56.7), "CT1": (12106.0, -56.7), "motor": (325.1, -66.4),
        },
        (0, "c"): {
            "G1 V": (6003.2, 119.4), "G1": (5868.4, -54.0),
            "F1 V": (17322.0, 120.0), "F1": (199.3, 104.0),
            "CT7": (62.16, 127.3), "CT1": (6232.2, 123.4), "motor": (306.2, 102.0),
        },
    },
    (B1, "single_line_to_ground"): {
        (0, "a"): {
            "G1 V": (5536.2, -2.7), "G1": (5706.4, -66.3),
            "F1 V": (19837.9, 30.1), "F1": (566.3, -47.1),
            "CT7": (436.2, -53.8), "CT1": (1738.0, -57.0), "motor": (60.10, -77.1),
            "neutral V": (3214.8, 142.7), "neutral": (7188.5, -63.8),
            "fault": (7188.5, -63.8),
        },
        (0, "b"): {
            "G1 V": (6000.6, -120.6), "G1": (626.7, -69.0),
            "F1 V": (20064.7, -90.4), "F1": (199.0, -136.7),
            "CT7": (60.99, -114.6), "CT1": (785.9, 133.8), "motor": (142.9, -163.6),
            "fault": (0, 0),
        },
        (0, "c"): {
            "G1 V": (5966.5, 114.5), "G1": (914.6, -44.5),
            "F1 V": (19804.7, 149.2), "F1": (601.5, 113.6),
            "CT7": (469.0, 119.7), "CT1": (977.2, 114.3), "motor": (158.4, 38.6),
            "fault": (0, 0),
        },
        (0, "zero"): {
            "G1": (2396.2, -63.8), "F1": (0, 0), "CT7": (0, 0), "CT1": (0, 0),
            "motor": (0, 0), "fault": (2396.2, -63.8),
        },
        (0.049149, "a"): {
            "CT7": (506.5, -47.5), "CT1": (2031.7, -55.6), "motor": (75.75, -71.6),
        },
        (8.023367, "a"): {
            "CT7": (737.0, -48.1), "CT1": (2757.8, -62.9), "motor": (105.7, -72.4),
        },
    },
    (B1, "double_line_to_ground_ab"): {
        (0, "a"): {
            "G1 V": (0, 0), "G1": (28951.2, -91.3),
            "F1 V": (17604.7, 34.7), "F1": (4854.2, -82.9),
            "CT7": (4790.2, -84.1), "CT1": (14103.3, -84.6), "motor": (847.6, 97.6),
            "neutral V": (1677.8, 86.3), "neutral": (3751.6, -120.3),
            "fault": (43757.5, -88.9),
        },
        (0, "b"): {
            "G1 V": (5126.5, -91.9), "G1": (26026.7, 92.7),
            "F1 V": (19953.7, -90.2), "F1": (2184.5, 100.5),
            "CT7": (2252.5, 97.4), "CT1": (13551.2, 96.3), "motor": (971.7, -87.7),
            "fault": (40601.4, 93.8),
        },
        (0, "c"): {
            "G1 V": (5126.5, 88.1), "G1": (294.4, -84.6),
            "F1 V": (17498.6, 145.4), "F1": (2676.7, 94.3),
            "CT7": (2539.1, 94.6), "CT1": (595.1, 73.9), "motor": (150.0, 60.6),
            "fault": (0, 0),
        },
        (0.049149, "c"): {
            "CT7": (2574.4, 86.1), "CT1": (1764.9, 23.9), "motor": (362.4, 34.7),
        },
        (8.023367, "c"): {
            "CT7": (3023.6, 59.2), "CT1": (6955.4, 6.8), "motor": (361.4, 17.8),
        },
    },
    (B1, "line_to_line_ab"): {
        (0, "a"): {
            "G1 V": (0, 0), "G1": (27522.3, -89.6),
            "F1 V": (17588.8, 34.8), "F1": (4854.2, -82.9),
            "CT7": (4790.2, -84.1), "CT1": (13931.7, -84.1), "motor": (834.3, 98.1),
            "fault": (42167.1, -87.6),
        },
        (0, "b"): {
            "G1 V": (5197.4, -90.6), "G1": (27421.7, 90.8),
            "F1 V": (20000.8, -90.0), "F1": (2268.8, 98.8),
            "CT7": (2340.7, 95.9), "CT1": (13721.9, 95.9), "motor": (985.0, -88.1),
            "fault": (42167.1, 92.4),
        },
        (0, "c"): {
            "G1 V": (5197.4, 89.4), "G1": (248.9, 24.4),
            "F1 V": (17541.3, 145.4), "F1": (2587.3, 95.6),
            "CT7": (2449.5, 95.9), "CT1": (209.8, 96.9), "motor": (179.5, 62.0),
            "fault": (0, 0), "neutral": (0, 0),
        },
    },
}


def network() -> Network:
    """The feeder-transformer-generator network in all three sequences.

    In the zero sequence T1 is an earth path on the 20 kV side of
    R0 + jX0 + 3 Zn and an open circuit on the 6 kV side.
    """
    result = Network()
    for bus in (B3, MAGNETIZING, B1):
        result.add_bus(Bus(bus))
    result.add_branch(
        Branch(
            B3, MAGNETIZING, _R, _X / 2,
            zero_sequence_impedance=_R0 + 1j * _X0 / 2 + 3 * _NEUTRAL,
        )
    )
    magnetizing = 1 / (1j * (_NO_LOAD_REACTANCE - _X / 2))
    result.shunts.append(
        Shunt(MAGNETIZING, magnetizing, zero_sequence_admittance=magnetizing * _X / _X0)
    )
    result.shunts.append(asynchronous_machine_shunt(B1, MOTOR.equivalent))
    leakage = 1j * _X / 2 / RATIO**2
    result.transformers.append(
        Transformer(
            MAGNETIZING, B1, leakage, leakage,
            zero_sequence_impedance=leakage * _X0 / _X,
            from_connection="grounded_wye",
            to_connection="delta",
            vector_group_clock=1,
            tap_ratio=RATIO,
        )
    )
    return result


def solve_load_flow():
    return solve_elplek_load_flow(
        network(),
        slack_voltages={B3: FEEDER_PHASE},
        generators=YD_GENERATORS,
        loads=LOADS,
    )


def simulate(flow, faulted_bus: str, fault_type: str):
    """Return the displayed quantities of each time and component."""
    net = network()
    state = load_flow_prefault_state(
        net,
        flow,
        feeder_impedances={B3: FEEDER_IMPEDANCE},
        generators=YD_GENERATORS,
        loads=LOADS,
        asynchronous=[MOTOR],
    )
    fault = load_flow_unbalanced_fault(
        state,
        net,
        faulted_bus,
        [GENERATOR],
        fault_type=fault_type,
        source_impedances=[FEEDER, EARTHED_GENERATOR],
    )
    motor_negative = asynchronous_negative_sequence_impedance(MOTOR.equivalent)
    high_load = flow.load_currents[0] / flow.bus_voltages[B3]
    low_load = flow.load_currents[1] / flow.bus_voltages[B1]
    nothing = (0j, 0j, 0j)
    results: dict[tuple[float, str], dict[str, complex]] = {}
    for sample in simulate_mixed_machine_fault(fault.machines, elplek_fault_time_grid()):
        sequence = fault.sequence_state(sample)
        high, low = sequence.voltages[B3], sequence.voltages[B1]
        generator = (
            complex(sample.synchronous_currents[0]),
            -low[1] / EARTHED_GENERATOR.negative,
            -low[2] / EARTHED_GENERATOR.zero,
        )
        feeder = (
            complex(sample.feeder_currents[0]),
            -high[1] / FEEDER.negative,
            -high[2] / FEEDER.zero,
        )
        motor = (complex(sample.asynchronous_currents[0]), low[1] / motor_negative, 0j)
        short = (
            sequence.fault.positive_current,
            sequence.fault.negative_current,
            sequence.fault.zero_current,
        )
        high_short = short if faulted_bus == B3 else nothing
        low_short = short if faulted_bus == B1 else nothing
        quantities = {
            "G1 V": (low[0] * _LEAD, low[1] * _LEAD.conjugate(), 0j),
            "F1 V": (high[0] * _LEAD, high[1] * _LEAD.conjugate(), 0j),
            "G1": generator,
            "F1": feeder,
            "motor": motor,
            "fault": short,
            # CT7 counts from B3 towards T1, CT1 from T1 towards B1.
            "CT7": (
                feeder[0] - high_short[0] - high[0] * high_load,
                feeder[1] - high_short[1] - high[1] * high_load,
                feeder[2] - high_short[2],
            ),
            "CT1": (
                low[0] * low_load + motor[0] + low_short[0] - generator[0],
                low[1] * low_load + motor[1] + low_short[1] - generator[1],
                low_short[2] - generator[2],
            ),
        }
        for name, (positive, negative, zero) in quantities.items():
            phases = sequence_to_phase_currents(zero, positive, negative)
            for component, value in zip(
                COMPONENTS, (*phases, positive, negative, zero), strict=True
            ):
                key = (round(sample.time_s, 6), component)
                results.setdefault(key, {})[name] = complex(value)
        for component in COMPONENTS:
            box = results[round(sample.time_s, 6), component]
            box["neutral"] = complex(3 * generator[2])
            box["neutral V"] = complex(-3 * generator[2] * EARTHING)
    return results


def compare_load_flow(flow) -> dict[str, tuple[float, float]]:
    """Return the vector error and limit of each load-flow box (phase b)."""
    low, high = flow.bus_voltages[B1], flow.bus_voltages[B3]
    feeder = (flow.slack_powers[B3] / high).conjugate()
    generator = flow.generator_currents[0]
    motor = low / MOTOR.equivalent.impedance
    values = {
        "G1 V": low * _LEAD,
        "G1 E": flow.generator_internal_voltages[0] * _LEAD,
        "G1": generator,
        "F1": feeder,
        "CT7": feeder - flow.load_currents[0],
        "CT1": flow.load_currents[1] + motor - generator,
        "motor": motor,
    }
    phase_b = rect(1, radians(-120))
    errors = {}
    for name, (magnitude, angle) in LOAD_FLOW_BOXES.items():
        error = abs(values[name] * phase_b - rect(magnitude, radians(angle)))
        errors[name] = (error, 0.1 + radians(0.05) * magnitude)
    return errors


# Fixed part of the allowed vector error, beyond the 0.05 degrees of the
# displayed angles.
INITIAL_LIMITS = {
    "G1 V": 0.5, "F1 V": 0.1, "G1": 6.0, "F1": 2.3, "CT7": 2.3, "CT1": 3.2,
    "motor": 1.7, "fault": 0.1, "neutral": 0.1, "neutral V": 0.1,
}
LATER_LIMITS = {"CT7": 0.9, "CT1": 3.0, "motor": 1.7}


def compare() -> dict[str, dict[str, tuple[float, float]]]:
    """Return the vector error and its limit for every value read in Elplek."""
    flow = solve_load_flow()
    errors = {"load flow": compare_load_flow(flow)}
    for (bus, fault_type), boxes in FAULT_BOXES.items():
        values = simulate(flow, bus, fault_type)
        case = errors[f"{fault_type} on {'B3' if bus == B3 else 'B1'}"] = {}
        for (time, component), box in boxes.items():
            fixed = INITIAL_LIMITS if time == 0 else LATER_LIMITS
            for name, (magnitude, angle) in box.items():
                error = abs(values[time, component][name] - rect(magnitude, radians(angle)))
                case[f"{name} {component} at {time:.8g} s"] = (
                    error,
                    fixed[name] + radians(0.05) * magnitude,
                )
    return errors


def main() -> None:
    for case, errors in compare().items():
        print(f"{case}:")
        for name, (error, limit) in errors.items():
            print(f"  {name}: error {error:.4g} (limit {limit:.4g})")
            assert error <= limit, (case, name)


if __name__ == "__main__":
    main()
