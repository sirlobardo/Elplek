"""Compare relay times and transformer currents of IEC 60909 faults with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_iec60909_relays.py

The network, the relays and most of their settings are those of `compare_sld_relays.py`
and `compare_sld_combined_relays.py`, where the faults are dynamic. Here Elplek calculated
them in its "IEC 60909" mode. The drawing was not saved. Two cases have one component more
at the left of CT37, so that a line's charging and a transformer flow through it.

Elplek writes times with two decimals and currents with one; the limits are half a unit
of the last one. Beside the relays there is little room: some times were cut off at the
right, and others hidden by the text of the next relay. Those have the range that can be
read, or are left out.
"""
from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare_sld_combined_relays as combined  # noqa: E402
from compare_sld_iec60909_fault import LINE_DATA, YD, _drawn  # noqa: E402
from compare_sld_mutual_fault import EARTH, LINES, LINES_EARTH, THREE_PHASE  # noqa: E402
from compare_sld_relays import DEFINITE, DELTAS, LONG, NORMAL  # noqa: E402
from compare_sld_relays import drawing as simple_drawing  # noqa: E402
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_iec60909 import SldIecFault, solve_sld_iec_fault  # noqa: E402
from elplek.sld_relays import sld_relay_activations  # noqa: E402

HIDDEN = ...
# a time, the range of one that is cut off, no time, or hidden
Reading = float | tuple[float, float] | None
Times = Sequence[Reading | type(HIDDEN)]
FAULTS = (THREE_PHASE, LINES, EARTH, LINES_EARTH)


@dataclass(frozen=True)
class Case:
    """A diagram, with times by fault type and current transformer, and phase a currents.

    The key "fault" of the currents is the short circuit, and "sum" the sum of the three
    phases at CT37.
    """

    diagram: SldDiagram
    times: dict[str, dict[str, Times]]
    currents: dict[str, dict[str, float]] = field(default_factory=dict)

    def solve(self, fault_type: str) -> SldIecFault:
        return solve_sld_iec_fault(self.diagram, fault_type)


def _combined(name: str, **changes: object) -> SldDiagram:
    case = replace(combined.CASES[name], **changes)
    diagram = combined.drawing(case.relays, case.transformers, case.sum_transformers, case.simple)
    return replace(diagram, three_times_negative=case.three_times_negative)


def _directional() -> SldDiagram:
    """Elplek warns that it does not regard the direction, and gives the time."""
    name = "PGQ, groups 5, 6, 7 and 10"
    relays = dict(combined.CASES[name].relays)
    symbol, (phase, *others) = relays["CT38"]
    relays["CT38"] = symbol, (replace(phase, directional=1), *others)
    return _combined(name, relays=relays)


SIMPLE = simple_drawing(
    {"CT37": ((LONG, 350, 0.01),),
     "CT38": ((DEFINITE, 5.7, 0.3), (NORMAL, 0.8, 0.05), (DEFINITE, 2.6, 0.2))},
    {"CT38": DELTAS["CT38"]},
    ("CT37",),
)  # fmt: skip


def _beside_ct37(symbol: str, parameters: dict[str, float]) -> SldDiagram:
    place = next(c for c in SIMPLE.components if c.label == "CT37").points[0]
    added = _drawn(symbol, "added", place, parameters)
    return replace(SIMPLE, components=(*SIMPLE.components, added))


CURRENTS = {
    THREE_PHASE: {"fault": 4920.6, "CT36": 914.7, "CT38": 665.3, "sum": 0.0},
    LINES: {"fault": 4106.2, "CT36": 765.4, "CT38": 566.1, "sum": 0.0},
    EARTH: {"fault": 3244.8, "CT36": 646.3, "CT38": 296.5, "sum": 641.9},
    LINES_EARTH: {"fault": 4342.0, "CT36": 821.1, "CT38": 571.7, "CT37": 771.3, "sum": 505.7},
}
_ = None
CASES = {
    "simple relays": Case(
        SIMPLE,
        {THREE_PHASE: {"CT37": (_,), "CT38": (0.30,)},
         LINES: {"CT37": (_,), "CT38": (0.20,)},
         EARTH: {"CT37": (1.44,), "CT38": (0.34,)},
         LINES_EARTH: {"CT37": (2.70,), "CT38": (0.20,)}},
        CURRENTS,
    ),
    # Elplek adds the charging to the line's ends but not to the network, so that it
    # flows through CT37 and not through CT36
    "charging of a line": Case(
        _beside_ct37("Trline_l", {**LINE_DATA, "S": 0.02}),
        {EARTH: {"CT37": (_,), "CT38": (0.34,)}, LINES_EARTH: {"CT37": (_,), "CT38": (0.20,)}},
        {EARTH: {**CURRENTS[EARTH], "CT37": 282.1, "sum": 344.6},
         LINES_EARTH: {**CURRENTS[LINES_EARTH], "CT37": 766.0, "sum": 271.5}},
    ),
    "transformer": Case(
        _beside_ct37("TrafoYD_l", {**YD, "V1": 24000}),
        {THREE_PHASE: {"CT37": (_,), "CT38": (0.30,)},
         LINES: {"CT37": (_,), "CT38": (0.30,)},
         EARTH: {"CT37": (0.30,), "CT38": (0.20,)},
         LINES_EARTH: {"CT37": (0.33,), "CT38": (0.30,)}},
        {THREE_PHASE: {"fault": 5826.4, "CT36": 1082.7, "CT38": 694.8, "sum": 0.0},
         LINES: {"fault": 4859.1, "CT36": 905.5, "CT38": 588.3, "CT37": 852.7, "sum": 0.0},
         EARTH: {"fault": 4971.9, "CT36": 485.3, "CT38": 400.1, "CT37": 1160.8, "sum": 1740.3},
         LINES_EARTH: {"fault": 5561.5, "CT36": 861.7, "CT38": 604.9, "CT37": 1160.5,
                       "sum": 1619.1}},
    ),
    "PGQ, groups 1, 2, 3, 4 and 8": Case(
        _combined("PGQ, groups 1, 2, 3, 4 and 8"),
        {THREE_PHASE: {"CT37": (1.72, _, _), "CT38": (0.30, _, _)},
         LINES: {"CT37": (2.22, _, 1.90), "CT38": (0.30, _, 3.61)},
         EARTH: {"CT37": (3.07, 0.58, _), "CT38": (0.78, _, (112.7, 112.8))},
         LINES_EARTH: {"CT37": (2.01, 0.90, 4.51), "CT38": (0.30, _, 6.58)}},
    ),
    "PGQ, groups 5, 6, 7 and 10, directional": Case(
        _directional(),
        {THREE_PHASE: {"CT37": (0.65, _, _), "CT38": (0.18, _, _)},
         LINES: {"CT37": (0.81, _, _), "CT38": (0.21, _, 2.75)},
         EARTH: {"CT37": (1.11, 1.28, _), "CT38": (0.45, _, (1169, 1170))},
         LINES_EARTH: {"CT37": (0.74, 1.51, _), "CT38": (0.20, _, 3.63)}},
    ),
    # A module with a factor above its time limit acts at that limit without current
    "PGQ, groups 2, 3, 9, 10 and 11": Case(
        _combined("PGQ, groups 2, 3, 9, 10 and 11"),
        {THREE_PHASE: {"CT37": (1.49, 4.00, 5.00), "CT38": (0.01, _, _)},
         LINES: {"CT37": (2.19, 4.00, 2.59), "CT38": (0.01, _, 3.41)},
         EARTH: {"CT37": (3.37, 0.49, 5.00), "CT38": (0.40, _, 15.21)},
         LINES_EARTH: {"CT37": (1.89, 0.74, 4.37), "CT38": (0.01, _, 4.19)}},
    ),
    "electromechanical": Case(
        _combined("electromechanical, other settings", simple=("CT38",)),
        {THREE_PHASE: {"CT37": (2.78, _, _), "CT38": (0.20, _, _)},
         LINES: {"CT37": (3.25, _, 3.35), "CT38": (0.20, _, 1.38)},
         EARTH: {"CT37": (4.08, 0.32, _), "CT38": (0.53, _, _)},
         LINES_EARTH: {"CT37": (3.03, 0.52, _), "CT38": (0.20, _, 1.71)}},
    ),
    "recloser": Case(
        _combined("recloser"),
        {THREE_PHASE: {"CT37": (0.02, HIDDEN, _, _, _, _), "CT38": (0.03, 1.17, _, _, _, _)},
         LINES: {"CT37": (0.02, HIDDEN, _, _, 38.69, 12.52),
                 "CT38": (0.05, 1.63, _, _, 1.42, 0.17)},
         EARTH: {"CT37": (0.02, HIDDEN, 6.01, 2.23, _, _),
                 "CT38": (0.11, 6.28, _, _, 4.93, 0.30)},
         LINES_EARTH: {"CT37": (0.02, HIDDEN, 6.39, 3.60, 42.04, 18.80),
                       "CT38": (0.05, 1.60, _, _, 1.91, 0.19)}},
    ),
    "recloser with definite times": Case(
        _combined("recloser with definite times"),
        {THREE_PHASE: {"CT37": (0.10, HIDDEN, _, _, _, _), "CT38": (0.02, 0.11, _, _, _, _)},
         LINES: {"CT37": (0.04, HIDDEN, _, _, 0.97, 2.53),
                 "CT38": (0.02, 0.15, _, _, _, 1.83)},
         EARTH: {"CT37": (0.05, _, _, _, _, 8.88), "CT38": (0.50, 0.64, _, _, _, 23.11)},
         LINES_EARTH: {"CT37": (0.04, HIDDEN, _, _, 1.57, 3.33),
                       "CT38": (0.02, 0.14, _, _, _, 3.11)}},
    ),
    "user defined": Case(
        _combined("user defined"),
        {THREE_PHASE: {"CT37": (1.20, 1.50, _, _, _, _), "CT38": (0.30, 0.30, _, _, _, _)},
         LINES: {"CT37": (1.79, 1.50, _, _, 3.30, 0.01), "CT38": (0.30, 0.30, _, _, _, 0.43)},
         EARTH: {"CT37": (2.75, 4.06, 1.50, 0.01, 14.97, 0.03),
                 "CT38": (1.50, 1.50, _, _, _, 1.50)},
         LINES_EARTH: {"CT37": (1.54, 1.50, 1.50, 0.01, 3.30, 0.01),
                       "CT38": (0.30, 0.30, _, _, _, 0.91)}},
    ),
    "user defined, other settings": Case(
        _combined("user defined, other settings"),
        {THREE_PHASE: {"CT37": (_, 2.50, _, _, _, _), "CT38": (0.02, _, _, _, _, _)},
         LINES: {"CT37": (_, 2.50, _, _, 3.97, 1.67),
                 "CT38": (0.02, _, _, _, (1000, 1001), 0.02)},
         EARTH: {"CT37": (_, 4.06, 1.00, 0.10, _, 8.04), "CT38": (0.35, _, _, _, _, 0.50)},
         LINES_EARTH: {"CT37": (_, 2.50, 1.00, 0.10, 4.82, 2.45),
                       "CT38": (0.02, _, _, _, _, 0.03)}},
    ),
    "sum current transformer and delta": Case(
        _combined("sum current transformer and delta, I2"),
        {THREE_PHASE: {"CT37": (_, _, _), "CT38": (0.01, 0.01, _, _, _, _)},
         LINES: {"CT37": (_, _, _), "CT38": (0.01, 0.01, _, _, 1.24, _)},
         EARTH: {"CT37": (0.61, 0.12, _), "CT38": (0.09, 0.04, _, _, _, _)},
         LINES_EARTH: {"CT37": (0.88, 0.13, _), "CT38": (0.01, 0.01, _, _, 1.89, _)}},
    ),
}  # fmt: skip


def module_times(fault: SldIecFault, label: str) -> list[float | None]:
    """The times at a current transformer; those of a combined relay, if it has one."""
    entries = [e for e in sld_relay_activations(fault) if e.current_transformer == label]
    modules = [entry for entry in entries if entry.quantity is not None]
    return [entry.time_s for entry in modules or entries]


def _time_error(time: float | None, reading: Reading) -> tuple[float, float]:
    if time is None or reading is None:
        return (0.0 if time is reading else float("inf")), 0.0
    low, high = reading if isinstance(reading, tuple) else (reading - 0.005, reading + 0.005)
    return abs(time - (low + high) / 2), (high - low) / 2 + 1e-6


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every value; the error is infinite when only one program has it."""
    errors = {}
    for name, case in CASES.items():
        for fault_type, readings in case.times.items():
            fault = case.solve(fault_type)
            for label, times in readings.items():
                calculated = module_times(fault, label)
                for number, (time, reading) in enumerate(
                    zip(calculated, times, strict=True), start=1
                ):
                    if reading is not HIDDEN:
                        key = f"{name}, {fault_type}, {label}, time {number}"
                        errors[key] = _time_error(time, reading)
            for label, expected in case.currents.get(fault_type, {}).items():
                if label == "fault":
                    current = fault.solution.fault.phase_currents[0]
                elif label == "sum":
                    current = sum(fault["CT37"][0])
                else:
                    current = fault[label][0][0]
                key = f"{name}, {fault_type}, {label}, current"
                errors[key] = abs(abs(current) - expected), 0.05 + 1e-3
    return errors


def main() -> None:
    errors = compare()
    for name, (error, allowed) in errors.items():
        if allowed:
            unit = "A" if name.endswith("current") else "s"
            print(f"{name}: error {error:.4g} {unit} (limit {allowed:.4g} {unit})")
    failed = [name for name, (error, allowed) in errors.items() if not error <= allowed]
    assert not failed, failed
    currents = sum(name.endswith("current") for name in errors)
    silent = sum(allowed == 0 for _, allowed in errors.values())
    print(f"{len(errors) - currents - silent} activation times, {silent} modules without one "
          f"and {currents} currents in {len(CASES)} cases")


if __name__ == "__main__":
    main()
