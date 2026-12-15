"""Compare IEC 60909 faults on a diagram with terminating stars with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_iec_terminating_star.py

`sld/iec_terminating_star.sld` is the network of `compare_sld_terminating_star.py`, written
to a file: one star behind the impedance Z1, with a grounding impedance at its neutral, and
one behind Z2 at the delta side of the Y-D transformer T34, without earthing. The current
transformer CT36 is between Z1 and the first star. Elplek opened the file and calculated
the four IEC 60909 faults; the readings are from its report.

``Starmat`` and ``Starzero`` give a star no current in these faults, so CT36 shows nothing
and the fault is that of the network without the stars. In the zero sequence the star
without earthing leaves its neutral without an equation; Elplek still gave the same values.

The report writes currents below 0.1 A as 0 (``smalcur`` in ``OutputCurrents``). Otherwise
the limit is that of `compare_iec60909_fault.py`: half a unit of the last digit written and
0.012 % for Elplek's single-precision transformers; it is 0.1 degrees for angles.
"""

from __future__ import annotations

import warnings
from cmath import phase
from math import degrees
from pathlib import Path

from elplek.sld import read_sld
from elplek.sld_iec60909 import TerminatingStarWarning, solve_sld_iec_fault

HERE = Path(__file__).resolve().parent
DIAGRAM = HERE / "sld" / "iec_terminating_star.sld"
SMALL = 0.1  # A, written as 0
SINGLE_PRECISION = 1.2e-4  # of the current

Reading = tuple[str, float]  # size as written, angle
# fault type: phase currents at the fault, zero sequence current or None, then by label the
# phase currents of the current transformers
READINGS: dict[str, tuple[tuple[Reading, ...], Reading | None, dict[str, tuple[Reading, ...]]]]
READINGS = {
    "three_phase": (
        (("4403.3", -81.0), ("4403.3", 159.0), ("4403.3", 39.0)),
        None,
        {"CT37": (("773", -83.0), ("773", 157.0), ("773", 37.0)),
         "CT36": (("0", 0.0),) * 3},
    ),
    "line_to_line_ab": (
        (("3663.1", -50.8), ("3663.1", 129.2), ("0", 0.0)),
        ("0", 0.0),
        {"CT37": (("643.05", -52.8), ("643.02", 127.2), ("0", 0.0)),
         "CT36": (("0", 0.0),) * 3},
    ),
    "single_line_to_ground": (
        (("3904", -78.5), ("0", 0.0), ("0", 0.0)),
        ("1301.3", -78.5),
        {"CT37": (("912.15", -78.2), ("229.03", -71.4), ("229.01", -71.4)),
         "CT36": (("0", 0.0),) * 3},
    ),
    "double_line_to_ground_ab": (
        (("4271.5", -76.9), ("4038.7", 156.9), ("0", 0.0)),
        ("1254.9", -136.8),
        {"CT37": (("905.74", -89.7), ("793.93", 170.5), ("220.81", -129.7)),
         "CT36": (("0", 0.0),) * 3},
    ),
}  # fmt: skip


def _errors(name: str, value: complex, reading: Reading) -> dict[str, tuple[float, float]]:
    written, angle = reading
    if float(written) == 0:
        return {name: (abs(value), SMALL)}
    decimals = len(written.partition(".")[2])
    limit = 0.5 * 10.0**-decimals + SINGLE_PRECISION * float(written)
    errors = {name: (abs(abs(value) - float(written)), limit)}
    difference = (degrees(phase(value)) - angle + 180) % 360 - 180
    errors[f"{name}, angle"] = (abs(difference), 0.1)
    return errors


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every value."""
    diagram = read_sld(DIAGRAM)
    errors = {}
    for fault_type, (at_fault, zero, transformers) in READINGS.items():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", TerminatingStarWarning)
            result = solve_sld_iec_fault(diagram, fault_type)
        fault = result.solution.fault
        for letter, value, reading in zip("abc", fault.phase_currents, at_fault, strict=True):
            errors.update(_errors(f"{fault_type}, fault {letter}", value, reading))
        if zero is not None:
            errors.update(_errors(f"{fault_type}, fault I0", fault.zero_current, zero))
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
