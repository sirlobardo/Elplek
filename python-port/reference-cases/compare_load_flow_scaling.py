"""Compare Elplek's load multiplier and load scenarios with its load flow.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_scaling.py

`sld/lf_load_scaling.sld` is `lf_two_loads.sld` with a global load
multiplier of 1.2 (the line after the ")" flag), Ld2's own multiplier m set
to 0.5, and scenario B lines for both loads: Ld1 4 MVA, PF 0.8 at 20 kV,
m = 1; Ld2 1 MVA, PF 0.9 at 6 kV, m = 2. Elplek 0.995 ran "Load Flow
calculation" twice: with no scenario ("none" under Advanced > Load scenario
and multiplier) and with scenario B. The active scenario is not saved in
the file.

Elplek opened an access-violation message when a load was double-clicked
in this diagram, so only F1's result box was read in each run. (The same
message appeared for a load in `lf_tap_changer.sld`, which has no load
multiplier; its cause is not known.) F1 carries both loads and T1's
losses, so its box depends on every load's power.
"""
from __future__ import annotations

import sys
from cmath import rect
from math import radians, sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare_load_flow_generator as base  # noqa: E402
from elplek.elplek_load_flow import (  # noqa: E402
    ElplekLoadParameters,
    elplek_load,
    solve_elplek_load_flow,
)

LOAD_MULTIPLIER = 1.2
LD1 = ElplekLoadParameters(5e6, 20_000.0, 0.9)
LD2 = ElplekLoadParameters(2e6, 6_000.0, 0.8, multiplier=0.5)
SCENARIOS = {
    "Ld1": {"B": ElplekLoadParameters(4e6, 20_000.0, 0.8)},
    "Ld2": {"B": ElplekLoadParameters(1e6, 6_000.0, 0.9, multiplier=2.0)},
}
DISPLAYED = {  # F1's box per scenario: internal voltage, current, power
    None: {
        "F1 internal voltage": (20080.6, 30.3),
        "F1 current": (207.9, -28.0),
        "F1 power": (7.2018e6, 28.0),
    },
    "B": {
        "F1 internal voltage": (20092.1, 30.3),
        "F1 current": (208.1, -33.6),
        "F1 power": (7.208e6, 33.6),
    },
}
TOLERANCES = {  # magnitude (in the displayed unit), angle in degrees
    "F1 internal voltage": (0.05, 0.05),
    "F1 current": (0.05, 0.05),
    "F1 power": (1e3, 0.05),
}
_LEAD = rect(sqrt(3), radians(30))
_SLACK_PHASE = base.BASE_VOLTAGE / sqrt(3)


def _per_unit(parameters: ElplekLoadParameters, base_voltage: float) -> ElplekLoadParameters:
    return ElplekLoadParameters(
        parameters.apparent_power / base.BASE_POWER,
        parameters.nominal_voltage / base_voltage,
        parameters.power_factor,
        parameters.multiplier,
    )


def solve(scenario: str | None = None) -> dict[str, complex]:
    """Return F1's displayed quantities for no scenario or scenario B."""
    loads = []
    for label, parameters, bus, base_voltage in (
        ("Ld1", LD1, base.SLACK, 20_000.0),
        ("Ld2", LD2, base.GENERATOR, 6_000.0),
    ):
        loads.append(
            elplek_load(
                bus,
                _per_unit(parameters, base_voltage),
                load_multiplier=LOAD_MULTIPLIER,
                scenario=scenario,
                scenarios={
                    key: _per_unit(value, base_voltage)
                    for key, value in SCENARIOS[label].items()
                },
                name=label,
            )
        )
    flow = solve_elplek_load_flow(
        base.network(), slack_voltages={base.SLACK: 1.0}, loads=loads
    )
    feeder_power = flow.slack_powers[base.SLACK] * base.BASE_POWER
    feeder_current = (feeder_power / (3 * _SLACK_PHASE)).conjugate()
    return {
        "F1 internal voltage": (_SLACK_PHASE + base.FEEDER_IMPEDANCE * feeder_current)
        * _LEAD,
        "F1 current": feeder_current,
        "F1 power": feeder_power,
    }


def compare(scenario: str | None = None) -> dict[str, tuple[float, float]]:
    """Return magnitude and angle errors against F1's result box."""
    return base.errors_against(solve(scenario), DISPLAYED[scenario])


def main() -> None:
    for scenario in DISPLAYED:
        for name, (magnitude_error, angle_error) in compare(scenario).items():
            print(
                f"scenario {scenario or 'none'}, {name}: errors "
                f"{magnitude_error:.4g}, {angle_error:.3f} deg"
            )
            magnitude_limit, angle_limit = TOLERANCES[name]
            assert magnitude_error <= magnitude_limit, (scenario, name)
            assert angle_error <= angle_limit, (scenario, name)


if __name__ == "__main__":
    main()
