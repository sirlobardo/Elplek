"""Compare the load flow and dynamic faults with a synchronous motor with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_synchronous_motor_fault.py

The network is the one of `compare_sld_mutual_fault.py` with the synchronous motor Ms3
at the downstream end of line 3, behind the current transformer CT38, and without the
generator and the induction motor in two faults and one load flow. Elplek calculated it
on its screen; the drawing was not saved. The short circuit is at the downstream ends of
lines 1 and 2 or in the middle of line 2.

The boxes, the times between the calculated instants and the limits are those of that
comparison. Elplek's box of the motor also has its internal voltage behind Rs + jXd, E
here, in the line-to-line size but with the angle of the phase; it is compared in the
load flows.
"""
from __future__ import annotations

import sys
from cmath import rect
from dataclasses import dataclass, replace
from functools import cache
from math import pi, radians, sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_iec60909_fault import _drawn  # noqa: E402
from compare_sld_mutual_fault import (  # noqa: E402
    DOWNSTREAM,
    EARTH,
    FAULT_TERMINALS,
    LINES,
    LINES_EARTH,
    MIDDLE,
    THREE_PHASE,
    Box,
    calculated,
)
from compare_sld_mutual_fault import drawing as coupled_lines  # noqa: E402
from compare_sld_three_winding_fault import limit  # noqa: E402
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_dynamic_fault import SldDynamicFault, solve_sld_dynamic_fault  # noqa: E402
from elplek.sld_load_flow import SldLoadFlowResult, solve_sld_load_flow  # noqa: E402

MOTOR = {
    "Vn": 20000, "Rs": 0.8, "Xd": 90, "fi": -20, "X'": 18, 'X"': 11, "T'": 0.6, 'T"': 0.05,
    "ef": 0.95, "Load": 3e6, "Xq'": 24, 'Xq"': 13, "Tq'": 0.5, 'Tq"': 0.04, "VAn": 5e6,
}  # fmt: skip
OTHER_MACHINES = ("G9", "Asm7")


def drawing(short_circuit: tuple[int, int] | None = None, *, alone: bool = False) -> SldDiagram:
    """With ``alone``, the motor is the only machine."""
    diagram = coupled_lines(short_circuit)
    x, y = DOWNSTREAM[2]
    return replace(
        diagram,
        components=(
            *(c for c in diagram.components if not (alone and c.label in OTHER_MACHINES)),
            _drawn("CurrTrafo_r", "CT38", (x, y), {}),
            _drawn("Moto_r", "Ms3", (x + 32, y), MOTOR),
        ),
    )


@dataclass(frozen=True)
class Case:
    """A fault, or the load flow without ``bus``; boxes by time and displayed phase."""

    boxes: dict[tuple[float, str], Box]
    bus: tuple[int, int] | None = None
    fault_type: str = THREE_PHASE
    from_load_flow: bool = False
    alone: bool = False

    def solve(self) -> SldLoadFlowResult | SldDynamicFault:
        diagram = drawing(self.bus, alone=self.alone)
        if self.bus is None:
            return solve_sld_load_flow(diagram)
        flow = solve_sld_load_flow(diagram) if self.from_load_flow else None
        return solve_sld_dynamic_fault(diagram, self.fault_type, load_flow=flow)


END, HALF = DOWNSTREAM[0], MIDDLE[1]
CASES = {
    "load flow": Case({(0, "b"): {
        "F11": (166.6, -140.4), "F11 V": (20000.0, -90.0), "G9": (144.5, -122.3),
        "Ld19": (115.5, -156.6), "Ld18": (87.91, -146.6), "Ld18 V": (19703.3, -90.8),
        "Asm7": (51.41, -154.3), "Asm7 V": (19269.9, -92.0), "CT36": (36.64, -153.2),
        "CT37": (127.1, 45.8), "Ms3": (93.47, -142.0), "Ms3 V": (19269.9, -92.0),
        "CT38": (93.47, -142.0), "Ms3 E": (19669.7, -165.9),
    }}),
    "three-phase": Case({
        (0, "b"): {
            "F11": (3614.6, 161.1), "F11 V": (7563.8, -99.0), "G9": (1415.7, 150.8),
            "Ld18": (36.33, -157.0), "Ld18 V": (8389.0, -101.2), "Asm7": (131.5, -24.5),
            "Ms3": (375.8, -36.2), "Ms3 V": (10447.1, -104.4), "CT36": (2391.1, -23.0),
            "CT37": (3107.0, -23.3), "CT38": (375.8, -36.2), "fault": (5508.6, 156.8),
        },
        (0.1, "b"): {"CT36": (2297.0, -23.6), "CT37": (2532.9, -23.0), "CT38": (261.9, -50.8)},
        (0.5, "b"): {"CT36": (2244.1, -23.5), "CT37": (2217.2, -22.2), "CT38": (173.6, -66.2)},
    }, END),
    "line to earth": Case({
        (0, "a"): {
            "F11": (2046.7, -75.1), "F11 V": (16811.1, 32.4), "G9": (416.9, -87.7),
            "Ld19": (78.08, -40.3), "Ld18": (68.90, -30.7), "Asm7": (30.18, 39.9),
            "Ms3": (112.2, 54.8), "Ms3 V": (16751.0, 28.1), "CT36": (1286.7, 99.0),
            "CT37": (1230.8, 99.1), "CT38": (112.2, 54.8), "fault": (2473.4, -82.2),
            "fault V": (15303.2, 36.9),
        },
        (0, "b"): {
            "F11": (578.8, -106.3), "F11 V": (19863.2, -92.8), "G9": (198.2, 96.0),
            "Ld19": (106.3, -151.6), "Ld18": (80.34, -144.8), "Asm7": (60.24, -131.8),
            "Ms3": (141.0, -120.5), "Ms3 V": (19088.0, -94.8), "CT36": (253.1, 93.8),
            "CT37": (163.5, -67.2), "CT38": (141.0, -120.5),
        },
        (0, "c"): {
            "F11": (76.62, -120.0), "F11 V": (17078.7, 140.7), "G9": (219.5, 88.9),
            "Ld19": (106.6, 71.4), "Ld18": (81.70, 85.5), "Asm7": (30.69, 56.4),
            "Ms3": (30.70, 77.2), "Ms3 V": (17259.7, 139.8), "CT36": (173.1, 84.5),
            "CT37": (227.3, -89.5), "CT38": (30.70, 77.2),
        },
        (0, "pos"): {
            "F11": (687.4, -59.4), "G9": (216.0, -86.1), "Ld19": (96.20, -40.2),
            "Ld18": (76.78, -30.0), "Asm7": (32.63, -12.0), "Ms3": (79.56, 17.0),
            "CT36": (354.8, 104.7), "CT37": (495.7, 101.4), "fault": (824.5, -82.2),
        },
        (0, "neg"): {
            "F11": (524.1, -82.6), "G9": (201.1, -89.5), "Ld19": (18.13, 140.5),
            "Ld18": (7.935, 156.0), "Asm7": (27.61, 108.5), "Ms3": (69.36, 99.4),
            "CT36": (365.1, 96.9), "CT37": (453.5, 96.8), "CT38": (69.36, 99.4),
        },
        (0, "zero"): {
            "F11": (873.3, -82.9), "CT36": (569.2, 96.7), "CT37": (282.4, 98.7),
            "Ms3": (0, 0), "CT38": (0, 0),
        },
        (0.5, "a"): {"CT36": (1297.3, 98.7), "CT37": (1137.1, 99.4), "CT38": (96.54, 38.6)},
        (0.5, "b"): {"CT36": (221.2, 82.0), "CT37": (121.3, -83.3), "CT38": (152.2, -131.2)},
    }, END, EARTH),
    "line to line": Case({
        (0, "b"): {
            "F11": (2894.5, 132.5), "F11 V": (17588.0, -75.0), "G9": (1146.9, 121.6),
            "Ld19": (58.50, -100.2), "Ld18": (49.84, -127.4), "Asm7": (135.4, -63.3),
            "Ms3": (382.6, -68.2), "Ms3 V": (16771.9, -82.7), "CT36": (1993.1, -53.0),
            "CT37": (2561.3, -52.5), "CT38": (382.6, -68.2), "fault": (4608.1, 127.1),
            "fault V": (17549.6, -63.4),
        },
        (0.5, "b"): {"CT36": (1942.6, -51.0), "CT37": (2158.2, -54.1), "CT38": (311.3, -83.5)},
    }, END, LINES),
    "two lines to earth from the load flow": Case({
        (0, "b"): {
            "F11": (3149.6, 147.9), "F11 V": (16630.2, -73.1), "G9": (1094.6, 136.9),
            "Ld19": (53.38, -96.3), "Ld18": (49.59, -127.1), "Asm7": (135.0, -55.9),
            "Ms3": (384.5, -61.5), "Ms3 V": (16206.3, -81.3), "CT36": (2119.2, -37.5),
            "CT37": (2600.2, -38.8), "CT38": (384.5, -61.5), "fault": (4759.1, 141.3),
        },
        (0, "c"): {
            "F11": (177.7, 179.7), "F11 V": (17508.7, 132.0), "G9": (252.1, 84.6),
            "Ld19": (106.8, 83.7), "Ld18": (84.77, 93.0), "Asm7": (42.54, 95.2),
            "Ms3": (95.71, 114.2), "Ms3 V": (17812.1, 134.3), "CT36": (181.4, 57.5),
            "CT37": (226.8, -101.7), "CT38": (95.71, 114.2),
        },
        (0.5, "c"): {"CT36": (66.98, 146.0), "CT37": (141.9, -44.0), "CT38": (167.6, 81.6)},
    }, END, LINES_EARTH, True),
    "three-phase from the load flow": Case({(0, "c"): {
        "F11": (3659.3, 42.5), "F11 V": (7667.3, 142.7), "G9": (1406.2, 43.8),
        "Ld18": (37.98, 84.8), "Asm7": (133.9, -140.9), "Ms3": (381.9, -152.6),
        "Ms3 V": (10619.5, 137.7), "CT36": (2423.8, -141.3), "CT37": (3134.5, -136.5),
        "CT38": (381.9, -152.6), "fault": (5564.1, 41.3),
    }}, END, THREE_PHASE, True),
    "line to earth in the middle from the load flow": Case({(0, "c"): {
        "F11": (244.1, -73.1), "F11 V": (16138.2, 139.7), "G9": (360.5, 105.9),
        "Ld19": (109.5, 74.7), "Ld18": (84.44, 85.8), "Asm7": (25.44, 35.7),
        "Ms3": (11.94, 5.6), "Ms3 V": (16735.6, 139.6), "CT36": (217.8, 97.9),
        "CT37": (276.5, -79.2), "CT38": (11.94, 5.6), "fault V": (14493.6, 135.8),
    }}, HALF, EARTH, True),
    "load flow, motor alone": Case({(0, "c"): {
        "F11": (261.8, 112.1), "F11 V": (20000.0, 150.0), "Ld19": (116.0, 82.7),
        "Ld19 V": (19905.6, 149.6), "Ld18": (87.56, 93.5), "Ms3": (94.71, 98.5),
        "Ms3 V": (19525.5, 148.5), "CT36": (55.23, -46.5), "CT37": (46.44, -93.3),
        "CT38": (94.71, 98.5), "Ms3 E": (19930.5, 74.5),
    }}, alone=True),
    "three-phase in the middle from the load flow, motor alone": Case({
        (0, "c"): {
            "F11": (4336.2, 42.4), "F11 V": (5294.9, 140.5), "Ld19": (15.27, 70.9),
            "Ld18": (27.22, 81.9), "Ms3": (510.7, -151.6), "Ms3 V": (8249.6, 134.3),
            "CT36": (843.8, -140.8), "CT37": (841.7, 38.4), "CT38": (510.7, -151.6),
            "fault": (4817.9, 40.6),
        },
        (0.5, "c"): {"CT36": (798.7, 218.8), "CT37": (796.7, 38.0), "CT38": (206.3, 181.0)},
    }, HALF, THREE_PHASE, True, True),
    "two lines to earth in the middle, motor alone": Case({
        (0, "a"): {
            "F11": (3874.0, -68.8), "F11 V": (5097.7, 18.3), "Ld19": (53.74, -87.1),
            "Ld18": (47.69, -62.5), "Ms3": (398.1, 114.8), "Ms3 V": (8061.9, 12.5),
            "CT36": (766.0, 108.0), "CT37": (724.0, -71.2), "CT38": (398.1, 114.8),
            "fault": (4189.6, -68.4),
        },
        (0.5, "a"): {"CT36": (742.1, 107.8), "CT37": (701.5, -71.5), "CT38": (211.2, 124.3)},
    }, HALF, LINES_EARTH, alone=True),
}  # fmt: skip


def _in_load_flow(result: SldLoadFlowResult, name: str, shown: str) -> complex:
    state = result["Ms3"]
    if name == "CT38":
        value = state.currents[0]
    elif name == "Ms3 E":
        # the voltages of a load flow lead those of phase a by 30 degrees
        terminal = state.voltages[0] * rect(1 / sqrt(3), -pi / 6)
        internal = terminal - complex(MOTOR["Rs"], MOTOR["Xd"]) * state.currents[0]
        value = sqrt(3) * internal
    else:
        value = calculated(result, name, 0, "a", None)
    return value * rect(1, -2 * pi / 3 * "abc".index(shown))


@cache
def compare() -> dict[str, tuple[float, float]]:
    """The vector error and its limit for every value read in Elplek."""
    errors = {}
    for case, entry in CASES.items():
        result = entry.solve()
        for (time, shown), box in entry.boxes.items():
            for name, (magnitude, angle) in box.items():
                if isinstance(result, SldLoadFlowResult):
                    value = _in_load_flow(result, name, shown)
                else:
                    value = calculated(result, name, time, shown, FAULT_TERMINALS[entry.bus])
                errors[f"{case}: {name}, {shown} at {time:g} s"] = (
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
    print(f"{len(errors)} values in {len(CASES)} cases")


if __name__ == "__main__":
    main()
