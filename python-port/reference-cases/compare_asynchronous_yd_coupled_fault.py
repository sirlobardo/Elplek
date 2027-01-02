"""Compare an induction machine behind a Y-D transformer with Elplek exports.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_asynchronous_yd_coupled_fault.py

`sld/asm_yd_coupled_fault.sld` starts from `asm_coupled_fault.sld`, but Asm1 is
the 6 kV, 2 MW machine of `asm_motor_fault.sld`, connected to the 20 kV bus B3
through current transformer CTM and a 20/6 kV Y-D transformer T2
(X = 4 ohm, R = 0.4 ohm on the 20 kV side, open-circuit current 1 A, default
-30 degree shift). Feeder F1 (0.04 + j0.4 ohm) and Asm1 feed a bolted
three-phase fault through T1 (0.2 + j2.0 ohm on the 20 kV side). CTM is on
the 20 kV side of T2, so it measures Asm1's current plus T2's magnetizing
current. Elplek 0.995 ran in dynamic (DYN) mode with no precalculated initial
state.

Everything is referred to Asm1's 6 kV base. T2's shift is applied only as a
rotation when comparing with Elplek's 6 kV result box; in the network it is
left out, which reproduces Elplek. T2 is modelled as Elplek's coupled
inductors: half the leakage impedance on each side of a magnetizing branch
`0.57735*V1/Io - X/2`. (Elplek has the whole resistance on the primary side;
here that changes CTM by only 0.0001 A.) The magnetizing branch of T1 is left out; it is in the
fault path and changes the results by far less than the tolerances.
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
EXPORT = "asm_yd_coupled_fault_three_phase.csv"
FREQUENCY_HZ = 50.0
MACHINE = {
    "nominal_voltage_ll": 6_000.0,
    "nominal_power": 2e6,
    "nominal_slip": 0.018,
    "nominal_power_factor": 0.8,
    "efficiency": 0.94,
    "locked_rotor_current_ratio": 5.0,
    "output_power": 2e6,
}
RATIO = 20 / 6  # T2 and T1 ratio; 20 kV quantities are divided by RATIO**2
BASE = RATIO**2
FEEDER_VOLTAGE = 20_000 / sqrt(3) / RATIO  # phase a, 0 degrees, 6 kV base
FEEDER_IMPEDANCE = complex(0.04, 0.4) / BASE
T1_IMPEDANCE = complex(0.2, 2.0) / BASE
T2_IMPEDANCE = complex(0.4, 4.0) / BASE
T2_OPEN_CIRCUIT_CURRENT = 1.0  # A on the 20 kV side
T2_MAGNETIZING = 1j * (0.57735 * 20_000 / T2_OPEN_CIRCUIT_CURRENT - 4.0 / 2) / BASE
T2_SHIFT_DEG = -30.0
# Elplek's 6 kV result box for Asm1 (line voltage and current, shifted frame)
DISPLAYED_VOLTAGE = (5880.2, -1.2)
DISPLAYED_CURRENT = (250.8, -68.1)
MAX_CURRENT_ERROR_A = 0.05
MAX_ANGLE_ERROR_DEG = 0.1
MAX_FAULT_CURRENT_ERROR_A = 10.0  # CT1 is printed with four significant digits

# Nodes: 0 = bus B3 (CTM side of T2), 1 = T2 magnetizing node, 2 = Asm1.
BUS, MAGNETIZING, MACHINE_NODE = 0, 1, 2


def node_admittance(*, faulted: bool) -> np.ndarray:
    admittance = np.zeros((3, 3), dtype=complex)
    for a, b in ((BUS, MAGNETIZING), (MAGNETIZING, MACHINE_NODE)):
        y = 2 / T2_IMPEDANCE
        admittance[a, a] += y
        admittance[b, b] += y
        admittance[a, b] -= y
        admittance[b, a] -= y
    admittance[MAGNETIZING, MAGNETIZING] += 1 / T2_MAGNETIZING
    if faulted:
        admittance[BUS, BUS] += 1 / T1_IMPEDANCE
    return admittance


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
    """Return CTM and CT1 currents (amperes at 20 kV and 6 kV) at Elplek's times."""
    equivalent = solve_asynchronous_motor_equivalent(**MACHINE)
    prefault = node_admittance(faulted=False)
    prefault[BUS, BUS] += 1 / FEEDER_IMPEDANCE
    prefault[MACHINE_NODE, MACHINE_NODE] += 1 / equivalent.impedance
    injection = np.zeros(3, dtype=complex)
    injection[BUS] = FEEDER_VOLTAGE / FEEDER_IMPEDANCE
    voltages = np.linalg.solve(prefault, injection)
    voltage = complex(voltages[MACHINE_NODE])
    current = voltage / equivalent.impedance
    shift = rect(1, radians(T2_SHIFT_DEG))
    v_ll, v_angle = DISPLAYED_VOLTAGE  # line voltage leads phase a by 30 degrees
    if not matches_display(voltage * shift * sqrt(3), v_ll, v_angle - 30, 1.0):
        raise AssertionError("prefault voltage differs from Elplek's result box")
    if not matches_display(current * shift, *DISPLAYED_CURRENT, 0.05):
        raise AssertionError("prefault current differs from Elplek's result box")

    parameters = solve_asynchronous_machine_dynamic_parameters(
        equivalent, frequency_hz=FREQUENCY_HZ, terminal_voltage=voltage, terminal_current=current
    )
    machine = make_decoupled_asynchronous_machine(
        equivalent, parameters, frequency_hz=FREQUENCY_HZ
    )
    nodal = make_nodal_asynchronous_network(
        node_admittance(faulted=True),
        [NodalAsynchronousMachine(MACHINE_NODE, machine)],
        [NodalFeeder(BUS, FEEDER_IMPEDANCE, FEEDER_VOLTAGE)],
    )
    currents = simulate_asynchronous_network_fault(nodal.network, elplek_fault_time_grid())
    ctm, ct1 = [], []
    for values in currents:
        nodes = nodal.node_voltages(values)
        into_t2 = (nodes[BUS] - nodes[MAGNETIZING]) * 2 / T2_IMPEDANCE
        ctm.append(complex(into_t2) / RATIO)
        ct1.append(complex(nodes[BUS] / T1_IMPEDANCE))
    return {"CTM": ctm, "CT1": ct1}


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
        limit = MAX_FAULT_CURRENT_ERROR_A if label == "CT1" else MAX_CURRENT_ERROR_A
        assert current_error <= limit
        assert angle_error <= MAX_ANGLE_ERROR_DEG


if __name__ == "__main__":
    main()
