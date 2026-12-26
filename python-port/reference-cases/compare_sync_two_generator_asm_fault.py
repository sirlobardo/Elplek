"""Compare two synchronous generators and an induction motor with Elplek exports.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sync_two_generator_asm_fault.py

`sld/sync_two_generator_asm_fault.sld` is `sync_two_generator_fault.sld` with
Asm1 and current transformer CTM of `asm_sync_coupled_fault.sld` added below
bus B3: generators G1 and G2 and the induction motor Asm1 (12 kV, 20 MVA, slip
0.01, PF 0.88, efficiency 0.97, locked-rotor ratio 6) share B3. CT7 is on the
T1 side of B3 and CT1 on the 165 kV side of T1. Elplek 0.995 ran a bolted
three-phase fault at the 165 kV bus in dynamic (DYN) mode after solving the
prefault network as such.

Everything is referred to the 12 kV side. Both generators enter Elplek's
``Derivates`` network as voltage sources behind ``Rs + j*Xd`` and Asm1 behind
``Z1 + Z3``.
"""
from __future__ import annotations

import csv
from cmath import phase, rect
from math import degrees, pi, radians, sqrt
from pathlib import Path

import numpy as np

from compare_asynchronous_sync_coupled_fault import MOTOR
from compare_sync_two_generator_fault import (
    FREQUENCY_HZ,
    GENERATORS,
    LOAD_BRANCH,
    T1_IMPEDANCE,
    T1_RATIO,
    _impedance,
    matches_display,
)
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
from elplek.synchronous_machine import solve_synchronous_machine_parameters

ROOT = Path(__file__).parent
EXPORT = "sync_two_generator_asm_fault_three_phase.csv"
# Elplek's result boxes (line voltage leads phase a by 30 degrees)
DISPLAYED_VOLTAGE = (6741.5, 7.9)
DISPLAYED_CURRENTS = ((1519.5, -66.1), (2090.1, -50.2))
DISPLAYED_MOTOR_CURRENT = (633.3, -50.5)
DISPLAYED_G1_INITIAL_CURRENT = (9629.3, -103.2)
LIMITS = {  # amperes, degrees; printed with four significant digits and 0.1 degrees
    "CTM": (0.7, 0.06),
    "CT7": (6.0, 0.06),
    "CT1": (0.6, 0.06),
}


def read_reference(label: str) -> list[tuple[float, complex]]:
    with (ROOT / "exports" / EXPORT).open(newline="") as handle:
        return [
            (float(row["time_s"]), rect(float(row["Ia_A"]), radians(float(row["Ia_deg"]))))
            for row in csv.DictReader(handle)
            if row["ct_label"] == label
        ]


def prefault() -> tuple[complex, list[complex], complex]:
    """Return the B3 phase voltage, generator currents and motor current."""
    equivalent = solve_asynchronous_motor_equivalent(**MOTOR)
    impedances = [_impedance(parameters) for parameters, _ in GENERATORS]
    admittance = (
        sum(1 / z for z in impedances)
        + 1 / equivalent.impedance
        + 1 / (T1_IMPEDANCE + LOAD_BRANCH)
    )
    voltage = sum(e / z for (_, e), z in zip(GENERATORS, impedances)) / admittance
    currents = [(e - voltage) / z for (_, e), z in zip(GENERATORS, impedances)]
    motor_current = voltage / equivalent.impedance
    v_ll, v_angle = DISPLAYED_VOLTAGE
    if not matches_display(voltage * sqrt(3), v_ll, v_angle - 30, 1.0):
        raise AssertionError("prefault voltage differs from Elplek's result box")
    for current, shown in zip(currents, DISPLAYED_CURRENTS, strict=True):
        if not matches_display(current, *shown, 0.05):
            raise AssertionError("prefault generator current differs from Elplek's result box")
    if not matches_display(motor_current, *DISPLAYED_MOTOR_CURRENT, 0.05):
        raise AssertionError("prefault motor current differs from Elplek's result box")
    return voltage, currents, motor_current


def build_fault() -> MixedMachineFault:
    voltage, currents, motor_current = prefault()
    equivalent = solve_asynchronous_motor_equivalent(**MOTOR)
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
        [NodalFeeder(0, _impedance(p), e) for p, e in GENERATORS],
        network_angular_frequency=2 * pi * FREQUENCY_HZ,
    )
    sources = tuple(
        SynchronousSource(
            index=index,
            machine=machine,
            physical=solve_synchronous_machine_parameters(machine),
            reference_voltage=source_voltage,
            prefault_current=current,
        )
        for index, ((machine, source_voltage), current) in enumerate(zip(GENERATORS, currents))
    )
    return MixedMachineFault(nodal.network, sources)


def simulate() -> dict[str, list[complex]]:
    """Return CTM, CT7 and CT1 currents (amperes) at Elplek's times."""
    samples = simulate_mixed_machine_fault(build_fault(), elplek_fault_time_grid())
    if not matches_display(samples[0].synchronous_currents[0], *DISPLAYED_G1_INITIAL_CURRENT, 10.0):
        raise AssertionError("initial G1 current differs from Elplek's result box")
    ctm = [complex(item.asynchronous_currents[0]) for item in samples]
    ct7 = [
        complex(item.synchronous_currents.sum()) - motor for item, motor in zip(samples, ctm)
    ]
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
