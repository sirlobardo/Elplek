"""Compare the load flow and dynamic faults with the other transformers with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_three_winding_fault.py

The network has the components that the other diagrams lack::

    F10 -- N1 -- T32 -- N2 -- AT3 -- N4 -- Zs1 -- N6 -- iz1 -- N7
                  |            |                  |            |
                  N3           N5                 G8           Ld15
                  |            |
        Ld16, yd2 and Asm6     Ld17

T32 is a three-winding transformer, AT3 an autotransformer with a tertiary winding,
yd2 an ideal 1:1 Y-D transformer, Zs1 a sequence impedance and iz1 an isolating
impedance. Elplek calculated the network drawn on its screen; that drawing was not
saved. The default is T32 Y-Y-D with -30 degrees, AT3 with a delta tertiary and yd2
earthed, with -30 degrees. The variants change these.

Boxes give phase a, with line-to-line voltages (V_ab). Elplek shows the secondary
current of the autotransformer with the opposite sign; here it flows into the
component, as every other one. Elplek interpolates the magnitude and the angle
between the calculated instants, so the comparison does too. The limits are the
resolution of the display and 0.01 %.

Elplek showed "negative resistance !?", alone or with "capacitive impedance", in the
faults on N5 and, with the first variant, on N2. The port warns in the same cases.

The line-to-earth fault of the second variant is on a bus without any earthing. No
current flows in the fault, but Elplek shows almost 1 kA in the primary winding: its
zero sequence equations of a Y-Y-D transformer have a term of the voltage of the
delta, which the port keeps.
"""
from __future__ import annotations

import sys
import warnings
from bisect import bisect_right
from cmath import phase, rect
from dataclasses import dataclass, field, replace
from functools import cache
from math import degrees, radians
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_iec60909_fault import SAVED, _drawn  # noqa: E402
from elplek.asynchronous_fault import MachineCouplingWarning  # noqa: E402
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_dynamic_fault import SldDynamicFault, solve_sld_dynamic_fault  # noqa: E402
from elplek.sld_load_flow import SldLoadFlowResult, solve_sld_load_flow  # noqa: E402

N1, N2, N3, N4 = (160, 160), (176, 176), (144, 176), (176, 208)
N5, N6, N7, N8 = (192, 192), (176, 240), (176, 272), (144, 192)

# symbol, first terminal and parameters
COMPONENTS = {
    "F10": ("feeder_d", N1, {
        "Vpp": 110000, "R1": 0.5, "X1": 5, "R0": 0.8, "X0": 7, "R2": 0.5, "X2": 5,
    }),
    "T32": ("Trafo3c_d", N1, {
        "V1": 110000, "V2": 20000, "V3": 10000, "X1": 40, "X3": 55, "X2": 0.8,
        "R1": 1, "R2": 0.03, "R3": 0.02, "VA": 3e7, "VAs": 3e7, "VAt": 3e7, "type": 2,
        "phase": 0, "R1g": 1, "X1g": 2, "R2g": 0.3, "X2g": 0.4,
        "Z0_12": 0.9, "Z0_13": 0.85, "Z0_23": 0.95,
    }),
    "Ld16": ("Load_l", N3, {"VA": 12e6, "Vn": 10000, "pf": 0.9, "m": 1}),
    "yd2": ("YDideal_a", N3, {"grnd": 1}),
    "Asm6": ("Asmot_d", N8, {
        "Vn": 10000, "Pn": 8e5, "sn": 0.01, "pf": 0.88, "eff": 0.95, "IsIn": 5.5, "P": 6e5,
    }),
    "AT3": ("Autotrafo_a", N2, {
        "V1": 20000, "V2": 10000, "X1": 1.5, "R1": 0.1, "Rg": 0.2, "Xg": 0.3, "V3": 6000,
        "D": 1, "X2": 0.8, "R2": 0.05, "X3": 0.6, "R3": 0.04,
    }),
    "Ld17": ("Load_r", N5, {"VA": 1e6, "Vn": 6000, "pf": 0.9, "m": 1}),
    "Zs1": ("Z012_a", N4, {"R1": 0.2, "X1": 1.5, "R2": 0.3, "X2": 1.2, "R0": 0.5, "X0": 4}),
    "G8": ("Gener_l", N6, {
        "Vn": 10000, "Rs": 0.1, "X": 12, "X'": 3, 'X"': 2, "T'": 0.9, 'T"': 0.04, "X0": 1,
        "X2": 2.2, "Xq'": 3.5, 'Xq"': 2.3, "Tq'": 0.8, 'Tq"': 0.05, "P": 4e6, "VAn": 1e7,
        "pf": 0.8,
    }),
    "iz1": ("isol_a", N6, {"R": 0.3, "X": 2}),
    "Ld15": ("Load_d", N7, {"VA": 1.5e6, "Vn": 10000, "pf": 0.8, "m": 1}),
}  # fmt: skip
VARIANTS = {
    "": {},
    "Y-Y-Y, Y tertiary": {"T32": {"type": 1}, "AT3": {"D": 0}, "yd2": {"+30?": 1, "grnd": 0}},
    "Y-Y-D +30, unearthed": {"T32": {"phase": 1}, "yd2": {"+30?": 1, "grnd": 0}},
}
EARTH = "single_line_to_ground"
LINES = "line_to_line_ab"
LINES_EARTH = "double_line_to_ground_ab"

# "label" or "label terminal", with " V" for the voltage: (magnitude, angle in degrees)
Box = dict[str, tuple[float, float]]


def drawing(variant: str = "", short_circuit: tuple[int, int] | None = None) -> SldDiagram:
    components = [
        _drawn(symbol, label, point, {**parameters, **VARIANTS[variant].get(label, {})})
        for label, (symbol, point, parameters) in COMPONENTS.items()
    ]
    if short_circuit:
        components.append(_drawn("Short_d", "", short_circuit, {}))
    return replace(SAVED, components=tuple(components), title="")


@dataclass(frozen=True)
class Case:
    """A fault, with its boxes at each time, or the load flow without ``bus``."""

    boxes: dict[float, Box]
    bus: tuple[int, int] | None = None
    fault_type: str = "three_phase"
    variant: str = ""
    from_load_flow: bool = False
    warned: frozenset[str] = field(default=frozenset())

    def solve(self) -> tuple[SldLoadFlowResult | SldDynamicFault, set[str]]:
        """The result and the first words of its warnings."""
        diagram = drawing(self.variant, self.bus)
        if self.bus is None:
            return solve_sld_load_flow(diagram, tap_changers=False), set()
        flow = solve_sld_load_flow(diagram, tap_changers=False) if self.from_load_flow else None
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", MachineCouplingWarning)
            fault = solve_sld_dynamic_fault(diagram, self.fault_type, load_flow=flow)
        return fault, {
            str(warning.message).split()[0]
            for warning in caught
            if warning.category is MachineCouplingWarning  # Elplek has no others
        }


CASES = {
    "load flow": Case({0: {
        "F10": (55.47, -37.6), "T32 0 V": (1.1e5, 30.0), "T32 1 V": (19620.9, 28.7),
        "T32 2 V": (9689.3, -2.4), "T32 0": (55.47, -37.6), "T32 1": (89.98, -178.7),
        "T32 2": (756.1, -58.6), "Ld16": (715.0, -58.3), "yd2 0": (41.36, -64.8),
        "yd2 1": (41.36, -94.8), "yd2 1 V": (9689.3, -32.4), "Asm6": (41.36, -94.8),
        "AT3 0": (89.98, -178.7), "AT3 1": (233.9, 174.9), "AT3 2": (97.78, -55.2),
        "AT3 1 V": (9840.5, 30.7), "AT3 2 V": (5904.3, 0.7), "Ld17": (97.78, -55.2),
        "Zs1": (233.9, 174.9), "Zs1 1 V": (10000.0, 34.1), "iz1 1": (88.58, -34.0),
        "iz1 1 V": (9776.7, 32.8), "G8": (233.9, -5.1), "Ld15": (88.58, -34.0),
    }}),
    "three-phase on N3": Case({
        0: {
            "F10": (1032.4, -86.2), "T32 0 V": (1.0102e5, 30.2), "T32 1 V": (6981.3, 26.6),
            "T32 1": (401.6, 92.2), "T32 2": (12157.1, -116.3), "yd2 0": (270.4, 61.9),
            "yd2 1": (270.4, 31.9), "AT3 1": (817.8, 93.9), "AT3 2": (46.75, -58.5),
            "AT3 1 V": (4858.8, 27.3), "AT3 2 V": (2915.3, -2.7), "G8": (817.8, -86.1),
            "G8 V": (7002.1, 27.0), "iz1 1": (59.35, -41.0), "iz1 1 V": (6852.6, 25.8),
            "Asm6": (270.4, 31.9),
        },
        0.1: {"G8": (670.0, -86.7), "Asm6": (48.12, -0.5)},
        0.2: {"G8": (627.4, -86.9), "Asm6": (8.668, -36.9)},
    }, N3),
    "line to earth on N3": Case({0: {
        "F10": (865.1, -114.9), "T32 0 V": (1.0789e5, 31.8), "T32 1 V": (17219.4, 46.1),
        "T32 2 V": (4832.4, 56.8), "T32 1": (361.7, 61.9), "T32 2": (12162.3, -116.2),
        "yd2 0": (6484.8, 63.7), "yd2 1": (215.5, 65.9), "AT3 1": (712.3, 64.8),
        "AT3 2": (46.90, -58.2), "AT3 2 V": (3871.1, 16.7), "Zs1 V": (8791.7, 41.5),
        "G8": (712.3, -115.2), "G8 V": (9194.7, 36.4), "iz1 1": (64.69, -30.7),
        "Asm6": (215.5, 65.9),
    }}, N3, EARTH),
    "line to line on N3": Case({0: {
        "F10": (1032.2, -86.2), "T32 0 V": (1.0359e5, 32.1), "T32 1 V": (11394.3, 55.7),
        "T32 1": (405.5, 93.0), "T32 2": (10833.7, -87.2), "yd2 0": (215.5, 95.9),
        "yd2 1": (105.6, 104.2), "yd2 1 V": (4832.2, -93.2), "AT3 1": (825.9, 94.6),
        "AT3 2": (62.03, -77.4), "Zs1 V": (6451.7, 46.7), "G8 V": (7632.3, 37.4),
        "iz1 1": (57.93, -41.4), "Ld16": (334.8, -119.0), "Asm6": (105.6, 104.2),
    }}, N3, LINES),
    "two lines to earth on N3": Case({0: {
        "F10": (1032.4, -86.2), "T32 1": (401.6, 92.2), "T32 2": (12157.1, -116.3),
        "yd2 0": (12571.8, 4.7), "yd2 1": (270.4, 31.9), "AT3 1": (817.8, 93.9),
        "G8": (817.8, -86.1),
    }}, N3, LINES_EARTH),
    "three-phase on N4": Case({0: {
        "F10": (406.4, -82.1), "T32 1 V": (14301.1, 28.3), "T32 2 V": (7364.5, -3.0),
        "T32 1": (2112.8, -88.1), "T32 2": (511.6, -53.0), "AT3 1": (4225.6, -88.1),
        "Zs1": (1616.3, 93.0), "G8 V": (4236.5, 25.4), "iz1 1": (35.91, -42.7),
        "Ld16": (510.2, -58.8), "Asm6": (52.08, 2.6),
    }}, N4),
    "line to earth on N4": Case({0: {
        "F10": (280.5, -73.9), "T32 1 V": (17426.5, 31.5), "T32 2 V": (8435.7, -3.7),
        "T32 1": (1893.4, -81.7), "T32 2": (618.8, -62.3), "AT3 1": (3829.7, -83.9),
        "AT3 2": (62.63, -81.1), "AT3 1 V": (6031.6, 46.8), "AT3 2 V": (2736.2, -6.9),
        "Zs1": (883.6, 98.3), "G8 V": (7377.3, 37.0), "iz1 1": (56.42, -43.5),
        "yd2 0": (11.60, -29.2), "yd2 1": (24.09, -109.0), "Ld16": (609.1, -62.8),
    }}, N4, EARTH),
    "line to line on N4": Case({0: {
        "F10": (380.4, -55.4), "T32 1": (1843.0, -58.3), "T32 2": (639.7, -66.0),
        "T32 2 V": (7985.0, -10.2), "AT3 1": (3661.6, -58.1), "AT3 2": (81.12, -88.4),
        "AT3 2 V": (2920.3, -62.6), "Zs1": (1415.7, 124.1), "G8 V": (3893.0, 23.5),
        "iz1 1": (53.59, -67.6), "yd2 0": (10.94, -113.1), "Asm6": (41.37, -94.6),
    }}, N4, LINES),
    "two lines to earth on N4": Case({0: {
        "F10": (392.5, -66.1), "T32 1": (2171.7, -81.3), "T32 2": (605.7, -63.9),
        "T32 2 V": (7812.3, -8.8), "AT3 1": (4258.7, -82.6), "AT3 2": (63.15, -90.4),
        "AT3 2 V": (2273.5, -64.5), "Zs1": (1442.1, 116.6), "G8 V": (3965.2, 24.0),
        "iz1 1": (48.63, -64.3), "yd2 0": (5.410, -3.6), "Asm6": (31.12, -75.4),
    }}, N4, LINES_EARTH),
    "line to earth on N4 from the load flow": Case({0: {
        "fault": (4744.4, -80.4), "F10": (280.0, -74.6), "T32 0 V": (1.087e5, 30.4),
        "T32 1": (1884.0, -81.9), "T32 2": (661.2, -61.9), "T32 2 V": (8453.9, -3.3),
        "AT3 1": (3819.0, -84.1), "AT3 2": (65.09, -78.0), "AT3 1 V": (6072.4, 49.9),
        "AT3 2 V": (2754.5, -3.8), "Zs1": (965.7, 114.5), "G8": (965.7, -65.5),
        "G8 V": (7643.4, 44.2), "iz1 1": (60.22, -35.5), "yd2 0": (10.82, -32.3),
        "Asm6": (24.53, -109.3), "Ld16": (651.9, -62.3),
    }}, N4, EARTH, from_load_flow=True),
    "three-phase on N5 from the load flow": Case({
        0: {
            "F10": (628.3, -83.1), "T32 1": (3369.8, -86.4), "T32 1 V": (11202.9, 27.6),
            "T32 2": (418.2, -48.4), "AT3 1": (1660.9, 105.0), "AT3 2": (13957.3, -114.1),
            "G8 V": (4353.4, 37.4), "iz1 1": (38.56, -30.7), "yd2 0": (88.39, 52.3),
            "Asm6": (88.39, 22.3), "Ld16": (443.3, -59.7),
        },
        0.1: {"G8": (1290.8, -73.7), "Asm6": (31.37, -60.3)},
        0.2: {"G8": (1191.9, -72.7), "Asm6": (29.44, -91.8)},
        0.3: {"G8": (1131.1, -72.1), "Asm6": (28.32, -97.5)},
    }, N5, from_load_flow=True, warned=frozenset({"Negative", "Capacitive"})),
    "line to earth on N7 from the load flow": Case({0: {
        "fault": (2833.4, -77.8), "iz1 1": (2854.8, -77.4), "iz1 1 V": (5701.6, 62.7),
        "Ld15": (29.97, -33.2), "F10": (55.47, -37.6), "T32 2": (756.1, -58.6),
        "AT3 1": (233.9, 174.9), "G8": (233.9, -5.1), "Asm6": (41.36, -94.8),
    }}, N7, EARTH, from_load_flow=True),
    "load flow, Y-Y-Y": Case({0: {
        "F10": (52.88, -36.9), "T32 1 V": (19647.9, 28.7), "T32 2 V": (9701.2, 27.6),
        "T32 1": (99.26, 174.8), "T32 2": (755.3, -28.6), "yd2 1 V": (9701.2, 57.6),
        "yd2 0": (41.41, -34.7), "yd2 1": (41.41, -4.7), "AT3 1": (235.4, 171.2),
        "AT3 2": (65.56, -27.4), "AT3 1 V": (9818.9, 28.9), "AT3 2 V": (8806.0, 28.4),
        "iz1 1": (88.58, -35.8), "Asm6": (41.41, -4.7), "G8": (235.4, -8.8),
    }}, variant="Y-Y-Y, Y tertiary"),
    "line to earth on N2, Y-Y-Y": Case({
        0: {
            "F10": (1056.1, -77.1), "T32 0 V": (1.0533e5, 30.9), "T32 1 V": (12505.1, 41.2),
            "T32 2 V": (6529.4, 37.6), "T32 1": (5706.0, -78.5), "T32 2": (347.0, -23.4),
            "yd2 0": (93.11, 93.0), "yd2 1": (98.13, 85.7), "yd2 1 V": (8534.0, 67.2),
            "AT3 0": (351.9, 100.0), "AT3 1": (737.7, 102.5), "AT3 2": (76.51, -36.2),
            "AT3 1 V": (6390.1, 39.8), "AT3 2 V": (5621.2, 39.9), "G8 V": (7654.0, 33.6),
            "iz1 1": (61.03, -44.6), "Ld16": (397.2, -35.5),
        },
        0.1: {"G8": (662.7, -77.8), "Asm6": (74.72, 56.2)},
    }, N2, EARTH, "Y-Y-Y, Y tertiary", warned=frozenset({"Negative"})),
    "three-phase on N3, +30": Case({0: {
        "F10": (1032.4, -86.2), "T32 1": (401.6, 92.2), "T32 2": (12157.1, -56.3),
        "yd2 0": (270.4, 121.9), "yd2 1": (270.4, 151.9), "AT3 1": (817.8, 93.9),
        "Asm6": (270.4, 151.9),
    }}, N3, variant="Y-Y-D +30, unearthed"),
    "line to earth on N3, unearthed": Case({0: {
        "F10": (985.4, -28.7), "T32 0 V": (1.0966e5, 29.7), "T32 1": (2102.6, 173.3),
        "T32 2": (710.8, 0.6), "T32 2 V": (9667.6, 56.9), "yd2 0": (41.27, -5.5),
        "yd2 1": (41.27, 24.5), "yd2 1 V": (9667.6, 86.9), "AT3 0": (2102.6, 173.3),
        "AT3 1": (19.63, 149.8), "AT3 2": (93.99, -58.1), "AT3 2 V": (5860.8, -2.3),
        "G8": (19.63, -30.2), "iz1 1": (83.04, -40.1), "Ld16": (669.8, 1.0),
    }}, N3, EARTH, "Y-Y-D +30, unearthed"),
}  # fmt: skip


def calculated(result: SldLoadFlowResult | SldDynamicFault, name: str, time: float) -> complex:
    """The quantity of a box in phase a."""
    label, _, rest = name.partition(" ")
    terminal = int(rest[0]) if rest[:1].isdigit() else 0
    is_voltage = rest.endswith("V")
    if isinstance(result, SldLoadFlowResult):
        state = result[label]
        return (state.voltages if is_voltage else state.currents)[terminal]
    if label == "fault":
        samples = result.fault_currents
    else:
        samples = (result.voltages if is_voltage else result.currents)(label, terminal)
    values = [a - b if is_voltage else a for a, b, _ in samples]
    last = bisect_right(result.times, time) - 1
    if result.times[last] == time:
        return values[last]
    share = (time - result.times[last]) / (result.times[last + 1] - result.times[last])
    old, new = values[last : last + 2]
    return rect(
        abs(old) + share * (abs(new) - abs(old)), phase(old) + share * phase(new / old)
    )


def limit(magnitude: float) -> float:
    """Allowed vector error: the resolution of the display and 0.01 %."""
    whole = len(str(int(magnitude)))
    digits = 4 if whole < 4 else 5 if whole > 5 else whole + 1
    half_unit = 0.5 * 10.0 ** (whole - digits)
    return half_unit + (radians(0.05) + 1e-4) * magnitude


@cache
def compare() -> dict[str, tuple[float, float]]:
    """The vector error and its limit for every value read in Elplek."""
    errors = {}
    for case, entry in CASES.items():
        result, warned = entry.solve()
        assert warned == entry.warned, (case, warned)
        for time, box in entry.boxes.items():
            for name, (magnitude, angle) in box.items():
                value = calculated(result, name, time)
                errors[f"{case}: {name} at {time:g} s"] = (
                    abs(value - rect(magnitude, radians(angle))),
                    limit(magnitude),
                )
    return errors


def main() -> None:
    errors = compare()
    for name, (error, allowed) in errors.items():
        print(f"{name}: error {error:.4g} (limit {allowed:.4g})")
    failed = [name for name, (error, allowed) in errors.items() if not error <= allowed]
    assert not failed, failed


if __name__ == "__main__":
    main()
