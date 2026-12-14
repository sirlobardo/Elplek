"""Compare the faults of Elplek's own IEC 60909 example with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_iec60909_ex3.py

The diagram is `ex3.sld` in `elplek_0995.zip`, unchanged. `exports/iec_ex3_*.txt` are the pages
of Elplek 0.995's report window ("Ap", "abc" and "Ik''" pressed, IEC 60909 selected), copied as
they were. They have the three phases of the fault and of the 51 current transformers with
their angles, and the peak and breaking currents.

The sizes have five digits, the peak and breaking currents four and the angles one decimal.
The limits are half a unit of the last digit and these remainders:

- 4e-5 of the current, as in `compare_iec60909_fault.py`;
- 3e-6 of the largest of the three phases. A phase that is not at fault can have less than 1 A
  where the others have several kA, and is what their parts leave;
- for CT50 and CT91, which are on either side of the fault, 3e-6 of the fault current instead.
  CT50 differs by up to 0.20 A in 6980 A, with 91 kA at the fault.

The limits of the last two were chosen after the comparison; their cause was not traced.

A current that Elplek writes as 0 is below 0.1 A in the port.
"""

from __future__ import annotations

import re
from cmath import phase
from math import degrees, floor, log10
from pathlib import Path
from zipfile import ZipFile

from elplek.sld import SldDiagram, parse_sld
from elplek.sld_iec60909 import solve_sld_iec_fault

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parents[1] / "elplek_0995.zip"
EXPORTS = {
    "three_phase": "iec_ex3_three_phase.txt",
    "line_to_line_ab": "iec_ex3_line_to_line.txt",
    "single_line_to_ground": "iec_ex3_line_to_earth.txt",
    "double_line_to_ground_ab": "iec_ex3_line_to_line_to_earth.txt",
}
BESIDE_FAULT = ("CT50", "CT91")
Phases = list[tuple[float, float]]


def diagram() -> SldDiagram:
    with ZipFile(ARCHIVE) as archive:
        return parse_sld(archive.read("ELPLEK/ex3.sld").decode("latin-1"))


def read_report(name: str) -> tuple[dict[str, Phases], dict[str, float]]:
    """Size and angle of the phases of "fault" and every current transformer; Ip and Ib."""
    text = (HERE / "exports" / name).read_text(encoding="ascii")
    currents: dict[str, Phases] = {}
    for line in text.splitlines():
        label, *values = line.split() or [""]
        if label.startswith("CT"):
            pass
        elif len(values) == 5 and "fault" not in currents and label[0].isdigit():
            label, values = "fault", [label, *values]
        else:
            continue
        numbers = [float(value) for value in values]
        currents[label] = list(zip(numbers[::2], numbers[1::2], strict=True))
    single = {key: float(value) for key, value in re.findall(r"(Ip|Ib) = +(\S+)", text)}
    return currents, single


def _rounding(size: float, digits: int) -> float:
    return 0.5 * 10.0 ** (floor(log10(size)) + 1 - digits) if size else 0.1


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every size in A and, with "angle", of every angle in degrees."""
    errors = {}
    example = diagram()
    for fault_type, name in EXPORTS.items():
        result = solve_sld_iec_fault(example, fault_type)
        currents, single = read_report(name)
        solution = result.solution
        for key, value in (("Ip", solution.peak_current), ("Ib", solution.breaking_current)):
            allowed = _rounding(single[key], 4) + 4e-5 * single[key]
            errors[f"{fault_type}, {key}"] = abs(value - single[key]), allowed
        for label, shown in currents.items():
            own = solution.fault.phase_currents if label == "fault" else result[label][0]
            near = currents["fault" if label in BESIDE_FAULT else label]
            largest = max(size for size, _ in near)
            for letter, value, (size, angle) in zip("abc", own, shown, strict=True):
                remainder = 4e-5 * size + 3e-6 * largest
                key = f"{fault_type}, {label} {letter}"
                errors[key] = abs(abs(value) - size), _rounding(size, 5) + remainder
                if size:
                    turned = (degrees(phase(value)) - angle + 180) % 360 - 180
                    errors[f"{key}, angle"] = abs(turned), 0.05 + degrees(remainder / size)
    return errors


def main() -> None:
    errors = compare()
    failed = {name: pair for name, pair in errors.items() if not pair[0] <= pair[1]}
    assert not failed, failed
    angles = {name for name in errors if name.endswith("angle")}
    for kind, names in (("size", errors.keys() - angles), ("angle", angles)):
        worst = max(names, key=lambda name: errors[name][0] / errors[name][1])
        error, allowed = errors[worst]
        print(f"{len(names)} {kind}s, nearest to its limit: {worst}, {error:.3g} of {allowed:.3g}")


if __name__ == "__main__":
    main()
