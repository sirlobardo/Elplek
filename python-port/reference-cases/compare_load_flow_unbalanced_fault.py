"""Compare unbalanced faults that start from a load flow with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_unbalanced_fault.py

The case is `sld/lf_asm_prefault_fault.sld` (one feeder, one generator and one
induction motor, short on B3). Elplek 0.995 ran "Load Flow calculation" and
then, in dynamic (DYN) mode, its line-to-earth, line-to-line-to-earth and
line-to-line faults with "use old initial state", and all three again with
"calculate initial st.". Phases a, b and c and the sequence components were
selected with the toolbar's phase button.

Values are compared as vectors, because the currents of the healthy phases are
small differences of large sequence currents. Beyond the 0.05 degrees of the
displayed angles, G1 and CT1 differ by up to 8.2 A, F1 by 2.4 A and the motor
by 0.9 A at t = 0; from 0.049 s on nothing is left. The three-phase fault of
this case also differs only at first, for a cause not identified (see
`compare_load_flow_asm_prefault_fault.py`). The fault current itself is not
displayed by Elplek and was not compared. Elplek's "internal voltage" of G1 is
left out of these boxes.
"""
from __future__ import annotations

import sys
from cmath import rect
from dataclasses import replace
from math import radians
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_load_flow_asm_prefault_fault import (  # noqa: E402
    MOTOR,
    nominal_state,
    prefault_state,
    solve_load_flow,
)
from compare_load_flow_asm_prefault_fault import (  # noqa: E402
    network as positive_sequence_network,
)
from compare_load_flow_prefault_fault import _LEAD, B1, B3, LOADS, MAGNETIZING  # noqa: E402
from compare_sync_yd_generator_fault import GENERATOR  # noqa: E402
from elplek.asynchronous_fault import elplek_fault_time_grid  # noqa: E402
from elplek.elplek_output_voltages import elplek_nominal_load_admittance  # noqa: E402
from elplek.elplek_prefault import LoadFlowPrefaultState  # noqa: E402
from elplek.elplek_unbalanced_fault import (  # noqa: E402
    ELPLEK_UNGROUNDED_NEUTRAL,
    SourceSequenceImpedances,
    asynchronous_machine_shunt,
    asynchronous_negative_sequence_impedance,
    load_flow_unbalanced_fault,
)
from elplek.mixed_machine_fault import simulate_mixed_machine_fault  # noqa: E402
from elplek.model import Network  # noqa: E402
from elplek.symmetrical_components import sequence_to_phase_currents  # noqa: E402

FEEDER = SourceSequenceImpedances(negative=0.04 + 0.4j, zero=0.16 + 1.6j)
UNEARTHED_GENERATOR = SourceSequenceImpedances(
    negative=0.002 + 0.11j, zero=0.002 + 3 * ELPLEK_UNGROUNDED_NEUTRAL
)
COMPONENTS = ("a", "b", "c", "pos", "neg", "zero")

# Elplek's result boxes: (time, component) -> {quantity: (magnitude, angle)}.
# "V" values are line voltages; "motor" is the current transformer CTA.
_Boxes = dict[tuple[float, str], dict[str, tuple[float, float]]]
FROM_LOAD_FLOW: dict[str, _Boxes] = {
    "single_line_to_ground": {
        (0, "a"): {
            "G1 V": (5482.3, 32.2), "G1": (3806.1, -85.3),
            "F1 V": (15625.6, 39.8), "F1": (13871.8, -83.5),
            "CT1": (3725.4, 91.0), "motor": (117.4, 18.1),
        },
        (0, "b"): {
            "G1 V": (6001.0, -90.6), "G1": (1849.2, 101.1),
            "F1 V": (20000.6, -90.0), "F1": (706.4, -96.8),
            "CT1": (2040.0, -88.5), "motor": (197.1, -132.7),
        },
        (0, "c"): {
            "G1 V": (5517.0, 146.0), "G1": (1979.1, 88.8),
            "F1 V": (15621.2, 140.2), "F1": (370.6, -87.8),
            "CT1": (1685.6, -89.5), "motor": (110.6, 78.5),
        },
        (0, "pos"): {
            "G1 V": (5661.5, 29.2), "G1": (2022.3, -84.2),
            "F1 V": (16930.6, 30.0), "F1": (4488.4, -82.0),
            "CT1": (1875.5, 87.9), "motor": (131.6, -11.7),
        },
        (0, "neg"): {
            "G1 V": (340.1, 152.5), "G1": (1784.6, -86.5),
            "F1 V": (3070.0, 150.0), "F1": (4409.2, -84.3),
            "CT1": (1855.5, 94.2), "motor": (65.50, 105.4),
        },
        (0, "zero"): {
            "G1": (0, 0), "F1": (4976.7, -84.3), "CT1": (0, 0), "motor": (0, 0),
        },
        (0.049149, "a"): {"CT1": (3545.1, 90.5), "motor": (121.4, 5.0)},
        (0.241561, "a"): {"CT1": (3379.6, 90.0), "motor": (118.9, -9.0)},
        (1.187245, "a"): {"CT1": (2990.4, 89.6), "motor": (114.7, -9.0)},
        (8.023367, "a"): {"CT1": (2374.1, 89.4), "motor": (109.3, -8.3)},
        (8.023367, "b"): {"CT1": (1826.7, -127.8), "motor": (210.2, -146.7)},
        (8.023367, "c"): {"CT1": (1434.8, -40.4), "motor": (147.6, 62.8)},
    },
    "double_line_to_ground_ab": {
        (0, "a"): {
            "G1 V": (3793.1, 27.5), "G1": (10338.1, -59.9),
            "F1 V": (0, 0), "F1": (25442.3, -64.6),
            "CT1": (10408.3, 119.9), "motor": (210.6, 117.7),
        },
        (0, "b"): {
            "G1 V": (5301.9, -81.7), "G1": (10266.5, 127.9),
            "F1 V": (15595.1, -60.0), "F1": (25321.5, 136.8),
            "CT1": (10595.5, -53.4), "motor": (353.8, -69.0),
        },
        (0, "c"): {
            "G1 V": (5408.0, 139.8), "G1": (1402.9, 36.9),
            "F1 V": (15595.1, 120.0), "F1": (346.9, -176.0),
            "CT1": (1238.0, -155.5), "motor": (146.7, 101.3),
        },
        (0, "pos"): {
            "F1 V": (9003.8, 30.0), "F1": (15870.3, -83.6),
            "CT1": (6665.5, 92.5), "motor": (163.6, 57.5),
        },
        (0, "neg"): {
            "F1 V": (9003.8, -150.0), "F1": (12931.4, -24.3),
            "CT1": (5441.9, 154.2), "motor": (192.1, 165.4),
        },
        (0, "zero"): {
            "G1": (0, 0), "F1": (3232.8, -144.3), "CT1": (0, 0), "motor": (0, 0),
        },
        (0.049149, "b"): {"CT1": (10018.5, -55.6), "motor": (312.6, -84.9)},
        (1.187245, "b"): {"CT1": (8247.6, -62.3), "motor": (237.6, -101.2)},
        (8.023367, "b"): {"CT1": (6443.5, -72.3), "motor": (220.1, -98.0)},
    },
    "line_to_line_ab": {
        (0, "b"): {
            "G1 V": (5476.7, -80.9), "G1": (10238.3, 124.6),
            "F1 V": (17322.0, -60.0), "F1": (24850.2, 126.2),
            "CT1": (10586.8, -56.7), "motor": (362.6, -72.0),
        },
        (0, "c"): {
            "G1 V": (5590.6, 139.2),
            "F1 V": (17322.0, 120.0), "F1": (199.3, 104.0),
            "CT1": (207.7, 128.2), "motor": (173.9, 89.4),
        },
        (0.049149, "b"): {"CT1": (10082.1, -58.8), "motor": (328.3, -86.2)},
        (1.187245, "b"): {"CT1": (8522.4, -65.3), "motor": (260.0, -100.1)},
        (8.023367, "b"): {"CT1": (6923.2, -74.4), "motor": (243.8, -97.3)},
    },
}
FROM_NOMINAL_STATE: dict[str, _Boxes] = {
    "single_line_to_ground": {
        (0, "b"): {
            "G1 V": (5910.3, -91.1), "G1": (1751.7, 95.8),
            "F1 V": (19905.6, -90.4), "F1": (697.2, -102.1),
            "CT1": (1982.8, -94.4), "motor": (194.4, -133.0),
        },
    },
    "double_line_to_ground_ab": {
        (0, "b"): {
            "G1 V": (5214.3, -82.1), "G1": (10062.2, 126.9),
            "F1 V": (15521.0, -60.4), "F1": (25254.7, 136.5),
            "CT1": (10390.3, -54.5), "motor": (351.5, -69.2),
        },
    },
    "line_to_line_ab": {
        (0, "b"): {
            "G1 V": (5388.2, -81.3),
            "F1 V": (17239.8, -60.4), "F1": (24779.4, 125.9),
            "CT1": (10389.2, -57.8), "motor": (360.2, -72.2),
        },
    },
}


def network() -> Network:
    """The load-flow network completed with its negative and zero sequences.

    T1 is Y-Y with both neutrals solidly earthed and R0 = R, X0 = X, so its
    zero-sequence circuit equals the positive one, no-load branch included.
    """
    result = positive_sequence_network()
    result.branches[:] = [
        replace(branch, zero_sequence_impedance=complex(branch.resistance, branch.reactance))
        for branch in result.branches
    ]
    result.shunts[:] = [
        replace(shunt, zero_sequence_admittance=shunt.admittance)
        for shunt in result.shunts
        if shunt.bus_id == MAGNETIZING
    ]
    result.shunts.append(asynchronous_machine_shunt(B1, MOTOR.equivalent))
    result.transformers[:] = [
        replace(
            transformer,
            zero_sequence_impedance=transformer.positive_sequence_impedance,
            zero_sequence_mode="through",
        )
        for transformer in result.transformers
    ]
    return result


def simulate(
    state: LoadFlowPrefaultState, load_admittance: complex, fault_type: str
) -> dict[tuple[float, str], dict[str, complex]]:
    """Return the displayed quantities of each time and component."""
    fault = load_flow_unbalanced_fault(
        state,
        network(),
        B3,
        [GENERATOR],
        fault_type=fault_type,
        source_impedances=[FEEDER, UNEARTHED_GENERATOR],
    )
    motor_negative = asynchronous_negative_sequence_impedance(MOTOR.equivalent)
    results: dict[tuple[float, str], dict[str, complex]] = {}
    for sample in simulate_mixed_machine_fault(fault.machines, elplek_fault_time_grid()):
        sequence = fault.sequence_state(sample)
        high, low = sequence.voltages[B3], sequence.voltages[B1]
        generator = (
            complex(sample.synchronous_currents[0]),
            -low[1] / UNEARTHED_GENERATOR.negative,
            -low[2] / UNEARTHED_GENERATOR.zero,
        )
        feeder = (
            complex(sample.feeder_currents[0]),
            -high[1] / FEEDER.negative,
            -high[2] / FEEDER.zero,
        )
        motor = (complex(sample.asynchronous_currents[0]), low[1] / motor_negative, 0j)
        load = (low[0] * load_admittance, low[1] * load_admittance, 0j)
        quantities = {
            "G1 V": (low[0] * _LEAD, low[1] * _LEAD.conjugate(), 0j),
            "F1 V": (high[0] * _LEAD, high[1] * _LEAD.conjugate(), 0j),
            "G1": generator,
            "F1": feeder,
            "motor": motor,
            # CT1 counts from T1 towards B1
            "CT1": tuple(a + b - c for a, b, c in zip(load, motor, generator, strict=True)),
        }
        for name, (positive, negative, zero) in quantities.items():
            phases = sequence_to_phase_currents(zero, positive, negative)
            for component, value in zip(
                COMPONENTS, (*phases, positive, negative, zero), strict=True
            ):
                key = (round(sample.time_s, 6), component)
                results.setdefault(key, {})[name] = complex(value)
    return results


INITIAL_LIMITS = {"G1 V": 1.5, "F1 V": 0.1, "G1": 9.0, "F1": 2.5, "CT1": 9.0, "motor": 0.9}


def tolerance(name: str, magnitude: float, time: float) -> float:
    """Allowed vector error: a fixed part plus the display's 0.05 degrees."""
    fixed = INITIAL_LIMITS[name] if time == 0 else 0.1
    return fixed + radians(0.05) * magnitude


def compare() -> dict[str, dict[str, tuple[float, float]]]:
    """Return the vector error and its limit for every value read in Elplek."""
    flow = solve_load_flow()
    cases = (
        (
            "from the load flow",
            FROM_LOAD_FLOW,
            prefault_state(flow),
            flow.load_currents[1] / flow.bus_voltages[B1],
        ),
        (
            "from the nominal state",
            FROM_NOMINAL_STATE,
            nominal_state(flow),
            elplek_nominal_load_admittance(LOADS[1]),
        ),
    )
    errors: dict[str, dict[str, tuple[float, float]]] = {}
    for label, references, state, load_admittance in cases:
        for fault_type, boxes in references.items():
            values = simulate(state, load_admittance, fault_type)
            errors[f"{fault_type} {label}"] = {
                f"{name} {component} at {time:.8g} s": (
                    abs(values[time, component][name] - rect(magnitude, radians(angle))),
                    tolerance(name, magnitude, time),
                )
                for (time, component), box in boxes.items()
                for name, (magnitude, angle) in box.items()
            }
    return errors


def main() -> None:
    for case, errors in compare().items():
        print(f"{case}:")
        for name, (error, limit) in errors.items():
            print(f"  {name}: error {error:.4g} (limit {limit:.4g})")
            assert error <= limit, (case, name)


if __name__ == "__main__":
    main()
