"""Compare a generator, feeder and two loads with Elplek's load flow.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_two_loads.py

`sld/lf_generator_two_loads.sld` is `lf_generator_load.sld` with a second
load Ld2 (2 MVA, PF 0.8 at 6 kV, multiplier 1) on G1's 6 kV bus. Elplek 0.995
ran "Load Flow calculation". The network model and output conventions are
those of `compare_load_flow_generator.py`; Ld2 is a constant-power load at
the generator's PV bus, so G1 supplies its active power from W and the
network supplies the rest.

In this case Elplek's result box shows G1's terminal at 6000.0 V, its `Vn`,
and the comparison uses that set point.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare_load_flow_generator as base  # noqa: E402

GENERATOR_TERMINAL_LL = 6000.0
GENERATOR_BUS_LOAD = 2e6 * complex(0.8, 0.6)
DISPLAYED = {
    "F1 internal voltage": (20053.1, 30.2),
    "F1 current": (112.2, -37.1),
    "F1 power": (3.8859e6, 37.1),
    "Ld1 current": (144.3, -25.8),
    "Ld2 current": (192.5, -36.5),
    "G1 internal voltage": (6201.5, 35.0),
    "G1 terminal voltage": (6000.0, 30.4),
    "G1 current": (306.9, -19.4),
    "G1 power": (3.1893e6, 19.8),
}
TOLERANCES = {  # magnitude (in the displayed unit), angle in degrees
    "F1 internal voltage": (0.1, 0.05),
    "F1 current": (0.05, 0.05),
    "F1 power": (100.0, 0.05),
    "Ld1 current": (0.05, 0.05),
    "Ld2 current": (0.05, 0.05),
    "G1 internal voltage": (0.1, 0.05),
    "G1 terminal voltage": (0.05, 0.05),
    "G1 current": (0.05, 0.05),
    "G1 power": (100.0, 0.05),
}


def solve() -> dict[str, complex]:
    return base.solve(GENERATOR_TERMINAL_LL, GENERATOR_BUS_LOAD)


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
