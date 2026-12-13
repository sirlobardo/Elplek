"""Compare dynamic line-to-earth faults behind Y-D, D-D and Y-Y with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_dynamic_connection_fault.py

The diagram is the one of `compare_sld_dynamic_line_fault.py` with

* a Y-D, D-D or Y-Y transformer with a tap of 5 % in place of T1. Every star
  point is earthed through an impedance;
* an earthing impedance in the feeder F1;
* load scenario A, given to the load Ld1 only, with its own power, power factor
  and multiplier. The scenario counts in the nominal state as well;
* three current transformers in a row, CT31 to CT33, in front of the line TL2.

Elplek calculated the same parameters, drawn on its screen; that drawing was not
saved. CTA stands for the current in the box of the motor, Asm1. The limits are
those of `compare_sld_dynamic_line_fault.py`, except for the machines at the first
instant of the faults on B1: the currents of G1 differ there by up to 18 A of
16591 A and 7.7 A of 2004 A, and those of the motor by up to 2.0 A of 143 A. Nearly all of the motor's difference is in
the positive sequence. Its cause is not known; it does not come from reading
Elplek a few milliseconds late, and at 8 s it is gone.
"""
from __future__ import annotations

import sys
from cmath import rect
from dataclasses import dataclass, replace
from math import radians
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_dynamic_line_fault import (  # noqa: E402
    BUS_B1,
    G1_UNITS,
    INITIAL_LIMITS,
    LATE,
    LINE,
    Boxes,
    calculated,
    limit,
)
from compare_sld_iec60909_fault import (  # noqa: E402
    B3,
    B3_RIGHT,
    SHORT_CIRCUIT,
    T1_PRIMARY,
    _drawn,
    drawing,
)
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_dynamic_fault import SldDynamicFault, solve_sld_dynamic_fault  # noqa: E402
from elplek.sld_load_flow import solve_sld_load_flow  # noqa: E402

_WINDINGS = {"V1": 20000, "V2": 6000, "X": 2, "R": 0.2, "Io1": 1, "tap": 5}
_ZERO = {"X0": 1.6, "R0": 0.3, "Rg1": 0.5, "Xg1": 0.5}
# symbol, parameters and the angle of G1 that goes with the connection
TRANSFORMERS = {
    "Y-D": ("TrafoYD_d", {**_WINDINGS, **_ZERO}, -30),
    "D-D": ("TrafoDD_d", _WINDINGS, 0),
    "Y-Y": ("trafoyy_d", {**_WINDINGS, **_ZERO, "Rg2": 0.05, "Xg2": 0.05}, 0),
}
FEEDER_EARTHING = {"Rg": 0.3, "Xg": 0.4}
SCENARIO = "A"
SCENARIO_LINE = "8e6 20000 0.6 1.5"  # VA, Vn, pf and m
CURRENT_TRANSFORMERS = ("CT31", "CT32", "CT33")  # "CT3x" in the boxes
_LINE_TOP = B3_RIGHT[1] + 32 * len(CURRENT_TRANSFORMERS)
BUS_B3 = SHORT_CIRCUIT[B3]
B1_INITIAL_LIMITS = {**INITIAL_LIMITS, "G1": 6.0, "CTA": 2.0}
LINE_END = (B3_RIGHT[0], _LINE_TOP + 32)


@dataclass(frozen=True)
class Case:
    connection: str
    short_circuit: tuple[int, int]
    boxes: Boxes
    from_load_flow: bool = False

    def diagram(self) -> SldDiagram:
        symbol, parameters, angle = TRANSFORMERS[self.connection]
        x, y = B3_RIGHT
        diagram = drawing(
            short_circuit=self.short_circuit,
            instead={"T1": _drawn(symbol, "T1", T1_PRIMARY, parameters)},
            added=(
                *(
                    _drawn("CurrTrafo_d", label, (x, y + 32 * i), {})
                    for i, label in enumerate(CURRENT_TRANSFORMERS)
                ),
                _drawn("Trline_d", "TL2", (x, _LINE_TOP), LINE),
            ),
            G1={"paral": G1_UNITS, "fi": angle},
            F1=FEEDER_EARTHING,
        )
        return replace(
            diagram,
            components=tuple(
                replace(c, sections=(SCENARIO_LINE, *c.sections[1:])) if c.label == "Ld1" else c
                for c in diagram.components
            ),
        )

    def solve(self) -> SldDynamicFault:
        diagram = self.diagram()
        if self.from_load_flow:
            options = {"load_flow": solve_sld_load_flow(diagram, scenario=SCENARIO)}
        else:
            options = {"scenario": SCENARIO}
        return solve_sld_dynamic_fault(diagram, "single_line_to_ground", **options)


CASES = {
    "Y-D, line to earth on B1": Case(
        "Y-D", BUS_B1,
        {
            (0, "a"): {
                "F1": (830.7, -55.8), "CTM": (337.6, -53.9), "CT7": (590.4, -63.1),
                "CT1": (2061.2, -66.4), "G1": (12541.7, -64.7), "CTA": (39.40, -90.8),
                "CT3x": (112.8, 89.2), "fault": (14566.8, -64.9), "neutral": (14566.8, -64.9),
                "neutral V": (3257.2, 141.7), "TL2 V": (19614.4, 29.7),
                "Asm1 V": (5574.2, -3.2),
            },
            (0, "b"): {
                "F1": (335.3, -167.0), "CTM": (343.2, -173.5), "CT7": (87.21, 165.9),
                "CT1": (1190.0, 122.7), "G1": (1170.1, -64.2), "CTA": (143.0, -158.8),
                "CT3x": (114.7, -30.4), "TL2 V": (19894.8, -90.9), "Asm1 V": (6152.7, -120.6),
            },
            (0, "c"): {
                "F1": (775.0, 100.5), "CTM": (342.5, 65.5), "CT7": (537.2, 109.9),
                "CT1": (905.8, 101.6), "G1": (856.6, -68.3), "CTA": (162.0, 34.3),
                "CT3x": (114.4, -151.5), "TL2 V": (19575.1, 148.6), "Asm1 V": (6114.2, 113.5),
            },
        },
    ),
    "Y-D, line to earth on B3": Case(
        "Y-D", BUS_B3,
        {
            (0, "a"): {
                "F1": (11513.5, -71.2), "F1 neutral V": (4094.0, 157.7), "CTM": (245.1, -59.3),
                "CT7": (3624.0, 112.2), "CT1": (3587.0, 110.6), "G1": (3693.0, -69.2),
                "CTA": (106.7, -62.7), "CT3x": (0.4506, -106.5), "fault": (14891.6, -70.5),
                "TL2 V": (14963.2, 35.0), "Asm1 V": (5760.5, -1.8),
            },
            (0, "b"): {
                "F1": (1656.8, 129.0), "CTM": (309.9, -166.7), "CT7": (1697.0, 119.2),
                "CT1": (3577.0, -73.8), "G1": (3567.3, 108.6), "CTA": (151.2, -158.9),
                "CT3x": (150.2, -55.2), "TL2 V": (19814.6, -90.4), "Asm1 V": (6001.6, -119.2),
            },
            (0, "c"): {
                "F1": (1793.9, 110.2), "CTM": (332.7, 58.0), "CT7": (1669.4, 114.1),
                "CT1": (274.8, 16.3), "G1": (186.0, 157.2), "CTA": (175.5, 58.3),
                "CT3x": (166.0, -132.8), "TL2 V": (16519.3, 137.2), "Asm1 V": (6111.5, 117.5),
            },
            (0, "zero"): {
                "F1": (2729.3, -75.5), "CTM": (0, 0), "CT7": (2327.3, 114.4), "CT1": (0, 0),
                "G1": (0, 0), "CT3x": (82.34, -96.3), "fault": (4963.9, -70.5),
            },
        },
    ),
    "Y-D, line to earth on B3 from the load flow": Case(
        "Y-D", BUS_B3,
        {
            (0, "a"): {
                "F1": (11803.1, -71.3), "F1 neutral V": (4132.5, 158.1), "CTM": (247.4, -58.9),
                "CT7": (3485.2, 114.5), "CT1": (3355.9, 121.0), "G1": (3457.6, -59.1),
                "CTA": (101.8, -61.4), "CT3x": (0.4542, -106.0), "fault": (15031.4, -70.1),
                "TL2 V": (15103.7, 35.4), "Asm1 V": (5604.4, -0.8),
            },
        },
        from_load_flow=True,
    ),
    "Y-D, line to earth at the end of the line": Case(
        "Y-D", LINE_END,
        {
            (0, "a"): {
                "F1": (3883.1, -73.8), "F1 neutral V": (1320.6, 153.2), "CTM": (311.0, -54.5),
                "CT7": (1104.2, 107.8), "CT1": (981.3, 111.4), "G1": (1133.5, -67.6),
                "CTA": (153.2, -61.5), "CT3x": (4693.8, -74.7), "TL2 end": (4731.6, -74.8),
                "fault": (4731.6, -74.8), "TL2 V": (18292.3, 31.4),
                "TL2 end V": (14889.6, 40.2), "Asm1 V": (6023.5, -0.9),
            },
            (LATE, "a"): {
                "CTA": (158.0, -64.3), "CTM": (309.7, -54.6), "CT3x": (4673.1, -74.8),
                "CT7": (970.9, 108.0), "CT1": (685.8, 131.5),
            },
        },
    ),
    "D-D, line to earth on B1": Case(
        "D-D", BUS_B1,
        {
            (0, "a"): {
                "F1": (907.0, -37.2), "CTM": (339.1, -54.5), "CT7": (649.6, -36.5),
                "CT1": (2060.6, -36.4), "G1": (12542.1, -34.7), "CTA": (39.41, -60.9),
                "CT3x": (113.3, 88.6), "fault": (14566.5, -34.9), "neutral": (14566.5, -34.9),
                "neutral V": (3257.2, 171.7), "TL2 V": (19493.9, 29.2),
                "Asm1 V": (5574.2, 26.8),
            },
            (0, "b"): {
                "F1": (578.5, 172.4), "CTM": (339.7, -173.5), "CT7": (375.8, 152.7),
                "CT1": (1189.7, 152.7), "CTA": (143.0, -128.8), "CT3x": (113.5, -30.4),
                "TL2 V": (19814.7, -90.4), "Asm1 V": (6152.7, -90.6),
            },
            (0, "c"): {
                "F1": (495.3, 107.5), "CTM": (344.6, 65.9), "CT7": (285.0, 131.4),
                "CT1": (905.5, 131.6), "CTA": (162.0, 64.3), "CT3x": (115.1, -151.0),
                "TL2 V": (19775.8, 148.6), "Asm1 V": (6114.1, 143.5),
            },
        },
    ),
    "D-D, line to earth on B3": Case(
        "D-D", BUS_B3,
        {
            (0, "a"): {
                "F1": (8665.2, -71.3), "F1 neutral V": (4711.6, 160.7), "CTM": (282.1, -56.3),
                "CT7": (765.8, 107.1), "CT1": (2433.9, 107.1), "G1": (2520.3, -70.5),
                "CTA": (135.0, -21.5), "CT3x": (0.5166, -103.5), "fault": (9158.1, -71.8),
                "TL2 V": (16836.4, 32.8), "Asm1 V": (5938.7, 29.9),
            },
            (0, "b"): {
                "F1": (617.7, -107.6), "CTM": (322.7, -169.4), "CT7": (389.2, -84.2),
                "CT1": (1237.2, -84.1), "G1": (1158.3, 103.5), "CTA": (176.8, -143.9),
                "CT3x": (169.1, -57.4), "TL2 V": (19814.3, -90.4), "Asm1 V": (6151.9, -90.6),
            },
            (0, "c"): {
                "F1": (306.4, -38.7), "CTM": (335.2, 61.3), "CT7": (391.6, -61.7),
                "CT1": (1243.1, -61.9), "G1": (1373.4, 114.5), "CTA": (154.8, 83.6),
                "CT3x": (177.2, -127.3), "TL2 V": (17629.8, 142.6), "Asm1 V": (6002.3, 147.9),
            },
        },
    ),
    "Y-Y, line to earth on B3": Case(
        "Y-Y", BUS_B3,
        {
            (0, "a"): {
                "F1": (9522.0, -69.3), "F1 neutral V": (4551.3, 159.0), "CTM": (272.5, -58.0),
                "CT7": (1635.3, 122.0), "CT1": (5192.2, 122.0), "G1": (5292.1, -57.2),
                "CTA": (125.6, -20.2), "CT3x": (0.5001, -105.1), "fault": (10861.2, -67.9),
                "neutral": (7098.0, -44.8), "neutral V": (1587.2, 161.8),
                "TL2 V": (16206.0, 32.6), "Asm1 V": (5895.4, 29.9),
            },
            (0, "b"): {
                "F1": (668.6, -169.3), "CTM": (317.1, -168.9), "CT7": (439.4, 170.3),
                "CT1": (1391.9, 170.5), "G1": (1279.3, -15.3), "CTA": (175.5, -142.3),
                "CT3x": (162.8, -57.5), "TL2 V": (19814.4, -90.4), "Asm1 V": (6152.0, -90.6),
            },
            (0, "c"): {
                "F1": (357.4, 130.3), "CTM": (336.5, 60.3), "CT7": (309.6, 158.0),
                "CT1": (984.7, 158.2), "G1": (959.7, -12.9), "CTA": (152.3, 82.1),
                "CT3x": (175.5, -129.3), "TL2 V": (17464.7, 140.7), "Asm1 V": (5988.9, 147.5),
            },
            (0, "zero"): {
                "F1": (3034.2, -74.2), "CTM": (0, 0), "CT7": (745.7, 135.2),
                "CT1": (2366.0, 135.2), "G1": (2366.0, -44.8), "CT3x": (91.53, -95.0),
                "fault": (3620.4, -67.9),
            },
        },
    ),
    "Y-Y, line to earth on B1": Case(
        "Y-Y", BUS_B1,
        {
            (0, "a"): {
                "F1": (2372.1, -57.2), "F1 neutral V": (1731.3, 164.9), "CTM": (334.4, -54.7),
                "CT7": (2101.4, -58.8), "CT1": (6670.2, -58.8), "G1": (16590.9, -47.1),
                "CTA": (58.39, 114.7), "CT3x": (76.96, 87.2), "fault": (23217.5, -50.5),
                "neutral": (13380.8, -36.8), "neutral V": (2992.0, 169.7),
                "TL2 V": (19263.2, 29.4), "Asm1 V": (5149.0, 27.9),
            },
            (0, "b"): {
                "F1": (836.5, -104.7), "CTM": (338.1, -173.2), "CT7": (678.1, -87.9),
                "CT1": (2156.2, -87.8), "G1": (2004.1, 94.3), "CTA": (169.7, -113.2),
                "CT3x": (134.2, -42.9), "TL2 V": (19815.1, -90.4), "Asm1 V": (6153.3, -90.6),
            },
            (0, "c"): {
                "F1": (463.7, -62.8), "CTM": (344.0, 65.5), "CT7": (658.0, -75.1),
                "CT1": (2091.3, -75.2), "G1": (2170.5, 101.8), "CTA": (137.6, 48.5),
                "CT3x": (134.7, -138.1), "TL2 V": (19608.9, 148.1), "Asm1 V": (5849.0, 140.2),
            },
            (0, "zero"): {
                "F1": (1154.2, -68.2), "CTM": (0, 0), "CT7": (1121.7, -67.6),
                "CT1": (3562.8, -67.6), "G1": (4460.3, -36.8), "CT3x": (34.82, -89.1),
                "fault": (7739.2, -50.5),
            },
            (LATE, "a"): {
                "CTA": (42.10, -32.4), "CTM": (325.2, -55.4), "CT3x": (79.77, 89.0),
                "CT7": (2728.1, -61.9), "CT1": (8659.6, -61.9),
            },
        },
    ),
}  # fmt: skip


def compare() -> dict[str, tuple[float, float]]:
    """The vector error and its limit for every value read in Elplek."""
    result = {}
    for case, entry in CASES.items():
        fault = entry.solve()
        initial = B1_INITIAL_LIMITS if entry.short_circuit == BUS_B1 else INITIAL_LIMITS
        for (time, component), box in entry.boxes.items():
            for name, (magnitude, angle) in box.items():
                for label in CURRENT_TRANSFORMERS if name == "CT3x" else (name,):
                    if label == "F1 neutral V":
                        earthing = complex(FEEDER_EARTHING["Rg"], FEEDER_EARTHING["Xg"])
                        value = -3 * calculated(fault, "F1", "zero", time) * earthing
                    else:
                        value = calculated(fault, label, component, time)
                    result[f"{case}: {label} {component} at {time:g} s"] = (
                        abs(value - rect(magnitude, radians(angle))),
                        limit(label, magnitude, time, initial),
                    )
    return result


def main() -> None:
    errors = compare()
    for name, (error, allowed) in errors.items():
        print(f"{name}: error {error:.4g} (limit {allowed:.4g})")
    failed = [name for name, (error, allowed) in errors.items() if not error <= allowed]
    assert not failed, failed


if __name__ == "__main__":
    main()
