"""Compare two parallel generators, a feeder and a load with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_parallel_generators.py

`sld/lf_parallel_generators.sld` is `lf_generator_load.sld` with a second
generator G2 on G1's 6 kV bus: the same machine data and Vn = 6 kV, but
W = 1.5 MW instead of 3 MW. Elplek 0.995 ran "Load Flow calculation".

Elplek's `TLoadFlow.SolveLoadFlow` (`loadflow.pas`) iterates on the
generators' internal voltages E behind Rs + jXd, starting from the nominal
sources Vn/sqrt(3) at the generators' angles (`FindNominalSolution`). Its
`FindParallelGenerator` (`genvolt.pas`) marks G2 as parallel to G1 because
their terminal voltages respond equally to both internal voltages. G2 keeps
its power equation, but its voltage equation is replaced by

    dP2/dEi2 * (dEr2 - dEr1) - dP2/dEr2 * (dEi2 - dEi1) = 0

for the corrections dE of each Newton step: the difference between the two
corrections is kept along G2's power gradient. The equation has no
right-hand side, so the reactive split between the generators is the end of
that path, not a solution of a set of bus equations.
`elplek.solve_elplek_load_flow` implements that formulation; this comparison
runs it on the per-unit network of `compare_load_flow_generator.py`.

Elplek's result boxes show the common terminal at 6000.3 V, not Vn. Its
complex type (`Complex` in `Compdef.pas`) holds single-precision parts, which
is a possible, unconfirmed source of that offset and of the residual
differences in G2's split. The comparison uses the displayed 6000.3 V as the
set point; G2's internal voltage is then 0.5 V and its current angle 0.1 deg
from the boxes, against 1.6 V and 0.3 deg with 6000 V.
"""
from __future__ import annotations

import sys
from cmath import rect
from math import radians, sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare_load_flow_generator as base  # noqa: E402
from elplek.elplek_load_flow import (  # noqa: E402
    ElplekGenerator,
    ElplekLoad,
    solve_elplek_load_flow,
)

GENERATOR_POWERS = (3e6, 1.5e6)
TERMINAL_LL = 6000.3  # Elplek's result boxes; Vn is 6000 V
NOMINAL_LL = 6000.0
DISPLAYED = {
    "F1 internal voltage": (20053.7, 30.0),
    "F1 current": (77.54, -89.8),
    "F1 power": (2.686e6, 89.8),
    "Ld1 current": (144.3, -25.8),
    "G1 internal voltage": (5995.3, 36.1),
    "G1 terminal voltage": (6000.3, 31.3),
    "G1 current": (289.1, 4.4),
    "G1 power": (3.0042e6, -3.1),
    "G2 internal voltage": (5971.4, 33.7),
    "G2 current": (145.7, 9.2),
    "G2 power": (1.5143e6, -7.9),
}
TOLERANCES = {  # magnitude (in the displayed unit), angle in degrees
    "F1 internal voltage": (0.1, 0.05),
    "F1 current": (0.06, 0.05),
    "F1 power": (2e3, 0.05),  # 0.05 A at 20 kV is 1.7 kVA
    "Ld1 current": (0.05, 0.05),
    "G1 internal voltage": (0.2, 0.05),
    "G1 terminal voltage": (0.05, 0.05),
    "G1 current": (0.05, 0.05),
    "G1 power": (1e3, 0.05),
    "G2 internal voltage": (0.6, 0.05),  # see the module notes
    "G2 current": (0.1, 0.15),
    "G2 power": (500.0, 0.15),
}
_LEAD = rect(sqrt(3), radians(30))
_SLACK_PHASE = base.BASE_VOLTAGE / sqrt(3)


def solve(terminal_ll: float = TERMINAL_LL) -> dict[str, complex]:
    """Return the displayed quantities (line voltages with the 30 degree lead)."""
    generator_impedance = base.GENERATOR_IMPEDANCE * base.RATIO**2 / base.BASE_IMPEDANCE
    flow = solve_elplek_load_flow(
        base.network(),
        slack_voltages={base.SLACK: 1.0},
        generators=[
            ElplekGenerator(
                base.GENERATOR,
                power / base.BASE_POWER,
                terminal_ll / NOMINAL_LL,
                generator_impedance,
                name=f"G{index}",
            )
            for index, power in enumerate(GENERATOR_POWERS, start=1)
        ],
        loads=[ElplekLoad(base.SLACK, base.LOAD_POWER / base.BASE_POWER, name="Ld1")],
    )
    if flow.parallel_to != (None, 0):
        raise AssertionError("G2 should be found parallel to G1")
    to_volts = _SLACK_PHASE / base.RATIO  # per-unit phase voltage at 6 kV
    to_amperes = base.BASE_POWER / (3 * _SLACK_PHASE) * base.RATIO  # at 6 kV
    feeder_power = flow.slack_powers[base.SLACK] * base.BASE_POWER
    feeder_current = (feeder_power / (3 * _SLACK_PHASE)).conjugate()
    values = {
        "F1 internal voltage": (_SLACK_PHASE + base.FEEDER_IMPEDANCE * feeder_current)
        * _LEAD,
        "F1 current": feeder_current,
        "F1 power": feeder_power,
        "Ld1 current": flow.load_currents[0] * base.BASE_POWER / (3 * _SLACK_PHASE),
        "G1 terminal voltage": flow.bus_voltages[base.GENERATOR] * to_volts * _LEAD,
    }
    for index, (voltage, current, power) in enumerate(
        zip(
            flow.generator_internal_voltages,
            flow.generator_currents,
            flow.generator_powers,
        ),
        start=1,
    ):
        values[f"G{index} internal voltage"] = voltage * to_volts * _LEAD
        values[f"G{index} current"] = current * to_amperes
        values[f"G{index} power"] = power * base.BASE_POWER
    return values


def compare(terminal_ll: float = TERMINAL_LL) -> dict[str, tuple[float, float]]:
    """Return magnitude and angle errors against Elplek's result boxes."""
    return base.errors_against(solve(terminal_ll), DISPLAYED)


def main() -> None:
    for name, (magnitude_error, angle_error) in compare().items():
        print(f"{name}: errors {magnitude_error:.4g}, {angle_error:.3f} deg")
        magnitude_limit, angle_limit = TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


if __name__ == "__main__":
    main()
