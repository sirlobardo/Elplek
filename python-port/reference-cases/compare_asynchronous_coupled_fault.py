"""Compare a feeder-coupled induction-machine fault contribution with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_asynchronous_coupled_fault.py

`sld/asm_coupled_fault.sld` has a 20 kV feeder F1 (0.04 + j0.4 ohm) and a
20 kV asynchronous machine Asm1 behind current transformer CTM on the same bus
B3, which reaches a bolted three-phase fault through T1 (0.2 + j2.0 ohm on the
20 kV side) and CT1. Elplek 0.995 ran in dynamic (DYN) mode with no
precalculated initial state, once with Asm1 at +2 MW (motor) and once at
-1.5 MW (induction generator).

The prefault state is computed from the network (feeder internal voltage
20 kV at 30 degrees line-to-line, Asm1 as its steady-state impedance) instead
of the rounded values in Elplek's result box; it is checked against those
values first. Rounding the displayed values shifts the initial current by
about 0.1 A.
"""
from __future__ import annotations

import csv
from cmath import phase, rect
from math import degrees, radians, sqrt
from pathlib import Path

from elplek.asynchronous_fault import (
    elplek_fault_time_grid,
    make_decoupled_asynchronous_machine,
    make_shared_bus_feeder_coupling,
    simulate_feeder_coupled_asynchronous_fault,
)
from elplek.asynchronous_motor import (
    solve_asynchronous_machine_dynamic_parameters,
    solve_asynchronous_motor_equivalent,
)

ROOT = Path(__file__).parent
FREQUENCY_HZ = 50.0
MACHINE = {
    "nominal_voltage_ll": 20_000.0,
    "nominal_power": 2e6,
    "nominal_slip": 0.018,
    "nominal_power_factor": 0.8,
    "efficiency": 0.94,
    "locked_rotor_current_ratio": 5.0,
}
FEEDER_VOLTAGE = 20_000 / sqrt(3)  # phase a, 0 degrees
FEEDER_IMPEDANCE = complex(0.04, 0.4)
T1_IMPEDANCE = complex(0.2, 2.0)
T1_RATIO = 20 / 6
# (output power W, displayed prefault Vab magnitude/angle, Ia magnitude/angle)
CASES = {
    "motor": (
        2e6,
        (19963.2, 29.9),
        (76.63, -37.0),
        "asm_coupled_motor_fault_three_phase.csv",
    ),
    "generator": (
        -1.5e6,
        (19972.7, 30.1),
        (60.73, -135.3),
        "asm_coupled_generator_fault_three_phase.csv",
    ),
}
MAX_CURRENT_ERROR_A = 0.05
MAX_ANGLE_ERROR_DEG = 0.1
MAX_FAULT_CURRENT_ERROR_A = 10.0  # CT1 is printed with four significant digits


def read_reference(name: str, label: str) -> list[tuple[float, complex]]:
    with (ROOT / "exports" / name).open(newline="") as handle:
        return [
            (float(row["time_s"]), rect(float(row["Ia_A"]), radians(float(row["Ia_deg"]))))
            for row in csv.DictReader(handle)
            if row["ct_label"] == label
        ]


def simulate_case(case: str) -> tuple[list[complex], list[complex]]:
    """Return Asm1 currents and the T1 fault-side current at Elplek's times."""
    output_power, (v_ll, v_angle), (i_mag, i_angle), _ = CASES[case]
    equivalent = solve_asynchronous_motor_equivalent(**MACHINE, output_power=output_power)
    current = FEEDER_VOLTAGE / (FEEDER_IMPEDANCE + equivalent.impedance)
    voltage = FEEDER_VOLTAGE - FEEDER_IMPEDANCE * current
    displayed_voltage = rect(v_ll / sqrt(3), radians(v_angle - 30))
    displayed_current = rect(i_mag, radians(i_angle))
    if abs(voltage - displayed_voltage) > 5 or abs(current - displayed_current) > 0.1:
        raise AssertionError(f"{case}: prefault state differs from Elplek's result box")
    parameters = solve_asynchronous_machine_dynamic_parameters(
        equivalent,
        frequency_hz=FREQUENCY_HZ,
        terminal_voltage=voltage,
        terminal_current=current,
    )
    machine = make_decoupled_asynchronous_machine(
        equivalent, parameters, frequency_hz=FREQUENCY_HZ
    )
    model = make_shared_bus_feeder_coupling(
        machine,
        feeder_impedance=FEEDER_IMPEDANCE,
        shared_impedance=T1_IMPEDANCE,
        feeder_voltage=FEEDER_VOLTAGE,
    )
    machine_currents = simulate_feeder_coupled_asynchronous_fault(
        model, elplek_fault_time_grid()
    )
    fault_currents = [
        (model.coupling.feeder_current(value) - value) * T1_RATIO
        for value in machine_currents
    ]
    return machine_currents, fault_currents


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


def compare_case(case: str) -> tuple[float, float, float, float]:
    machine, fault = simulate_case(case)
    name = CASES[case][3]
    current_error, angle_error = max_errors(read_reference(name, "CTM"), machine)
    fault_error, fault_angle = max_errors(read_reference(name, "CT1"), fault)
    return current_error, angle_error, fault_error, fault_angle


def main() -> None:
    for case in CASES:
        current_error, angle_error, fault_error, fault_angle = compare_case(case)
        print(
            f"{case}: CTM max error {current_error:.3f} A, {angle_error:.3f} deg; "
            f"CT1 max error {fault_error:.1f} A, {fault_angle:.3f} deg"
        )
        assert current_error <= MAX_CURRENT_ERROR_A
        assert angle_error <= MAX_ANGLE_ERROR_DEG
        assert fault_error <= MAX_FAULT_CURRENT_ERROR_A
        assert fault_angle <= MAX_ANGLE_ERROR_DEG


if __name__ == "__main__":
    main()
