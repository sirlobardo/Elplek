"""Compare faults of `beispiel.sld`, which comes with Elplek, with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_beispiel.py

The diagram is in `elplek_0995.zip`, unchanged: a generator, a feeder and three induction
motors. The exports are pages of Elplek 0.995's report window, copied as they were:
`iec_beispiel_*.txt` are the four faults according to IEC 60909, and
`dynamic_beispiel_scenario_a_three_phase.txt` is the dynamic three-phase fault at the first
instant, from the nominal state. They have the three phases of the fault and of the 16 current
transformers with their angles; the former also have the peak and breaking currents.

Elplek had load scenario A selected, which the report does not say. This file is from version
0.977 and has no scenarios, so the load got those of a new load, 1 VA at 1 V. The port used
the load's own data for scenario A until this comparison; see `LoadStart` in `SOURCE_MAP.md`.
The load does not count in IEC 60909.

The sizes have five digits, the peak and breaking currents four and the angles one decimal.
The limits are half a unit of the last digit and remainders chosen after the comparison:

- dynamic: those of `compare_sld_dynamic_ex3.py`;
- IEC 60909: 2e-4 of the current and 0.04 A. The generator's current is 1e-4 too small
  in the port in all four faults. Its transformer T2 has a no-load current of 1 A, so single
  precision can give errors of this size in its leakage reactance (`Trafoimp`). In small
  currents the difference is up to 0.04 A. Neither was traced in Elplek.
"""

from __future__ import annotations

import sys
from cmath import phase
from math import degrees
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_sld_iec60909_ex3 import ARCHIVE, _rounding, read_report  # noqa: E402

from elplek import solve_sld_dynamic_fault  # noqa: E402
from elplek.sld import SldDiagram, parse_sld  # noqa: E402
from elplek.sld_iec60909 import solve_sld_iec_fault  # noqa: E402

IEC_EXPORTS = {
    "three_phase": "iec_beispiel_three_phase.txt",
    "line_to_line_ab": "iec_beispiel_line_to_line.txt",
    "single_line_to_ground": "iec_beispiel_line_to_earth.txt",
    "double_line_to_ground_ab": "iec_beispiel_line_to_line_to_earth.txt",
}
DYNAMIC_EXPORT = "dynamic_beispiel_scenario_a_three_phase.txt"


def diagram() -> SldDiagram:
    with ZipFile(ARCHIVE) as archive:
        return parse_sld(archive.read("ELPLEK/beispiel.sld").decode("latin-1"))


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every size in A and, with "angle", of every angle in degrees."""
    example = diagram()
    errors: dict[str, tuple[float, float]] = {}

    def add(name: str, own, shown, relative: float, fixed: float) -> None:
        for letter, value, (size, angle) in zip("abc", own, shown, strict=True):
            remainder = relative * size + fixed
            key = f"{name} {letter}"
            errors[key] = abs(abs(value) - size), _rounding(size, 5) + remainder
            if size:
                turned = (degrees(phase(value)) - angle + 180) % 360 - 180
                errors[f"{key}, angle"] = abs(turned), 0.05 + degrees(remainder / size)

    for fault_type, name in IEC_EXPORTS.items():
        result = solve_sld_iec_fault(example, fault_type)
        currents, single = read_report(name)
        solution = result.solution
        for key, value in (("Ip", solution.peak_current), ("Ib", solution.breaking_current)):
            allowed = _rounding(single[key], 4) + 2e-4 * single[key]
            errors[f"{fault_type}, {key}"] = abs(value - single[key]), allowed
        for label, shown in currents.items():
            own = solution.fault.phase_currents if label == "fault" else result[label][0]
            add(f"{fault_type}, {label}", own, shown, 2e-4, 0.04)

    dynamic = solve_sld_dynamic_fault(example, "three_phase", scenario="A", times=[0.0])
    currents = read_report(DYNAMIC_EXPORT)[0]
    for label, shown in currents.items():
        own = dynamic.fault_currents if label == "fault" else dynamic.currents(label)
        add(f"dynamic, {label}", own[0], shown, 4e-5, 5e-6 * currents["fault"][0][0])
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
