"""Compare an induction machine coupled to two feeders with Elplek exports.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_asynchronous_two_feeder_fault.py

`sld/asm_two_feeder_fault.sld` starts from `asm_coupled_fault.sld` (feeder F1,
the 20 kV, 2 MW motor Asm1 behind CTM on bus B3, and a bolted three-phase
fault behind T1 and CT1). Bus B3 is widened and a second feeder F2 is placed
directly on it (20.5 kV at 5 degrees behind 0.08 + j1.2 ohm), so the two
feeders exchange about 680 A before the fault. CT7 is on the 20 kV side of
T1 and CT1 on its 6 kV side. Elplek 0.995 ran in dynamic (DYN) mode with no
precalculated initial state.
"""
from __future__ import annotations

import csv
from cmath import phase, rect
from math import degrees, radians, sqrt
from pathlib import Path

import numpy as np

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
EXPORT = "asm_two_feeder_fault_three_phase.csv"
FREQUENCY_HZ = 50.0
MACHINE = {
    "nominal_voltage_ll": 20_000.0,
    "nominal_power": 2e6,
    "nominal_slip": 0.018,
    "nominal_power_factor": 0.8,
    "efficiency": 0.94,
    "locked_rotor_current_ratio": 5.0,
    "output_power": 2e6,
}
FEEDERS = (  # phase-a internal voltage, impedance
    (20_000 / sqrt(3), complex(0.04, 0.4)),
    (rect(20_500 / sqrt(3), radians(5.0)), complex(0.08, 1.2)),
)
T1_IMPEDANCE = complex(0.2, 2.0)  # 20 kV side
T1_RATIO = 20 / 6
# Elplek's result boxes: bus line voltage, then F1 and F2 currents
DISPLAYED_VOLTAGE = (20094.2, 31.2)
DISPLAYED_FEEDER_CURRENTS = ((609.3, 173.5), (677.7, -9.8))
DISPLAY_ANGLE_DEG = 0.15  # F1's displayed angle is 0.1 degree from the model
LIMITS = {  # amperes, degrees
    "CTM": (0.05, 0.1),
    "CT7": (2.0, 0.1),
    "CT1": (10.0, 0.1),  # printed with four significant digits
}


def matches_display(value: complex, magnitude: float, angle_deg: float, digits: float) -> bool:
    return (
        abs(abs(value) - magnitude) <= digits
        and abs(degrees(phase(value * rect(1, -radians(angle_deg))))) <= DISPLAY_ANGLE_DEG
    )


def read_reference(label: str) -> list[tuple[float, complex]]:
    with (ROOT / "exports" / EXPORT).open(newline="") as handle:
        return [
            (float(row["time_s"]), rect(float(row["Ia_A"]), radians(float(row["Ia_deg"]))))
            for row in csv.DictReader(handle)
            if row["ct_label"] == label
        ]


def simulate() -> dict[str, list[complex]]:
    """Return CTM, CT7 and CT1 currents (amperes) at Elplek's times."""
    equivalent = solve_asynchronous_motor_equivalent(**MACHINE)
    admittance = sum(1 / z for _, z in FEEDERS) + 1 / equivalent.impedance
    voltage = sum(e / z for e, z in FEEDERS) / admittance
    if not matches_display(voltage * sqrt(3), DISPLAYED_VOLTAGE[0], DISPLAYED_VOLTAGE[1] - 30, 1.0):
        raise AssertionError("prefault voltage differs from Elplek's result box")
    for (e, z), shown in zip(FEEDERS, DISPLAYED_FEEDER_CURRENTS, strict=True):
        if not matches_display((e - voltage) / z, *shown, 0.1):
            raise AssertionError("prefault feeder current differs from Elplek's result box")
    current = voltage / equivalent.impedance

    parameters = solve_asynchronous_machine_dynamic_parameters(
        equivalent, frequency_hz=FREQUENCY_HZ, terminal_voltage=voltage, terminal_current=current
    )
    machine = make_decoupled_asynchronous_machine(equivalent, parameters, frequency_hz=FREQUENCY_HZ)
    nodal = make_nodal_asynchronous_network(
        np.array([[1 / T1_IMPEDANCE]]),
        [NodalAsynchronousMachine(0, machine)],
        [NodalFeeder(0, z, e) for e, z in FEEDERS],
    )
    currents = simulate_asynchronous_network_fault(nodal.network, elplek_fault_time_grid())
    ctm = [complex(values[0]) for values in currents]
    ct7 = [complex(nodal.node_voltages(values)[0] / T1_IMPEDANCE) for values in currents]
    return {"CTM": ctm, "CT7": ct7, "CT1": [value * T1_RATIO for value in ct7]}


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
