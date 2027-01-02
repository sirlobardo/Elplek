"""Compare induction machines on both sides of a Y-D transformer with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_asynchronous_yd_two_machine_fault.py

`sld/asm_yd_two_machine_fault.sld` is `asm_yd_coupled_fault.sld` with the
current transformer CTG and induction generator Asm2 of
`asm_two_machine_fault.sld` (20 kV, 1.5 MVA, slip 0.015, PF 0.85, efficiency
0.95, locked-rotor ratio 6, output -1.2 MW) added on the 20 kV bus B3. Feeder
F1 and Asm2 are on the 20 kV side of the 20/6 kV Y-D transformer T2, Asm1 on
its 6 kV side. Elplek 0.995 solved the prefault network as such and ran a
bolted three-phase fault in dynamic (DYN) mode with no old initial state.

Everything is referred to Asm1's 6 kV base, as in
`compare_asynchronous_yd_coupled_fault.py`: T2's shift is a rotation applied
only to Asm1's displayed values. Asm2 is entered with its data at 6 kV, which
divides its impedances by the square of the ratio and leaves its per-unit
model unchanged.
"""
from __future__ import annotations

import csv
from cmath import phase, rect
from math import degrees, radians, sqrt
from pathlib import Path

import numpy as np

from compare_asynchronous_yd_coupled_fault import (
    BUS,
    FEEDER_IMPEDANCE,
    FEEDER_VOLTAGE,
    FREQUENCY_HZ,
    MACHINE,
    MACHINE_NODE,
    MAGNETIZING,
    RATIO,
    T1_IMPEDANCE,
    T2_IMPEDANCE,
    T2_SHIFT_DEG,
    matches_display,
    node_admittance,
)
from elplek.asynchronous_fault import (
    NodalAsynchronousMachine,
    NodalFeeder,
    elplek_fault_time_grid,
    make_decoupled_asynchronous_machine,
    make_nodal_asynchronous_network,
    simulate_asynchronous_network_fault,
)
from elplek.asynchronous_motor import (
    solve_asynchronous_machine_dynamic_parameters,
    solve_asynchronous_motor_equivalent,
)

ROOT = Path(__file__).parent
EXPORT = "asm_yd_two_machine_fault_three_phase.csv"
GENERATOR = {  # Asm2's SLD data referred to 6 kV
    "nominal_voltage_ll": 6_000.0,
    "nominal_power": 1.5e6,
    "nominal_slip": 0.015,
    "nominal_power_factor": 0.85,
    "efficiency": 0.95,
    "locked_rotor_current_ratio": 6.0,
    "output_power": -1.2e6,
}
# Elplek's result boxes (line voltages lead phase a by 30 degrees)
DISPLAYED_BUS_VOLTAGE = (19946.4, 30.0)
DISPLAYED_FEEDER_CURRENT = (78.83, -71.8)
DISPLAYED_GENERATOR_CURRENT = (43.61, -142.4)
DISPLAYED_MOTOR_VOLTAGE = (5875.5, -1.1)  # 6 kV, shifted frame
DISPLAYED_MOTOR_CURRENT = (250.6, -68.0)
LIMITS = {  # amperes, degrees
    "CTM": (0.05, 0.1),
    "CTG": (0.05, 0.1),
    "CT7": (1.0, 0.1),  # printed with four significant digits
    "CT1": (10.0, 0.1),
}


def read_reference(label: str) -> list[tuple[float, complex]]:
    with (ROOT / "exports" / EXPORT).open(newline="") as handle:
        return [
            (float(row["time_s"]), rect(float(row["Ia_A"]), radians(float(row["Ia_deg"]))))
            for row in csv.DictReader(handle)
            if row["ct_label"] == label
        ]


def simulate() -> dict[str, list[complex]]:
    """Return CTM, CTG, CT7 (20 kV) and CT1 (6 kV) currents at Elplek's times."""
    motor_equivalent = solve_asynchronous_motor_equivalent(**MACHINE)
    generator_equivalent = solve_asynchronous_motor_equivalent(**GENERATOR)
    prefault = node_admittance(faulted=False)
    prefault[BUS, BUS] += 1 / FEEDER_IMPEDANCE + 1 / generator_equivalent.impedance
    prefault[MACHINE_NODE, MACHINE_NODE] += 1 / motor_equivalent.impedance
    injection = np.zeros(3, dtype=complex)
    injection[BUS] = FEEDER_VOLTAGE / FEEDER_IMPEDANCE
    voltages = np.linalg.solve(prefault, injection)
    bus_voltage = complex(voltages[BUS])
    motor_voltage = complex(voltages[MACHINE_NODE])
    motor_current = motor_voltage / motor_equivalent.impedance
    generator_current = bus_voltage / generator_equivalent.impedance
    feeder_current = (FEEDER_VOLTAGE - bus_voltage) / FEEDER_IMPEDANCE
    shift = rect(1, radians(T2_SHIFT_DEG))
    checks = (
        (bus_voltage * RATIO * sqrt(3), DISPLAYED_BUS_VOLTAGE, 30, 1.0),
        (generator_current / RATIO, DISPLAYED_GENERATOR_CURRENT, 0, 0.01),
        (motor_voltage * shift * sqrt(3), DISPLAYED_MOTOR_VOLTAGE, 30, 1.0),
        (motor_current * shift, DISPLAYED_MOTOR_CURRENT, 0, 0.05),
    )
    for value, (magnitude, angle), lead, digits in checks:
        if not matches_display(value, magnitude, angle - lead, digits):
            raise AssertionError("prefault state differs from Elplek's result boxes")
    # F1's box also carries T1's magnetizing current, which the model leaves
    # out: T1 has no open-circuit current in the SLD and Elplek warns that it
    # uses a default. The difference is about 1 A and almost purely reactive.
    missing = rect(DISPLAYED_FEEDER_CURRENT[0], radians(DISPLAYED_FEEDER_CURRENT[1])) - (
        feeder_current / RATIO
    )
    if not (0.9 <= abs(missing) <= 1.1 and abs(degrees(phase(missing / bus_voltage)) + 90) <= 5):
        raise AssertionError("F1's prefault current differs by more than T1's magnetizing current")

    machines = []
    for equivalent, voltage, current in (
        (motor_equivalent, motor_voltage, motor_current),
        (generator_equivalent, bus_voltage, generator_current),
    ):
        parameters = solve_asynchronous_machine_dynamic_parameters(
            equivalent, frequency_hz=FREQUENCY_HZ, terminal_voltage=voltage, terminal_current=current
        )
        machines.append(
            make_decoupled_asynchronous_machine(equivalent, parameters, frequency_hz=FREQUENCY_HZ)
        )
    nodal = make_nodal_asynchronous_network(
        node_admittance(faulted=True),
        [NodalAsynchronousMachine(MACHINE_NODE, machines[0]), NodalAsynchronousMachine(BUS, machines[1])],
        [NodalFeeder(BUS, FEEDER_IMPEDANCE, FEEDER_VOLTAGE)],
    )
    currents = simulate_asynchronous_network_fault(nodal.network, elplek_fault_time_grid())
    result: dict[str, list[complex]] = {"CTM": [], "CTG": [], "CT7": [], "CT1": []}
    for values in currents:
        nodes = nodal.node_voltages(values)
        into_t2 = (nodes[BUS] - nodes[MAGNETIZING]) * 2 / T2_IMPEDANCE
        fault_current = complex(nodes[BUS] / T1_IMPEDANCE)
        result["CTM"].append(complex(into_t2) / RATIO)
        result["CTG"].append(complex(values[1]) / RATIO)
        result["CT1"].append(fault_current)
        result["CT7"].append(fault_current / RATIO)
    return result


def max_errors(
    reference: list[tuple[float, complex]], simulated: list[complex]
) -> tuple[float, float]:
    times = elplek_fault_time_grid()
    max_current = max_angle = 0.0
    for (time_s, expected), actual, grid_time in zip(reference, simulated, times, strict=True):
        if abs(time_s - grid_time) > 5e-4:
            raise AssertionError(f"Time grid mismatch at {time_s} s")
        max_current = max(max_current, abs(abs(actual) - abs(expected)))
        max_angle = max(max_angle, abs(degrees(phase(actual / expected))))
    return max_current, max_angle


def compare() -> dict[str, tuple[float, float]]:
    return {label: max_errors(read_reference(label), values) for label, values in simulate().items()}


def main() -> None:
    for label, (current_error, angle_error) in compare().items():
        print(f"{label}: max error {current_error:.3f} A, {angle_error:.3f} deg")
        current_limit, angle_limit = LIMITS[label]
        assert current_error <= current_limit
        assert angle_error <= angle_limit


if __name__ == "__main__":
    main()
