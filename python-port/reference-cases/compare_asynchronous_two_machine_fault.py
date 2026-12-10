"""Compare two coupled induction machines and a feeder with Elplek exports.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_asynchronous_two_machine_fault.py

`sld/asm_two_machine_fault.sld` extends `asm_coupled_fault.sld` with a second
20 kV asynchronous machine Asm2 (1.5 MW nameplate, running as a -1.2 MW
induction generator) behind current transformer CTG on bus B3. Asm1 (+2 MW
motor, CTM), Asm2 and feeder F1 (0.04 + j0.4 ohm) all feed a bolted
three-phase fault through T1 (0.2 + j2.0 ohm on the 20 kV side) and CT1. The
machines turn at different speeds, so the machine-to-machine terms rotate.
Elplek 0.995 ran in dynamic (DYN) mode with no precalculated initial state.

The prefault state is computed from the network and checked against the
rounded values in Elplek's result boxes.
"""
from __future__ import annotations

import csv
from cmath import phase, rect
from math import degrees, radians, sqrt
from pathlib import Path

from elplek.asynchronous_fault import (
    elplek_fault_time_grid,
    make_decoupled_asynchronous_machine,
    make_shared_bus_asynchronous_network,
    simulate_asynchronous_network_fault,
)
from elplek.asynchronous_motor import (
    solve_asynchronous_machine_dynamic_parameters,
    solve_asynchronous_motor_equivalent,
)

ROOT = Path(__file__).parent
EXPORT = "asm_two_machine_fault_three_phase.csv"
FREQUENCY_HZ = 50.0
FEEDER_VOLTAGE = 20_000 / sqrt(3)  # phase a, 0 degrees
FEEDER_IMPEDANCE = complex(0.04, 0.4)
T1_IMPEDANCE = complex(0.2, 2.0)
T1_RATIO = 20 / 6
# (CT label, SLD data, displayed prefault Ia magnitude/angle)
MACHINES = (
    (
        "CTM",
        {
            "nominal_voltage_ll": 20_000.0,
            "nominal_power": 2e6,
            "nominal_slip": 0.018,
            "nominal_power_factor": 0.8,
            "efficiency": 0.94,
            "locked_rotor_current_ratio": 5.0,
            "output_power": 2e6,
        },
        (76.57, -36.9),
    ),
    (
        "CTG",
        {
            "nominal_voltage_ll": 20_000.0,
            "nominal_power": 1.5e6,
            "nominal_slip": 0.015,
            "nominal_power_factor": 0.85,
            "efficiency": 0.95,
            "locked_rotor_current_ratio": 6.0,
            "output_power": -1.2e6,
        },
        (43.61, -142.4),
    ),
)
DISPLAYED_BUS_VOLTAGE = (19947.2, 30.0)
MAX_CURRENT_ERROR_A = 0.05
MAX_ANGLE_ERROR_DEG = 0.1
MAX_FAULT_CURRENT_ERROR_A = 10.0  # CT1 is printed with four significant digits


def matches_display(value: complex, magnitude: float, angle_deg: float, digits: float) -> bool:
    """True if ``value`` rounds to a displayed magnitude and 0.1-degree angle."""
    return (
        abs(abs(value) - magnitude) <= digits
        and abs(degrees(phase(value * rect(1, -radians(angle_deg))))) <= 0.05
    )


def read_reference(label: str) -> list[tuple[float, complex]]:
    with (ROOT / "exports" / EXPORT).open(newline="") as handle:
        return [
            (float(row["time_s"]), rect(float(row["Ia_A"]), radians(float(row["Ia_deg"]))))
            for row in csv.DictReader(handle)
            if row["ct_label"] == label
        ]


def simulate() -> dict[str, list[complex]]:
    """Return the currents at Elplek's times for CTM, CTG and CT1."""
    equivalents = [solve_asynchronous_motor_equivalent(**data) for _, data, _ in MACHINES]
    admittance = sum(1 / equivalent.impedance for equivalent in equivalents)
    voltage = FEEDER_VOLTAGE / (1 + FEEDER_IMPEDANCE * admittance)
    v_ll, v_angle = DISPLAYED_BUS_VOLTAGE
    if not matches_display(voltage * sqrt(3), v_ll, v_angle - 30, 1.0):
        raise AssertionError("prefault bus voltage differs from Elplek's result box")
    machines = []
    for (label, _, (i_mag, i_angle)), equivalent in zip(MACHINES, equivalents, strict=True):
        current = voltage / equivalent.impedance
        if not matches_display(current, i_mag, i_angle, 0.01):
            raise AssertionError(f"{label}: prefault current differs from Elplek's result box")
        parameters = solve_asynchronous_machine_dynamic_parameters(
            equivalent,
            frequency_hz=FREQUENCY_HZ,
            terminal_voltage=voltage,
            terminal_current=current,
        )
        machines.append(
            make_decoupled_asynchronous_machine(
                equivalent, parameters, frequency_hz=FREQUENCY_HZ
            )
        )
    network = make_shared_bus_asynchronous_network(
        machines,
        feeder_impedance=FEEDER_IMPEDANCE,
        shared_impedance=T1_IMPEDANCE,
        feeder_voltage=FEEDER_VOLTAGE,
    )
    currents = simulate_asynchronous_network_fault(network, elplek_fault_time_grid())
    result = {
        label: [complex(values[index]) for values in currents]
        for index, (label, _, _) in enumerate(MACHINES)
    }
    result["CT1"] = [
        complex(network.feeder_currents(values)[0] - values.sum()) * T1_RATIO
        for values in currents
    ]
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
    simulated = simulate()
    return {label: max_errors(read_reference(label), values) for label, values in simulated.items()}


def main() -> None:
    for label, (current_error, angle_error) in compare().items():
        print(f"{label}: max error {current_error:.3f} A, {angle_error:.3f} deg")
        limit = MAX_FAULT_CURRENT_ERROR_A if label == "CT1" else MAX_CURRENT_ERROR_A
        assert current_error <= limit
        assert angle_error <= MAX_ANGLE_ERROR_DEG


if __name__ == "__main__":
    main()
