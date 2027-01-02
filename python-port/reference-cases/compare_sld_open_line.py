"""Compare the open line fault with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_open_line.py

The component "Open line fault" is in the network of `compare_sld_relays.py` with a Y-D
transformer, either in the loop of the two parallel lines in the place of CT37 or before the
synchronous motor in the place of CT38. The network of Elplek's example `open.sld` has the
open line between an impedance and earth, with either end at earth. Elplek calculated the cases
on its screen with the
buttons for one and for two open lines; the drawing was not saved. A wire joins the open
line to the next bus.

Elplek shows a voltage between two phases as that of a, b or c, also for the sequences. It
writes voltages above 1 kV with one decimal, other values with at least four digits and
angles with one decimal. The limits are one unit of the last digit, but at least 0.01 V and
0.003 A, and 0.01 A without an impedance in the feeder, where Elplek puts 0.001 ohm. That is
the scatter of Elplek's method with test voltages when it is repeated in single precision
with different orders of the buses; in double precision it gives the results of the port.
Elplek shows 0 for small currents, here for up to 0.025 A of the port.

Elplek counts the current of the motor Ms3 out of it; its angles are turned by 180 degrees
here.
"""
from __future__ import annotations

import sys
from cmath import phase
from dataclasses import dataclass, replace
from math import degrees, floor, log10
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_iec60909_fault import SAVED, _changed, _drawn, _wire  # noqa: E402
from compare_sld_relays import drawing as simple_drawing  # noqa: E402
from compare_sld_unsymmetrical_load import T34  # noqa: E402
from elplek.sld import SldComponent, SldDiagram  # noqa: E402
from elplek.sld_initial_state import _TO_PHASES  # noqa: E402
from elplek.sld_open_line import solve_sld_open_line_fault  # noqa: E402

Reading = tuple[float, float]  # size and angle
NO_IMPEDANCE = {"R1": 0, "X1": 0, "R2": 0, "X2": 0}
VIEWS = ("a", "b", "c", "positive", "negative", "zero")


def drawing(
    replaced: str, at: tuple[int, int], feeder: dict[str, float] | None = None
) -> SldDiagram:
    """The network with the open line in the place of a current transformer."""
    diagram = simple_drawing({})
    components: list[SldComponent] = []
    for component in diagram.components:
        if component.kind == "Feeder" and feeder:
            component = _changed(component, **feeder)
        if component.label != replaced:
            components.append(component)
    x, y = at
    components += [T34, _drawn("OpenLineh_a", "OL", at, {})]
    components.append(_wire((x + 16, y), (x + 48, y)))
    return replace(diagram, components=tuple(components))


IN_LOOP = drawing("CT37", (320, 352))
STIFF = drawing("CT37", (320, 352), NO_IMPEDANCE)
BEFORE_MOTOR = drawing("CT38", (384, 352))


def earthed(end: int, resistance: float) -> SldDiagram:
    """1000 V and a resistance before the open line, which has this end at earth."""
    feeder = dict.fromkeys(("R1", "X1", "fi", "Rg", "Xg", "R0", "X0", "R2", "X2"), 0)
    line, earth = (("OpenLine_a", (32, 480)), (32, 496)) if end else (
        ("OpenLineh_a", (16, 480)), (16, 480)
    )  # fmt: skip
    components = (
        _drawn("feeder_d", "F12", (32, 448), {"Vpp": 1000, **feeder}),
        _drawn("imped_d", "Z4", (32, 448), {"R": resistance, "X": 0}),
        _drawn(line[0], "OL", line[1], {}),
        _drawn("ground_a", "", earth, {}),
    )
    return replace(SAVED, components=components)


@dataclass(frozen=True)
class Case:
    """A diagram and Elplek's voltages and currents by view and label.

    The second terminal of a component has the key "label 2".
    """

    diagram: SldDiagram
    open_lines: int
    voltages: dict[str, dict[str, Reading]]
    currents: dict[str, dict[str, Reading]]


CASES = {
    "one line in a loop": Case(
        IN_LOOP, 1,
        {"a": {"F11": (19765.6, 27.5), "T34": (19668.9, 27.1), "T34 2": (5884.8, -2.8),
               "Ms3": (19299.1, 26.0)},
         "b": {"F11": (19764.8, -92.5), "T34": (19638.0, -93.1), "T34 2": (5901.7, -123.0),
               "Ms3": (19298.4, -94.0)},
         "c": {"F11": (19766.7, 147.5), "T34": (19581.3, 147.1), "T34 2": (5875.5, 116.9),
               "Ms3": (19300.3, 146.0)}},
        {"a": {"F11": (256.3, -11.2), "T34": (4.765, -94.8), "T34 2": (0, 0),
               "Ms3": (93.61, -24.0), "CT36": (53.08, -176.3), "CT38": (93.62, -24.0)},
         "b": {"F11": (258.1, -130.6), "T34": (2.661, -172.0), "T34 2": (0, 0),
               "Ms3": (93.61, -144.0), "CT36": (59.20, 71.7), "CT38": (93.61, -144.0)},
         "c": {"F11": (254.0, 109.4), "T34": (2.356, -15.8), "T34 2": (0, 0),
               "Ms3": (93.61, 96.0), "CT36": (89.52, -71.3), "CT38": (93.61, 96.0)}},
    ),
    "two lines in a loop": Case(
        IN_LOOP, 2,
        {"a": {"F11": (19764.9, 27.5), "T34": (19631.8, 26.9), "T34 2": (5886.5, -3.0),
               "Ms3": (19298.5, 26.0)},
         "c": {"F11": (19766.5, 147.5), "T34": (19587.0, 147.0), "T34 2": (5864.4, 117.0),
               "Ms3": (19300.1, 146.0)},
         "positive": {"F11": (19765.8, 27.5), "T34": (19592.3, 26.9), "T34 2": (5876.2, -3.1),
                      "Ms3": (19299.4, 26.0)},
         "negative": {"F11": (0.9386, -131.2), "T34": (42.82, 4.1), "T34 2": (12.84, 34.1),
                      "Ms3": (0.9153, -132.7)}},
        {"a": {"F11": (258.1, -11.0), "T34": (4.370, -69.1), "Ms3": (93.61, -24.0),
               "CT36": (58.81, -174.0), "CT38": (93.61, -24.0)},
         "c": {"F11": (253.9, 109.0), "T34": (4.220, 0.3), "Ms3": (93.61, 96.0),
               "CT36": (89.39, -72.5), "CT38": (93.62, 96.0)},
         "positive": {"F11": (255.9, -10.8), "T34": (2.828, -93.1), "Ms3": (93.61, -24.0),
                      "CT36": (79.05, 172.7), "CT38": (93.61, -24.0)},
         "negative": {"F11": (0.2447, -4.7), "T34": (0, 0), "Ms3": (0, 0),
                      "CT36": (13.81, -39.1), "CT38": (0, 0)},
         "zero": {"F11": (2.250, -37.0), "T34": (2.117, -36.4), "Ms3": (0, 0),
                  "CT36": (11.84, -38.9), "CT38": (0, 0)}},
    ),
    "one line in a loop, feeder without impedance": Case(
        STIFF, 1,
        {"a": {"F11": (19999.6, 30.0), "T34": (19901.7, 29.6), "T34 2": (5954.1, -0.4),
               "Ms3": (19527.6, 28.5)},
         "b": {"F11": (19999.6, -90.0), "T34": (19871.2, -90.7), "T34 2": (5971.9, -120.6),
               "Ms3": (19527.6, -91.5)},
         "c": {"F11": (19999.6, 150.0), "T34": (19812.0, 149.5), "T34 2": (5945.0, 119.4),
               "Ms3": (19527.6, 148.5)}},
        {"a": {"F11": (259.4, -8.7), "T34": (4.820, -92.3), "Ms3": (94.72, -21.5),
               "CT36": (53.71, -173.9), "CT38": (94.72, -21.5)},
         "b": {"F11": (261.1, -128.1), "T34": (2.697, -169.5), "Ms3": (94.72, -141.5),
               "CT36": (59.90, 74.2), "CT38": (94.72, -141.5)},
         "c": {"F11": (257.0, 111.9), "T34": (2.379, -13.3), "Ms3": (94.72, 98.5),
               "CT36": (90.58, -68.8), "CT38": (94.72, 98.5)}},
    ),
    "one line before the motor": Case(
        BEFORE_MOTOR, 1,
        {"a": {"F11": (19755.0, 27.5), "T34": (19658.4, 27.1), "T34 2": (5949.1, -2.9),
               "Ms3": (19288.8, 26.0)},
         "b": {"F11": (19758.3, -91.6), "T34": (19661.7, -92.0), "T34 2": (5869.8, -122.5),
               "Ms3": (9645.2, -154.0)},
         "c": {"F11": (20022.9, 147.9), "T34": (19925.0, 147.5), "T34 2": (5950.1, 117.9),
               "Ms3": (9643.6, -154.0)},
         "positive": {"F11": (19845.0, 27.9), "T34": (19748.0, 27.5), "T34 2": (5922.9, -2.5),
                      "Ms3": (9643.3, 26.0)},
         "negative": {"F11": (177.9, -92.7), "T34": (177.0, -93.1), "T34 2": (53.10, -63.1),
                      "Ms3": (9645.5, 26.0)}},
        {"a": {"F11": (248.7, -0.4), "T34": (2.867, -92.9), "Ms3": (43.64, -21.1),
               "CT36": (54.21, -170.2), "OL": (81.00, 6.0), "OL 2": (81.00, 6.0)},
         "b": {"F11": (225.6, -139.1), "T34": (2.820, 147.6), "Ms3": (50.32, -142.1),
               "CT36": (53.49, 70.2), "OL": (81.02, -174.0), "OL 2": (81.02, -174.0)},
         "c": {"F11": (168.7, 117.6), "T34": (2.864, 27.8), "Ms3": (46.61, 91.2),
               "CT36": (54.22, -49.3), "OL": (0, 0), "OL 2": (0, 0)},
         "positive": {"F11": (211.9, -7.5), "T34": (2.850, -92.5), "Ms3": (46.78, -24.0),
                      "CT36": (53.97, -169.8), "OL": (46.76, -24.0), "OL 2": (46.76, -24.0)},
         "negative": {"F11": (46.39, 33.8), "Ms3": (3.885, 121.2), "CT36": (0.4839, 129.6),
                      "OL": (46.78, 36.0), "OL 2": (46.78, 36.0)}},
    ),
    "two lines before the motor": Case(
        BEFORE_MOTOR, 2,
        {"b": {"F11": (19925.5, -91.7), "T34": (19828.1, -92.1), "T34 2": (5947.0, -122.1),
               "Ms3": (0, 0)}},
        {"b": {"F11": (168.6, -122.4), "T34": (2.854, 147.8), "Ms3": (0, 0),
               "CT36": (54.19, 70.6), "OL": (0, 0), "OL 2": (0, 0)}},
    ),
    "one line, second end at earth": Case(
        earthed(1, 1), 1,
        {"a": {"Z4": (999.5, 30.0), "Z4 2": (499.7, 30.0)},
         "b": {"Z4": (999.8, -90.0), "Z4 2": (763.6, -79.1)},
         "c": {"Z4": (999.8, 150.0), "Z4 2": (763.6, 139.1)},
         "positive": {"Z4": (999.7, 30.0), "Z4 2": (666.5, 30.0)},
         "negative": {"Z4 2": (166.7, -150.0)}},
        {"a": {"Z4": (288.6, 0.0)}, "b": {"Z4": (288.6, -120.0)}, "c": {"Z4": (0, 0)},
         "positive": {"Z4": (192.4, 0.0)}, "negative": {"Z4": (96.16, 60.0)},
         "zero": {"Z4": (96.21, -60.0)}},
    ),
    "two lines, second end at earth": Case(
        earthed(1, 1), 2,
        {"a": {"Z4": (999.8, 30.0), "Z4 2": (763.6, 40.9)},
         "b": {"Z4": (1000.0, -90.0), "Z4 2": (1000.0, -90.0)},
         "c": {"Z4": (999.8, 150.0), "Z4 2": (763.6, 139.1)},
         "negative": {"Z4 2": (166.8, 150.0)}},
        {"a": {"Z4": (288.6, 0.0), "OL": (288.6, 0.0), "OL 2": (288.6, 0.0)},
         "b": {"Z4": (0, 0), "OL": (0, 0), "OL 2": (0, 0)},
         "c": {"Z4": (0, 0), "OL": (0, 0), "OL 2": (0, 0)},
         "negative": {"Z4": (96.19, 0.0)}, "zero": {"Z4": (96.19, 0.0)}},
    ),
    "one line, first end at earth": Case(
        earthed(0, 5), 1,
        {"a": {"Z4": (999.8, 30.0), "Z4 2": (249.9, -150.0)},
         "b": {"Z4": (999.9, -90.0), "Z4 2": (520.4, -46.1)},
         "c": {"Z4": (999.9, 150.0), "Z4 2": (520.4, 106.1)}},
        {"a": {"Z4": (144.3, 0.0)}, "b": {"Z4": (144.3, -120.0)}, "c": {"Z4": (0, 0)}},
    ),
    "two lines, first end at earth": Case(
        earthed(0, 5), 2,
        {"a": {"Z4": (999.9, 30.0), "Z4 2": (520.4, 73.9)}},
        {"a": {"Z4": (144.3, 0.0)}, "zero": {"Z4": (48.10, 0.0)}},
    ),
}  # fmt: skip


def _limit(size: float, smallest: float) -> float:
    if size == 0:
        return 0.03
    return max(10.0 ** (floor(log10(size)) - 3) if size < 1000 else 0.1, smallest)


def _between_phases(sequences: tuple[complex, complex, complex]) -> list[complex]:
    """Phase a less phase b, and the others likewise."""
    a, b, c = _TO_PHASES @ sequences
    return [a - b, b - c, c - a]


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every value."""
    errors = {}
    for name, case in CASES.items():
        state = solve_sld_open_line_fault(case.diagram, case.open_lines)
        values = {}
        for quantity, views in ("voltage", case.voltages), ("current", case.currents):
            for view, readings in views.items():
                for key, reading in readings.items():
                    place = key.split()[0], int(key.endswith(" 2"))
                    if quantity == "current":
                        ours = (*state.currents(*place), *state.sequence_currents(*place))
                    else:
                        parts = state.sequence_voltages(*place)
                        positive = _between_phases((parts[0], 0, 0))[0]
                        negative = _between_phases((0, parts[1], 0))[0]
                        ours = (*_between_phases(parts), positive, negative)
                    values[f"{key}, {quantity} {view}"] = ours[VIEWS.index(view)], reading
        smallest = 0.01 if case.diagram is STIFF else 0.003
        for key, (value, (size, angle)) in values.items():
            errors[f"{name}, {key}"] = abs(abs(value) - size), _limit(
                size, 0.01 if "voltage" in key else smallest
            )
            if size:
                error = abs(degrees(phase(value)) - angle)
                errors[f"{name}, {key}, angle"] = error, 0.1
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
