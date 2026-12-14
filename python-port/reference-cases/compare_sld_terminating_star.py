"""Compare terminating stars with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_terminating_star.py

The network of `compare_sld_relays.py` without its motor has two stars: one behind the
impedance Z1 at the lines, with or without a grounding impedance at its neutral, and one
behind the impedance Z2 at the delta side of a Y-D transformer. The current transformer CT36
is between Z1 and the first star or, with the second star on its first side, between this
and Z2. Elplek calculated the cases on its screen; the drawing was not saved.

Elplek shows voltages between phases a-b, b-c and c-a. It writes voltages above 1 kV with one
decimal, other values with at least four digits and angles with one decimal. The limits are
one unit of the last digit, which leaves half a unit for Elplek's single precision.
"""
from __future__ import annotations

import sys
import warnings
from cmath import phase
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import partial
from math import degrees, floor, log10
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_iec60909_fault import _drawn, _wire  # noqa: E402
from compare_sld_relays import drawing as simple_drawing  # noqa: E402
from compare_sld_unsymmetrical_load import T34  # noqa: E402
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_dynamic_fault import (  # noqa: E402
    TerminatingStarWarning,
    solve_sld_dynamic_fault,
)
from elplek.sld_initial_state import solve_sld_initial_state  # noqa: E402
from elplek.sld_load_flow import solve_sld_load_flow  # noqa: E402

Reading = tuple[float, float]  # size and angle
GROUNDING = (5, 3)
CAPACITOR = (0, -10)
VIEWS = ("a", "b", "c", "positive")


def drawing(
    grounding: tuple[float, float] | None = GROUNDING, star_first: bool = False
) -> SldDiagram:
    """``star_first`` moves CT36 to the second star, which is then on its first side."""
    diagram = simple_drawing({})
    components = [c for c in diagram.components if c.label not in ("CT36", "CT38", "Ms3")]
    components += [
        _wire((320, 320), (352, 320)),
        _drawn("imped_r", "Z1", (384, 352), {"R": 100, "X": 40}),
        _wire((416, 352), (448, 352)),
        _drawn("wye_a", "", (480, 352), {}),
        T34,
        _drawn("imped_r", "Z2", (256, 352), {"R": 10, "X": 6}),
        _wire((224, 352), (256, 352)),
        _drawn("wye_a", "", (192, 352), {}),
    ]
    here, there = (192, 448) if star_first else (448, 192)
    components.append(_drawn("CurrTrafo_r", "CT36", (here, 352), {}))
    components.append(_wire((there, 352), (there + 32, 352)))
    if grounding is not None:
        values = dict(zip("RX", grounding, strict=True))
        components.append(_drawn("GrImped_a", "", (480, 360), values))
    return replace(diagram, components=tuple(components))


@dataclass(frozen=True)
class Case:
    """A calculation, and Elplek's voltages and currents by view and label.

    The second terminal of a component has the key "label 2". ``neutral`` is the voltage
    and the current of the grounding impedance.
    """

    diagram: SldDiagram
    solve: Callable
    voltages: dict[str, dict[str, Reading]]
    currents: dict[str, dict[str, Reading]]
    neutral: tuple[Reading, Reading] | None = None
    grounding: complex = field(default=complex(*GROUNDING))


def fault(fault_type: str) -> Callable:
    return partial(solve_sld_dynamic_fault, fault_type=fault_type, times=[0, 0.01])


EARTH, LINES = fault("single_line_to_ground"), fault("line_to_line_ab")
LINES_EARTH, THREE = fault("double_line_to_ground_ab"), fault("three_phase")
OUTPUT = partial(solve_sld_load_flow, calculation="output_voltages", tap_changers=True)
ZERO = (0, 0)

CASES = {
    "state": Case(
        drawing(), solve_sld_initial_state,
        {"b": {"F11": (19546.5, -93.2), "Z1": (19031.9, -94.8), "Z1 2": ZERO, "Z2": ZERO,
               "Z2 2": (5744.2, -124.6), "T34": (19330.9, -93.9), "T34 2": (5744.2, -124.6)}},
        {"b": {"F11": (341.5, -138.3), "Z1": (102.0, -146.6), "Z2": (284.4, -5.6),
               "T34": (86.79, -157.1), "T34 2": (284.4, 174.4)}},
        (ZERO, ZERO),
    ),
    "line to earth": Case(
        drawing(), EARTH,
        {"a": {"F11": (13261.5, 42.5), "Z1": (12912.3, 40.9), "Z1 2": ZERO, "Z2": ZERO,
               "T34": (12390.7, 46.0), "T34 2": (2730.1, -7.4)},
         "b": {"F11": (19967.0, -93.3), "Z1": (19441.3, -94.9), "Z1 2": ZERO, "Z2": ZERO,
               "T34": (19746.7, -94.1), "T34 2": (5200.5, -110.0)},
         "c": {"F11": (13941.7, 128.1), "Z1": (13574.7, 126.5), "Z1 2": ZERO, "Z2": ZERO,
               "T34": (12963.6, 123.8), "T34 2": (5322.3, 100.1)}},
        {"a": {"F11": (3326.4, -78.5), "Z1": (37.37, -27.4), "Z2": (190.7, 92.1),
               "T34": (500.7, 102.4), "T34 2": (190.7, -87.9), "CT36": (37.37, -27.4)},
         "b": {"F11": (414.1, 144.1), "Z1": (98.04, -144.8), "Z2": (182.3, 14.4),
               "T34": (509.3, 113.3), "T34 2": (182.3, -165.6), "CT36": (98.04, -144.8)},
         "c": {"F11": (828.8, 100.0), "Z1": (104.7, 89.4), "Z2": (290.5, -125.7),
               "T34": (599.7, 100.5), "T34 2": (290.5, 54.3), "CT36": (104.7, 89.4)},
         "positive": {"F11": (1398.4, -70.5), "Z1": (79.94, -27.7), "Z2": (212.8, 113.4),
                      "T34": (64.94, -38.1), "CT36": (79.94, -27.7)}},
        ((322.3, 176.9), (55.27, 146.0)),
    ),
    "two lines to earth": Case(
        drawing(), LINES_EARTH,
        {"a": {"F11": (4674.7, 18.8), "Z1": (4551.6, 17.2), "T34": (2300.8, 15.9),
               "T34 2": (2434.3, -52.1)},
         "b": {"F11": (13884.7, -74.3), "Z1": (13519.1, -75.9), "T34": (13118.8, -70.3),
               "T34 2": (2258.9, -81.0)}},
        {"a": {"F11": (4025.0, -69.9), "Z1": (35.42, -48.5), "Z2": (198.2, 87.9),
               "T34": (476.3, 42.4), "CT36": (35.42, -48.5)},
         "b": {"F11": (3866.4, 149.8), "Z1": (29.72, -128.8), "Z2": (33.85, -15.8),
               "T34": (467.6, 44.3), "CT36": (29.72, -128.8)},
         "positive": {"F11": (2798.2, -77.7), "Z1": (54.19, -29.5), "Z2": (129.3, 111.9),
                      "T34": (39.45, -39.7), "CT36": (54.19, -29.5)}},
        ((301.3, 117.6), (51.68, 86.6)),
    ),
    "two lines": Case(
        drawing(), LINES, {},
        {"positive": {"F11": (2210.6, -76.4), "Z1": (64.84, -28.3), "Z2": (163.9, 113.1),
                      "T34": (50.01, -38.4), "CT36": (64.84, -28.3)}},
    ),
    "three phases": Case(
        drawing(), THREE,
        {"a": {"F11": (4801.1, 18.6), "Z1": (4674.7, 17.0), "Z1 2": ZERO, "Z2": ZERO,
               "T34": (2363.0, 15.6), "T34 2": (702.2, -15.1)}},
        {"a": {"F11": (4401.7, -80.7), "Z1": (25.06, -34.8), "Z2": (34.76, 104.0),
               "T34": (10.61, -47.6), "CT36": (25.06, -34.8)}},
        (ZERO, ZERO),
    ),
    "line to earth, capacitor at the neutral": Case(
        drawing(CAPACITOR), EARTH,
        {"b": {"F11": (19967.1, -93.3), "Z1": (19441.4, -94.9), "T34": (19746.9, -94.1),
               "T34 2": (5199.8, -110.0)}},
        {"b": {"F11": (415.9, 144.1), "Z1": (99.27, -146.2), "Z2": (182.2, 14.4),
               "T34": (508.6, 113.3), "CT36": (99.27, -146.2)}},
        (ZERO, (63.68, 146.6)), 0j,
    ),
    "line to earth, no earthing": Case(
        drawing(None), EARTH,
        {"b": {"F11": (19965.8, -93.3), "Z1": (19440.2, -94.9), "T34": (19745.6, -94.1),
               "T34 2": (5204.4, -110.0)}},
        {"b": {"F11": (402.2, 144.2), "Z1": (93.17, -134.1), "Z2": (182.7, 14.4),
               "T34": (514.6, 113.8), "CT36": (93.17, -134.1)}},
    ),
    "state, star on the first side of CT36": Case(
        drawing(None, True), solve_sld_initial_state, {},
        {"b": {"Z1": (102.0, -146.6), "Z2": (284.4, -5.6), "CT36": ZERO}},
    ),
    "line to earth, star on the first side of CT36": Case(
        drawing(None, True), EARTH, {},
        {"b": {"Z1": (93.17, -134.1), "Z2": (182.7, 14.4), "CT36": ZERO}},
    ),
    "given output voltages": Case(
        drawing(None, True), OUTPUT,
        {"b": {"F11": (20000.0, -90.0), "Z1": (19473.5, -91.6), "Z1 2": ZERO, "Z2": ZERO,
               "T34": (19779.4, -90.7), "T34 2": (5877.5, -121.4)}},
        {"b": {"F11": (349.5, -135.1), "Z1": (104.4, -143.4), "Z2": (291.0, -2.4),
               "T34": (88.80, -153.9), "T34 2": (291.0, 177.6)}},
    ),
    "load flow": Case(
        drawing(None, True), solve_sld_load_flow,
        {"b": {"F11": (20000.0, -90.0), "Z1": (19470.7, -91.6), "Z1 2": ZERO, "Z2": ZERO,
               "T34": (19775.5, -90.7), "T34 2": (5876.3, -121.4)}},
        {"b": {"F11": (353.8, -135.3), "Z1": (104.4, -143.4), "Z2": (290.9, -2.4),
               "T34": (88.79, -154.0), "T34 2": (290.9, 177.6)}},
    ),
}  # fmt: skip
TURN = complex(-0.5, -(3**0.5) / 2)  # from phase a to phase b


def _limit(size: float) -> float:
    if size == 0:
        return 0.01
    return 10.0 ** (floor(log10(size)) - 3) if size < 1000 else 0.1


def _values(case: Case, result, quantity: str, view: str, key: str) -> complex:
    label, terminal = key.split()[0], int(key.endswith(" 2"))
    if quantity == "voltage":
        if hasattr(result, "states"):
            return result[label].voltages[terminal] * TURN
        values = result.voltages(label, terminal)
        a, b, c = values[0] if isinstance(values[0], tuple) else values
        return (a - b, b - c, c - a)[VIEWS.index(view)]
    if hasattr(result, "states"):
        return result[label].currents[terminal] * TURN
    method = result.sequence_currents if view == "positive" else result.currents
    values = method(label, terminal)
    values = values[0] if isinstance(values[0], tuple) else values
    return values[VIEWS.index(view) % 3]


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every value."""
    errors = {}
    for name, case in CASES.items():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", TerminatingStarWarning)
            result = case.solve(case.diagram)
            values = {
                f"{key}, {quantity} {view}": (_values(case, result, quantity, view, key), reading)
                for quantity, views in (("voltage", case.voltages), ("current", case.currents))
                for view, readings in views.items()
                for key, reading in readings.items()
            }
        if case.neutral is not None:
            current = sum(
                _values(case, result, "current", phase_name, "Z1") for phase_name in "abc"
            )
            values["neutral, voltage"] = current * case.grounding, case.neutral[0]
            values["neutral, current"] = current, case.neutral[1]
        for key, (value, (size, angle)) in values.items():
            errors[f"{name}, {key}"] = abs(abs(value) - size), _limit(size)
            if size:
                errors[f"{name}, {key}, angle"] = abs(degrees(phase(value)) - angle), 0.1
    return errors


def main() -> None:
    errors = compare()
    for name, (error, allowed) in errors.items():
        unit = "degrees" if name.endswith("angle") else "A" if "current" in name else "V"
        print(f"{name}: error {error:.4g} {unit} (limit {allowed:.4g} {unit})")
    failed = [name for name, (error, allowed) in errors.items() if not error <= allowed]
    assert not failed, failed
    angles = sum(name.endswith("angle") for name in errors)
    print(f"{len(errors) - angles} sizes and {angles} angles in {len(CASES)} cases")


if __name__ == "__main__":
    main()
