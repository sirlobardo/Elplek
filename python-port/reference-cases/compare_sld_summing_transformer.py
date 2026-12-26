"""Compare a summing current transformer with coefficients with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_summing_transformer.py

In the network of `compare_sld_relays.py` the current transformer CT37, in the middle of
line 2, is a "Summing Current Transformer" in the opposite direction. It adds the currents
of CT36, in line 1, and CT38, at the motor, and a PGQ relay gets the sum. Elplek calculated
the faults on its screen, as dynamic ones and in its "IEC 60909" mode; the drawing was not
saved.

Elplek writes currents above 10 A with at least four digits, angles with one decimal and
times with two; the limits are half a unit of the last one. Its single precision gets a
millionth of the largest current that is added.
"""
from __future__ import annotations

import sys
from cmath import phase
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from math import degrees, sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_combined_relays import PGQ, Module, Relay, settings  # noqa: E402
from compare_sld_iec60909_fault import _drawn  # noqa: E402
from compare_sld_mutual_fault import EARTH, LINES, LINES_EARTH, THREE_PHASE  # noqa: E402
from compare_sld_relays import drawing as simple_drawing  # noqa: E402
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault  # noqa: E402
from elplek.sld_iec60909 import solve_sld_iec_fault  # noqa: E402
from elplek.sld_relays import sld_relay_activations  # noqa: E402

SUMMING = "SCT1"
ADDED = ("CT36", "CT38")


def drawing(
    parameters: dict[str, float],
    transformers: dict[str, dict[str, float]],
    relay: Relay | None = None,
    added: Sequence[str] = ADDED,
) -> SldDiagram:
    """The network with a summing current transformer, drawn to the left, for CT37."""
    diagram = simple_drawing({}, transformers)
    components = []
    for number, component in enumerate(diagram.components):
        # as long as those of Elplek, which reads at most one per 15 characters
        component = replace(component, identifier=f"2026 12 14 10 0 0 0 {number}")
        if component.label == "CT37":
            right = component.points[1]
            component = _drawn("CTspec_l", SUMMING, right, parameters)
        components.append(component)
    identifiers = "".join(
        next(c.identifier for c in components if c.label == label) + "$" for label in added
    )
    for number, component in enumerate(components):
        if component.label == SUMMING:
            descriptions = ("", "", "", "", "", identifiers)
            components[number] = component = replace(component, descriptions=descriptions)
            if relay is not None:
                x, y = component.points[2]
                symbol, _ = relay
                components.append(_drawn(symbol, "relay", (x + 16, y - 16), settings(relay)))
            break
    return replace(diagram, components=tuple(components))


COEFFICIENTS = {"p1": 1.5, "p2": 20, "p3": 0.7, "p4": -40, "p5": 2, "p6": 110}
PRIMARY = {**COEFFICIENTS, "p25": 1, "p26": 1, "p28": 1}
# The sum of secondary currents, which the relay gets in multiples of 5 A
SECONDARY = {**COEFFICIENTS, "p24": 1, "p25": 200, "p26": 5, "p28": 200 / 5, "p29": 2}
# a - b at CT36 and a - c at CT38
DELTAS = {
    "CT36": {"p1": 400, "p2": 5, "p3": 1, "p4": 400 / 5 / sqrt(3)},
    "CT38": {"p1": 300, "p2": 1, "p3": 2, "p4": 300 / sqrt(3)},
}
RELAY_1 = (PGQ, (
    Module(2, 300, 0.2, definite=((1300, 0.4),)), Module(2, 300, 0.3), Module(1, 80, 0.3),
))  # fmt: skip
RELAY_2 = (PGQ, (
    Module(2, 1, 0.2, definite=((6, 0.3),)), Module(2, 2, 0.3), Module(1, 0.5, 0.3),
))  # fmt: skip
# Elplek's list had CT38 before CT36, with the coefficients of SECONDARY
OTHER_ORDER = {**SECONDARY, "p3": 2, "p4": 110, "p5": 0.7, "p6": -40}


@dataclass(frozen=True)
class Reading:
    """What Elplek shows: current and angle by phase, without angles for IEC 60909."""

    currents: dict[str, tuple[float, float | None]]
    times: tuple[float | None, float | None, float | None] | None = None


@dataclass(frozen=True)
class Case:
    """Settings, and the readings by fault type of both kinds of faults."""

    parameters: dict[str, float]
    relay: Relay
    dynamic: dict[str, Reading]
    iec: dict[str, Reading] = field(default_factory=dict)
    transformers: dict[str, dict[str, float]] = field(default_factory=dict)

    def solve(self, fault_type: str, iec: bool) -> tuple[tuple[complex, ...], list[float | None]]:
        """The sum at the beginning of the fault, and the times of the relay's modules."""
        diagram = drawing(self.parameters, self.transformers, self.relay)
        if iec:
            fault = solve_sld_iec_fault(diagram, fault_type)
            currents = fault[SUMMING][0]
        else:
            fault = solve_sld_dynamic_fault(diagram, fault_type)
            currents = fault.currents(SUMMING)[0]
        return currents, [entry.time_s for entry in sld_relay_activations(fault)]


def _angled(**currents: tuple[float, float]) -> dict[str, tuple[float, float | None]]:
    return dict(currents)


def _plain(**currents: float) -> dict[str, tuple[float, float | None]]:
    return {name: (current, None) for name, current in currents.items()}


_ = None
CASES = {
    "primary currents": Case(
        PRIMARY, RELAY_1,
        {THREE_PHASE: Reading(_angled(b=(1791.8, 11.9)), (0.40, _, _)),
         LINES: Reading(_angled(a=(1390.0, 161.7), b=(1609.2, -14.1), c=(244.9, -169.7)),
                        (0.40, _, 0.60)),
         LINES_EARTH: Reading(_angled(a=(1305.2, 143.1), b=(1848.9, -2.2), c=(136.9, -107.1)),
                              (0.40, 1.96, 0.63)),
         EARTH: Reading(_angled(a=(1212.7, 118.0), b=(381.6, 3.3), c=(131.8, 79.6)),
                        (0.88, 1.33, 0.78))},
        {THREE_PHASE: Reading(_plain(a=1693.4), (0.40, _, _)),
         LINES: Reading(_plain(a=1424.6, b=1434.1, c=20.99), (0.40, _, 0.87)),
         LINES_EARTH: Reading(_plain(a=1249.6, b=1721.5, c=239.4), (0.40, 1.70, 0.95)),
         EARTH: Reading(_plain(a=1094.9, b=314.4, c=326.9), (1.02, 1.23, 1.33))},
    ),
    "secondary currents and deltas": Case(
        SECONDARY, RELAY_2,
        {THREE_PHASE: Reading(_angled(a=(1840.7, 113.8)), (0.30, _, _)),
         LINES: Reading(_angled(a=(1508.9, 144.7), b=(1581.2, -35.7), c=(73.10, 136.1)),
                        (0.30, _, 0.62)),
         LINES_EARTH: Reading(_angled(a=(1561.4, 126.2), b=(1694.7, -18.9), c=(40.99, 92.4)),
                              (0.30, 2.84, 0.66)),
         EARTH: Reading(_angled(a=(1231.2, 110.8), b=(32.80, -21.2), c=(97.10, 90.5)),
                        (0.30, 1.84, 0.83))},
        {THREE_PHASE: Reading(_plain(a=1905.4), (0.30, _, _)),
         LINES: Reading(_plain(a=1594.0, b=1595.4, c=5.586), (0.30, _, 0.92)),
         LINES_EARTH: Reading(_plain(a=1642.7, b=1728.5, c=57.23), (0.30, 2.41, 1.01)),
         EARTH: Reading(_plain(a=1290.6, b=68.86, c=73.21), (0.30, 1.69, 1.44))},
        DELTAS,
    ),
    "added in the other order": Case(
        OTHER_ORDER, RELAY_2,
        {LINES: Reading(_angled(a=(1104.2, -143.2)))},
        transformers=DELTAS,
    ),
}  # fmt: skip


def _last_digit(current: float) -> float:
    return 0.1 if current >= 100 else 0.01 if current >= 10 else 0.001


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every value; the error is infinite when only one program acts."""
    errors = {}
    for name, case in CASES.items():
        for kind, readings in (("dynamic", case.dynamic), ("IEC", case.iec)):
            for fault_type, reading in readings.items():
                currents, times = case.solve(fault_type, kind == "IEC")
                key = f"{name}, {kind}, {fault_type}"
                precision = 1e-6 * max(abs(current) for current in currents)
                for letter, (size, angle) in reading.currents.items():
                    current = currents["abc".index(letter)]
                    limit = _last_digit(size) / 2 + precision
                    errors[f"{key}, {letter}, current"] = abs(abs(current) - size), limit
                    if angle is not None:
                        error = abs(degrees(phase(current)) - angle)
                        errors[f"{key}, {letter}, angle"] = error, 0.05 + 1e-3
                if reading.times is None:
                    continue
                for module, time, expected in zip("PGQ", times, reading.times, strict=True):
                    if time is None or expected is None:
                        error = 0.0 if time is expected else float("inf")
                        errors[f"{key}, {module}, time"] = error, 0.0
                    else:
                        errors[f"{key}, {module}, time"] = abs(time - expected), 0.005 + 1e-6
    return errors


def main() -> None:
    errors = compare()
    for name, (error, allowed) in errors.items():
        if allowed:
            unit = {"current": "A", "angle": "degrees", "time": "s"}[name.rsplit(", ", 1)[1]]
            print(f"{name}: error {error:.4g} {unit} (limit {allowed:.4g} {unit})")
    failed = [name for name, (error, allowed) in errors.items() if not error <= allowed]
    assert not failed, failed
    count = {kind: sum(name.endswith(kind) for name in errors) for kind in ("current", "angle")}
    silent = sum(allowed == 0 for _, allowed in errors.values())
    times = len(errors) - sum(count.values()) - silent
    print(f"{count['current']} currents, {count['angle']} angles, {times} activation times and "
          f"{silent} modules without one in {len(CASES)} cases")


if __name__ == "__main__":
    main()
