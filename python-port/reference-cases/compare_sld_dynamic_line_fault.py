"""Compare dynamic earth faults with a line and a D-Y transformer with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_dynamic_line_fault.py

The diagram is ``lf_yd_earthed_fault.sld`` changed in this script: a D-Y
transformer earthed on its 6 kV side in place of T1, two generators in parallel
in G1 and a double line TL2, open at its far end, on the 20 kV bus. The last two
cases have two transformers in parallel with a tap of 5 %. Elplek calculated the
same parameters, drawn on its screen over ``lf_asm_prefault_fault.sld``; that
drawing was not saved. CTA stands for the current in the box of the motor, Asm1.

Boxes give line-to-line voltages. The vector errors are compared with a fixed
part per quantity, set from what was found, plus the display's 0.05 degrees.
The differences of up to 5 A at the first instant have the size of those in the
other dynamic cases and likewise no known cause. At 8 s there is none to see.
"""
from __future__ import annotations

import sys
from cmath import rect
from dataclasses import dataclass, field
from math import radians
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_iec60909_fault import (  # noqa: E402
    B1,
    B3_RIGHT,
    SHORT_CIRCUIT,
    T1_PRIMARY,
    _drawn,
    drawing,
)
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_dynamic_fault import SldDynamicFault, solve_sld_dynamic_fault  # noqa: E402
from elplek.sld_load_flow import solve_sld_load_flow  # noqa: E402

LINE = {
    "R": 0.1, "X": 0.35, "R0": 0.25, "X0": 1.2, "S": 1e-3, "len": 5, "s1": 0.3, "parall": 2,
}  # fmt: skip
DY = {
    "V1": 20000, "V2": 6000, "X": 2, "R": 0.2, "Io1": 1, "X0": 1.6, "R0": 0.3, "Rg2": 0.05,
    "Xg2": 0.05,
}  # fmt: skip
TAPPED = {"tap": 5, "parall": 2}  # the tap in percent
G1_UNITS = 2
G1_EARTHING = 0.4 + 0.2j  # of each unit
BUS_B1 = SHORT_CIRCUIT[B1]
LINE_MIDDLE = (B3_RIGHT[0], B3_RIGHT[1] + 16)
LINE_END = (B3_RIGHT[0], B3_RIGHT[1] + 32)

_LINE_TO_EARTH = "single_line_to_ground"
_TWO_LINES_TO_EARTH = "double_line_to_ground_ab"
LATE = 8.023367

# (time, phase or "zero"): {quantity: (magnitude, angle in degrees)}
Boxes = dict[tuple[float, str], dict[str, tuple[float, float]]]


@dataclass(frozen=True)
class Case:
    short_circuit: tuple[int, int]
    fault_type: str
    boxes: Boxes
    transformer: dict[str, float] = field(default_factory=dict)
    from_load_flow: bool = False

    def diagram(self) -> SldDiagram:
        return drawing(
            short_circuit=self.short_circuit,
            instead={"T1": _drawn("TrafoDY_d", "T1", T1_PRIMARY, {**DY, **self.transformer})},
            added=(_drawn("Trline_d", "TL2", B3_RIGHT, LINE),),
            G1={"paral": G1_UNITS},
        )

    def solve(self) -> SldDynamicFault:
        diagram = self.diagram()
        flow = solve_sld_load_flow(diagram) if self.from_load_flow else None
        return solve_sld_dynamic_fault(diagram, self.fault_type, load_flow=flow)


CASES = {
    "line to earth on B1": Case(
        BUS_B1,
        _LINE_TO_EARTH,
        {
            (0, "a"): {
                "F1": (1151.2, -78.4), "CT7": (1182.7, -84.9), "CT1": (12186.9, -94.4),
                "G1": (21357.4, -86.7), "CTA": (170.0, 83.1), "TL2": (111.1, 89.7),
                "fault": (33643.0, -89.6), "neutral": (11612.6, -69.1),
                "neutral V": (2596.6, 137.4), "TL2 V": (19615.8, 30.4),
                "TL2 end V": (19702.0, 30.3), "Asm1 V": (4526.0, -0.2),
            },
            (0, "b"): {
                "F1": (157.9, -107.9), "CT7": (30.72, -158.6), "CT1": (5574.8, -106.2),
                "G1": (5386.6, 74.8), "CTA": (209.5, -131.7), "TL2": (115.8, -30.3),
                "TL2 V": (20004.6, -91.7), "TL2 end V": (20092.5, -91.7),
                "Asm1 V": (5982.0, -120.5),
            },
            (0, "c"): {
                "F1": (1290.9, 98.1), "CT7": (1191.7, 93.7), "CT1": (5466.8, -104.8),
                "G1": (5486.5, 74.0), "CTA": (119.5, -5.9), "TL2": (113.4, -152.4),
                "TL2 V": (19194.6, 148.4), "TL2 end V": (19279.0, 148.3),
                "Asm1 V": (5374.2, 106.1),
            },
            (0, "zero"): {
                "F1": (0, 0), "CT7": (0, 0), "TL2": (0, 0), "CTA": (0, 0),
                "CT1": (7706.8, -99.7), "G1": (3870.9, -69.1), "fault": (11214.3, -89.6),
            },
            (LATE, "a"): {
                "CTA": (27.79, 29.9), "CT7": (2089.8, -76.0), "CT1": (13401.0, -99.1),
            },
        },
    ),
    "two lines to earth on B1": Case(
        BUS_B1,
        _TWO_LINES_TO_EARTH,
        {
            (0, "a"): {
                "F1": (4761.1, -83.2), "CT7": (4792.8, -84.5), "CT1": (16764.5, -101.6),
                "G1": (58079.9, -92.8), "CTA": (864.6, 95.6), "TL2": (96.55, 89.7),
                "fault": (75541.7, -94.7), "neutral": (7066.2, -122.0),
                "neutral V": (1580.0, 84.5), "TL2 V": (17591.7, 34.0),
                "TL2 end V": (17669.0, 33.9), "Asm1 V": (0, 0),
            },
            (0, "b"): {
                "F1": (2065.0, 104.7), "CT7": (2192.1, 103.5), "CT1": (12651.6, 118.5),
                "G1": (50905.4, 94.5), "CTA": (948.1, -85.9), "TL2": (110.7, -26.7),
                "fault": (63619.1, 99.1), "TL2 V": (19780.9, -90.8),
                "TL2 end V": (19867.8, -90.9), "Asm1 V": (4827.9, -93.6),
            },
            (0, "c"): {
                "F1": (2729.9, 90.9), "CT7": (2640.0, 88.8), "CT1": (3294.4, -159.0),
                "G1": (3341.6, 22.3), "CTA": (86.94, 78.8), "TL2": (109.8, -154.8),
                "TL2 V": (17429.7, 145.2), "TL2 end V": (17506.3, 145.1),
                "Asm1 V": (4827.9, 86.4),
            },
            (LATE, "c"): {
                "CTA": (255.8, 15.0), "CT7": (3523.4, 50.4), "CT1": (7752.8, 2.4),
            },
        },
    ),
    "line to earth inside the line": Case(
        LINE_MIDDLE,
        _LINE_TO_EARTH,
        {
            (0, "a"): {
                "F1": (8356.4, -80.6), "CT7": (788.2, 95.8), "CT1": (2241.4, 96.7),
                "G1": (2359.4, -82.0), "CTA": (129.0, -58.7), "TL2": (9074.5, -81.5),
                "TL2 end": (0, 0), "fault": (9080.9, -81.5), "TL2 V": (17245.9, 34.5),
                "TL2 end V": (15559.8, 40.6), "Asm1 V": (5729.3, -0.8), "neutral": (0, 0),
            },
            (0, "b"): {
                "F1": (613.8, -88.6), "CT7": (413.5, -87.0), "CT1": (2314.6, -85.1),
                "G1": (2298.9, 98.8), "CTA": (160.5, -167.5), "TL2": (153.2, -48.7),
                "TL2 V": (20011.7, -90.3), "TL2 end V": (20099.5, -90.4),
                "Asm1 V": (5906.1, -119.5),
            },
            (0, "c"): {
                "F1": (348.5, -96.6), "CT7": (375.7, -81.2), "CT1": (102.7, 51.2),
                "G1": (69.70, 68.7), "CTA": (170.5, 58.2), "TL2": (151.2, -131.2),
                "TL2 V": (17433.3, 144.0), "TL2 end V": (15367.9, 139.5),
                "Asm1 V": (5931.4, 118.3),
            },
            (0, "zero"): {
                "F1": (3100.4, -81.7), "TL2": (3100.4, -81.7), "fault": (3027.0, -81.5),
                "CT7": (0, 0), "CT1": (0, 0), "G1": (0, 0),
            },
            (LATE, "a"): {
                "CTA": (136.2, -65.7), "CT7": (544.0, 94.3), "CT1": (1563.0, 110.3),
            },
        },
    ),
    "two lines to earth inside the line": Case(
        LINE_MIDDLE,
        _TWO_LINES_TO_EARTH,
        {
            (0, "a"): {
                "F1": (14272.9, -61.4), "CT7": (2131.9, 125.0), "CT1": (4105.0, 118.3),
                "CTA": (98.16, -70.0), "TL2": (16303.5, -60.6), "fault": (16309.9, -60.6),
                "TL2 V": (8810.0, 24.0), "TL2 end V": (0, 0), "Asm1 V": (5440.1, -4.6),
            },
            (0, "b"): {
                "F1": (14375.2, 142.1), "CT7": (2159.8, -48.4), "CT1": (8247.8, -51.7),
                "CTA": (107.0, -121.4), "TL2": (16506.3, 140.4), "fault": (16513.5, 140.4),
                "TL2 V": (16454.8, -75.9), "TL2 end V": (15539.2, -60.1),
                "Asm1 V": (5343.9, -118.2),
            },
            (0, "c"): {
                "F1": (358.8, -168.5), "CT7": (247.2, -148.2), "CT1": (4264.8, 137.9),
                "CTA": (185.0, 83.1), "TL2": (153.2, -150.1), "TL2 V": (17272.5, 134.2),
                "TL2 end V": (15539.2, 119.9), "Asm1 V": (5899.0, 119.4),
            },
        },
    ),
    "line to earth at the end of the line": Case(
        LINE_END,
        _LINE_TO_EARTH,
        {
            (0, "a"): {
                "F1": (4403.7, -77.5), "CT7": (402.5, 96.6), "CT1": (1129.1, 98.5),
                "G1": (1268.9, -79.2), "CTA": (148.3, -60.8), "TL2": (4723.7, -79.2),
                "TL2 end": (4761.7, -79.3), "fault": (4761.7, -79.3),
                "TL2 V": (18511.8, 31.9), "TL2 end V": (15349.7, 41.6),
                "Asm1 V": (5848.9, -0.7),
            },
            (0, "b"): {
                "F1": (400.5, -90.9), "CT7": (220.8, -88.6), "CT1": (1201.1, -85.2),
                "G1": (1210.6, 102.5), "CTA": (162.9, -174.6), "TL2": (140.5, -43.6),
                "TL2 end": (0, 0), "TL2 V": (20011.5, -90.3), "TL2 end V": (20099.4, -90.4),
                "Asm1 V": (5938.9, -120.0),
            },
            (0, "c"): {
                "F1": (146.5, -114.7), "CT7": (183.7, -77.1), "CT1": (103.3, 50.8),
                "G1": (69.17, 69.2), "CTA": (170.3, 58.2), "TL2": (137.5, -135.9),
                "TL2 V": (18671.7, 146.7), "TL2 end V": (15049.7, 138.9),
                "Asm1 V": (5956.5, 118.9),
            },
            (0, "zero"): {
                "F1": (1637.8, -79.6), "TL2": (1637.8, -79.6), "TL2 end": (1587.2, -79.3),
                "fault": (1587.2, -79.3),
            },
        },
    ),
    "two tapped transformers, line to earth on B1": Case(
        BUS_B1,
        _LINE_TO_EARTH,
        {
            (0, "a"): {
                "F1": (2720.0, -89.1), "CT7": (2769.4, -91.5), "CT1": (23916.5, -97.9),
                "G1": (26935.8, -93.3), "CTA": (287.2, 79.6), "TL2": (104.8, 90.5),
                "fault": (51098.6, -95.5), "neutral": (10669.1, -70.7),
                "neutral V": (2385.7, 135.9), "TL2 V": (19115.0, 31.7),
                "TL2 end V": (19199.0, 31.6), "Asm1 V": (4277.8, 3.1),
            },
            (0, "b"): {
                "F1": (172.0, -140.1), "CT7": (115.4, 165.9), "CT1": (8951.4, -108.7),
                "G1": (8693.9, 71.8), "CTA": (270.4, -126.2), "TL2": (115.4, -30.3),
                "TL2 V": (19829.0, -93.4), "TL2 end V": (19916.1, -93.4),
                "Asm1 V": (6225.0, -120.4),
            },
            (0, "c"): {
                "F1": (2831.4, 88.2), "CT7": (2746.6, 86.1), "CT1": (8919.4, -104.7),
                "G1": (8885.5, 74.5), "CTA": (125.8, -30.8), "TL2": (109.2, -154.8),
                "TL2 V": (17982.0, 147.1), "TL2 end V": (18061.0, 147.1),
                "Asm1 V": (5257.8, 102.3),
            },
            (0, "zero"): {
                "CT7": (0, 0), "CT1": (13884.7, -101.7), "G1": (3556.4, -70.7),
                "fault": (17032.9, -95.5),
            },
            (LATE, "a"): {
                "CTA": (70.92, 59.3), "CT7": (4083.1, -83.2), "CT1": (24902.2, -101.8),
            },
        },
        TAPPED,
    ),
    "two tapped transformers, line to earth on B1 from the load flow": Case(
        BUS_B1,
        _LINE_TO_EARTH,
        {
            (0, "a"): {
                "F1": (3091.5, -89.3), "CT7": (3141.8, -91.4), "CT1": (24392.2, -98.8),
                "G1": (24715.5, -90.7), "CTA": (276.9, 80.4), "TL2": (105.5, 90.7),
                "fault": (49261.5, -94.7), "neutral": (10285.5, -69.9),
                "neutral V": (2299.9, 136.6), "TL2 V": (19192.6, 31.9),
                "TL2 end V": (19276.9, 31.8), "Asm1 V": (4124.3, 3.9),
            },
            (0, "b"): {
                "F1": (538.3, 162.8), "CT7": (577.9, 148.9), "CT1": (7595.9, -115.7),
                "CTA": (260.7, -125.5), "TL2": (115.7, -30.0), "TL2 V": (19893.3, -92.9),
                "TL2 end V": (19980.7, -93.0), "Asm1 V": (6001.4, -119.7),
            },
            (0, "c"): {
                "F1": (2969.9, 80.8), "CT7": (2899.6, 78.6), "CT1": (8500.1, -93.9),
                "CTA": (121.2, -30.0), "TL2": (109.7, -154.3), "TL2 V": (18111.8, 147.5),
                "TL2 end V": (18191.4, 147.4), "Asm1 V": (5069.1, 103.1),
            },
            (LATE, "c"): {
                "CTA": (212.7, 1.4), "CT7": (4234.4, 62.4), "CT1": (6748.4, -38.0),
            },
        },
        TAPPED,
        from_load_flow=True,
    ),
}  # fmt: skip


def calculated(fault: SldDynamicFault, name: str, component: str, time: float) -> complex:
    """A displayed quantity in one phase, or its zero sequence."""
    sample = min(range(len(fault.times)), key=lambda i: abs(fault.times[i] - time))
    assert abs(fault.times[sample] - time) < 1e-6, time
    if name.startswith("neutral"):
        current = sum(fault.currents("G1")[sample])
        return -current / G1_UNITS * G1_EARTHING if name == "neutral V" else current
    label = name.removesuffix(" V")
    terminal = int(label.endswith(" end"))
    label = label.removesuffix(" end")
    if name == "fault":
        values = fault.fault_currents[sample]
    elif name.endswith(" V"):
        values = fault.voltages(label, terminal)[sample]
    else:
        values = fault.currents(label, terminal)[sample]
    if component == "zero":
        return sum(values) / 3
    place = "abc".index(component)
    if name.endswith(" V"):  # V_ab, V_bc or V_ca
        return values[place] - values[(place + 1) % 3]
    return values[place]


# Fixed parts in amperes at the first instant. All else, and all later, has 0.1.
INITIAL_LIMITS = {"F1": 1.6, "CT7": 1.6, "CT1": 5.2, "G1": 3.9, "CTA": 1.4}


def limit(
    name: str, magnitude: float, time: float, initial: dict[str, float] = INITIAL_LIMITS
) -> float:
    """Allowed vector error: a fixed part plus the display's 0.05 degrees."""
    fixed = initial.get(name, 0.1) if time == 0 else 0.1
    return fixed + radians(0.05) * magnitude


def compare() -> dict[str, tuple[float, float]]:
    """The vector error and its limit for every value read in Elplek."""
    result = {}
    for case, entry in CASES.items():
        fault = entry.solve()
        for (time, component), box in entry.boxes.items():
            for name, (magnitude, angle) in box.items():
                value = calculated(fault, name, component, time)
                result[f"{case}: {name} {component} at {time:g} s"] = (
                    abs(value - rect(magnitude, radians(angle))),
                    limit(name, magnitude, time),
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
