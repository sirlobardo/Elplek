"""Compare the open line fault from a load flow with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_open_line_load_flow.py

`sld/open_line_load_flow.sld` is the case "one line in a loop" of `compare_sld_open_line.py`
written to a file. Elplek opened it with the load scenario "none", ran the load flow, in
which the open line is closed (``OpenLineMat``), and then, with "use old initial state",
the buttons for one and for two open lines. The readings are the current transformers of
its report.

From the load flow the feeder has its internal voltage, the loads their impedances V/I and
the transformer its tap (``ConstrMatr`` with ``IsInitState``). From the nominal state
CT36 would carry 53.078 A in phase a with one open line, where Elplek shows 54.172 A.

CT38 has only the synchronous motor Ms3 on its first side and shows the motor's current,
which is taken from the motor's own result in the load flow. The limits are those of
`compare_sld_open_line.py`.
"""
from __future__ import annotations

import sys
from cmath import phase
from dataclasses import replace
from math import degrees
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from compare_sld_dynamic_ex3 import flow_current  # noqa: E402
from compare_sld_open_line import _limit  # noqa: E402
from elplek.sld import SldDiagram, read_sld  # noqa: E402
from elplek.sld_load_flow import solve_sld_load_flow  # noqa: E402
from elplek.sld_open_line import solve_sld_open_line_fault  # noqa: E402

SMALLEST = 0.003  # A
Reading = tuple[float, float]  # size and angle

# calculation: by label, phases a, b and c
READINGS: dict[str, dict[str, tuple[Reading, Reading, Reading]]] = {
    "load flow": {
        "CT36": ((54.813, -168.3), (54.813, 71.7), (54.813, -48.3)),
        "CT38": ((94.709, -21.5), (94.709, -141.5), (94.709, 98.5)),
    },
    "one open line": {
        "CT36": ((54.172, -174.4), (60.354, 73.7), (91.555, -69.2)),
        "CT38": ((94.714, -21.5), (94.705, -141.5), (94.71, 98.5)),
    },
    "two open lines": {
        "CT36": ((60.013, -172.1), (93.119, 51.5), (91.438, -70.4)),
        "CT38": ((94.71, -21.5), (94.707, -141.5), (94.715, 98.5)),
    },
}  # fmt: skip


def diagram() -> SldDiagram:
    """The file; Elplek draws no label at the open line, the port names it OL."""
    drawing = read_sld(HERE / "sld" / "open_line_load_flow.sld")
    return replace(drawing, components=tuple(
        replace(c, label="OL") if c.kind == "Open line fault" else c
        for c in drawing.components
    ))  # fmt: skip


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every size in A and, with "angle", of every angle in degrees."""
    drawing = diagram()
    flow = solve_sld_load_flow(drawing)
    errors = {}
    for name, readings in READINGS.items():
        if name == "load flow":
            motor = flow["Ms3"].currents[0]
            values = {
                "CT36": flow_current(drawing, flow, "CT36"),
                "CT38": [(abs(motor), degrees(phase(motor)) - turn) for turn in (0, 120, 240)],
            }
        else:
            state = solve_sld_open_line_fault(
                drawing, 1 if name == "one open line" else 2, load_flow=flow
            )
            values = {
                label: [(abs(v), degrees(phase(v))) for v in state.currents(label)]
                for label in readings
            }
        for label, shown in readings.items():
            for letter, (size, angle), (own, own_angle) in zip(
                "abc", shown, values[label], strict=True
            ):
                key = f"{name}, {label} {letter}"
                errors[key] = abs(own - size), _limit(size, SMALLEST)
                difference = (own_angle - angle + 180) % 360 - 180
                errors[f"{key}, angle"] = abs(difference), 0.1
    return errors


def main() -> None:
    errors = compare()
    for name, (error, allowed) in errors.items():
        unit = "degrees" if name.endswith("angle") else "A"
        print(f"{name}: error {error:.4g} {unit} (limit {allowed:.4g} {unit})")
    failed = [name for name, (error, allowed) in errors.items() if not error <= allowed]
    assert not failed, failed
    angles = sum(name.endswith("angle") for name in errors)
    print(f"{len(errors) - angles} currents and {angles} angles in {len(READINGS)} calculations")


if __name__ == "__main__":
    main()
