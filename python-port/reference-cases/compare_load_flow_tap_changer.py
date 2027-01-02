"""Compare Elplek's load flow with an on-load tap changer.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_load_flow_tap_changer.py

`sld/lf_tap_changer.sld` is `lf_two_loads.sld` with T1's secondary system
voltage set to 6300 V and its tap limits "tapmin" 0.85 and "tapmax" 1.15.
Elplek 0.995 ran "Load flow with tap changers". It displayed T1's tap as
0.946 (the relative primary voltage 1/(1+t)) and warned "T1: Small
magnetization current. Default used.": T1's magnetizing current 1 A divided
by 1 + t falls below 1 A, and with no rated power given
`CheckMagnetizingCurrent` raises it back to 1 A. The model below follows
that. Double-clicking Ld2 gave an access-violation message, so T1's box
gives Ld2's voltage and current.

T1 is Elplek's coupled-coil model referred to the 20 kV side: R1/(1+t) and
half of X/(1+t) on the primary side, the magnetizing reactance, the other
half of X/(1+t) on the secondary side, then an ideal ratio 1 : (1+t).
"""
from __future__ import annotations

import sys
from cmath import rect
from math import radians, sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare_load_flow_generator as base  # noqa: E402
from elplek import Branch, Bus, Network, Shunt, Transformer  # noqa: E402
from elplek.elplek_load_flow import ElplekLoad  # noqa: E402
from elplek.elplek_tap_changer import (  # noqa: E402
    ElplekTapChanger,
    ElplekTapLoadFlowResult,
    solve_elplek_tap_load_flow,
)

T1_PRIMARY_RESISTANCE = 0.2
T1_LEAKAGE_REACTANCE = 2.0
T1_MAGNETIZING_CURRENT = 1.0
T1_MINIMUM_MAGNETIZING_CURRENT = 1.0  # CheckMagnetizingCurrent, no rated power
TARGET_VOLTAGE_LL = 6300.0
LD1_POWER = 5e6 * complex(0.9, sqrt(0.19))
LD2_POWER = 2e6 * complex(0.8, 0.6)
DISPLAYED = {
    "T1 tap ratio": 0.946,  # 1/(1+t), three decimals
    "Ld2 voltage": (6299.9, 29.6),
    "Ld2 current": (183.3, -37.3),
    "T1 primary current": (58.76, -38.1),
    "F1 internal voltage": (20081.2, 30.3),
    "F1 current": (202.1, -29.4),
    "F1 power": (7.0025e6, 29.4),
}
TOLERANCES = {  # magnitude (in the displayed unit), angle in degrees
    "Ld2 voltage": (0.05, 0.05),
    "Ld2 current": (0.05, 0.05),
    "T1 primary current": (0.005, 0.05),
    "F1 internal voltage": (0.05, 0.05),
    "F1 current": (0.05, 0.05),
    "F1 power": (100, 0.05),
}
_LEAD = rect(sqrt(3), radians(30))
_SLACK_PHASE = base.BASE_VOLTAGE / sqrt(3)
_INTERNAL = base.MAGNETIZING


def network_for_taps(taps: tuple[float, ...]) -> Network:
    """Return the 20 kV-referred per-unit network with T1 at tap taps[0]."""
    (tap,) = taps
    scale = 1.0 + tap
    result = Network()
    for bus_id in (base.SLACK, _INTERNAL, base.GENERATOR):
        result.add_bus(Bus(bus_id))
    primary = complex(T1_PRIMARY_RESISTANCE, T1_LEAKAGE_REACTANCE / 2) / scale
    primary /= base.BASE_IMPEDANCE
    result.add_branch(Branch(base.SLACK, _INTERNAL, primary.real, primary.imag))
    current = max(T1_MAGNETIZING_CURRENT / scale, T1_MINIMUM_MAGNETIZING_CURRENT)
    open_circuit = 0.57735 * base.BASE_VOLTAGE / scale / current
    magnetizing = sqrt(open_circuit**2 - (T1_PRIMARY_RESISTANCE / scale) ** 2)
    magnetizing -= T1_LEAKAGE_REACTANCE / 2 / scale
    result.shunts.append(Shunt(_INTERNAL, 1 / (1j * magnetizing / base.BASE_IMPEDANCE)))
    secondary = 1j * T1_LEAKAGE_REACTANCE / 2 * scale / base.BASE_IMPEDANCE
    result.transformers.append(
        Transformer(_INTERNAL, base.GENERATOR, secondary, secondary, tap_ratio=1 / scale)
    )
    return result


def solve_taps() -> ElplekTapLoadFlowResult:
    return solve_elplek_tap_load_flow(
        network_for_taps,
        [ElplekTapChanger(base.GENERATOR, TARGET_VOLTAGE_LL / 6000.0, 0.85, 1.15, "T1")],
        slack_voltages={base.SLACK: 1.0},
        loads=[
            ElplekLoad(base.SLACK, LD1_POWER / base.BASE_POWER, name="Ld1"),
            ElplekLoad(base.GENERATOR, LD2_POWER / base.BASE_POWER, name="Ld2"),
        ],
    )


def solve() -> dict[str, complex | float]:
    """Return the displayed quantities (line voltages with the 30 degree lead)."""
    result = solve_taps()
    flow = result.load_flow
    feeder_power = flow.slack_powers[base.SLACK] * base.BASE_POWER
    feeder_current = (feeder_power / (3 * _SLACK_PHASE)).conjugate()
    load_current = flow.load_currents[1] * base.BASE_POWER / (3 * _SLACK_PHASE)
    ld1_current = (LD1_POWER / (3 * _SLACK_PHASE)).conjugate()
    return {
        "T1 tap ratio": 1 / (1 + result.taps[0]),
        "Ld2 voltage": flow.bus_voltages[base.GENERATOR] * _SLACK_PHASE / base.RATIO * _LEAD,
        "Ld2 current": load_current * base.RATIO,
        "T1 primary current": feeder_current - ld1_current,
        "F1 internal voltage": (_SLACK_PHASE + base.FEEDER_IMPEDANCE * feeder_current)
        * _LEAD,
        "F1 current": feeder_current,
        "F1 power": feeder_power,
    }


def compare() -> dict[str, tuple[float, float]]:
    """Return magnitude and angle errors against Elplek's boxes (not the tap)."""
    values = solve()
    displayed = {name: value for name, value in DISPLAYED.items() if name in TOLERANCES}
    return base.errors_against(
        {name: values[name] for name in displayed}, displayed
    )


def main() -> None:
    values = solve()
    print(f"T1 tap ratio {values['T1 tap ratio']:.4f} (Elplek {DISPLAYED['T1 tap ratio']})")
    assert round(values["T1 tap ratio"], 3) == DISPLAYED["T1 tap ratio"]
    for name, (magnitude_error, angle_error) in compare().items():
        print(f"{name}: errors {magnitude_error:.4g}, {angle_error:.3f} deg")
        magnitude_limit, angle_limit = TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


if __name__ == "__main__":
    main()
