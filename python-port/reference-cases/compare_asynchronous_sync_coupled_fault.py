"""Compare a synchronous generator and an induction motor with Elplek exports.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_asynchronous_sync_coupled_fault.py

`sld/asm_sync_coupled_fault.sld` starts from `earth_fault_base.sld`: generator
G1 (12 kV, the data of `compare_earth_fault_dynamic.py`) feeds bus B3, T1
(15/165 kV) and the 165 kV load branch. Asm1 (12 kV, 20 MVA, slip 0.01,
PF 0.88, efficiency 0.97, locked-rotor ratio 6) is added on B3 through current
transformer CTM. CT7 is on the T1 side of B3 and CT1 on the 165 kV side of T1.
Elplek 0.995 ran a bolted three-phase fault at the 165 kV bus in dynamic (DYN)
mode with no precalculated initial state.

Everything is referred to the 12 kV side. During the fault the load branch is
shorted, so B3 sees T1's impedance to the fault. G1 enters Elplek's
``Derivates`` network as a voltage source behind ``Rs + j*Xd`` and Asm1 behind
``Z1 + Z3``.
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
)
from elplek.asynchronous_motor import (
    solve_asynchronous_machine_dynamic_parameters,
    solve_asynchronous_motor_equivalent,
)
from elplek.mixed_machine_fault import (
    MixedMachineFault,
    SynchronousSource,
    simulate_mixed_machine_fault,
)
from elplek.synchronous_machine import (
    AxisReactanceData,
    SynchronousMachineParameters,
    solve_synchronous_machine_parameters,
)

ROOT = Path(__file__).parent
EXPORT = "asm_sync_coupled_fault_three_phase.csv"
FREQUENCY_HZ = 50.0
GENERATOR = SynchronousMachineParameters(
    stator_resistance=0.0044,
    d_axis=AxisReactanceData(2.39, 0.3445, 0.26, 0.8433, 0.0251),
    q_axis=AxisReactanceData(2.39, 0.534, 0.26, 0.123, 0.02),
    frequency_hz=FREQUENCY_HZ,
)
GENERATOR_IMPEDANCE = complex(0.0044, 2.39)  # Rs + j*Xd
GENERATOR_VOLTAGE = 12_000 / sqrt(3)  # phase a, 0 degrees
MOTOR = {
    "nominal_voltage_ll": 12_000.0,
    "nominal_power": 20e6,
    "nominal_slip": 0.01,
    "nominal_power_factor": 0.88,
    "efficiency": 0.97,
    "locked_rotor_current_ratio": 6.0,
    "output_power": 20e6,
}
T1_RATIO = 165 / 15
T1_IMPEDANCE = complex(0.015, 0.0735)  # 12 kV side
LOAD_BRANCH = (
    complex(2.85, 8.15) + complex(121e3**2 / 1e8 * 0.85, 121e3**2 / 1e8 * sqrt(1 - 0.85**2))
) / T1_RATIO**2
# Elplek's result boxes (line voltage leads phase a by 30 degrees)
DISPLAYED_VOLTAGE = (4157.6, -8.6)
DISPLAYED_GENERATOR_CURRENT = (2205.3, -73.4)
DISPLAYED_MOTOR_CURRENT = (390.6, -67.0)
LIMITS = {  # amperes, degrees
    "CTM": (2.0, 0.2),
    "CT7": (25.0, 0.35),  # the synchronous-only reference reaches 18 A, 0.33 deg
    "CT1": (3.0, 0.35),  # printed with four significant digits
}


def matches_display(value: complex, magnitude: float, angle_deg: float, digits: float) -> bool:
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
    """Return CTM, CT7 and CT1 currents (amperes) at Elplek's times."""
    equivalent = solve_asynchronous_motor_equivalent(**MOTOR)
    admittance = (
        1 / GENERATOR_IMPEDANCE + 1 / equivalent.impedance + 1 / (T1_IMPEDANCE + LOAD_BRANCH)
    )
    voltage = GENERATOR_VOLTAGE / GENERATOR_IMPEDANCE / admittance
    generator_current = (GENERATOR_VOLTAGE - voltage) / GENERATOR_IMPEDANCE
    motor_current = voltage / equivalent.impedance
    v_ll, v_angle = DISPLAYED_VOLTAGE
    if not matches_display(voltage * sqrt(3), v_ll, v_angle - 30, 1.0):
        raise AssertionError("prefault voltage differs from Elplek's result box")
    if not matches_display(generator_current, *DISPLAYED_GENERATOR_CURRENT, 0.05):
        raise AssertionError("prefault generator current differs from Elplek's result box")
    if not matches_display(motor_current, *DISPLAYED_MOTOR_CURRENT, 0.05):
        raise AssertionError("prefault motor current differs from Elplek's result box")

    parameters = solve_asynchronous_machine_dynamic_parameters(
        equivalent,
        frequency_hz=FREQUENCY_HZ,
        terminal_voltage=voltage,
        terminal_current=motor_current,
    )
    motor = make_decoupled_asynchronous_machine(equivalent, parameters, frequency_hz=FREQUENCY_HZ)
    nodal = make_nodal_asynchronous_network(
        np.array([[1 / T1_IMPEDANCE]]),
        [NodalAsynchronousMachine(0, motor)],
        [NodalFeeder(0, GENERATOR_IMPEDANCE, GENERATOR_VOLTAGE)],
    )
    generator = SynchronousSource(
        index=0,
        machine=GENERATOR,
        physical=solve_synchronous_machine_parameters(GENERATOR),
        reference_voltage=GENERATOR_VOLTAGE,
        prefault_current=generator_current,
    )
    fault = MixedMachineFault(nodal.network, (generator,))
    samples = simulate_mixed_machine_fault(fault, elplek_fault_time_grid())
    ctm = [complex(item.asynchronous_currents[0]) for item in samples]
    ct7 = [item.synchronous_currents[0] - motor for item, motor in zip(samples, ctm)]
    return {"CTM": ctm, "CT7": ct7, "CT1": [value / T1_RATIO for value in ct7]}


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
