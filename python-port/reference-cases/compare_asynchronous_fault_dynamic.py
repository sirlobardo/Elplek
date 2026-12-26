"""Compare a decoupled induction-machine fault contribution with Elplek exports.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_asynchronous_fault_dynamic.py

`sld/asm_motor_fault.sld` has a 20 kV feeder, a 20/6 kV transformer T1, and a
6 kV asynchronous machine Asm1 connected through current transformer CTM to
the fault node. A bolted three-phase fault at that node decouples the machine
from the feeder. Elplek 0.995 ran in dynamic (DYN) mode with no precalculated
initial state, once with Asm1 at +2 MW (motor) and once at -1.5 MW (induction
generator). The prefault terminal voltage and current below are Elplek's
"solve network as such" results for Asm1, read from its result box; the line
voltage angle is shifted by -30 degrees to obtain the phase-a voltage.
"""
from __future__ import annotations

import csv
from cmath import phase, rect
from math import degrees, radians, sqrt
from pathlib import Path

from elplek.asynchronous_fault import (
    elplek_fault_time_grid,
    make_decoupled_asynchronous_machine,
    simulate_decoupled_asynchronous_fault,
)
from elplek.asynchronous_motor import (
    solve_asynchronous_machine_dynamic_parameters,
    solve_asynchronous_motor_equivalent,
)

ROOT = Path(__file__).parent
FREQUENCY_HZ = 50.0
MACHINE = {
    "nominal_voltage_ll": 6_000.0,
    "nominal_power": 2e6,
    "nominal_slip": 0.018,
    "nominal_power_factor": 0.8,
    "efficiency": 0.94,
    "locked_rotor_current_ratio": 5.0,
}
# (output power W, prefault Vab kV magnitude/angle, prefault Ia magnitude/angle)
CASES = {
    "motor": (2e6, (5934.5, 29.3), (253.1, -37.5), "asm_motor_fault_three_phase.csv"),
    "generator": (
        -1.5e6,
        (5951.5, 30.6),
        (201.1, -134.8),
        "asm_generator_fault_three_phase.csv",
    ),
}
# Below this magnitude Elplek's exported angle is not meaningful (it prints 0).
MIN_COMPARED_CURRENT_A = 0.05
MAX_CURRENT_ERROR_A = 0.3
MAX_ANGLE_ERROR_DEG = 0.15
# Feeder 0.04 + j0.4 ohm and T1 0.2 + j2.0 ohm, both on the 20 kV side.
FEEDER_SIDE_CURRENT = (20_000 / sqrt(3)) / complex(0.24, 2.4) * (20 / 6)


def read_reference(name: str, label: str) -> list[tuple[float, complex]]:
    with (ROOT / "exports" / name).open(newline="") as handle:
        return [
            (float(row["time_s"]), rect(float(row["Ia_A"]), radians(float(row["Ia_deg"]))))
            for row in csv.DictReader(handle)
            if row["ct_label"] == label
        ]


def simulate_case(case: str) -> list[complex]:
    output_power, (v_ll, v_angle), (i_mag, i_angle), _ = CASES[case]
    equivalent = solve_asynchronous_motor_equivalent(**MACHINE, output_power=output_power)
    voltage = rect(v_ll / sqrt(3), radians(v_angle - 30))
    current = rect(i_mag, radians(i_angle))
    parameters = solve_asynchronous_machine_dynamic_parameters(
        equivalent,
        frequency_hz=FREQUENCY_HZ,
        terminal_voltage=voltage,
        terminal_current=current,
    )
    model = make_decoupled_asynchronous_machine(
        equivalent, parameters, frequency_hz=FREQUENCY_HZ
    )
    return simulate_decoupled_asynchronous_fault(model, elplek_fault_time_grid())


def compare_case(case: str) -> tuple[float, float, float]:
    reference = read_reference(CASES[case][3], "CTM")
    simulated = simulate_case(case)
    times = elplek_fault_time_grid()
    max_current = max_angle = 0.0
    for (time_s, expected), actual, grid_time in zip(reference, simulated, times):
        if abs(time_s - grid_time) > 5e-4:
            raise AssertionError(f"Time grid mismatch at {time_s} s")
        max_current = max(max_current, abs(abs(actual) - abs(expected)))
        if abs(expected) >= MIN_COMPARED_CURRENT_A:
            difference = degrees(phase(actual / expected))
            max_angle = max(max_angle, abs(difference))
    feeder = read_reference(CASES[case][3], "CT1")
    max_feeder = max(abs(abs(value) - abs(FEEDER_SIDE_CURRENT)) for _, value in feeder)
    return max_current, max_angle, max_feeder


def main() -> None:
    for case in CASES:
        current_error, angle_error, feeder_error = compare_case(case)
        print(
            f"{case}: CTM max error {current_error:.3f} A, {angle_error:.3f} deg; "
            f"CT1 constant within {feeder_error:.1f} A of the feeder fault current"
        )
        assert current_error <= MAX_CURRENT_ERROR_A
        assert angle_error <= MAX_ANGLE_ERROR_DEG
        assert feeder_error <= 10.0


if __name__ == "__main__":
    main()
