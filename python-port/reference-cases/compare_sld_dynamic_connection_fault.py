"""Compare dynamic earth faults behind Y-D, D-D and Y-Y with Elplek.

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
those of `compare_sld_dynamic_line_fault.py`, whose docstring explains the part
beyond the display. The equations of a Y-Y transformer do not take that small
difference, and its values agree within the display but for 0.2 A in 13 kA.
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
TWO_LINES = "double_line_to_ground_ab"
SCENARIO = "A"
SCENARIO_LINE = "8e6 20000 0.6 1.5"  # VA, Vn, pf and m
CURRENT_TRANSFORMERS = ("CT31", "CT32", "CT33")  # "CT3x" in the boxes
_LINE_TOP = B3_RIGHT[1] + 32 * len(CURRENT_TRANSFORMERS)
BUS_B3 = SHORT_CIRCUIT[B3]
LINE_END = (B3_RIGHT[0], _LINE_TOP + 32)


@dataclass(frozen=True)
class Case:
    connection: str
    short_circuit: tuple[int, int]
    boxes: Boxes
    from_load_flow: bool = False
    fault_type: str = "single_line_to_ground"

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
        return solve_sld_dynamic_fault(diagram, self.fault_type, **options)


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
    "Y-D, two lines to earth on B1": Case(
        "Y-D", BUS_B1,
        {
            (0, "a"): {
                "F1": (5112.6, -82.8), "CTM": (284.8, -53.4), "CT7": (4961.1, -84.6),
                "CT1": (13874.8, -85.7), "G1": (58889.5, -91.2), "CTA": (872.2, 97.5),
                "CT3x": (95.13, 89.7), "fault": (73577.1, -90.1), "neutral": (7670.8, -120.5),
                "neutral V": (1715.2, 86.0), "TL2 V": (17380.9, 34.3),
            },
            (0, "b"): {
                "F1": (2296.9, 104.9), "CTM": (329.6, -169.4), "CT7": (2357.5, 98.9),
                "CT1": (13407.1, 96.5), "G1": (52706.8, 92.5), "CTA": (993.1, -87.6),
                "CT3x": (110.1, -26.3), "fault": (67079.8, 93.3), "TL2 V": (19757.7, -90.7),
                "Asm1 V": (5241.1, -92.1),
            },
            (0, "c"): {
                "F1": (2853.6, 90.9), "CTM": (328.0, 61.9), "CT7": (2612.1, 92.2),
                "CT1": (706.8, 46.8), "G1": (564.7, -136.6), "CTA": (147.0, 60.2),
                "CT3x": (109.6, -155.0), "TL2 V": (17279.4, 144.8), "Asm1 V": (5241.1, 87.9),
            },
        },
        fault_type=TWO_LINES,
    ),
    "Y-D, two lines to earth on B3": Case(
        "Y-D", BUS_B3,
        {
            (0, "a"): {
                "F1": (25957.1, -61.2), "F1 neutral V": (2608.4, 101.6), "CTM": (156.2, -115.4),
                "CT7": (4872.5, 105.9), "CT1": (7644.6, 117.1), "G1": (7682.7, -63.0),
                "CTA": (42.99, -90.5), "CT3x": (0.2858, -162.2), "fault": (30630.2, -63.0),
                "Asm1 V": (5144.0, -7.5),
            },
            (0, "b"): {
                "F1": (24184.3, 133.1), "CTM": (156.2, -115.4), "CT7": (3627.0, -31.1),
                "CT1": (14521.2, -55.9), "G1": (14362.9, 124.4), "CTA": (182.4, -85.5),
                "CT3x": (0.2871, -162.8), "fault": (27744.9, 134.8), "TL2 V": (15618.5, -62.3),
                "Asm1 V": (5093.4, -115.3),
            },
            (0, "c"): {
                "F1": (1310.1, 64.6), "CTM": (312.4, 64.6), "CT7": (1127.0, 59.8),
                "CT1": (6995.2, 131.7), "G1": (6819.6, -47.1), "CTA": (225.3, 93.5),
                "CT3x": (156.8, -152.3), "TL2 V": (15618.5, 117.7), "Asm1 V": (6033.2, 119.0),
            },
            (0, "zero"): {
                "F1": (1738.9, -131.5), "CTM": (0, 0), "CT7": (1482.8, 58.3), "CT1": (0, 0),
                "G1": (0, 0), "CT3x": (52.46, -152.3), "fault": (3162.6, -126.6),
            },
            (LATE, "a"): {
                "CTA": (138.3, -118.3), "CTM": (148.5, -115.5), "CT3x": (0.2717, -162.0),
                "CT7": (3245.7, 109.4), "CT1": (5536.0, 155.0),
            },
        },
        fault_type=TWO_LINES,
    ),
    "D-D, line to earth on B1 from the load flow": Case(
        "D-D", BUS_B1,
        {
            (0, "a"): {
                "F1": (1004.7, -47.3), "CTM": (342.4, -54.0), "CT7": (748.4, -50.3),
                "CT1": (2373.6, -50.3), "G1": (11983.4, -30.8), "CTA": (38.42, -59.9),
                "CT3x": (114.4, 89.0), "fault": (14208.6, -33.9), "neutral": (14208.6, -33.9),
                "neutral V": (3177.1, 172.7), "TL2 V": (19689.2, 29.6),
                "Asm1 V": (5437.2, 27.8),
            },
        },
        from_load_flow=True,
    ),
    "D-D, line to earth on B3 from the load flow": Case(
        "D-D", BUS_B3,
        {
            (0, "a"): {
                "F1": (8928.3, -71.5), "F1 neutral V": (4755.9, 161.1), "CTM": (284.8, -55.9),
                "CT7": (597.0, 116.9), "CT1": (1897.8, 116.9), "G1": (1995.1, -60.5),
                "CTA": (130.8, -19.9), "CT3x": (0.5228, -103.1), "fault": (9244.1, -71.4),
                "TL2 V": (16994.6, 33.2), "Asm1 V": (5786.1, 31.0),
            },
            (0, "b"): {
                "F1": (573.9, -126.7), "CTM": (325.7, -169.0), "CT7": (280.3, -114.5),
                "CT1": (889.9, -114.3), "G1": (742.3, 72.1), "CTA": (172.9, -142.6),
                "CT3x": (170.7, -57.0), "TL2 V": (20000.4, -90.0), "Asm1 V": (6000.7, -89.6),
            },
            (0, "c"): {
                "F1": (455.8, -15.6), "CTM": (338.3, 61.7), "CT7": (475.5, -35.7),
                "CT1": (1508.0, -35.8), "G1": (1589.0, 139.5), "CTA": (150.1, 84.5),
                "CT3x": (178.8, -126.9), "TL2 V": (17795.4, 143.1), "Asm1 V": (5848.1, 148.9),
            },
        },
        from_load_flow=True,
    ),
    "D-D, two lines to earth on B1": Case(
        "D-D", BUS_B1,
        {
            (0, "a"): {
                "F1": (4591.3, -55.1), "CTM": (299.3, -58.3), "CT7": (4369.2, -55.7),
                "CT1": (13869.4, -55.7), "G1": (58889.4, -61.2), "CTA": (872.2, 127.5),
                "CT3x": (99.99, 84.8), "fault": (73571.6, -60.1), "neutral": (7670.8, -90.5),
                "neutral V": (1715.2, 116.0), "TL2 V": (16443.0, 29.7),
            },
            (0, "b"): {
                "F1": (4267.8, 129.6), "CTM": (301.1, -168.8), "CT7": (4222.0, 126.5),
                "CT1": (13401.8, 126.5), "G1": (52706.5, 122.5), "CTA": (993.1, -57.6),
                "CT3x": (100.6, -25.7), "fault": (67074.3, 123.3), "TL2 V": (19029.7, -86.3),
                "Asm1 V": (5241.0, -62.1),
            },
            (0, "c"): {
                "F1": (482.9, 79.3), "CTM": (342.2, 66.2), "CT7": (223.3, 76.6),
                "CT1": (706.6, 76.8), "G1": (564.6, -106.6), "CTA": (147.0, 90.2),
                "CT3x": (114.3, -150.7), "TL2 V": (18936.9, 145.1), "Asm1 V": (5241.0, 117.9),
            },
        },
        fault_type=TWO_LINES,
    ),
    "D-D, two lines to earth on B3": Case(
        "D-D", BUS_B3,
        {
            (0, "a"): {
                "F1": (25730.0, -60.1), "F1 neutral V": (2719.5, 102.6), "CTM": (162.8, -114.3),
                "CT7": (3982.5, 123.0), "CT1": (12643.8, 123.0), "CTA": (75.56, 98.0),
                "CT3x": (0.2992, -161.0), "fault": (29613.5, -59.5), "Asm1 V": (4775.5, 28.4),
            },
            (0, "b"): {
                "F1": (24297.9, 131.9), "CTM": (162.8, -114.4), "CT7": (3937.9, -54.8),
                "CT1": (12502.5, -54.8), "CTA": (240.3, -86.7), "CT3x": (0.2994, -161.7),
                "fault": (28280.9, 130.7), "TL2 V": (16284.2, -61.2), "Asm1 V": (5754.1, -85.3),
            },
            (0, "c"): {
                "F1": (146.7, 139.9), "CTM": (325.7, 65.7), "CT7": (160.9, -129.8),
                "CT1": (513.9, -130.0), "CTA": (165.1, 91.2), "CT3x": (163.5, -151.3),
                "TL2 V": (16284.2, 118.8), "Asm1 V": (5817.6, 143.4),
            },
        },
        fault_type=TWO_LINES,
    ),
    "Y-Y, line to earth on B1 from the load flow": Case(
        "Y-Y", BUS_B1,
        {
            (0, "a"): {
                "F1": (2479.2, -59.6), "F1 neutral V": (1688.8, 165.9), "CTM": (337.9, -54.3),
                "CT7": (2210.3, -61.5), "CT1": (7015.8, -61.5), "CTA": (56.96, 115.7),
                "CT3x": (79.00, 87.5), "fault": (22646.8, -49.5), "neutral": (13051.8, -35.8),
                "neutral V": (2918.5, 170.7), "TL2 V": (19463.6, 29.8),
                "Asm1 V": (5022.6, 28.8),
            },
            (0, "b"): {
                "F1": (750.8, -119.0), "CTM": (341.4, -172.8), "CT7": (538.3, -103.5),
                "CT1": (1711.5, -103.3), "CTA": (165.6, -112.2), "CT3x": (135.0, -42.1),
                "TL2 V": (20001.2, -90.0), "Asm1 V": (6002.1, -89.6),
            },
            (0, "c"): {
                "F1": (524.6, -37.5), "CTM": (347.2, 66.0), "CT7": (662.5, -55.5),
                "CT1": (2104.3, -55.6), "CTA": (134.2, 49.5), "CT3x": (134.9, -138.0),
                "TL2 V": (19805.0, 148.5), "Asm1 V": (5705.3, 141.1),
            },
        },
        from_load_flow=True,
    ),
    "Y-Y, two lines to earth on B1": Case(
        "Y-Y", BUS_B1,
        {
            (0, "a"): {
                "F1": (4907.1, -62.7), "F1 neutral V": (970.7, 110.6), "CTM": (298.7, -58.2),
                "CT7": (4690.7, -63.4), "CT1": (14890.0, -63.4), "G1": (59180.2, -61.9),
                "CTA": (879.5, 126.7), "CT3x": (88.00, 94.4), "fault": (74935.0, -62.1),
                "neutral": (7502.3, -91.2), "neutral V": (1677.6, 115.4),
                "TL2 V": (16442.9, 29.7),
            },
            (0, "b"): {
                "F1": (4104.4, 139.0), "CTM": (300.9, -168.9), "CT7": (4018.9, 135.7),
                "CT1": (12757.0, 135.7), "G1": (52468.5, 123.2), "CTA": (985.3, -56.9),
                "CT3x": (93.12, -36.6), "fault": (65968.1, 125.6), "TL2 V": (18984.6, -86.4),
                "Asm1 V": (5125.9, -62.8),
            },
            (0, "c"): {
                "F1": (201.7, 171.3), "CTM": (340.9, 66.1), "CT7": (308.8, -136.1),
                "CT1": (984.3, -136.2), "G1": (1063.6, 49.0), "CTA": (121.2, 95.7),
                "CT3x": (133.3, -149.7), "TL2 V": (18866.2, 145.1), "Asm1 V": (5125.9, 117.2),
            },
            (0, "zero"): {
                "F1": (647.1, -122.6), "CTM": (0, 0), "CT7": (628.9, -121.9),
                "CT1": (1997.6, -122.0), "G1": (2500.8, -91.2), "CT3x": (19.52, -143.4),
                "fault": (4339.2, -104.8),
            },
        },
        fault_type=TWO_LINES,
    ),
    "Y-Y, two lines to earth on B3": Case(
        "Y-Y", BUS_B3,
        {
            (0, "a"): {
                "F1": (25840.9, -60.4), "F1 neutral V": (2693.2, 102.1), "CTM": (161.3, -114.9),
                "CT7": (4329.5, 118.6), "CT1": (13745.7, 118.6), "G1": (13673.5, -61.3),
                "CTA": (77.25, 97.8), "CT3x": (0.2966, -161.2), "fault": (30076.1, -60.3),
                "neutral": (4200.3, -101.6), "neutral V": (939.2, 105.0),
                "Asm1 V": (4775.5, 28.4),
            },
            (0, "b"): {
                "F1": (24213.0, 132.2), "CTM": (161.3, -114.9), "CT7": (3633.2, -49.4),
                "CT1": (11535.0, -49.4), "G1": (11346.0, 131.4), "CTA": (238.6, -86.6),
                "CT3x": (0.2974, -162.6), "fault": (27908.6, 131.7), "TL2 V": (16126.7, -61.7),
                "Asm1 V": (5749.1, -85.4),
            },
            (0, "c"): {
                "F1": (469.1, 94.3), "CTM": (322.5, 65.1), "CT7": (253.2, 96.3),
                "CT1": (802.3, 96.6), "G1": (641.4, -82.0), "CTA": (161.7, 91.3),
                "CT3x": (161.9, -151.8), "TL2 V": (16126.7, 118.3), "Asm1 V": (5803.6, 143.4),
            },
            (LATE, "a"): {
                "CTA": (37.37, -134.1), "CTM": (153.6, -114.9), "CT3x": (0.2798, -162.0),
                "CT7": (2889.5, 128.5), "CT1": (9173.9, 128.5),
            },
        },
        fault_type=TWO_LINES,
    ),
}  # fmt: skip


def compare() -> dict[str, tuple[float, float]]:
    """The vector error and its limit for every value read in Elplek."""
    result = {}
    for case, entry in CASES.items():
        fault = entry.solve()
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
                        limit(magnitude),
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
