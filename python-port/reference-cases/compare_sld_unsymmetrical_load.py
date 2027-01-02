"""Compare the state with unsymmetrical loads with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_unsymmetrical_load.py

Unsymmetrical loads are added to the network of `compare_sld_relays.py`, and in three cases
a Y-D transformer. Elplek calculated the cases on its screen with the button "Yv=i"; the
drawing was not saved. Its drawing had a summing current transformer in the place of CT37,
which is not compared. In two cases a load is on each side of the transformer, where
Elplek's currents do not fit the impedances of the loads and the port follows it.

Elplek shows voltages between phases a-b, b-c and c-a. It writes voltages above 1 kV with
one decimal, other values with at least four digits and angles with one decimal; the limits
are half a unit of the last one and a millionth of the value for its single precision. With
an earthing impedance of 1e6 ohm single precision has steps of 0.06 ohm in the sum with the
impedance of a phase. Errors of half a step in the equations of the port move the neutral
voltage of U3 by up to 20 V, and phase voltages and currents hardly. There the neutral
voltage gets limits of 1.5 V and 0.2 degrees.

With unsymmetrical loads Elplek counts the current of the motor Ms3 out of it; its angles
are turned by 180 degrees here.
"""
from __future__ import annotations

import sys
import warnings
from cmath import phase
from dataclasses import dataclass, replace
from math import degrees
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_distance_relays import YD  # noqa: E402
from compare_sld_iec60909_fault import _changed, _drawn  # noqa: E402
from compare_sld_relays import drawing as simple_drawing  # noqa: E402
from elplek.sld import SldComponent, SldDiagram  # noqa: E402
from elplek.sld_initial_state import (  # noqa: E402
    UnsymmetricalLoadWarning,
    solve_sld_initial_state,
)

Values = tuple[tuple[float, float], ...]  # size and angle of phase a, or of a, b and c


def unsymmetrical(
    symbol: str, label: str, at: tuple[int, int], phases: tuple[complex, complex, complex],
    earthing: complex, multiplier: float = 1,
) -> SldComponent:  # fmt: skip
    """A load with the impedances of phases a, b and c and of the common point to earth."""
    parameters = {"Rg": earthing.real, "Xg": earthing.imag, "m": multiplier}
    for letter, impedance in zip("abc", phases, strict=True):
        parameters |= {f"R{letter}": impedance.real, f"X{letter}": impedance.imag}
    return _drawn(symbol, label, at, parameters)


U1 = unsymmetrical("unsymm_r", "U1", (384, 320), (60 + 30j, 200 + 50j, 100 - 20j), 5 + 3j)
U2 = unsymmetrical("unsymm_u", "U2", (416, 352), (90 + 10j, 50 + 70j, 300 + 0j), 2 + 8j)
T34 = _drawn("TrafoYD_l", "T34", (320, 352), {**YD, "V1": 20000})
U3 = unsymmetrical(
    "unsymm_d", "U3", (288, 352), (14.4 + 7.2j, 45 + 9j, 21.6 - 5.4j), 0j, multiplier=2
)
UNEARTHED = {"Rg": 1e6, "Xg": 1e6}


def drawing(*added: SldComponent) -> SldDiagram:
    diagram = simple_drawing({})
    return replace(diagram, components=(*diagram.components, *added))


@dataclass(frozen=True)
class Case:
    """Components, and Elplek's voltages, currents and neutral voltages.

    The second terminal of a transformer has the key "label 2".
    """

    added: tuple[SldComponent, ...]
    voltages: dict[str, Values]
    currents: dict[str, Values]
    neutral: dict[str, tuple[float, float]]
    wrong: bool = False


CASES = {
    "no unsymmetrical load": Case(
        (),
        {"F11": ((19775.2, 27.5),), "Ld18": ((19561.6, 26.9),), "Ld19": ((19683.4, 27.1),),
         "Ms3": ((19308.6, 26.0),)},
        {"F11": ((256.2, -10.1),), "Ld18": ((84.70, -29.0),), "Ld19": ((113.6, -39.8),),
         "Ms3": ((93.66, -24.0),), "CT36": ((54.24, -168.5),), "CT38": ((93.66, -24.0),)},
        {},
    ),
    "one load": Case(
        (U1,),
        {"F11": ((19478.2, 26.8), (19828.2, -93.2), (19642.0, 145.9)),
         "U1": ((19478.2, 26.8), (19828.2, -93.2), (19642.0, 145.9)),
         "Ld18": ((19267.8, 26.2), (19614.0, -93.9), (19429.8, 145.3)),
         "Ld19": ((19387.8, 26.4), (19736.2, -93.6), (19550.8, 145.5))},
        {"F11": ((410.8, -18.8), (310.2, -131.8), (365.3, 114.7)),
         "U1": ((163.4, -30.2), (55.65, -138.2), (113.8, 128.7)),
         "Ld18": ((83.40, -30.3), (84.20, -149.4), (84.90, 89.7)),
         "Ld19": ((111.9, -41.1), (113.0, -160.2), (113.9, 78.9)),
         "CT36": ((53.51, -170.0), (54.08, 71.3), (54.09, -49.8)),
         "CT38": ((92.21, -25.3), (93.10, -144.4), (93.87, 94.7))},
        {"U1": (243.9, -15.9)},
    ),
    "two loads": Case(
        (U1, U2),
        {"F11": ((19149.2, 25.8), (19618.7, -93.3), (19645.6, 145.1)),
         "U1": ((19149.2, 25.8), (19618.7, -93.3), (19645.6, 145.1)),
         "U2": ((18037.8, 22.9), (18782.3, -94.8), (19065.7, 142.2)),
         "Ld18": ((18741.6, 24.8), (19295.2, -93.9), (19394.7, 144.0)),
         "Ld19": ((19060.3, 25.4), (19527.6, -93.7), (19554.4, 144.7))},
        {"F11": ((523.0, -18.9), (391.4, -145.3), (401.9, 114.2)),
         "U1": ((162.3, -31.3), (54.48, -138.7), (113.8, 128.3)),
         "U2": ((118.6, -13.6), (119.6, -179.9), (37.44, 113.1)),
         "Ld18": ((82.25, -32.0), (81.81, -149.9), (84.62, 89.3)),
         "Ld19": ((111.1, -42.3), (110.9, -160.6), (113.7, 78.6)),
         "CT36": ((53.15, -171.4), (53.20, 71.0), (53.87, -50.0)),
         "CT38": ((206.6, -20.0), (198.7, -165.2), (129.2, 99.4))},
        {"U1": (241.0, -17.5), "U2": (165.8, -122.1)},
    ),
    "loads on both sides of a Y-D transformer": Case(
        (U1, T34, U3),
        {"F11": ((19411.3, 26.5), (19853.4, -94.3), (19409.4, 145.0)),
         "U1": ((19411.3, 26.5), (19853.4, -94.3), (19409.4, 145.0)),
         "T34": ((19269.2, 25.9), (19742.7, -95.2), (19178.8, 144.1)),
         "T34 2": ((5658.1, -5.5), (5900.9, -124.9), (5838.7, 112.7)),
         "U3": ((5658.1, -5.5), (5900.9, -124.9), (5838.7, 112.7))},
        {"F11": ((475.5, -22.9), (368.1, -128.6), (488.8, 112.8)),
         "U1": ((160.1, -30.5), (54.82, -137.9), (112.8, 128.1)),
         "T34": ((76.72, -42.8), (62.19, -109.5), (126.7, 110.7)),
         "U3": ((378.2, -58.1), (145.7, -171.8), (346.4, 99.2)),
         "CT36": ((86.41, 164.7), (90.32, 69.4), (126.0, -62.9)),
         "CT38": ((91.22, -25.8), (93.34, -145.0), (93.33, 93.5))},
        {"U1": (234.9, -15.7), "U3": (0, 0)},
        wrong=True,
    ),
    "the same loads without earth": Case(
        (_changed(U1, **UNEARTHED), T34, _changed(U3, **UNEARTHED)),
        {"F11": ((19439.6, 26.5), (19869.6, -94.3), (19435.5, 145.0)),
         "U1": ((19439.6, 26.5), (19869.6, -94.3), (19435.5, 145.0)),
         "T34": ((19297.4, 25.9), (19759.1, -95.2), (19204.7, 144.1)),
         "T34 2": ((5667.3, -5.5), (5907.3, -124.9), (5844.5, 112.7)),
         "Ms3": ((18980.8, 25.0), (19400.8, -95.8), (18976.9, 143.5)),
         "U3": ((5667.3, -5.5), (5907.3, -124.9), (5844.5, 112.7))},
        {"F11": ((463.3, -21.4), (367.2, -129.1), (496.1, 113.7)),
         "U1": ((142.4, -26.1), (55.22, -145.1), (125.4, 131.2)),
         "T34": ((80.82, -42.6), (63.75, -106.1), (123.3, 109.8)),
         "U3": ((378.6, -58.1), (145.8, -171.8), (346.6, 99.3)),
         "Ms3": ((92.72, -25.8), (92.64, -145.7), (92.84, 94.3)),
         "CT36": ((88.85, 164.1), (91.24, 70.9), (123.8, -63.3)),
         "CT38": ((91.37, -25.8), (93.44, -145.0), (93.42, 93.5))},
        {"U1": (1794.5, -30.0), "U3": (383.1, -84.1)},
        wrong=True,
    ),
    "the last load alone": Case(
        (T34, _changed(U3, **UNEARTHED)),
        {"F11": ((19700.6, 27.2),), "T34": ((19556.7, 26.6),), "T34 2": ((5747.5, -4.3),),
         "U3": ((5747.5, -4.3),)},
        {"F11": ((324.5, -18.1),), "T34": ((80.62, -41.9),), "U3": ((375.8, -57.0),),
         "CT36": ((89.23, 165.4),), "CT38": ((92.64, -24.5),)},
        {"U3": (389.5, -75.7)},
    ),
}  # fmt: skip


def _last_digit(value: float) -> float:
    return 0.1 if value >= 100 else 0.01


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every value."""
    errors = {}
    for name, case in CASES.items():
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            state = solve_sld_initial_state(drawing(*case.added))
        wrong = any(issubclass(w.category, UnsymmetricalLoadWarning) for w in caught)
        assert wrong == case.wrong, name
        values = []
        for label, readings in case.voltages.items():
            a, b, c = state.voltages(label.split()[0], int(label.endswith(" 2")))
            values.append((f"{label}, voltage", (a - b, b - c, c - a), readings, False))
        for label, readings in case.currents.items():
            values.append((f"{label}, current", state.currents(label), readings, False))
        for label, reading in case.neutral.items():
            loose = abs(state.data.diagram.find(label)["Rg"]) >= 1e6
            values.append(
                (f"{label}, neutral voltage", [state.neutral_voltage(label)], [reading], loose)
            )
        for key, ours, readings, loose in values:
            for letter, value, (size, angle) in zip("abc", ours, readings):  # noqa: B905
                limit = 1.5 if loose else _last_digit(size) / 2 + 1e-6 * size
                errors[f"{name}, {key} {letter}"] = abs(abs(value) - size), limit
                if size:
                    error = abs(degrees(phase(value)) - angle)
                    errors[f"{name}, {key} {letter}, angle"] = error, 0.2 if loose else 0.051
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
