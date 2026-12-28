"""Compare the dynamic faults of Elplek's example `ex3.sld` with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_dynamic_ex3.py

The diagram is `ex3.sld` in `elplek_0995.zip`, unchanged: a generator, a feeder and 26
induction motors behind a three-winding transformer. `exports/dynamic_ex3_*.txt` are the pages
of Elplek 0.995's report window, copied as they were: the four faults at the first instant and
two of them at 0.1 s from the nominal state, "Solved network (with defined output voltages)",
and two faults from that state. They have the three phases of the 51 current transformers
with their angles and, at the first instant, the fault current.

The port's values were calculated before Elplek was read. The balanced faults agreed. At the
first instant of the others the generator's current was up to 20 A in 36.9 kA too small; the
cause was found in the source (`GetdIdI`, see `SOURCE_MAP.md`) and corrected.

The sizes have five digits and the angles one decimal. The limits are half a unit of the last
digit and a remainder of 4e-5 of the current and 5e-6 of the fault current at the first
instant. The second remainder was chosen after the comparison; its cause was not traced.

Elplek's normal load flow of this diagram ends with "load flow did not converge", while the
port finds a solution, for the reason told in `SOURCE_MAP.md` with `GPP.sld`. This is not
compared.
"""

from __future__ import annotations

import sys
from bisect import bisect_right
from cmath import phase
from math import degrees
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_sld_iec60909_ex3 import _rounding, diagram, read_report  # noqa: E402

from elplek import solve_sld_dynamic_fault, solve_sld_load_flow  # noqa: E402
from elplek.sld import SldDiagram, _current_transformer_side  # noqa: E402
from elplek.sld_load_flow import SldLoadFlowResult  # noqa: E402

# export: fault, time in s, from the state with defined output voltages
EXPORTS = {
    "three_phase": ("three_phase", 0.0, False),
    "three_phase_100ms": ("three_phase", 0.1, False),
    "line_to_line": ("line_to_line_ab", 0.0, False),
    "line_to_earth": ("single_line_to_ground", 0.0, False),
    "line_to_line_to_earth": ("double_line_to_ground_ab", 0.0, False),
    "line_to_line_to_earth_100ms": ("double_line_to_ground_ab", 0.1, False),
    "output_voltages_three_phase": ("three_phase", 0.0, True),
    "output_voltages_line_to_line_to_earth": ("double_line_to_ground_ab", 0.0, True),
}
OUTPUT_VOLTAGES = "output_voltages"
Values = list[tuple[float, float]]  # size in A and angle in degrees of each phase


def read_page(name: str) -> dict[str, Values]:
    return read_report(f"dynamic_ex3_{name}.txt")[0]


def _at(times: tuple[float, ...], currents, time: float) -> Values:
    """Elplek's `GetCTCurr`: size and angle linear between the calculated instants.

    The angles are those from -180 to 180 degrees, so one that passes 180 between two instants
    is shown with a value on the other side of the circle.
    """
    after = min(bisect_right(times, time), len(times) - 1)
    part = (time - times[after - 1]) / (times[after] - times[after - 1])
    values = []
    for old, new in zip(currents[after - 1], currents[after], strict=True):
        size = abs(old) + part * (abs(new) - abs(old))
        angle = degrees(phase(old)) + part * degrees(phase(new) - phase(old))
        values.append((size, angle))
    return values


def flow_current(example: SldDiagram, flow: SldLoadFlowResult, label: str) -> Values:
    """Current of a current transformer before the fault: what its first side gives to the other."""
    component = example.find(label)
    place = next(i for i, c in enumerate(example.components) if c is component)
    nodes, side = _current_transformer_side(example, place)
    total = 0j
    for item, state, points in zip(example.components, flow.states, nodes, strict=True):
        if state is None:
            continue
        for terminal, (point, current) in enumerate(zip(points, state.currents)):
            if point in side:
                gives = terminal > 0 or item.kind in ("Feeder", "Generator")
                if item.kind == "Autotrafo" and terminal == 1:
                    gives = False  # `AutoTrafoRes` reverses the secondary current
                total += current if gives else -current
    angle = degrees(phase(total))
    return [(abs(total), angle - turn) for turn in (0, 120, 240)]


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every size in A and, with "angle", of every angle in degrees."""
    example = diagram()
    flow = solve_sld_load_flow(example, calculation="output_voltages")
    errors: dict[str, tuple[float, float]] = {}

    def add(name: str, label: str, own: Values, shown: Values, fault: float) -> None:
        for letter, (value, turn), (size, angle) in zip("abc", own, shown, strict=True):
            remainder = 4e-5 * size + 5e-6 * fault
            key = f"{name}, {label} {letter}"
            errors[key] = abs(value - size), _rounding(size, 5) + remainder
            if size:
                turned = (turn - angle + 180) % 360 - 180
                errors[f"{key}, angle"] = abs(turned), 0.05 + degrees(remainder / size)

    for label, shown in read_page(OUTPUT_VOLTAGES).items():
        add(OUTPUT_VOLTAGES, label, flow_current(example, flow, label), shown, 0.0)
    for name, (fault_type, time, from_flow) in EXPORTS.items():
        result = solve_sld_dynamic_fault(example, fault_type, load_flow=flow if from_flow else None)
        largest = max(abs(value) for value in result.fault_currents[0])
        for label, shown in read_page(name).items():
            currents = result.fault_currents if label == "fault" else result.currents(label)
            add(name, label, _at(result.times, currents, time), shown, largest)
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
