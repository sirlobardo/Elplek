"""Compare a synchronous generator behind a Y-D transformer with Elplek exports.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sync_yd_generator_fault.py

`sld/sync_yd_generator_fault.sld` is `asm_yd_coupled_fault.sld` with Asm1
replaced by a 6 kV synchronous generator G2 (`Gener_u_img_m`) below the 20/6 kV
Y-D transformer T2: internal voltage 6 kV at 10 degrees, Rs = 0.002 ohm,
Xd = Xq = 1.0, Xd' = 0.15, Xd'' = 0.11, Td' = 1.0 s, Td'' = 0.03 s, Xq' = 0.22,
Xq'' = 0.11, Tq' = 0.15 s, Tq'' = 0.025 s. Feeder F1 is on the 20 kV side.
Elplek 0.995 solved the prefault network as such and ran a bolted three-phase
fault in dynamic (DYN) mode with no old initial state.

Everything is referred to G2's 6 kV base, as in
`compare_asynchronous_yd_coupled_fault.py`, and T2's -30 degree shift is left
out of the network. Elplek's result boxes show that G2's 10 degree angle is
taken in the 6 kV frame: in the network frame its internal voltage is at
10 + 30 = 40 degrees. With that, G2's prefault box is reproduced exactly.
"""
from __future__ import annotations

import csv
from cmath import phase, rect
from math import degrees, pi, radians, sqrt
from pathlib import Path

import numpy as np

from compare_asynchronous_yd_coupled_fault import (
    BUS,
    FEEDER_IMPEDANCE,
    FEEDER_VOLTAGE,
    FREQUENCY_HZ,
    MACHINE_NODE,
    RATIO,
    T1_IMPEDANCE,
    T2_SHIFT_DEG,
    matches_display,
    node_admittance,
)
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
EXPORT = "sync_yd_generator_fault_three_phase.csv"
GENERATOR = SynchronousMachineParameters(
    stator_resistance=0.002,
    d_axis=AxisReactanceData(1.0, 0.15, 0.11, 1.0, 0.03),
    q_axis=AxisReactanceData(1.0, 0.22, 0.11, 0.15, 0.025),
    frequency_hz=FREQUENCY_HZ,
)
GENERATOR_IMPEDANCE = complex(0.002, 1.0)  # Rs + j*Xd
SLD_ANGLE_DEG = 10.0  # in the 6 kV frame
GENERATOR_VOLTAGE = rect(6_000 / sqrt(3), radians(SLD_ANGLE_DEG - T2_SHIFT_DEG))
# Elplek's result boxes (line voltages lead phase a by 30 degrees)
DISPLAYED_TERMINAL_VOLTAGE = (5787.0, 11.2)  # G2, 6 kV frame
DISPLAYED_CURRENT = (1696.5, -8.3)
DISPLAYED_INITIAL_CURRENT = (1765.6, -46.9)
LIMITS = {  # amperes, degrees; printed with four significant digits and 0.1 degrees
    "CTM": (0.1, 0.06),
    "CT7": (0.6, 0.06),
    "CT1": (6.0, 0.06),
}


def read_reference(label: str) -> list[tuple[float, complex]]:
    with (ROOT / "exports" / EXPORT).open(newline="") as handle:
        return [
            (float(row["time_s"]), rect(float(row["Ia_A"]), radians(float(row["Ia_deg"]))))
            for row in csv.DictReader(handle)
            if row["ct_label"] == label
        ]


def build_fault() -> MixedMachineFault:
    prefault = node_admittance(faulted=False)
    prefault[BUS, BUS] += 1 / FEEDER_IMPEDANCE
    prefault[MACHINE_NODE, MACHINE_NODE] += 1 / GENERATOR_IMPEDANCE
    injection = np.zeros(3, dtype=complex)
    injection[BUS] = FEEDER_VOLTAGE / FEEDER_IMPEDANCE
    injection[MACHINE_NODE] = GENERATOR_VOLTAGE / GENERATOR_IMPEDANCE
    voltages = np.linalg.solve(prefault, injection)
    terminal = complex(voltages[MACHINE_NODE])
    current = (GENERATOR_VOLTAGE - terminal) / GENERATOR_IMPEDANCE
    shift = rect(1, radians(T2_SHIFT_DEG))
    v_ll, v_angle = DISPLAYED_TERMINAL_VOLTAGE
    if not matches_display(terminal * shift * sqrt(3), v_ll, v_angle - 30, 1.0):
        raise AssertionError("prefault G2 voltage differs from Elplek's result box")
    if not matches_display(current * shift, *DISPLAYED_CURRENT, 0.05):
        raise AssertionError("prefault G2 current differs from Elplek's result box")

    nodal = make_nodal_asynchronous_network(
        node_admittance(faulted=True),
        [],
        [
            NodalFeeder(BUS, FEEDER_IMPEDANCE, FEEDER_VOLTAGE),
            NodalFeeder(MACHINE_NODE, GENERATOR_IMPEDANCE, GENERATOR_VOLTAGE),
        ],
        network_angular_frequency=2 * pi * FREQUENCY_HZ,
    )
    source = SynchronousSource(
        index=1,
        machine=GENERATOR,
        physical=solve_synchronous_machine_parameters(GENERATOR),
        reference_voltage=GENERATOR_VOLTAGE,
        prefault_current=current,
    )
    return MixedMachineFault(nodal.network, (source,))


def simulate() -> dict[str, list[complex]]:
    """Return CTM, CT7 (20 kV) and CT1 (6 kV) currents at Elplek's times."""
    samples = simulate_mixed_machine_fault(build_fault(), elplek_fault_time_grid())
    shift = rect(1, radians(T2_SHIFT_DEG))
    if not matches_display(
        samples[0].synchronous_currents[0] * shift, *DISPLAYED_INITIAL_CURRENT, 0.1
    ):
        raise AssertionError("initial G2 current differs from Elplek's result box")
    result: dict[str, list[complex]] = {"CTM": [], "CT7": [], "CT1": []}
    for sample in samples:
        feeder_current = complex(sample.feeder_currents[0])
        bus_voltage = FEEDER_VOLTAGE - FEEDER_IMPEDANCE * feeder_current
        fault_current = bus_voltage / T1_IMPEDANCE
        result["CTM"].append((feeder_current - fault_current) / RATIO)  # bus into T2
        result["CT7"].append(fault_current / RATIO)
        result["CT1"].append(fault_current)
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
