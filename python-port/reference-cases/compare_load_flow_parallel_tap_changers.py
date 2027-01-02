"""Compare Elplek's load flow with two parallel tap-changing transformers.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_parallel_tap_changers.py

`sld/lf_parallel_tap_changers.sld` is `lf_tap_changer.sld` with a second
transformer T2 beside T1, between the same buses: 20/6.1 kV instead of
20/6 kV and 0.3 + j3 ohm instead of 0.2 + j2 ohm, with the same secondary
system voltage of 6300 V and the same tap limits. Elplek 0.995 ran "Load
flow with tap changers" and "Output voltages and tap changers"; the boxes of
T1 and T2 were read only for the first.

T1 has the larger dV/dtap and regulates the voltage; T2 follows it. Because
their rated ratios differ, so do their taps: equal taps would give 0.955 for
both and 29.3 and 58.9 A on the primary sides. Elplek warned of small
magnetizing currents (see `compare_load_flow_tap_changer.py`) and of
"inconsistent voltages in node 4", the 6 kV bus where the two rated secondary
voltages differ.
"""
from __future__ import annotations

import sys
from cmath import rect
from math import radians, sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare_load_flow_generator as base  # noqa: E402
import compare_load_flow_tap_changer as single  # noqa: E402
from elplek import Branch, Bus, Network, Shunt, Transformer  # noqa: E402
from elplek.elplek_load_flow import ElplekLoad  # noqa: E402
from elplek.elplek_tap_changer import (  # noqa: E402
    ElplekTapChanger,
    ElplekTapLoadFlowResult,
    solve_elplek_tap_load_flow,
)

# name: (internal bus, rated secondary voltage, primary R, leakage X)
TRANSFORMERS = {"T1": (2, 6000.0, 0.2, 2.0), "T2": (4, 6100.0, 0.3, 3.0)}
MAGNETIZING_CURRENT = 1.0  # CheckMagnetizingCurrent keeps it at 1 A or more
SECONDARY_BASE = 6000.0
TAP_RATIOS_DISPLAYED = {  # 1/(1+t), three decimals
    "load_flow": {"T1": 0.949, "T2": 0.964},
    "output_voltages": {"T1": 0.948, "T2": 0.964},
}
DISPLAYED = {
    "load_flow": {
        "F1 internal voltage": (20081.8, 30.3),
        "F1 current": (202.5, -29.6),
        "F1 power": (7.0157e6, 29.6),
        "T1 secondary voltage": (6300.0, 29.8),
        "T1 primary current": (35.71, -38.6),
        "T1 secondary current": (110.9, -37.3),
        "T2 secondary voltage": (6300.0, 29.8),
        "T2 primary current": (23.54, -38.9),
        "T2 secondary current": (72.42, -36.9),
    },
    "output_voltages": {
        "F1 internal voltage": (20084.7, 30.3),
        "F1 current": (208.4, -29.8),
        "F1 power": (7.2205e6, 29.8),
    },
}
TOLERANCES = {  # magnitude (in the displayed unit), angle in degrees
    "F1 internal voltage": (0.05, 0.05),
    "F1 current": (0.05, 0.05),
    "F1 power": (100.0, 0.05),
    "T1 secondary voltage": (0.05, 0.05),
    "T1 primary current": (0.005, 0.05),
    "T1 secondary current": (0.05, 0.05),
    "T2 secondary voltage": (0.05, 0.05),
    "T2 primary current": (0.005, 0.05),
    "T2 secondary current": (0.005, 0.05),
}
_LEAD = rect(sqrt(3), radians(30))
_SLACK_PHASE = base.BASE_VOLTAGE / sqrt(3)
_CURRENT_BASE = base.BASE_POWER / (3 * _SLACK_PHASE)


def _transformer_parts(name: str, tap: float) -> tuple[complex, complex, complex, float]:
    """Per-unit primary impedance, magnetizing admittance, secondary impedance, ratio."""
    _, rated_secondary, resistance, reactance = TRANSFORMERS[name]
    scale = 1.0 + tap
    rated = rated_secondary / SECONDARY_BASE
    primary = complex(resistance, reactance / 2) / scale / base.BASE_IMPEDANCE
    current = max(MAGNETIZING_CURRENT / scale, 1.0)
    open_circuit = 0.57735 * base.BASE_VOLTAGE / scale / current
    magnetizing = sqrt(open_circuit**2 - (resistance / scale) ** 2) - reactance / 2 / scale
    secondary = 1j * reactance / 2 * scale * rated**2 / base.BASE_IMPEDANCE
    return primary, 1 / (1j * magnetizing / base.BASE_IMPEDANCE), secondary, 1 / scale / rated


def network_for_taps(taps: tuple[float, ...]) -> Network:
    """Return the per-unit network (20 kV and 6 kV bases) for both taps."""
    result = Network()
    for bus_id in (base.SLACK, base.GENERATOR, *(t[0] for t in TRANSFORMERS.values())):
        result.add_bus(Bus(bus_id))
    for (name, (internal, *_)), tap in zip(TRANSFORMERS.items(), taps):
        primary, magnetizing, secondary, ratio = _transformer_parts(name, tap)
        result.add_branch(Branch(base.SLACK, internal, primary.real, primary.imag))
        result.shunts.append(Shunt(internal, magnetizing))
        result.transformers.append(
            Transformer(internal, base.GENERATOR, secondary, secondary, tap_ratio=ratio)
        )
    return result


def solve_taps(calculation: str = "load_flow") -> ElplekTapLoadFlowResult:
    return solve_elplek_tap_load_flow(
        network_for_taps,
        [
            ElplekTapChanger(
                base.GENERATOR,
                single.TARGET_VOLTAGE_LL / SECONDARY_BASE,
                0.85,
                1.15,
                name,
                primary_bus_id=base.SLACK,
                rated_ratio=rated_secondary / SECONDARY_BASE,
            )
            for name, (_, rated_secondary, _, _) in TRANSFORMERS.items()
        ],
        slack_voltages={base.SLACK: 1.0},
        loads=[
            ElplekLoad(base.SLACK, single.LD1_POWER / base.BASE_POWER, name="Ld1"),
            ElplekLoad(base.GENERATOR, single.LD2_POWER / base.BASE_POWER, name="Ld2"),
        ],
        calculation=calculation,
    )


def solve(calculation: str = "load_flow") -> dict[str, complex]:
    """Return the displayed quantities (line voltages with the 30 degree lead)."""
    result = solve_taps(calculation)
    flow = result.load_flow
    feeder_power = flow.slack_powers[base.SLACK] * base.BASE_POWER
    feeder_current = (feeder_power / (3 * _SLACK_PHASE)).conjugate()
    values = {
        "F1 internal voltage": (_SLACK_PHASE + base.FEEDER_IMPEDANCE * feeder_current)
        * _LEAD,
        "F1 current": feeder_current,
        "F1 power": feeder_power,
    }
    secondary_voltage = flow.bus_voltages[base.GENERATOR]
    for (name, (internal, *_)), tap in zip(TRANSFORMERS.items(), result.taps):
        primary, _, secondary, ratio = _transformer_parts(name, tap)
        middle = flow.bus_voltages[internal]
        values[f"{name} secondary voltage"] = (
            secondary_voltage * _SLACK_PHASE / base.RATIO * _LEAD
        )
        values[f"{name} primary current"] = (
            (flow.bus_voltages[base.SLACK] - middle) / primary * _CURRENT_BASE
        )
        values[f"{name} secondary current"] = (
            (middle / ratio - secondary_voltage) / secondary * _CURRENT_BASE * base.RATIO
        )
    return values


def compare(calculation: str = "load_flow") -> dict[str, tuple[float, float]]:
    """Return magnitude and angle errors against Elplek's boxes (not the taps)."""
    displayed = DISPLAYED[calculation]
    values = solve(calculation)
    return base.errors_against({name: values[name] for name in displayed}, displayed)


def main() -> None:
    for calculation, ratios in TAP_RATIOS_DISPLAYED.items():
        print(calculation)
        for (name, ratio), tap in zip(ratios.items(), solve_taps(calculation).taps):
            print(f"  {name} tap ratio {1 / (1 + tap):.4f} (Elplek {ratio})")
            assert round(1 / (1 + tap), 3) == ratio, name
        for name, (magnitude_error, angle_error) in compare(calculation).items():
            print(f"  {name}: errors {magnitude_error:.4g}, {angle_error:.3f} deg")
            magnitude_limit, angle_limit = TOLERANCES[name]
            assert magnitude_error <= magnitude_limit, name
            assert angle_error <= angle_limit, name


if __name__ == "__main__":
    main()
