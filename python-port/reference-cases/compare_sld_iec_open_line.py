"""Compare IEC 60909 faults on a diagram with an open line with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_iec_open_line.py

`sld/iec_open_line.sld` is the case "one line in a loop" of `compare_sld_open_line.py`
written to a file: the component "Open line fault" is in the place of CT37, and CT38 has
on its first side only the open line. Elplek opened the file and calculated the four
IEC 60909 faults; the readings are from its report.

Outside the open line fault ``OpenLineMat`` gives both ends one voltage, so the line is
closed, and ``OpenLineres`` saves its current, which CT38 shows. The port calculated the
values before Elplek was read.

The report writes currents below 0.1 A as 0 (``smalcur`` in ``OutputCurrents``). Otherwise
the limit is that of `compare_iec60909_fault.py`: half a unit of the last digit written and
0.012 % for Elplek's single-precision transformers; it is 0.1 degrees for angles.
"""

from __future__ import annotations

from cmath import phase
from math import degrees
from pathlib import Path

from elplek.sld import read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault

HERE = Path(__file__).resolve().parent
DIAGRAM = HERE / "sld" / "iec_open_line.sld"
SMALL = 0.1  # A, written as 0
SINGLE_PRECISION = 1.2e-4  # of the current

Reading = tuple[str, float]  # size as written, angle
# fault type: phase currents at the fault, zero sequence current or None, peak and breaking
# current, then by label the phase currents of the current transformers
READINGS: dict[
    str,
    tuple[tuple[Reading, ...], Reading | None, tuple[str, str], dict[str, tuple[Reading, ...]]],
]
READINGS = {
    "three_phase": (
        (("4923", -80.3), ("4923", 159.7), ("4923", 39.7)), None, ("1.184E4", "4842"),
        {"CT36": (("913.46", 97.4), ("913.46", -22.6), ("913.46", -142.6)),
         "CT38": (("665.27", 102.2), ("665.27", -17.8), ("665.27", -137.8))},
    ),
    "line_to_line_ab": (
        (("4108.4", -50.2), ("4108.4", 129.8), ("0", 0.0)), ("0", 0.0), ("9879", "4108"),
        {"CT36": (("764.37", 127.6), ("763.92", -52.6), ("2.174", 25.6)),
         "CT38": (("566.11", 132.2), ("559.56", -48.7), ("11.011", 5.2))},
    ),
    "single_line_to_ground": (
        (("4181.7", -78.0), ("0", 0.0), ("0", 0.0)), ("1393.9", -78.0), ("1.006E4", "4182"),
        {"CT36": (("406.26", 92.8), ("377.3", -73.0), ("378.03", -72.7)),
         "CT38": (("381.9", 103.9), ("187.67", -77.5), ("194.34", -74.8))},
    ),
    "double_line_to_ground_ab": (
        (("4691.6", -74.5), ("4462.6", 155.5), ("0", 0.0)), ("1290.7", -136.5),
        ("1.128E4", "4692"),
        {"CT36": (("727.25", 126.3), ("815.48", -51.4), ("347.68", -131.1)),
         "CT38": (("581.15", 123.6), ("563.61", -39.6), ("168.48", -132.1))},
    ),
}  # fmt: skip


def _limit(written: str) -> float:
    """Half a unit of the last digit written, also in the form 1.184E4, and the precision."""
    digits, _, exponent = written.upper().partition("E")
    decimals = len(digits.partition(".")[2]) - int(exponent or 0)
    return 0.5 * 10.0**-decimals + SINGLE_PRECISION * float(written)


def _errors(name: str, value: complex, reading: Reading) -> dict[str, tuple[float, float]]:
    written, angle = reading
    if float(written) == 0:
        return {name: (abs(value), SMALL)}
    errors = {name: (abs(abs(value) - float(written)), _limit(written))}
    difference = (degrees(phase(value)) - angle + 180) % 360 - 180
    errors[f"{name}, angle"] = (abs(difference), 0.1)
    return errors


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every value."""
    diagram = read_sld(DIAGRAM)
    errors = {}
    for fault_type, (at_fault, zero, (peak, breaking), transformers) in READINGS.items():
        result = solve_sld_iec_fault(diagram, fault_type)
        solution = result.solution
        fault = solution.fault
        for letter, value, reading in zip("abc", fault.phase_currents, at_fault, strict=True):
            errors.update(_errors(f"{fault_type}, fault {letter}", value, reading))
        if zero is not None:
            errors.update(_errors(f"{fault_type}, fault I0", fault.zero_current, zero))
        for name, value, written in (
            ("peak", solution.peak_current, peak),
            ("breaking", solution.breaking_current, breaking),
        ):
            errors[f"{fault_type}, {name} current"] = abs(value - float(written)), _limit(written)
        for label, readings in transformers.items():
            currents = result[label][0]
            for letter, value, reading in zip("abc", currents, readings, strict=True):
                errors.update(_errors(f"{fault_type}, {label} {letter}", value, reading))
    return errors


def main() -> None:
    errors = compare()
    for name, (error, allowed) in errors.items():
        unit = "degrees" if name.endswith("angle") else "A"
        print(f"{name}: error {error:.4g} {unit} (limit {allowed:.4g} {unit})")
    failed = [name for name, (error, allowed) in errors.items() if not error <= allowed]
    assert not failed, failed
    angles = sum(name.endswith("angle") for name in errors)
    print(f"{len(errors) - angles} currents and {angles} angles in {len(READINGS)} faults")


if __name__ == "__main__":
    main()
