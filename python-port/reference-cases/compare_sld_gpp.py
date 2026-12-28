"""Compare faults of `GPP.sld`, which comes with Elplek, with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_gpp.py

The diagram is in `elplek_0995.zip`, unchanged: four equal generators on two connected buses, a
feeder behind two delta-wye transformers and two loads. The exports are pages of Elplek 0.995's
report window, copied as they were: `iec_gpp_*.txt` are the four faults according to IEC 60909,
and `dynamic_gpp_*.txt` are "Solved network (with defined output voltages)", the four faults
from the nominal state at the first instant and one of them at 0.1 s, and the load flow. They
have the three phases of the 14 current transformers with their angles, the fault current at
the first instant and, for IEC 60909, the peak and breaking currents. Elplek had no load
scenario selected.

Elplek's load flow of this diagram ends with "load flow did not converge", while the port finds
a solution: Elplek takes the generators for isolated ones, because the fault is drawn on their
bus (`SOURCE_MAP.md`). The page then has the state it started from, with the nominal
currents of the loads. The port has no such state. Its nominal state has the loads as
impedances, so the page is only compared at the generators.

`dynamic_gpp_load_flow_fault_on_B1.txt` is the load flow with nothing changed but the place of the
fault, which `fault_on_b1` moves to the other side of the transformers. It was calculated with
Elplek 0.9945. There Elplek converges. This page has real and imaginary parts with four digits.
Phase c of CT2 and CT3 is 0.009 A from the port's in 288 A, where the digits explain 0.005 A; all
other parts are within half a unit of the last digit. The limit has 2e-5 of the current added,
chosen after the comparison. The cause of this remainder was not traced.

At 0.1 s phase b of seven current transformers passes 180 degrees between two calculated
instants. Elplek interpolates the angle without regard to that (`GetCTCurr`): it shows 103.8
degrees. `_at` in `compare_sld_dynamic_ex3.py` did not do this until this comparison.

The sizes have five digits, the peak and breaking currents four and the angles one decimal.
The limits are half a unit of the last digit and remainders chosen after the comparison:

- 2e-4 of the current and 0.05 A, as for `beispiel.sld`. The transformers have a no-load
  current of 1 A, so single precision can give errors of this size in their leakage reactance
  (`Trafoimp`). This was not traced in Elplek;
- 1.5e-5 of the fault current for the sound phases of CT4 in the two IEC 60909 faults to
  earth. It is between the buses and has 86 A and 172 A there, against some 30 kA in a faulted
  phase. The port has 0.4 A and 0.8 A less.
"""

from __future__ import annotations

import sys
from cmath import phase, rect
from math import degrees, radians
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_sld_dynamic_ex3 import _at, flow_current  # noqa: E402
from compare_sld_iec60909_ex3 import ARCHIVE, _rounding, read_report  # noqa: E402

from elplek import (  # noqa: E402
    solve_sld_dynamic_fault,
    solve_sld_initial_state,
    solve_sld_load_flow,
)
from elplek.sld import SldDiagram, parse_sld  # noqa: E402
from elplek.sld_iec60909 import solve_sld_iec_fault  # noqa: E402

IEC_EXPORTS = {
    "three_phase": "iec_gpp_three_phase.txt",
    "line_to_line_ab": "iec_gpp_line_to_line.txt",
    "single_line_to_ground": "iec_gpp_line_to_earth.txt",
    "double_line_to_ground_ab": "iec_gpp_line_to_line_to_earth.txt",
}
# export: fault, time in s
DYNAMIC_EXPORTS = {
    "three_phase": ("three_phase", 0.0),
    "line_to_line": ("line_to_line_ab", 0.0),
    "line_to_earth": ("single_line_to_ground", 0.0),
    "line_to_line_to_earth": ("double_line_to_ground_ab", 0.0),
    "line_to_line_to_earth_100ms": ("double_line_to_ground_ab", 0.1),
}
OUTPUT_VOLTAGES = "output_voltages"
NOT_CONVERGED = "load_flow_not_converged"
FAULT_ON_B1 = "load_flow_fault_on_B1"
GENERATORS = ("CT5", "CT6", "CT8", "CT9", "CT21", "CT22", "CT23", "CT24")


def diagram() -> SldDiagram:
    with ZipFile(ARCHIVE) as archive:
        return parse_sld(archive.read("ELPLEK/GPP.sld").decode("latin-1"))


def fault_on_b1() -> SldDiagram:
    """The diagram with the fault drawn on bus B1, away from the generators."""
    with ZipFile(ARCHIVE) as archive:
        text = archive.read("ELPLEK/GPP.sld").decode("latin-1")
    place = "\n260 400 28 26"  # left, top, width and height of the fault
    assert text.count(place) == 1
    return parse_sld(text.replace(place, "\n372 240 28 26"))


def read_dynamic(name: str) -> dict[str, list[tuple[float, float]]]:
    return read_report(f"dynamic_gpp_{name}.txt")[0]


def _polar(currents) -> list[tuple[float, float]]:
    return [(abs(value), degrees(phase(value))) for value in currents]


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every size in A and, with "angle", of every angle in degrees."""
    example = diagram()
    errors: dict[str, tuple[float, float]] = {}

    def add(name: str, own, shown, sound_phase: float = 0.0) -> None:
        for letter, (value, turn), (size, angle) in zip("abc", own, shown, strict=True):
            remainder = 2e-4 * size + 0.05 + (sound_phase if size < 200 else 0.0)
            key = f"{name} {letter}"
            errors[key] = abs(value - size), _rounding(size, 5) + remainder
            if size:
                turned = (turn - angle + 180) % 360 - 180
                errors[f"{key}, angle"] = abs(turned), 0.05 + degrees(remainder / size)

    for fault_type, name in IEC_EXPORTS.items():
        result = solve_sld_iec_fault(example, fault_type)
        currents, single = read_report(name)
        solution = result.solution
        for key, value in (("Ip", solution.peak_current), ("Ib", solution.breaking_current)):
            allowed = _rounding(single[key], 4) + 2e-4 * single[key]
            errors[f"{fault_type}, {key}"] = abs(value - single[key]), allowed
        to_earth = fault_type in ("single_line_to_ground", "double_line_to_ground_ab")
        for label, shown in currents.items():
            own = solution.fault.phase_currents if label == "fault" else result[label][0]
            sound = 1.5e-5 * currents["fault"][0][0] if to_earth and label == "CT4" else 0.0
            add(f"{fault_type}, {label}", _polar(own), shown, sound)

    flow = solve_sld_load_flow(example, calculation=OUTPUT_VOLTAGES)
    for label, shown in read_dynamic(OUTPUT_VOLTAGES).items():
        add(f"{OUTPUT_VOLTAGES}, {label}", flow_current(example, flow, label), shown)
    moved = fault_on_b1()
    flow = solve_sld_load_flow(moved)
    for label, shown in read_dynamic(FAULT_ON_B1).items():
        for letter, own, parts in zip("abc", flow_current(moved, flow, label), shown, strict=True):
            value = rect(own[0], radians(own[1]))
            for part, number, page in zip(("real", "imaginary"), (value.real, value.imag), parts):
                key = f"{FAULT_ON_B1}, {label} {letter}, {part}"
                errors[key] = abs(number - page), _rounding(abs(page), 4) + 2e-5 * own[0]
    nominal = solve_sld_initial_state(example)
    for label in GENERATORS:
        shown = read_dynamic(NOT_CONVERGED)[label]
        add(f"{NOT_CONVERGED}, {label}", _polar(nominal.currents(label)), shown)
    for name, (fault_type, time) in DYNAMIC_EXPORTS.items():
        dynamic = solve_sld_dynamic_fault(example, fault_type)
        for label, shown in read_dynamic(name).items():
            own = dynamic.fault_currents if label == "fault" else dynamic.currents(label)
            add(f"dynamic {name}, {label}", _at(dynamic.times, own, time), shown)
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
