"""Compare faults of `autotrafo.sld`, which comes with Elplek, with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_autotrafo.py

The diagram is in `elplek_0995.zip`, unchanged: a feeder, an autotransformer and a load, with a
current transformer (CT4, CT5) on each side of the autotransformer and the fault on its primary
side. The exports are pages of Elplek 0.995's report window, copied as they were:
`iec_autotrafo_*.txt` are the four faults according to IEC 60909, and `dynamic_autotrafo_*.txt`
are the load flow, "Solved network (with defined output voltages)", the four faults from the
nominal state and two of them from the load flow, at the first instant. They have the three
phases of both current transformers with their angles, the fault current and, for IEC 60909, the
peak and breaking currents. Elplek had no load scenario selected.

The sizes agreed before anything was changed, but the angles of CT5 were 180 degrees off. It has
the secondary side of the autotransformer on its first side. `AutoTrafoRes` takes that current
as flowing into the autotransformer, while in `AutoTrafoeqD` and `AutoTrafoeqY` it flows out.
The port now reverses it as well, with an `AutotransformerCurrentWarning`. In the IEC 60909
faults no current flows there, so for them this is from the source only.

The sizes have five digits, the peak and breaking currents four and the angles one decimal.
The limits are half a unit of the last digit and a remainder chosen after the comparison, 1e-5
of the current and 5e-4 A: 4082.4 A is shown where the port has 4082.48 A, and 3.4996 A, with
4 kA in the other phases, where it has 3.4993 A.
"""

from __future__ import annotations

import sys
import warnings
from cmath import phase
from math import degrees
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_sld_dynamic_ex3 import _at, flow_current  # noqa: E402
from compare_sld_iec60909_ex3 import ARCHIVE, _rounding, read_report  # noqa: E402

from elplek import (  # noqa: E402
    AutotransformerCurrentWarning,
    solve_sld_dynamic_fault,
    solve_sld_load_flow,
)
from elplek.sld import SldDiagram, parse_sld  # noqa: E402
from elplek.sld_iec60909 import solve_sld_iec_fault  # noqa: E402

IEC_EXPORTS = {
    "three_phase": "iec_autotrafo_three_phase.txt",
    "line_to_line_ab": "iec_autotrafo_line_to_line.txt",
    "single_line_to_ground": "iec_autotrafo_line_to_earth.txt",
    "double_line_to_ground_ab": "iec_autotrafo_line_to_line_to_earth.txt",
}
# export: fault, from the load flow
DYNAMIC_EXPORTS = {
    "three_phase": ("three_phase", False),
    "line_to_line": ("line_to_line_ab", False),
    "line_to_earth": ("single_line_to_ground", False),
    "line_to_line_to_earth": ("double_line_to_ground_ab", False),
    "load_flow_three_phase": ("three_phase", True),
    "load_flow_line_to_line_to_earth": ("double_line_to_ground_ab", True),
}
FLOW_EXPORTS = ("load_flow", "output_voltages")


def diagram() -> SldDiagram:
    with ZipFile(ARCHIVE) as archive:
        return parse_sld(archive.read("ELPLEK/autotrafo.sld").decode("latin-1"))


def read_dynamic(name: str) -> dict[str, list[tuple[float, float]]]:
    return read_report(f"dynamic_autotrafo_{name}.txt")[0]


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every size in A and, with "angle", of every angle in degrees."""
    example = diagram()
    errors: dict[str, tuple[float, float]] = {}

    def add(name: str, own, shown) -> None:
        for letter, (value, turn), (size, angle) in zip("abc", own, shown, strict=True):
            remainder = 1e-5 * size + 5e-4
            key = f"{name} {letter}"
            errors[key] = abs(value - size), _rounding(size, 5) + remainder
            if size:
                turned = (turn - angle + 180) % 360 - 180
                errors[f"{key}, angle"] = abs(turned), 0.05 + degrees(remainder / size)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", AutotransformerCurrentWarning)
        for fault_type, name in IEC_EXPORTS.items():
            result = solve_sld_iec_fault(example, fault_type)
            currents, single = read_report(name)
            solution = result.solution
            for key, value in (("Ip", solution.peak_current), ("Ib", solution.breaking_current)):
                errors[f"{fault_type}, {key}"] = abs(value - single[key]), _rounding(single[key], 4)
            for label, shown in currents.items():
                own = solution.fault.phase_currents if label == "fault" else result[label][0]
                polar = [(abs(value), degrees(phase(value))) for value in own]
                add(f"{fault_type}, {label}", polar, shown)

        flows = {name: solve_sld_load_flow(example, calculation=name) for name in FLOW_EXPORTS}
        for name, flow in flows.items():
            for label, shown in read_dynamic(name).items():
                add(f"{name}, {label}", flow_current(example, flow, label), shown)
        for name, (fault_type, from_flow) in DYNAMIC_EXPORTS.items():
            flow = flows["load_flow"] if from_flow else None
            dynamic = solve_sld_dynamic_fault(example, fault_type, load_flow=flow)
            for label, shown in read_dynamic(name).items():
                own = dynamic.fault_currents if label == "fault" else dynamic.currents(label)
                add(f"dynamic {name}, {label}", _at(dynamic.times, own, 0.0), shown)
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
