"""Compare the activation times of combined overcurrent relays with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_combined_relays.py

The combined relays are the "PGQ" and electromechanical ones, with one module for the
largest phase current (P), one for the sum of the phases (G) and one for the negative
sequence current (Q), and the recloser and user defined relays with two of each. The network
and the current transformers are those of `compare_sld_relays.py`. Elplek calculated the
faults on its screen; the drawing was not saved. The second modules of the user defined
relays at CT37 were read without the relay at CT38, which covers them.

Elplek writes the times of the modules that act with two decimals; the limits are those of
`compare_sld_relays.py`.
"""
from __future__ import annotations

import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_iec60909_fault import _drawn  # noqa: E402
from compare_sld_mutual_fault import EARTH, LINES, LINES_EARTH, THREE_PHASE  # noqa: E402
from compare_sld_relays import DEFINITE, DELTAS, WIDTH  # noqa: E402
from compare_sld_relays import drawing as simple_drawing  # noqa: E402
from elplek.relay_curves import USER_POINTS  # noqa: E402
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault  # noqa: E402
from elplek.sld_relays import SldRelayActivation, sld_relay_activations  # noqa: E402

PGQ, ELECTROMECHANICAL, RECLOSER = "PGQrelay_d", "EMrelay_d", "RCrelay_d"
USER_DEFINED = "UDrelay_d"
# The rows of the settings, which have one column for each module
ROWS = {"group": 0, "curve": 1, "Is": 2, "factor": 3, "k": 5, "adder": 6, "least": 7,
        "definite": 9, "directional": 19, "line": 20}  # fmt: skip


@dataclass(frozen=True)
class Module:
    """The settings of one module."""

    curve: int = 1
    Is: float = 0.0
    k: float = 1.0
    group: int = 1
    factor: float = 1.0
    adder: float = 0.0
    least: float = 0.0
    definite: tuple[tuple[float, float], ...] = ()  # I and t
    directional: float = 0.0
    line: tuple[float, float] = (0.0, 0.0)  # impedance and angle
    points: tuple[tuple[float, float], ...] = ()  # of a user defined curve
    last: int | None = None  # what Elplek saves as the number of points


Relay = tuple[str, tuple[Module, ...]]  # symbol and modules


def settings(relay: Relay) -> dict[str, float]:
    """The parameters p1, p2 ... of a combined relay."""
    symbol, modules = relay
    two_units = symbol in (RECLOSER, USER_DEFINED)
    result = {}
    for column, module in enumerate(modules, start=1):
        values = {
            row: getattr(module, name)
            for name, row in ROWS.items()
            if name not in ("definite", "line")
        }
        values[ROWS["line"]], values[ROWS["line"] + 1] = module.line
        for number, pair in enumerate(module.definite):
            for part, value in enumerate(pair):
                values[ROWS["definite"] + 2 * number + part] = value
        if two_units:  # they have no groups
            values = {row - 1: value for row, value in values.items() if row > 0}
        for row, value in values.items():
            result[f"p{(6 if two_units else 3) * row + column}"] = value
        if symbol == USER_DEFINED:
            first = 175 + 2 * USER_POINTS * (column - 1)
            for number, value in enumerate(value for point in module.points for value in point):
                result[f"p{first + number}"] = value
            last = len(module.points) if module.last is None else module.last
            result[f"p{175 + 12 * USER_POINTS + column - 1}"] = last
    return result


def drawing(
    relays: Mapping[str, Relay],
    transformers: dict[str, dict[str, float]] | None = None,
    sum_transformers: tuple[str, ...] = (),
    simple: tuple[str, ...] = (),
) -> SldDiagram:
    """The network with combined relays, behind a simple one at the transformers ``simple``."""
    between = {label: ((DEFINITE, 0, 0),) for label in simple}
    diagram = simple_drawing(between, transformers, sum_transformers)
    components = list(diagram.components)
    for label, relay in relays.items():
        x, y = next(c for c in components if c.label == label).points[2]
        x += WIDTH if label in simple else 0
        # the first point of the symbol is for the voltage
        place = (x + 16, y - 16)
        components.append(_drawn(relay[0], f"{label}-relay", place, settings(relay)))
    return replace(diagram, components=tuple(components))


Times = Sequence[float | None]


@dataclass(frozen=True)
class Case:
    """Relays, and the times of their modules by current transformer and fault type."""

    relays: dict[str, Relay]
    times: dict[str, dict[str, Times]]
    transformers: dict[str, dict[str, float]] = field(default_factory=dict)
    sum_transformers: tuple[str, ...] = ()
    simple: tuple[str, ...] = ()
    three_times_negative: bool = True

    def solve(self, fault_type: str) -> dict[str, list[SldRelayActivation]]:
        diagram = drawing(self.relays, self.transformers, self.sum_transformers, self.simple)
        diagram = replace(diagram, three_times_negative=self.three_times_negative)
        result: dict[str, list[SldRelayActivation]] = {}
        for entry in sld_relay_activations(solve_sld_dynamic_fault(diagram, fault_type)):
            if entry.quantity is not None:
                result.setdefault(entry.current_transformer, []).append(entry)
        return result


NONE = Module()
NO_TIMES = (None, None, None)
RECLOSER_BEHIND_DELTA = (RECLOSER, (
    Module(6, 0.8), Module(7, 0.6, definite=((4.9, 0.01),)), Module(4, 1),
    Module(definite=((2, 0.02),)), Module(8, 2), Module(definite=((7.6, 0.02),)),
))  # fmt: skip
TIMES_BEHIND_DELTA = {
    THREE_PHASE: (0.02, 0.01, None, 0.35, None, None),
    LINES: (0.02, 0.01, None, None, 0.23, None),
    LINES_EARTH: (0.02, 0.01, None, None, 0.32, None),
    EARTH: (0.13, 0.07, None, 0.03, 0.91, None),
}
BEHIND_SUM = (PGQ, (Module(2, 200, 0.1), Module(3, 150, group=2), Module(3, 200, 0.1)))
SPECIAL = {"transformers": {"CT38": DELTAS["CT38"]}, "sum_transformers": ("CT37",)}
ELECTROMECHANICAL_2 = (ELECTROMECHANICAL, (
    Module(1, 90, 6, group=3, definite=((450, 0.2),)), NONE, Module(5, 150, 2, least=0.8),
))  # fmt: skip
# Some points of a fuse in Elplek's example "beispiel.sld"
FUSE = ((13.8786, 300.021), (13.8786, 277.508), (14.5028, 52.8706), (16.2541, 15.5),
        (20.1327, 7.0487), (28.5983, 2.97678), (51.3336, 0.815332), (99.1214, 0.215636))
# Other curves: a vertical and a level part; a time below Elplek's least one; currents that
# do not always rise; as many points as there can be
STEPS = ((1, 10), (2, 4), (2, 1.5), (4, 1.5), (6, 0.3))
FAST = ((1.5, 0.5), (3, 0.02), (6, 0.004))
BENT = ((1, 8), (2, 4), (3, 2), (2.5, 1), (4, 0.6), (6, 0.3))
FULL = tuple((round(1 + 0.05 * i, 2), round(10 / (1 + 0.05 * i) ** 2, 4)) for i in range(120))
USER_1 = {
    "CT37": (USER_DEFINED, (
        Module(1, 20, points=FUSE), Module(1, 300, points=STEPS), Module(1, 240, points=STEPS),
        Module(1, 150, 0.5, points=FAST), Module(1, 150, 2, adder=0.3, points=STEPS),
        Module(1, 100, 0.1, adder=0.001, points=FAST))),
    "CT38": (USER_DEFINED, (
        Module(1, 90, factor=1.5, points=STEPS), Module(1, 90, points=STEPS), NONE, NONE,
        Module(1, 30, factor=2, points=FUSE),
        Module(1, 60, definite=((800, 0.5),), points=STEPS))),
}
USER_2 = {
    "CT37": (USER_DEFINED, (
        Module(1, 20, factor=150, points=FUSE), Module(1, 300, least=2.5, points=STEPS),
        Module(1, 200, points=((2, 1),)),
        Module(1, 100, definite=((500, 0.1),), points=FAST), Module(1, 207, points=BENT),
        Module(1, 170, points=FULL))),
    "CT38": (USER_DEFINED, (
        Module(1, 80, 0.1, adder=0.2, definite=((480, 0.02),), points=STEPS), Module(1, 100),
        NONE, NONE, Module(1, 200, 3, adder=1500, points=FAST),
        Module(1, 100, points=FAST, last=0))),
}
CASES = {
    "PGQ, groups 1, 2, 3, 4 and 8": Case(
        {"CT37": (PGQ, (Module(6, 300, 0.2), Module(9, 150, 1.5, 3), Module(3, 300, 2, 8))),
         "CT38": (PGQ, (Module(2, 90, group=2, definite=((400, 0.3),)), Module(1, 100),
                        Module(1, 200, 1.2, 4)))},
        {"CT37": {THREE_PHASE: (2.00, None, None), LINES: (2.38, None, 0.58),
                  LINES_EARTH: (2.25, 1.06, 0.62), EARTH: (3.67, 0.64, 1.04)},
         "CT38": {LINES: (0.30, None, 0.40), LINES_EARTH: (0.59, None, 0.58),
                  EARTH: (1.45, None, 2.33)}},
    ),
    "PGQ, groups 5, 6, 7 and 10": Case(
        {"CT37": (PGQ, (Module(2, 300, 0.6, 5, adder=0.3), Module(2, 140, 0.3, 6),
                        Module(2, 250, 0.8, 7, factor=2.1))),
         "CT38": (PGQ, (Module(3, 80, 0.1, 6), NONE, Module(3, 150, 0.4, 10, least=1.7)))},
        {"CT37": {THREE_PHASE: (0.72, None, None), LINES: (0.85, None, 1.08),
                  LINES_EARTH: (0.81, 1.62, 1.43), EARTH: (1.33, 1.33, 4.37)},
         "CT38": {THREE_PHASE: (9.27, None, None), LINES: (0.29, None, 1.70),
                  LINES_EARTH: (0.32, None, 1.70), EARTH: (0.85, None, 2.31)}},
    ),
    "PGQ, groups 2, 3, 9, 10 and 11": Case(
        {"CT37": (PGQ, (Module(1, 200, 0.3, 11), Module(9, 100, 3, 9, factor=4),
                        Module(7, 200, 1.5, 10, factor=5))),
         "CT38": (PGQ, (Module(1, 70, 0.8, 3, factor=2, definite=(
             (500, 0.01), (230, 0.4), (350, 0.15), (300, 0.25))), NONE, Module(5, 120, 20, 2)))},
        {"CT37": {THREE_PHASE: (1.88, None, None), LINES: (2.41, None, 0.27),
                  LINES_EARTH: (2.23, 0.86, 0.38), EARTH: (4.14, 0.54, None)},
         "CT38": {THREE_PHASE: NO_TIMES, LINES: (0.15, None, 1.78),
                  LINES_EARTH: (0.15, None, 1.97), EARTH: (0.55, None, 2.96)}},
    ),
    "electromechanical": Case(
        {"CT37": (ELECTROMECHANICAL,
                  (Module(2, 200, 3), Module(1, 120, 4.7, 2), Module(4, 150, 2.5, 3))),
         "CT38": (ELECTROMECHANICAL, (Module(3, 60, 0.33, 4), NONE, Module(8, 200, 5)))},
        {"CT37": {THREE_PHASE: (1.22, None, None), LINES: (1.33, None, 0.67),
                  LINES_EARTH: (1.30, 1.70, 0.77), EARTH: (1.63, 1.19, 1.50)},
         "CT38": {THREE_PHASE: NO_TIMES, LINES: (0.60, None, 1.34),
                  LINES_EARTH: (0.67, None, 1.72), EARTH: (1.35, None, 4.55)}},
    ),
    "electromechanical, other settings": Case(
        {"CT37": (ELECTROMECHANICAL, (Module(1, 250, 0.5, 4), Module(6, 150, 1, 3),
                                      Module(4, 100, 1, 4, adder=0.4, factor=4))),
         "CT38": ELECTROMECHANICAL_2},
        {"CT37": {THREE_PHASE: (3.03, None, None), LINES: (3.42, None, 0.87),
                  LINES_EARTH: (3.29, 0.63, 1.00), EARTH: (4.54, 0.35, 2.04)},
         "CT38": {THREE_PHASE: NO_TIMES, LINES: (0.41, None, 0.80),
                  LINES_EARTH: (0.44, None, 0.80), EARTH: (0.80, None, 1.19)}},
    ),
    "behind a simple relay": Case(
        {"CT38": ELECTROMECHANICAL_2},
        {"CT38": {EARTH: (0.80, None, 1.19)}},
        simple=("CT38",),
    ),
    "recloser": Case(
        {"CT37": (RECLOSER, tuple(Module(curve, 200) for curve in (1, 10, 20, 32, 33, 40))),
         "CT38": (RECLOSER, (Module(5, 80), Module(41, 80), NONE, NONE,
                             Module(25, 100, adder=0.3), Module(42, 100, 3)))},
        {"CT37": {THREE_PHASE: (0.02, 0.26, None, None, None, None),
                  LINES: (0.02, 0.29, None, None, None, 2.67),
                  LINES_EARTH: (0.02, 0.28, 6.68, 4.41, None, 3.37),
                  EARTH: (0.02, 0.41, 6.09, 2.49, None, 7.59)},
         "CT38": {THREE_PHASE: (0.10, None, None, None, None, None),
                  LINES: (0.07, 4.32, None, None, 0.45, 0.12),
                  LINES_EARTH: (0.07, 5.75, None, None, 0.56, 0.13),
                  EARTH: (0.16, None, None, None, 1.18, 0.16)}},
    ),
    # The second module of CT37 has a definite time of the phase current, but after its
    # 0.05 s Elplek watches the sum of the phases
    "recloser with definite times": Case(
        {"CT37": (RECLOSER, (
            Module(2, 250, 2, factor=1.3, definite=((800, 0.1),)),
            Module(3, 700, definite=((610, 0.05),)), Module(definite=((1010, 0.05),)),
            Module(definite=((1020, 0.3), (1200, 0.2))), Module(15, 250, 0.5, factor=8),
            Module(27, 120, least=2))),
         "CT38": (RECLOSER, (
            Module(30, 90, definite=((300, 0.02), (150, 0.5))), Module(35, 90, 0.5), NONE, NONE,
            Module(definite=((380, 0.1),)), Module(38, 90)))},
        {"CT37": {THREE_PHASE: (0.10, 0.05, None, None, None, None),
                  LINES: (0.04, 0.05, None, None, None, 2.00),
                  LINES_EARTH: (0.04, 0.05, 0.60, None, None, 2.00),
                  EARTH: (0.05, 0.16, None, None, None, 2.00)},
         "CT38": {THREE_PHASE: (0.02, None, None, None, None, None),
                  LINES: (0.02, 0.30, None, None, 0.10, 0.26),
                  LINES_EARTH: (0.02, 0.38, None, None, 0.10, 0.37),
                  EARTH: (0.50, 1.29, None, None, 0.10, 1.25)}},
    ),
    # Option "Use I2 (not 3*I2) in relays"
    "sum current transformer and delta, I2": Case(
        {"CT37": BEHIND_SUM, "CT38": RECLOSER_BEHIND_DELTA},
        {"CT37": {THREE_PHASE: NO_TIMES, LINES: (None, None, 2.59),
                  LINES_EARTH: (1.03, 0.55, 4.50), EARTH: (0.66, 0.35, None)},
         "CT38": TIMES_BEHIND_DELTA},
        **SPECIAL, three_times_negative=False,
    ),
    "sum current transformer and delta, 3*I2": Case(
        {"CT37": (PGQ, (Module(1, 100, group=8), Module(5, 100, group=8),
                        Module(9, 100, group=8))),
         "CT38": RECLOSER_BEHIND_DELTA},
        {"CT37": {LINES: (None, None, 0.08), LINES_EARTH: (0.10, 0.58, 0.10),
                  EARTH: (0.09, 0.42, 0.28)},
         "CT38": {name: TIMES_BEHIND_DELTA[name] for name in (LINES, LINES_EARTH, EARTH)}},
        **SPECIAL,
    ),
    "user defined": Case(
        USER_1,
        {"CT37": {THREE_PHASE: (1.52, 1.50, None, None, None, None),
                  LINES: (1.96, 1.50, None, None, 0.90, 0.01),
                  LINES_EARTH: (1.82, 1.50, 4.25, 0.02, 0.90, 0.01),
                  EARTH: (3.40, 4.58, 1.50, 0.01, 3.30, 0.01)},
         "CT38": {THREE_PHASE: (None, 8.79, None, None, None, None),
                  LINES: (1.37, 1.37, None, None, 3.16, 0.50),
                  LINES_EARTH: (1.50, 1.50, None, None, None, 0.30),
                  EARTH: (1.50, 1.50, None, None, None, 0.30)}},
    ),
    "user defined, other settings": Case(
        USER_2,
        {"CT37": {THREE_PHASE: (None, 2.50, None, None, None, None),
                  LINES: (None, 2.50, None, None, 0.31, 0.21),
                  LINES_EARTH: (None, 2.50, 1.00, 0.01, 0.42, 0.28),
                  EARTH: (None, 4.58, 1.00, 0.10, 0.92, 0.93)},
         "CT38": {THREE_PHASE: (0.35, None, None, None, None, None),
                  LINES: (0.25, None, None, None, None, 0.00),
                  LINES_EARTH: (0.27, None, None, None, None, 0.00),
                  EARTH: (0.35, None, None, None, None, 0.01)}},
    ),
}  # fmt: skip


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every module; the error is infinite when only one program has it."""
    errors = {}
    for name, case in CASES.items():
        for fault_type in dict.fromkeys(fault for times in case.times.values() for fault in times):
            activations = case.solve(fault_type)
            for label, times in case.times.items():
                if fault_type not in times:
                    continue
                for entry, expected in zip(activations[label], times[fault_type], strict=True):
                    key = f"{name}, {fault_type}, {label}, {entry.quantity}{entry.unit}"
                    if expected is None or entry.time_s is None:
                        same = expected is entry.time_s
                        errors[key] = 0.0 if same else float("inf"), 0.0
                    else:
                        errors[key] = abs(entry.time_s - expected), 0.005 + 1e-3 * expected
    return errors


def main() -> None:
    errors = compare()
    for name, (error, allowed) in errors.items():
        if allowed:
            print(f"{name}: error {error:.4g} s (limit {allowed:.4g} s)")
    failed = [name for name, (error, allowed) in errors.items() if not error <= allowed]
    assert not failed, failed
    acting = sum(allowed > 0 for _, allowed in errors.values())
    print(f"{acting} activation times and {len(errors) - acting} modules without one, "
          f"in {len(CASES)} cases")


if __name__ == "__main__":
    main()
