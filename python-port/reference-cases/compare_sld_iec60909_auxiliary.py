"""Compare IEC 60909 faults at a power station with an auxiliary transformer with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_iec60909_auxiliary.py

The network of `compare_sld_iec60909_impedances.py` has the auxiliary transformer T1 in place
of Z2, behind a wire from the bus of G1, which T34 connects to the lines. The short circuit is
at the end of this wire, at its middle or at the generator. In some cases a second generator G2
is at the lines, before or after G1 in the order of the components. Elplek calculated the cases
on its screen; the drawing was not saved.

Elplek writes currents below 1 kA with four digits and others with one decimal. The limits are
one unit of the last digit and 4e-5 of the current, for the remainder that is described in
`compare_iec60909_fault.py`. Here the largest is 0.34 A in 12.8 kA. The two places of the fault
differ by 4 %.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_iec60909_fault import _drawn, _wire  # noqa: E402
from compare_sld_iec60909_impedances import GENERATOR, _limit  # noqa: E402
from compare_sld_iec60909_impedances import drawing as impedance_drawing  # noqa: E402
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_iec60909 import solve_sld_iec_fault  # noqa: E402

AUXILIARY = {"V1": 6000, "V2": 400, "X": 2, "R": 0.3, "Io1": 1, "X0": 2, "R0": 0.3, "VAn": 2e6}
SECOND = {
    **GENERATOR, "Vn": 20000, "X": 60, "X'": 12, 'X"': 8, "X0": 4, "X2": 10, "Xq'": 15, 'Xq"': 9,
}  # fmt: skip
AT_T1, MIDDLE, AT_G1 = (256, 352), (272, 352), (288, 352)


def drawing(short_circuit: tuple[int, int], *generators: str) -> SldDiagram:
    """``generators`` are drawn in this order; the default is G1 alone."""
    diagram = impedance_drawing()
    components = [
        item
        for item in diagram.components
        if item.kind not in ("Short Circuit", "Generator")
        and item.label != "Z2"
        and not (item.kind == "wire" and item.points[0] == (224, 352))
    ]
    drawn = {
        "G1": _drawn("Gener_d", "G1", AT_G1, GENERATOR),
        "G2": _drawn("Gener_d", "G2", (512, 352), SECOND),
    }
    components += [
        _wire(AT_T1, AT_G1),
        _drawn("TrafoDY_l", "T1", AT_T1, AUXILIARY),
        _drawn("Short_d", "", short_circuit, {}),
        *(drawn[name] for name in generators or ("G1",)),
    ]
    return replace(diagram, components=tuple(components))


@dataclass(frozen=True)
class Case:
    """A fault, Elplek's initial, peak and breaking currents and those of components.

    All are those of phase a. "T34 2" is the second side of T34.
    """

    diagram: SldDiagram
    fault: tuple[float, float, float]
    currents: dict[str, float]
    fault_type: str = "three_phase"


BRANCH = Case(
    drawing(AT_T1), (12301.0, 30685.1, 11129.5),
    {"F11": 2278.0, "G1": 4905.9, "T34": 2221.7, "T34 2": 7414.1, "T1": 0.8341, "T1 2": 3.990,
     "C2": 3.990},
)  # fmt: skip
UNCORRECTED = Case(
    drawing(AT_G1, "G1", "G2"), (13442.5, 33448.4, 12271.5),
    {"F11": 2184.3, "G1": 4905.9, "G2": 435.9, "T34": 2565.3, "T34 2": 8559.5, "T1": 0.8341,
     "T1 2": 3.990, "C2": 3.990},
)  # fmt: skip
CASES = {
    "at T1, three phases": BRANCH,
    "in the middle of the wire, three phases": replace(BRANCH, diagram=drawing(MIDDLE)),
    "at G1, three phases": Case(
        drawing(AT_G1), (12827.5, 31962.4, 11656.1),
        {"F11": 2440.3, "G1": 4905.9, "T34": 2380.1, "T34 2": 7942.1, "T1": 0.8341,
         "T1 2": 3.990, "C2": 3.990},
    ),
    "at T1, two lines": Case(
        drawing(AT_T1), (10070.2, 25120.2, 10070.2),
        {"F11": 2232.5, "G1": 3815.3, "T34": 2175.0, "T34 2": 6289.7, "T1": 0.7239,
         "T1 2": 2.014, "C2": 2.014},
        "line_to_line_ab",
    ),
    "at G1, two lines": Case(
        drawing(AT_G1), (10506.9, 26180.2, 10506.9),
        {"F11": 2388.1, "G1": 3815.8, "T34": 2326.6, "T34 2": 6727.8, "T1": 0.7240,
         "T1 2": 2.014, "C2": 2.014},
        "line_to_line_ab",
    ),
    "at G1, G2 drawn last": UNCORRECTED,
    "at T1, G2 drawn last": replace(UNCORRECTED, diagram=drawing(AT_T1, "G1", "G2")),
    "at T1, G1 drawn last": Case(
        drawing(AT_T1, "G2", "G1"), (12834.3, 31974.7, 11663.0),
        {"F11": 2028.5, "G1": 4905.9, "T34": 2382.4, "T34 2": 7949.4, "T1": 0.8341,
         "T1 2": 3.990, "C2": 3.990},
    ),
}  # fmt: skip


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
        for key, size in case.currents.items():
            label, *side = key.split()
            values[key] = result[label][int(bool(side))][0], size
        for key, (value, size) in values.items():
            errors[f"{name}, {key}"] = abs(abs(value) - size), _limit(size) + 4e-5 * size
    return errors


def main() -> None:
    errors = compare()
    for name, (error, allowed) in errors.items():
        print(f"{name}: error {error:.4g} A (limit {allowed:.4g} A)")
    failed = [name for name, (error, allowed) in errors.items() if not error <= allowed]
    assert not failed, failed
    print(f"{len(errors)} currents in {len(CASES)} cases")


if __name__ == "__main__":
    main()
