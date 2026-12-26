"""Compare Elplek's load flow with a generator on the feeder bus.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_feeder_bus_generator.py

`sld/lf_feeder_bus_generator.sld` is `lf_two_loads.sld` with a generator G2
(Vn 20 kV, Rs 0.02 ohm, Xd 4 ohm, W 1 MW) on the feeder bus B3. The feeder
holds B3 at its voltage, so G2 cannot change its terminal voltage: Elplek's
`SolveLoadFlow` keeps only G2's power equation and moves its internal
voltage along its power gradient. Starting from E = Vn = U, that gradient is
U*conj(1/Zg), so G2 ends with 1 MW and no reactive power. Elplek 0.995 ran
"Load Flow calculation".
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

G2_IMPEDANCE = complex(0.02, 4.0)  # ohm at 20 kV
G2_POWER = 1e6
LD1_POWER = 5e6 * complex(0.9, sqrt(0.19))
LD2_POWER = 2e6 * complex(0.8, 0.6)
DISPLAYED = {
    "G2 internal voltage": (20002.0, 30.6),
    "G2 terminal voltage": (20000.0, 30.0),
    "G2 current": (28.87, 0.0),
    "G2 power": (1e6, 0.0),
    "F1 internal voltage": (20079.1, 30.3),
    "F1 current": (177.5, -33.9),
    "F1 power": (6.1503e6, 33.9),
}
TOLERANCES = {  # magnitude (in the displayed unit), angle in degrees
    "G2 internal voltage": (0.05, 0.05),
    "G2 terminal voltage": (0.05, 0.05),
    "G2 current": (0.005, 0.05),
    "G2 power": (500.0, 0.05),  # the box shows "1E6"
    "F1 internal voltage": (0.05, 0.05),
    "F1 current": (0.05, 0.05),
    "F1 power": (100.0, 0.05),
}
_LEAD = rect(sqrt(3), radians(30))
_SLACK_PHASE = base.BASE_VOLTAGE / sqrt(3)


def solve() -> dict[str, complex]:
    """Return the displayed quantities (line voltages with the 30 degree lead)."""
    flow = solve_elplek_load_flow(
        base.network(),
        slack_voltages={base.SLACK: 1.0},
        generators=[
            ElplekGenerator(
                base.SLACK,
                G2_POWER / base.BASE_POWER,
                1.0,
                G2_IMPEDANCE / base.BASE_IMPEDANCE,
                name="G2",
            )
        ],
        loads=[
            ElplekLoad(base.SLACK, LD1_POWER / base.BASE_POWER, name="Ld1"),
            ElplekLoad(base.GENERATOR, LD2_POWER / base.BASE_POWER, name="Ld2"),
        ],
    )
    to_volts = _SLACK_PHASE * _LEAD
    feeder_power = flow.slack_powers[base.SLACK] * base.BASE_POWER
    feeder_current = (feeder_power / (3 * _SLACK_PHASE)).conjugate()
    return {
        "G2 internal voltage": flow.generator_internal_voltages[0] * to_volts,
        "G2 terminal voltage": flow.bus_voltages[base.SLACK] * to_volts,
        "G2 current": flow.generator_currents[0] * base.BASE_POWER / (3 * _SLACK_PHASE),
        "G2 power": flow.generator_powers[0] * base.BASE_POWER,
        "F1 internal voltage": (_SLACK_PHASE + base.FEEDER_IMPEDANCE * feeder_current)
        * _LEAD,
        "F1 current": feeder_current,
        "F1 power": feeder_power,
    }


def compare() -> dict[str, tuple[float, float]]:
    """Return magnitude and angle errors against Elplek's result boxes."""
    return base.errors_against(solve(), DISPLAYED)


def main() -> None:
    for name, (magnitude_error, angle_error) in compare().items():
        print(f"{name}: errors {magnitude_error:.4g}, {angle_error:.3f} deg")
        magnitude_limit, angle_limit = TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


if __name__ == "__main__":
    main()
