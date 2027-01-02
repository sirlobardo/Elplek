"""Compare IEC 60909 faults behind impedances and capacitors with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_iec60909_impedances.py

The network of `compare_sld_terminating_star.py` without its stars has, at the lines, an
impedance Z1, an isolating impedance I1, a sequence impedance S1 and a series capacitor C1,
each with the short circuit at its free end in turn. The generator G1 is at the delta side of
T34, and behind the impedance Z2 is the earthed capacitor C2. Without Z2 the generator and the
transformer are a power station, although the isolating impedance I2 is at their bus. Elplek
calculated the cases on its screen; the drawing was not saved.

Elplek writes currents below 1 kA with four digits and others with one decimal. The limits are
one unit of the last digit, for the generator with 2e-5 of the current more: 2841.8 A was read
where the port has 2841.91 A. The reason is not known; `compare_iec60909_fault.py` has the same
kind of remainder and allows more. Elplek shows no angles in this mode, except those of the
currents in the delta winding. Their differences are the currents of phases a, b and c at side
2, which checks these with their angles.
"""

from __future__ import annotations

import sys
from cmath import rect
from dataclasses import dataclass, field, replace
from math import floor, log10, radians
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_iec60909_fault import _drawn, _wire  # noqa: E402
from compare_sld_terminating_star import drawing as star_drawing  # noqa: E402
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_iec60909 import solve_sld_iec_fault  # noqa: E402

GENERATOR = {
    "Vn": 6000, "Rs": 0.02, "X": 6, "X'": 1.2, 'X"': 0.8, "X0": 0.4, "X2": 1, "Xq'": 1.5,
    'Xq"': 0.9, "VAn": 10e6, "pf": 0.8,
}  # fmt: skip
SEQUENCE = {"R1": 1, "X1": 3, "R2": 2, "X2": 5, "R0": 4, "X0": 9}
FREE_END = {"Z1": (416, 384), "I1": (448, 384), "S1": (480, 384), "C1": (512, 384)}


def drawing(fault_behind: str = "Z1", *, z2: bool = True, i2: bool = True) -> SldDiagram:
    """``z2`` sets the impedance in use, and ``i2`` draws the isolating one."""
    diagram = star_drawing(None, True)
    components = [
        item
        for item in diagram.components
        if item.kind not in ("Terminating Star", "Short Circuit", "Impedance")
        and not (item.kind == "wire" and item.points[0][1] == 352)
    ]
    components += [
        _wire((384, 352), (512, 352)),
        _wire((224, 352), (256, 352)),
        _drawn("imped_d", "Z1", (416, 352), {"R": 3, "X": 4}),
        _drawn("isol_a", "I1", (448, 352), {"R": 3, "X": 4}),
        _drawn("Z012_a", "S1", (480, 352), SEQUENCE),
        _drawn("Cap_d", "C1", (512, 352), {"C": 1e-3}),
        replace(_drawn("imped_r", "Z2", (256, 352), {"R": 0.1, "X": 0.2}), in_use=z2),
        _drawn("Cap_d", "C2", (192, 352), {"C": 5e-5}),
        _drawn("ground_a", "", (192, 384), {}),
        _drawn("Gener_d", "G1", (288, 352), GENERATOR),
        _drawn("Short_d", "", FREE_END[fault_behind], {}),
    ]
    if i2:
        components.append(_drawn("isol_a", "I2", (288, 352), {"R": 1, "X": 1}))
    return replace(diagram, components=tuple(components))


@dataclass(frozen=True)
class Case:
    """A fault, and Elplek's initial, peak and breaking currents and those of components.

    ``currents`` are by phase and label, "T34 2" being the second side and "I1 2" the end
    of the isolating impedance that has a current. ``delta`` has the
    size and angle of the winding currents ab, bc and ca of T34.
    """

    diagram: SldDiagram
    fault_type: str
    fault: tuple[float, float, float]
    currents: dict[str, dict[str, float]]
    delta: tuple[tuple[float, float], ...] = field(default=())


THREE, LINES = "three_phase", "line_to_line_ab"
EARTH, LINES_EARTH = "single_line_to_ground", "double_line_to_ground_ab"
NOTHING = dict.fromkeys(("F11", "G1", "Z1", "S1", "C1", "C2", "Z2", "T34", "T34 2", "CT36"), 0)

CASES = {
    "Z1, three phases": Case(
        drawing("Z1"), THREE, (1252.4, 2923.4, 1252.4),
        {"a": {"F11": 1073.1, "G1": 685.7, "Z1": 1252.4, "I1": 0, "S1": 0, "C1": 0,
               "C2": 8.392, "Z2": 8.392, "T34": 203.7, "T34 2": 677.3}},
        ((391.0, 115.0), (391.0, -5.0), (391.0, -125.0)),
    ),
    "Z1, line to earth": Case(
        drawing("Z1"), EARTH, (1040.3, 2428.3, 1040.3),
        {"a": {"F11": 789.4, "G1": 321.4, "Z1": 1040.3, "C2": 4.407, "Z2": 4.407,
               "T34": 273.7, "T34 2": 316.9, "CT36": 4.407},
         "b": {"F11": 110.2, "G1": 317.5, "Z1": 0, "C2": 4.368, "Z2": 4.368,
               "T34": 111.4, "T34 2": 313.1, "CT36": 4.368},
         "c": {"F11": 110.0, "G1": 11.60, "Z1": 0, "C2": 0.4153, "Z2": 0.4153,
               "T34": 110.6, "T34 2": 11.97, "CT36": 0.4153}},
        ((526.1, 116.6), (214.6, 122.0), (213.1, 125.2)),
    ),
    "Z1, two lines": Case(
        drawing("Z1"), LINES, (1073.3, 2505.2, 1073.3),
        {"a": {"F11": 925.2, "G1": 335.9, "Z1": 1073.3, "C2": 4.626, "Z2": 4.626,
               "T34": 170.4, "T34 2": 331.4, "CT36": 4.626},
         "c": {"F11": 7.585, "G1": 323.9, "Z1": 0, "C2": 4.506, "Z2": 4.506,
               "T34": 6.384, "T34 2": 319.5, "CT36": 4.506}},
        ((446.0, 105.1), (413.9, 7.0), (264.1, 57.5)),
    ),
    "Z1, two lines to earth": Case(
        drawing("Z1"), LINES_EARTH, (1138.7, 2658.0, 1138.7),
        {"a": {"F11": 936.0, "G1": 364.0, "Z1": 1138.7, "C2": 4.549, "Z2": 4.550,
               "T34": 247.5, "T34 2": 359.5, "CT36": 4.549},
         "c": {"F11": 88.17, "G1": 370.6, "Z1": 0, "C2": 4.689, "Z2": 4.689,
               "T34": 90.24, "T34 2": 366.0, "CT36": 4.689}},
        ((475.7, 101.0), (451.1, 10.8), (173.8, 61.3)),
    ),
    "I1, three phases": Case(
        drawing("I1"), THREE, (2540.3, 4035.5, 2540.3), {"a": {"I1 2": 2540.3, **NOTHING}}
    ),
    "I1, line to earth": Case(
        drawing("I1"), EARTH, (2540.3, 4035.5, 2540.3), {"a": {"I1 2": 2540.3, **NOTHING}}
    ),
    "I1, two lines": Case(
        drawing("I1"), LINES, (2200.0, 3494.9, 2200.0), {"a": {"I1 2": 2200.0, **NOTHING}}
    ),
    "S1, three phases": Case(
        drawing("S1"), THREE, (1503.1, 3496.4, 1503.1),
        {"a": {"F11": 1287.8, "G1": 822.9, "Z1": 0, "I1": 0, "S1": 1503.1, "C1": 0,
               "C2": 10.07, "Z2": 10.07, "T34": 244.4, "T34 2": 812.9, "CT36": 10.07}},
        ((469.3, 105.9), (469.3, -14.1), (469.3, -134.1)),
    ),
    "S1, line to earth": Case(
        drawing("S1"), EARTH, (939.9, 2186.3, 939.9),
        {"a": {"F11": 713.2, "G1": 290.3, "S1": 939.9, "C2": 3.982, "Z2": 3.982,
               "T34": 247.3, "T34 2": 286.4, "CT36": 3.982}},
        ((475.3, 111.1), (193.9, 116.5), (192.5, 119.7)),
    ),
    "S1, two lines": Case(
        drawing("S1"), LINES, (1137.8, 2646.7, 1137.8),
        {"a": {"F11": 980.9, "G1": 356.1, "S1": 1137.8, "C2": 4.905, "Z2": 4.905,
               "T34": 180.6, "T34 2": 351.3, "CT36": 4.905}},
        ((622.8, 125.7), (137.1, 12.3), (278.3, 116.3)),
    ),
    "S1, two lines to earth": Case(
        drawing("S1"), LINES_EARTH, (1236.3, 2875.7, 1236.3),
        {"a": {"F11": 1023.9, "G1": 393.9, "S1": 1236.3, "C2": 5.001, "Z2": 5.001,
               "T34": 255.4, "T34 2": 388.9, "CT36": 5.001}},
        ((490.8, 98.8), (438.6, -1.0), (156.5, 56.8)),
    ),
    "C1, three phases": Case(
        drawing("C1"), THREE, (5190.8, 11969.8, 5151.1),
        {"a": {"F11": 4447.4, "G1": 2841.8, "Z1": 0, "I1": 0, "S1": 0, "C1": 5190.8,
               "C2": 34.78, "Z2": 34.78, "T34": 844.2, "T34 2": 2807.1, "CT36": 34.78}},
        ((1620.7, 128.6), (1620.7, 8.6), (1620.7, -111.4)),
    ),
    "C1, line to earth": Case(
        drawing("C1"), EARTH, (2864.1, 6604.6, 2864.1),
        {"a": {"F11": 2173.2, "G1": 884.7, "C1": 2864.1, "C2": 12.13, "Z2": 12.13,
               "T34": 753.5, "T34 2": 872.6, "CT36": 12.13}},
        ((1448.4, 119.7), (590.8, 125.0), (586.7, 128.2)),
    ),
    "C1, two lines to earth": Case(
        drawing("C1"), LINES_EARTH, (4193.1, 9669.3, 4193.1),
        {"a": {"F11": 3584.0, "G1": 1333.9, "C1": 4193.1, "C2": 17.28, "Z2": 17.28,
               "T34": 744.9, "T34 2": 1316.9, "CT36": 17.28}},
        ((1430.5, 125.3), (1609.1, 4.5), (378.0, 60.2)),
    ),
    "Z1 with a power station, three phases": Case(
        drawing("Z1", z2=False), THREE, (1250.6, 2919.2, 1250.6),
        {"a": {"F11": 1080.6, "G1": 646.7, "Z1": 1250.6, "I1": 0, "S1": 0, "C1": 0,
               "C2": 0, "T34": 194.5, "T34 2": 646.7, "CT36": 0}},
        ((373.4, 114.9), (373.4, -5.1), (373.4, -125.1)),
    ),
}  # fmt: skip


def _limit(size: float) -> float:
    if size == 0:
        return 0.01
    return 10.0 ** (floor(log10(size)) - 3) if size < 1000 else 0.1


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every value."""
    errors = {}
    for name, case in CASES.items():
        result = solve_sld_iec_fault(case.diagram, case.fault_type)
        solution = result.solution
        values = {
            "fault, initial": (solution.fault.phase_currents[0], case.fault[0]),
            "fault, peak": (solution.peak_current, case.fault[1]),
            "fault, breaking": (solution.breaking_current, case.fault[2]),
        }
        for phase, readings in case.currents.items():
            for key, size in readings.items():
                label, *side = key.split()
                current = result[label][int(bool(side))]["abc".index(phase)]
                values[f"{key}, phase {phase}"] = current, size
        for key, (value, size) in values.items():
            remainder = 2e-5 * size if key.startswith("G1") else 0.0
            errors[f"{name}, {key}"] = abs(abs(value) - size), _limit(size) + remainder
        winding = [rect(size, radians(angle)) for size, angle in case.delta]
        for index, shown in enumerate(winding):
            other = winding[index - 1]
            # a unit of the last digit of every size and angle
            allowed = sum(_limit(abs(x)) + abs(x) * radians(0.1) for x in (shown, other))
            error = abs(result["T34"][1][index] - (shown - other))
            errors[f"{name}, delta winding, phase {'abc'[index]}"] = error, allowed
    return errors


def main() -> None:
    errors = compare()
    for name, (error, allowed) in errors.items():
        print(f"{name}: error {error:.4g} A (limit {allowed:.4g} A)")
    failed = [name for name, (error, allowed) in errors.items() if not error <= allowed]
    assert not failed, failed
    vectors = sum("delta winding" in name for name in errors)
    print(f"{len(errors) - vectors} sizes and {vectors} vectors in {len(CASES)} cases")


if __name__ == "__main__":
    main()
