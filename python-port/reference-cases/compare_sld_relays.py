"""Compare the activation times of overcurrent relays with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_relays.py

The network is the one of `compare_sld_synchronous_motor_fault.py` with its motor as the
only machine and the short circuit in the middle of line 2. The relays stand at the
current transformers CT37, between the two halves of that line, and CT38, at the motor,
whose current decays to a fifth in a three-phase fault and has its minimum at 0.026 s in
a line-to-earth one. Elplek calculated the faults on its screen; the drawing was not
saved.

Elplek writes the time under the relays with two decimals, and nothing when none acts. The
limit is half a unit of the last one, and 0.1 % of the time for the currents between the
calculated instants: for a delta Elplek interpolates the phase currents, and the port
their difference.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field, replace
from math import sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_iec60909_fault import _changed, _drawn  # noqa: E402
from compare_sld_mutual_fault import EARTH, LINES, LINES_EARTH, THREE_PHASE  # noqa: E402
from compare_sld_synchronous_motor_fault import HALF  # noqa: E402
from compare_sld_synchronous_motor_fault import drawing as motor_network  # noqa: E402
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault  # noqa: E402
from elplek.sld_load_flow import solve_sld_load_flow  # noqa: E402
from elplek.sld_relays import SldRelayActivation, sld_relay_activations  # noqa: E402

DEFINITE, NORMAL, VERY, EXTREMELY, LONG = (
    "Relay_a", "Relay_inv_a", "Relay_vinv_a", "Relay_einv_a", "Relay_Ltinv_a",
)  # fmt: skip
Relay = tuple[str, float, float]  # symbol, I0 and t or Is and k
WIDTH = 16  # of a relay on the drawing


def drawing(
    relays: dict[str, tuple[Relay, ...]],
    transformers: dict[str, dict[str, float]] | None = None,
    sum_transformers: tuple[str, ...] = (),
) -> SldDiagram:
    """The network with relays and, by label, what the current transformers have."""
    diagram = motor_network(HALF, alone=True)
    components = []
    for component in diagram.components:
        if component.label in sum_transformers:
            component = _drawn("sumtrafo_r", component.label, component.points[0], {})
        if transformers and component.label in transformers:
            component = _changed(component, **transformers[component.label])
        components.append(component)
    for label, group in relays.items():
        x, y = next(c for c in components if c.label == label).points[2]
        for number, (symbol, current, time) in enumerate(group, start=1):
            names = ("I0", "t") if symbol == DEFINITE else ("Is", "k")
            settings = dict(zip(names, (current, time), strict=True))
            place = (x + WIDTH * (number - 1), y)
            components.append(_drawn(symbol, f"{label}-{number}", place, settings))
    return replace(diagram, components=tuple(components))


@dataclass(frozen=True)
class Case:
    """Relays, and the times at CT37 and CT38 by the type of the fault."""

    relays: dict[str, tuple[Relay, ...]]
    times: dict[str, tuple[float | None, float | None]]
    transformers: dict[str, dict[str, float]] = field(default_factory=dict)
    sum_transformers: tuple[str, ...] = ()
    from_load_flow: bool = False

    def solve(self, fault_type: str) -> dict[str, SldRelayActivation]:
        diagram = drawing(self.relays, self.transformers, self.sum_transformers)
        flow = solve_sld_load_flow(diagram) if self.from_load_flow else None
        fault = solve_sld_dynamic_fault(diagram, fault_type, load_flow=flow)
        return {entry.current_transformer: entry for entry in sld_relay_activations(fault)}


LONG_TIME = ((LONG, 400, 0.01),)
# The relays get a - b in A at CT38, and a - c in multiples of the 5 A at CT37
DELTAS = {
    "CT38": {"p1": 1000, "p2": 5, "p3": 1, "p4": 1000 / 5 / sqrt(3), "p5": 1},
    "CT37": {"p1": 500, "p2": 5, "p3": 2, "p4": 500 / 5 / sqrt(3), "p5": 2},
}
SECONDARY = ((DEFINITE, 4.2, 0.05), (NORMAL, 0.8, 0.05), (DEFINITE, 2.6, 0.2))
DELTA_RELAYS = {"CT37": ((LONG, 1.4, 0.01),), "CT38": SECONDARY}
CASES = {
    "very inverse": Case(
        {"CT37": ((VERY, 400, 0.2),), "CT38": ((DEFINITE, 300, 0.1), (NORMAL, 90, 0.05))},
        {THREE_PHASE: (2.90, 0.10), LINES: (3.73, 0.10), EARTH: (7.63, 0.41),
         LINES_EARTH: (3.44, 0.10)},
    ),
    "extremely inverse": Case(
        {"CT37": ((EXTREMELY, 400, 0.1),), "CT38": ((DEFINITE, 480, 0.05), (NORMAL, 90, 0.05))},
        {THREE_PHASE: (2.93, 0.38), LINES: (4.06, 0.22), EARTH: (9.60, 0.41),
         LINES_EARTH: (3.67, 0.24)},
    ),
    "long time inverse": Case(
        {"CT37": LONG_TIME, "CT38": ((DEFINITE, 480, 0.05), (NORMAL, 90, 0.3))},
        {THREE_PHASE: (1.27, None), LINES: (1.65, 1.48), EARTH: (3.39, 2.40),
         LINES_EARTH: (1.52, 1.63)},
    ),
    "current that rises to I0": Case(
        {"CT37": LONG_TIME, "CT38": ((DEFINITE, 210, 0.03), (NORMAL, 90, 0.05))},
        {EARTH: (3.39, 0.23)},
    ),
    "two definite times": Case(
        {"CT37": LONG_TIME,
         "CT38": ((DEFINITE, 480, 0.05), (NORMAL, 90, 0.05), (DEFINITE, 250, 0.2))},
        {THREE_PHASE: (1.27, 0.20), EARTH: (3.39, 0.41)},
    ),
    "next definite time first": Case(
        {"CT37": LONG_TIME,
         "CT38": ((DEFINITE, 210, 0.03), (NORMAL, 90, 0.05), (DEFINITE, 205, 0.1))},
        {THREE_PHASE: (1.27, 0.03), EARTH: (3.39, 0.10)},
    ),
    "between the two characteristics": Case(
        {"CT37": LONG_TIME,
         "CT38": ((DEFINITE, 250, 1), (NORMAL, 90, 0.02), (DEFINITE, 280, 0.3))},
        {THREE_PHASE: (1.27, 0.27), LINES: (1.65, 0.30), EARTH: (3.39, 0.16)},
    ),
    "deltas": Case(
        DELTA_RELAYS,
        {THREE_PHASE: (1.30, 0.40), LINES: (1.29, 0.20), EARTH: (None, 0.42),
         LINES_EARTH: (1.29, 0.20)},
        DELTAS,
    ),
    "deltas after a load flow": Case(
        DELTA_RELAYS,
        {THREE_PHASE: (1.27, 0.39), LINES: (1.26, 0.20), EARTH: (None, 0.41),
         LINES_EARTH: (1.26, 0.20)},
        DELTAS,
        from_load_flow=True,
    ),
    "sum current transformer": Case(
        {"CT37": ((LONG, 350, 0.01),), "CT38": SECONDARY},
        {THREE_PHASE: (None, 0.40), EARTH: (1.64, 0.42), LINES_EARTH: (3.87, 0.20)},
        {"CT38": DELTAS["CT38"]},
        ("CT37",),
    ),
}  # fmt: skip


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every time; the error is infinite when only one program has it."""
    errors = {}
    for name, case in CASES.items():
        for fault_type, times in case.times.items():
            activations = case.solve(fault_type)
            for label, expected in zip(("CT37", "CT38"), times, strict=True):
                time = activations[label].time_s
                if expected is None or time is None:
                    error = 0.0 if expected is time else float("inf")
                    errors[f"{name}, {fault_type}, {label}"] = error, 0.0
                else:
                    limit = 0.005 + 1e-3 * expected
                    errors[f"{name}, {fault_type}, {label}"] = abs(time - expected), limit
    return errors


def main() -> None:
    errors = compare()
    for name, (error, allowed) in errors.items():
        print(f"{name}: error {error:.4g} s (limit {allowed:.4g} s)")
    failed = [name for name, (error, allowed) in errors.items() if not error <= allowed]
    assert not failed, failed
    print(f"{len(errors)} activation times in {len(CASES)} cases")


if __name__ == "__main__":
    main()
