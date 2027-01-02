"""Compare a feeder and two loads, one on a free 6 kV bus, with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_free_bus.py

`sld/lf_two_loads.sld` is `lf_generator_two_loads.sld` without generator G1:
load Ld2 (2 MVA, PF 0.8 at 6 kV) is alone on the 6 kV side of T1, so its
voltage is set only by the network. Elplek 0.995 ran "Load Flow calculation".
The network model and output conventions are those of
`compare_load_flow_generator.py`.

Ld2's box shows S = 2 MVA at 5958.2 V, and a constant-power PQ load
reproduces every box. A constant impedance of 2 MVA at 6 kV would instead
give 5958.8 V and 1.973 MVA (`constant_impedance_load_voltage`).
"""
from __future__ import annotations

import sys
from cmath import phase, rect
from math import degrees, radians, sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare_load_flow_generator as base  # noqa: E402
from elplek.load_flow import solve_load_flow  # noqa: E402
from elplek.model import Shunt  # noqa: E402

FREE_BUS_LOAD = 2e6 * complex(0.8, 0.6)
DISPLAYED = {
    "F1 internal voltage": (20081.2, 30.3),
    "F1 current": (202.1, -29.4),
    "F1 power": (7.0022e6, 29.4),
    "Ld1 current": (144.3, -25.8),
    "Ld2 voltage": (5958.2, 29.6),
    "Ld2 current": (193.8, -37.3),
}
TOLERANCES = {  # magnitude (in the displayed unit), angle in degrees
    "F1 internal voltage": (0.05, 0.05),
    "F1 current": (0.05, 0.05),
    "F1 power": (100.0, 0.05),
    "Ld1 current": (0.05, 0.05),
    "Ld2 voltage": (0.05, 0.05),
    "Ld2 current": (0.05, 0.05),
}
_LEAD = rect(sqrt(3), radians(30))
_SLACK_PHASE = base.BASE_VOLTAGE / sqrt(3)


def solve() -> dict[str, complex]:
    """Return the displayed quantities (line voltages with the 30 degree lead)."""
    flow = solve_load_flow(
        base.network(),
        slack_bus_id=base.SLACK,
        specified_power_injections={base.GENERATOR: -FREE_BUS_LOAD / base.BASE_POWER},
    )
    feeder_power = flow.bus_power_injections[base.SLACK] * base.BASE_POWER + base.LOAD_POWER
    feeder_current = (feeder_power / (3 * _SLACK_PHASE)).conjugate()
    load_voltage = flow.bus_voltages[base.GENERATOR] * _SLACK_PHASE / base.RATIO
    return {
        "F1 internal voltage": (_SLACK_PHASE + base.FEEDER_IMPEDANCE * feeder_current)
        * _LEAD,
        "F1 current": feeder_current,
        "F1 power": feeder_power,
        "Ld1 current": (base.LOAD_POWER / (3 * _SLACK_PHASE)).conjugate(),
        "Ld2 voltage": load_voltage * _LEAD,
        "Ld2 current": (FREE_BUS_LOAD / (3 * load_voltage)).conjugate(),
    }


def constant_impedance_load_voltage() -> complex:
    """Return Ld2's line voltage if it were a constant impedance (2 MVA at 6 kV)."""
    impedance = 6000.0**2 / FREE_BUS_LOAD.conjugate()  # ohm per phase, 6 kV side
    network = base.network()
    network.shunts.append(
        Shunt(base.GENERATOR, base.BASE_IMPEDANCE / (impedance * base.RATIO**2))
    )
    flow = solve_load_flow(network, slack_bus_id=base.SLACK)
    return flow.bus_voltages[base.GENERATOR] * _SLACK_PHASE / base.RATIO * _LEAD


def compare() -> dict[str, tuple[float, float]]:
    """Return magnitude and angle errors against Elplek's result boxes."""
    return base.errors_against(solve(), DISPLAYED)


def main() -> None:
    for name, (magnitude_error, angle_error) in compare().items():
        print(f"{name}: errors {magnitude_error:.4g}, {angle_error:.3f} deg")
        magnitude_limit, angle_limit = TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name
    alternative = constant_impedance_load_voltage()
    print(
        f"constant-impedance Ld2 would be at {abs(alternative):.1f} V, "
        f"{degrees(phase(alternative)):.2f} deg"
    )


if __name__ == "__main__":
    main()
