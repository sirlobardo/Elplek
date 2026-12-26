"""Compare Elplek's "given generator OUTPUT voltage" calculations.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_output_voltages.py

Two runs of Elplek 0.995:

* "Solve net with given generator OUTPUT voltage" on
  `sld/lf_generator_two_loads.sld`: G1's terminal is held at its Vn = 6000 V
  at its angle 0 (displayed 30 deg with the 30 deg line lead), loads are
  constant impedances at their nominal voltage.
* "Output voltages and tap changers" on `sld/lf_tap_changer.sld` (no
  generator): T1's tap brings its secondary voltage to 6300 V with
  constant-impedance loads. Elplek showed the tap as 0.945.

In the first run both terminals of T1 are at their set voltages, in phase, and
yet about 1.7 kW crosses it: Elplek's T model has T1's whole resistance on the
primary side, where half the magnetizing current drops 0.1 V, 8.7e-6 rad.
The T1 box is sensitive to this; with the resistance split between the sides
T1 would carry 0.5000 A at -90 deg. F1's power box was cut after "5.009E6".
"""
from __future__ import annotations

import sys
from cmath import rect
from math import radians, sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare_load_flow_generator as base  # noqa: E402
import compare_load_flow_tap_changer as tap_case  # noqa: E402
from elplek.elplek_load_flow import ElplekGenerator, ElplekLoad  # noqa: E402
from elplek.elplek_output_voltages import solve_elplek_output_voltages  # noqa: E402
from elplek.elplek_tap_changer import (  # noqa: E402
    ElplekTapChanger,
    solve_elplek_tap_load_flow,
)

LD1_POWER = 5e6 * complex(0.9, sqrt(0.19))
LD2_POWER = 2e6 * complex(0.8, 0.6)
DISPLAYED = {
    "generator": {
        "G1 internal voltage": (6209.1, 32.5),
        "G1 terminal voltage": (6000.0, 30.0),
        "G1 current": (193.3, -37.3),
        "G1 power": (2.0092e6, 37.3),
        "F1 internal voltage": (20053.1, 30.2),
        "F1 current": (144.6, -26.0),
        "F1 power": (5.009e6, 26.0),
        "T1 primary current": (0.4978, -84.3),
        "T1 secondary current": (1.691, 84.4),
    },
    "tap": {
        "T1 secondary voltage": (6300.0, 29.6),
        "T1 primary current": (64.76, -38.1),
        "T1 secondary current": (202.1, -37.3),
        "F1 internal voltage": (20084.1, 30.3),
        "F1 current": (208.1, -29.6),
        "F1 power": (7.2082e6, 29.6),
    },
}
TAP_RATIO_DISPLAYED = 0.945
TOLERANCES = {  # magnitude (in the displayed unit), angle in degrees
    "generator": {
        "G1 internal voltage": (0.05, 0.05),
        "G1 terminal voltage": (0.05, 0.05),
        "G1 current": (0.05, 0.05),
        "G1 power": (50.0, 0.05),
        "F1 internal voltage": (0.05, 0.05),
        "F1 current": (0.05, 0.05),
        "F1 power": (100.0, 0.05),
        "T1 primary current": (0.0005, 0.05),  # display resolution is 0.0001
        "T1 secondary current": (0.0005, 0.05),
    },
    "tap": {
        "T1 secondary voltage": (0.05, 0.05),
        "T1 primary current": (0.005, 0.05),
        "T1 secondary current": (0.05, 0.05),
        "F1 internal voltage": (0.05, 0.05),
        "F1 current": (0.05, 0.05),
        "F1 power": (100.0, 0.05),
    },
}
_LEAD = rect(sqrt(3), radians(30))
_SLACK_PHASE = base.BASE_VOLTAGE / sqrt(3)
_TO_AMPERES = base.BASE_POWER / (3 * _SLACK_PHASE)


def _feeder(flow) -> dict[str, complex]:
    power = flow.slack_powers[base.SLACK] * base.BASE_POWER
    current = (power / (3 * _SLACK_PHASE)).conjugate()
    return {
        "F1 internal voltage": (_SLACK_PHASE + base.FEEDER_IMPEDANCE * current) * _LEAD,
        "F1 current": current,
        "F1 power": power,
    }


def _loads() -> list[ElplekLoad]:
    return [
        ElplekLoad(base.SLACK, LD1_POWER / base.BASE_POWER, name="Ld1"),
        ElplekLoad(base.GENERATOR, LD2_POWER / base.BASE_POWER, name="Ld2"),
    ]


def solve_generator() -> dict[str, complex]:
    impedance = base.GENERATOR_IMPEDANCE * base.RATIO**2 / base.BASE_IMPEDANCE
    flow = solve_elplek_output_voltages(
        base.network(),
        slack_voltages={base.SLACK: 1.0},
        generators=[ElplekGenerator(base.GENERATOR, 3.0, 1.0, impedance, name="G1")],
        loads=_loads(),
    )
    to_generator_volts = _SLACK_PHASE / base.RATIO * _LEAD
    feeder = _feeder(flow)
    load_currents = [current * _TO_AMPERES for current in flow.load_currents]
    generator_current = flow.generator_currents[0] * _TO_AMPERES
    return {
        "G1 internal voltage": flow.generator_internal_voltages[0] * to_generator_volts,
        "G1 terminal voltage": flow.bus_voltages[base.GENERATOR] * to_generator_volts,
        "G1 current": generator_current * base.RATIO,
        "G1 power": flow.generator_powers[0] * base.BASE_POWER,
        "T1 primary current": feeder["F1 current"] - load_currents[0],
        "T1 secondary current": (load_currents[1] - generator_current) * base.RATIO,
        **feeder,
    }


def solve_tap() -> tuple[float, dict[str, complex]]:
    result = solve_elplek_tap_load_flow(
        tap_case.network_for_taps,
        [ElplekTapChanger(base.GENERATOR, 6300.0 / 6000.0, 0.85, 1.15, "T1")],
        slack_voltages={base.SLACK: 1.0},
        loads=_loads(),
        calculation="output_voltages",
    )
    flow = result.load_flow
    feeder = _feeder(flow)
    return 1 / (1 + result.taps[0]), {
        "T1 secondary voltage": flow.bus_voltages[base.GENERATOR]
        * _SLACK_PHASE
        / base.RATIO
        * _LEAD,
        "T1 primary current": feeder["F1 current"] - flow.load_currents[0] * _TO_AMPERES,
        "T1 secondary current": flow.load_currents[1] * _TO_AMPERES * base.RATIO,
        **feeder,
    }


def compare(case: str) -> dict[str, tuple[float, float]]:
    """Return magnitude and angle errors against Elplek's boxes for a case."""
    values = solve_generator() if case == "generator" else solve_tap()[1]
    return base.errors_against(values, DISPLAYED[case])


def main() -> None:
    ratio, _ = solve_tap()
    print(f"T1 tap ratio {ratio:.4f} (Elplek {TAP_RATIO_DISPLAYED})")
    assert round(ratio, 3) == TAP_RATIO_DISPLAYED
    for case in DISPLAYED:
        for name, (magnitude_error, angle_error) in compare(case).items():
            print(f"{case}, {name}: errors {magnitude_error:.4g}, {angle_error:.3f} deg")
            magnitude_limit, angle_limit = TOLERANCES[case][name]
            assert magnitude_error <= magnitude_limit, (case, name)
            assert angle_error <= angle_limit, (case, name)


if __name__ == "__main__":
    main()
