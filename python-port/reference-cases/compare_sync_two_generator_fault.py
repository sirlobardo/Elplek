"""Compare two synchronous generators in a three-phase fault with Elplek exports.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sync_two_generator_fault.py

`sld/sync_two_generator_fault.sld` starts from `earth_fault_base.sld`: generator
G1 (12 kV, the data of `compare_earth_fault_dynamic.py`) feeds bus B3, T1
(15/165 kV) and the 165 kV load branch. Bus B3 is widened and a second
generator G2 is placed directly on it (12 kV at 10 degrees, Rs = 0.005 ohm,
Xd = 2.0, Xd' = 0.3, Xd'' = 0.22, Td' = 1.0 s, Td'' = 0.03 s, Xq' = 0.45,
Xq'' = 0.22, Tq' = 0.15 s, Tq'' = 0.025 s). CT7 is on the T1 side of B3 and
CT1 on the 165 kV side of T1. Elplek 0.995 ran a bolted three-phase fault at
the 165 kV bus in dynamic (DYN) mode with no precalculated initial state.

Everything is referred to the 12 kV side. During the fault the load branch is
shorted, so B3 sees T1's impedance to the fault. Both generators enter
Elplek's ``Derivates`` network as voltage sources behind ``Rs + j*Xd``.
"""
from __future__ import annotations

import csv
from cmath import phase, rect
from math import degrees, pi, radians, sqrt
from pathlib import Path

import numpy as np

from elplek.asynchronous_fault import (
    NodalFeeder,
    elplek_fault_time_grid,
    make_nodal_asynchronous_network,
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
EXPORT = "sync_two_generator_fault_three_phase.csv"
FREQUENCY_HZ = 50.0
GENERATORS = (  # parameters, internal phase-a voltage
    (
        SynchronousMachineParameters(
            stator_resistance=0.0044,
            d_axis=AxisReactanceData(2.39, 0.3445, 0.26, 0.8433, 0.0251),
            q_axis=AxisReactanceData(2.39, 0.534, 0.26, 0.123, 0.02),
            frequency_hz=FREQUENCY_HZ,
        ),
        12_000 / sqrt(3),
    ),
    (
        SynchronousMachineParameters(
            stator_resistance=0.005,
            d_axis=AxisReactanceData(2.0, 0.3, 0.22, 1.0, 0.03),
            q_axis=AxisReactanceData(2.0, 0.45, 0.22, 0.15, 0.025),
            frequency_hz=FREQUENCY_HZ,
        ),
        rect(12_000 / sqrt(3), radians(10.0)),
    ),
)
T1_RATIO = 165 / 15
T1_IMPEDANCE = complex(0.015, 0.0735)  # 12 kV side
LOAD_BRANCH = (
    complex(2.85, 8.15) + complex(121e3**2 / 1e8 * 0.85, 121e3**2 / 1e8 * sqrt(1 - 0.85**2))
) / T1_RATIO**2
# Elplek's result boxes (line voltage leads phase a by 30 degrees)
DISPLAYED_VOLTAGE = (7337.1, 11.4)
DISPLAYED_CURRENTS = ((1344.6, -65.0), (1899.4, -47.5))
DISPLAYED_G1_INITIAL_CURRENT = (10674.9, -101.2)
LIMITS = {  # amperes, degrees; the one-generator references have errors of the same size
    "CT7": (40.0, 0.3),
    "CT1": (4.0, 0.3),  # printed with four significant digits
}


def _impedance(parameters: SynchronousMachineParameters) -> complex:
    return complex(parameters.stator_resistance, parameters.d_axis.synchronous_reactance)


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


def build_fault() -> MixedMachineFault:
    impedances = [_impedance(parameters) for parameters, _ in GENERATORS]
    admittance = sum(1 / z for z in impedances) + 1 / (T1_IMPEDANCE + LOAD_BRANCH)
    voltage = sum(e / z for (_, e), z in zip(GENERATORS, impedances)) / admittance
    currents = [(e - voltage) / z for (_, e), z in zip(GENERATORS, impedances)]
    v_ll, v_angle = DISPLAYED_VOLTAGE
    if not matches_display(voltage * sqrt(3), v_ll, v_angle - 30, 1.0):
        raise AssertionError("prefault voltage differs from Elplek's result box")
    for current, shown in zip(currents, DISPLAYED_CURRENTS, strict=True):
        if not matches_display(current, *shown, 0.05):
            raise AssertionError("prefault generator current differs from Elplek's result box")

    nodal = make_nodal_asynchronous_network(
        np.array([[1 / T1_IMPEDANCE]]),
        [],
        [NodalFeeder(0, z, e) for (_, e), z in zip(GENERATORS, impedances)],
        network_angular_frequency=2 * pi * FREQUENCY_HZ,
    )
    sources = tuple(
        SynchronousSource(
            index=index,
            machine=parameters,
            physical=solve_synchronous_machine_parameters(parameters),
            reference_voltage=voltage_source,
            prefault_current=current,
        )
        for index, ((parameters, voltage_source), current) in enumerate(zip(GENERATORS, currents))
    )
    return MixedMachineFault(nodal.network, sources)


def simulate() -> dict[str, list[complex]]:
    """Return CT7 and CT1 currents (amperes) at Elplek's times."""
    samples = simulate_mixed_machine_fault(build_fault(), elplek_fault_time_grid())
    if not matches_display(samples[0].synchronous_currents[0], *DISPLAYED_G1_INITIAL_CURRENT, 10.0):
        raise AssertionError("initial G1 current differs from Elplek's result box")
    ct7 = [complex(item.synchronous_currents.sum()) for item in samples]
    return {"CT7": ct7, "CT1": [value / T1_RATIO for value in ct7]}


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
