"""Compare the load flow and dynamic faults with coupled lines with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_mutual_fault.py

M2 is a mutual impedance with three lines, drawn downwards. Its upstream ends are
connected to the feeder F11 and its downstream ends to other components; its point in
the middle has a load in line 3 and a short circuit in line 2::

                 F11
                  |
       +-- CT36 --+-- B15 --+
       1          2         3
       |          |         +-- Ld18
       +-- CT37 --+         |
       |          |        Asm7
      Ld19        G9

Elplek calculated the network drawn on its screen; that drawing was not saved. The
current transformers CT36 and CT37 measure the current from line 1 to line 2. Elplek
has no result box for the lines themselves.

Boxes give one phase, with line-to-line voltages, or one sequence current. Elplek
interpolates the magnitude and the angle between the calculated instants, so the
comparison does too. The limits are the resolution of the display and 0.01 %.
"""
from __future__ import annotations

import sys
from bisect import bisect_right
from cmath import phase, rect
from dataclasses import dataclass, replace
from functools import cache
from math import pi, radians
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_iec60909_fault import COUPLED_LINES, MUTUAL_DATA  # noqa: E402
from compare_sld_iec60909_fault import SAVED, _drawn, _wire  # noqa: E402
from compare_sld_three_winding_fault import limit  # noqa: E402
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_dynamic_fault import SldDynamicFault, solve_sld_dynamic_fault  # noqa: E402
from elplek.sld_load_flow import SldLoadFlowResult, solve_sld_load_flow  # noqa: E402

UPSTREAM = [(320, 320), (352, 320), (384, 320)]
MIDDLE = [(x, y + 16) for x, y in UPSTREAM]
DOWNSTREAM = [(x, y + 32) for x, y in UPSTREAM]

THREE_PHASE = "three_phase"
EARTH = "single_line_to_ground"
LINES = "line_to_line_ab"
LINES_EARTH = "double_line_to_ground_ab"


def mutual_parameters() -> dict[str, float]:
    parameters = {"p1": len(COUPLED_LINES), "p90": 0.3}
    for pair, (length, mutual) in enumerate(MUTUAL_DATA):
        for offset, value in enumerate((length, mutual.real, mutual.imag)):
            parameters[f"p{2 + 3 * pair + offset}"] = value
    for line, (length, z1, z0, b) in enumerate(COUPLED_LINES):
        for offset, value in enumerate((length, z1.real, z1.imag, z0.real, z0.imag, b)):
            parameters[f"p{91 + 7 * line + offset}"] = value
    return parameters


def drawing(short_circuit: tuple[int, int] | None = None) -> SldDiagram:
    components = [
        _drawn("mutual8_d", "M2", UPSTREAM[0], mutual_parameters()),
        _drawn("feeder_d", "F11", UPSTREAM[1], {
            "Vpp": 20000, "R1": 0.2, "X1": 2, "R0": 0.3, "X0": 3, "R2": 0.25, "X2": 2.2,
            "Rg": 0.1, "Xg": 0.2,
        }),
        _drawn("CurrTrafo_r", "CT36", UPSTREAM[0], {}),
        _drawn("CurrTrafo_r", "CT37", DOWNSTREAM[0], {}),
        replace(_wire(UPSTREAM[1], UPSTREAM[2]), label="B15"),
        _drawn("Load_r", "Ld18", MIDDLE[2], {"VA": 3e6, "Vn": 20000, "pf": 0.9, "m": 1}),
        _drawn("Asmot_d", "Asm7", DOWNSTREAM[2], {
            "Vn": 20000, "Pn": 2e6, "sn": 0.01, "pf": 0.88, "eff": 0.95, "IsIn": 5.5,
            "P": 1.5e6,
        }),
        _drawn("Load_d", "Ld19", DOWNSTREAM[0], {"VA": 4e6, "Vn": 20000, "pf": 0.8, "m": 1}),
        _drawn("Gener_u", "G9", DOWNSTREAM[1], {
            "Vn": 20000, "Rs": 0.5, "X": 60, "X'": 12, 'X"': 8, "T'": 0.9, 'T"': 0.04,
            "X0": 4, "X2": 9, "Xq'": 14, 'Xq"': 9.5, "Tq'": 0.8, 'Tq"': 0.05, "P": 5e6,
            "VAn": 1e7, "pf": 0.8,
        }),
    ]  # fmt: skip
    if short_circuit:
        components.append(_drawn("Short_d", "", short_circuit, {}))
    return replace(SAVED, components=tuple(components), title="")


# "label", with " V" for the voltage: (magnitude, angle in degrees)
Box = dict[str, tuple[float, float]]


@dataclass(frozen=True)
class Case:
    """A fault, or the load flow without ``bus``; boxes by time and displayed phase."""

    boxes: dict[tuple[float, str], Box]
    bus: tuple[int, int] | None = None
    fault_type: str = THREE_PHASE
    from_load_flow: bool = False

    def solve(self) -> SldLoadFlowResult | SldDynamicFault:
        diagram = drawing(self.bus)
        if self.bus is None:
            return solve_sld_load_flow(diagram)
        flow = solve_sld_load_flow(diagram) if self.from_load_flow else None
        return solve_sld_dynamic_fault(diagram, self.fault_type, load_flow=flow)


CASES = {
    "load flow": Case({(0, "a"): {
        "F11": (73.88, -17.4), "F11 V": (20000.0, 30.0), "G9": (144.5, -2.3),
        "G9 V": (20000.0, 30.3), "Ld19": (115.5, -36.6), "Ld19 V": (20000.0, 30.3),
        "Ld18": (87.37, -26.3), "Ld18 V": (19823.5, 29.5), "Asm7": (52.46, -33.2),
        "Asm7 V": (19661.9, 29.2), "CT36": (36.64, -33.2), "CT37": (127.1, 165.8),
    }}),
    "three-phase in the middle": Case({
        (0, "a"): {
            "F11": (4221.1, -80.0), "F11 V": (5457.6, 18.4), "G9": (1114.4, -85.7),
            "G9 V": (4437.9, 15.7), "Ld19": (25.62, -51.2), "Ld18": (25.15, -38.3),
            "Ld18 V": (5807.7, 17.6), "Asm7": (212.6, 94.8), "Asm7 V": (6698.2, 16.7),
            "CT36": (325.0, 106.5), "CT37": (314.2, -76.6), "fault": (5524.5, -81.8),
        },
        (0.1, "a"): {"CT36": (455.1, 102.3), "CT37": (447.6, -79.6)},
    }, MIDDLE[1]),
    "line to earth in the middle": Case({
        (0, "a"): {
            "F11": (2888.4, -78.2), "F11 V": (15391.4, 37.2), "G9": (442.7, -84.9),
            "G9 V": (15046.9, 37.7), "Ld19": (76.71, -40.9), "Ld18": (59.77, -30.0),
            "Ld18 V": (15341.6, 36.3), "Asm7": (72.74, 77.3), "Asm7 V": (15422.7, 34.9),
            "CT36": (377.5, 105.0), "CT37": (327.1, -83.3), "fault": (3315.4, -81.3),
            "fault V": (14196.3, 42.8),
        },
        (0, "b"): {
            "F11": (487.8, -98.9), "F11 V": (20125.2, -92.1), "G9": (213.5, 97.1),
            "G9 V": (20050.3, -92.5), "Ld19": (106.3, -150.5), "Ld18": (79.72, -140.4),
            "Ld18 V": (19942.2, -92.5), "Asm7": (82.84, -117.3), "CT36": (227.0, 92.6),
            "CT37": (136.0, -66.2), "fault V": (20117.8, -92.2),
        },
        (0, "c"): {
            "F11": (129.9, -98.4), "F11 V": (15800.1, 136.9), "G9": (229.4, 93.2),
            "Ld19": (108.3, 71.4), "Ld18": (81.34, 83.2), "Ld18 V": (15788.9, 136.7),
            "Asm7": (22.13, 6.9), "CT36": (144.0, 83.0), "CT37": (199.7, -89.9),
            "fault V": (14224.6, 132.7),
        },
        (0, "pos"): {
            "F11": (913.0, -69.8), "G9": (225.6, -83.7), "Ld19": (96.23, -40.0),
            "Ld18": (73.05, -29.1), "Asm7": (35.10, 31.2), "CT36": (77.84, 138.2),
            "CT37": (42.55, -115.2), "fault": (1105.1, -81.3),
        },
        (0, "neg"): {
            "F11": (831.8, -82.3), "G9": (217.1, -86.1), "Ld19": (19.57, 143.8),
            "Ld18": (13.33, 155.4), "Asm7": (54.61, 104.9), "CT36": (68.63, 98.1),
            "CT37": (74.42, -70.1), "fault": (1105.1, -81.3),
        },
        (0, "zero"): {
            "F11": (1157.8, -81.7), "CT36": (246.6, 97.1), "CT37": (218.6, -81.8),
            "fault": (1105.1, -81.3),
        },
        (0.1, "a"): {"CT36": (404.0, 104.2), "CT37": (355.2, -83.4)},
        (0.1, "b"): {"CT36": (210.0, 84.4), "CT37": (111.1, -78.1)},
        (0.1, "c"): {"CT36": (121.3, 94.7), "CT37": (178.4, -81.2)},
    }, MIDDLE[1], EARTH),
    "two lines to earth in the middle": Case({
        (0, "a"): {
            "F11": (3799.4, -68.5), "F11 V": (5294.9, 18.6), "G9": (936.2, -61.3),
            "Ld19": (60.05, -79.4), "Ld18": (47.48, -62.9), "Ld18 V": (5649.2, 17.8),
            "Asm7": (167.7, 126.4), "CT36": (338.1, 99.5), "CT37": (291.0, -81.4),
            "fault": (4806.3, -66.6),
        },
        (0, "b"): {
            "F11": (3697.0, 149.4), "F11 V": (15633.9, -72.3), "G9": (925.0, 129.9),
            "Ld19": (52.39, -123.6), "Ld18": (41.60, -119.2), "Asm7": (203.6, -55.6),
            "CT36": (353.4, -7.8), "CT37": (344.4, 162.9), "fault": (4796.8, 143.5),
            "fault V": (15109.6, -62.4),
        },
        (0, "c"): {
            "F11": (268.0, 171.6), "G9": (181.5, 37.8), "Ld19": (104.2, 80.1),
            "Ld18": (78.58, 91.0), "Asm7": (36.46, 115.5), "CT36": (158.1, 18.1),
            "CT37": (156.3, -131.1), "fault V": (15109.6, 117.6),
        },
        (0, "zero"): {
            "F11": (871.4, -141.8), "CT36": (185.6, 37.0), "CT37": (164.5, -141.9),
            "fault": (831.8, -141.3),
        },
    }, MIDDLE[1], LINES_EARTH),
    "line to earth in the middle from the load flow": Case({
        (0, "b"): {
            "F11": (359.9, -88.0), "F11 V": (20275.2, -90.0), "G9": (132.4, 142.2),
            "Ld19": (107.7, -147.6), "Ld18": (81.69, -138.3), "Ld18 V": (20089.0, -90.4),
            "Asm7": (84.04, -114.8), "CT36": (165.7, 112.4), "CT37": (113.8, -24.6),
            "fault V": (20290.6, -89.9),
        },
        (0, "c"): {
            "F11": (262.0, -75.9), "F11 V": (15928.5, 138.9), "G9": (370.1, 105.9),
            "Ld19": (109.4, 74.3), "Ld18": (83.45, 85.3), "Asm7": (21.87, 10.2),
            "CT36": (221.9, 98.1), "CT37": (281.4, -79.2), "fault V": (14346.6, 135.0),
        },
    }, MIDDLE[1], EARTH, True),
    "line to line in the middle from the load flow": Case({
        (0, "b"): {
            "F11": (3515.7, 130.9), "F11 V": (17632.2, -68.4), "G9": (851.5, 137.1),
            "Ld19": (60.04, -117.0), "Ld18": (46.42, -113.5), "Asm7": (211.0, -58.5),
            "CT36": (294.5, -59.7), "CT37": (339.6, 116.5), "fault": (4641.8, 131.0),
            "fault V": (17907.4, -59.8),
        },
        (0, "c"): {
            "F11": (62.58, 79.5), "F11 V": (18534.2, 128.2), "G9": (178.7, 121.3),
            "Ld19": (119.3, 83.7), "Ld18": (90.19, 93.8), "Asm7": (62.64, 82.4),
            "CT36": (51.60, 102.2), "CT37": (147.4, -70.5), "fault V": (17907.4, 120.2),
        },
        (0.1, "b"): {"CT36": (344.7, -51.8), "CT37": (384.8, 124.2)},
    }, MIDDLE[1], LINES, True),
    "two lines to earth in the middle from the load flow": Case({(0, "b"): {
        "F11": (3738.5, 149.5), "F11 V": (15683.3, -70.0), "G9": (872.9, 142.7),
        "Ld19": (53.64, -120.1), "Ld18": (42.34, -117.1), "Asm7": (206.4, -53.3),
        "CT36": (335.5, -21.4), "CT37": (343.8, 148.8), "fault": (4827.1, 146.1),
        "fault V": (15203.9, -59.8),
    }}, MIDDLE[1], LINES_EARTH, True),
    "line to earth at the downstream ends from the load flow": Case({
        (0, "b"): {
            "F11": (337.5, -90.0), "F11 V": (20198.5, -89.9), "G9": (126.6, 142.2),
            "Ld19": (108.1, -147.7), "Ld18": (83.20, -140.9), "Asm7": (71.00, -122.8),
            "CT36": (199.1, 111.7), "CT37": (139.0, -34.4), "fault V": (20205.6, -89.6),
        },
        (0.1, "b"): {"CT36": (174.6, 103.9), "CT37": (104.6, -38.4)},
    }, DOWNSTREAM[0], EARTH, True),
    "two lines to earth at the downstream ends": Case({
        (0, "b"): {
            "F11": (3165.9, 145.3), "F11 V": (16580.4, -74.6), "G9": (1166.4, 125.6),
            "Ld19": (52.92, -99.6), "Ld18": (46.88, -124.2), "Asm7": (179.7, -59.4),
            "CT36": (1955.0, -37.4), "CT37": (2522.8, -44.2), "fault": (4508.9, 138.2),
            "fault V": (15874.9, -62.7),
        },
        (0.1, "b"): {"CT36": (1940.1, -36.7), "CT37": (2250.1, -45.0)},
    }, DOWNSTREAM[0], LINES_EARTH),
}  # fmt: skip

_TURN = rect(1, 2 * pi / 3)


def _shown(values: tuple[complex, complex, complex], shown: str, is_voltage: bool) -> complex:
    if shown in "abc":
        index = "abc".index(shown)
        return values[index] - values[(index + 1) % 3] if is_voltage else values[index]
    turn = {"pos": _TURN, "neg": _TURN**2, "zero": 1}[shown]
    return (values[0] + turn * values[1] + turn**2 * values[2]) / 3


def calculated(
    result: SldLoadFlowResult | SldDynamicFault,
    name: str,
    time: float,
    shown: str,
    fault_terminal: int | None,
) -> complex:
    """The quantity of a box; ``fault_terminal`` is the one of M2 on the faulted bus."""
    label, _, rest = name.partition(" ")
    if isinstance(result, SldLoadFlowResult):
        # current transformers have no state in the load flow: the sum of their bus
        if label == "CT36":
            return -result["M2"].currents[0]
        if label == "CT37":
            return result["M2"].currents[1] - result["Ld19"].currents[0]
        state = result[label]
        return (state.voltages if rest else state.currents)[0]
    if label == "fault":
        samples = result.voltages("M2", fault_terminal) if rest else result.fault_currents
    else:
        samples = result.voltages(label) if rest else result.currents(label)
    values = [_shown(sample, shown, bool(rest)) for sample in samples]
    last = bisect_right(result.times, time) - 1
    if result.times[last] == time:
        return values[last]
    share = (time - result.times[last]) / (result.times[last + 1] - result.times[last])
    old, new = values[last : last + 2]
    return rect(
        abs(old) + share * (abs(new) - abs(old)), phase(old) + share * phase(new / old)
    )


# terminals of M2: upstream, downstream and middle for each line
FAULT_TERMINALS = {None: None, MIDDLE[1]: 5, DOWNSTREAM[0]: 1}


@cache
def compare() -> dict[str, tuple[float, float]]:
    """The vector error and its limit for every value read in Elplek."""
    errors = {}
    for case, entry in CASES.items():
        result = entry.solve()
        for (time, shown), box in entry.boxes.items():
            for name, (magnitude, angle) in box.items():
                value = calculated(
                    result, name, time, shown, FAULT_TERMINALS[entry.bus]
                )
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
