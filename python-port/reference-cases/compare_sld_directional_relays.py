"""Compare what directional overcurrent relays do in dynamic faults with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_directional_relays.py

The network is `autotrafo.sld`, which comes with Elplek, with a recloser relay at CT4 that
measures the voltage of the feeder. The short circuit is between CT4 and the autotransformer,
where that voltage is zero in a three-phase fault, or at the load. Elplek calculated the
faults on its screen, with "calculate initial st." and no load scenario; the drawing was not
saved. There the relay was connected with a bus and not with the wire that is drawn here.

Each of the six modules has a definite time of its own, which Elplek writes beside the relay,
or "R" for a fault in the other direction. The impedance and angle of the line are close to
where the direction changes, by 1 % and half a degree, and on both sides of it:

* Modules 1 and 2 (P) test the angle in a three-phase fault. Their small impedances make
  the result of the other faults at CT4 the opposite one, if no delta turns the current.
* Modules 3 and 4 (G) have the angle of the line, and modules 5 and 6 (Q) the opposite one.

The impedances were chosen with the port, which was not changed after Elplek was read, except
for the relay without a voltage: it was refused before. Elplek's window lets one enter the
impedance and the angle of the first module only. The values were pasted from the clipboard.
"""

from __future__ import annotations

import sys
import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_autotrafo import diagram as autotrafo  # noqa: E402
from compare_sld_combined_relays import RECLOSER, Module, settings  # noqa: E402
from compare_sld_iec60909_fault import _changed, _drawn, _wire  # noqa: E402
from compare_sld_mutual_fault import EARTH, LINES, LINES_EARTH, THREE_PHASE  # noqa: E402

from elplek import RelayWithoutVoltageWarning  # noqa: E402
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault  # noqa: E402
from elplek.sld_relays import sld_relay_activations  # noqa: E402

REVERSE = "R"
Result = float | str | None  # a time, REVERSE, or no activation
AT_LOAD = (448, 272)
RATIO = {"p1": 100, "p2": 5, "p4": 20}


def drawing(
    limits: Sequence[tuple[float, float]],
    pickup: float = 100,
    transformer: dict[str, float] | None = None,
    fault_point: tuple[int, int] | None = None,
    connected: bool = True,
) -> SldDiagram:
    """The network with the impedance and the angle of the line for each module."""
    components = []
    for component in autotrafo().components:
        if component.label == "CT4":
            component = _changed(component, **(transformer or {}))
        if component.kind == "Short Circuit" and fault_point:
            component = _drawn("Short_r", component.label, fault_point, {})
        components.append(component)
    modules = tuple(
        Module(definite=((pickup, round(0.1 * number, 1)),), directional=1, line=line)
        for number, line in enumerate(limits, start=1)
    )
    components.append(_drawn(RECLOSER, "relay", (480, 144), settings((RECLOSER, modules))))
    if connected:
        components.append(_wire((448, 144), (480, 144)))
    return replace(autotrafo(), components=tuple(components))


@dataclass(frozen=True)
class Case:
    """The relay, and what its modules show by the type of the fault."""

    limits: tuple[tuple[float, float], ...]
    results: dict[str, tuple[Result, ...]]
    pickup: float = 100
    transformer: dict[str, float] = field(default_factory=dict)
    fault_point: tuple[int, int] | None = None
    connected: bool = True

    def solve(self, fault_type: str) -> tuple[Result, ...]:
        diagram = drawing(
            self.limits, self.pickup, self.transformer, self.fault_point, self.connected
        )
        with warnings.catch_warnings():
            if not self.connected:
                warnings.simplefilter("ignore", RelayWithoutVoltageWarning)
            entries = sld_relay_activations(solve_sld_dynamic_fault(diagram, fault_type))
        return tuple(REVERSE if entry.reverse else entry.time_s for entry in entries)


_AHEAD = (0.1, REVERSE, None, None, None, None)
_OTHERS = {
    LINES: (REVERSE, 0.2, None, None, 0.5, REVERSE),
    EARTH: (REVERSE, 0.2, 0.3, REVERSE, 0.5, REVERSE),
    LINES_EARTH: (REVERSE, 0.2, 0.3, REVERSE, 0.5, REVERSE),
}
_ONLY_Q = (REVERSE, REVERSE, None, None, 0.5, REVERSE)
_WITHOUT_VOLTAGE = (REVERSE, 0.2, None, None, 0.5, 0.6)
_LOAD_LIMITS = (
    (-0.009899, 165.5), (0.009899, 166.5), (-0.28, 45), (-0.2857, 45), (0.2857, -135),
    (0.28, -135),
)  # fmt: skip
CASES = {
    "primary current": Case(
        ((-0.009899, 134.4), (0.009899, 135.4), (-0.28, 45), (-0.2857, 45), (0.2857, -135),
         (0.28, -135)),
        {THREE_PHASE: _AHEAD, **_OTHERS},
    ),
    "secondary current": Case(
        ((-0.198, 134.4), (0.198, 135.4), (-5.6, 45), (-5.713, 45), (5.713, -135), (5.6, -135)),
        {THREE_PHASE: _AHEAD, **_OTHERS},
        pickup=5,
        transformer={**RATIO, "p5": 1},
    ),
    "delta a - b": Case(
        ((-0.198, 104.4), (0.198, 105.4), (-5.6, 75), (-5.713, 75), (5.713, -105), (5.6, -105)),
        {THREE_PHASE: _AHEAD,
         **dict.fromkeys((LINES, EARTH, LINES_EARTH), (0.1, 0.2, None, None, 0.5, REVERSE))},
        pickup=5,
        transformer={**RATIO, "p3": 1, "p5": 1},
    ),
    "delta a - c, multiples of 5 A": Case(
        ((-0.9899, 164.4), (0.9899, 165.4), (-28, 15), (-28.57, 15), (28.57, -165),
         (28, -165)),
        {THREE_PHASE: _AHEAD, **dict.fromkeys((LINES, EARTH, LINES_EARTH), _ONLY_Q)},
        pickup=1,
        transformer={**RATIO, "p3": 2, "p5": 2},
    ),
    "fault at the load": Case(
        _LOAD_LIMITS,
        {THREE_PHASE: _AHEAD, LINES: _ONLY_Q, EARTH: (None,) * 6, LINES_EARTH: _ONLY_Q},
        pickup=10,
        fault_point=AT_LOAD,
    ),
    "relay without a voltage": Case(
        _LOAD_LIMITS,
        {THREE_PHASE: (REVERSE, REVERSE, None, None, None, None), LINES: _WITHOUT_VOLTAGE,
         LINES_EARTH: _WITHOUT_VOLTAGE},
        pickup=10,
        fault_point=AT_LOAD,
        connected=False,
    ),
}  # fmt: skip


def compare() -> dict[str, tuple[Result, Result]]:
    """The result of every module in the port and in Elplek."""
    return {
        f"{name}, {fault_type}, module {number}": (own, shown)
        for name, case in CASES.items()
        for fault_type, results in case.results.items()
        for number, (own, shown) in enumerate(
            zip(case.solve(fault_type), results, strict=True), start=1
        )
    }


def main() -> None:
    results = compare()
    different = {name: pair for name, pair in results.items() if pair[0] != pair[1]}
    assert not different, different
    shown = [value for _, value in results.values()]
    reverse = shown.count(REVERSE)
    acting = len(shown) - reverse - shown.count(None)
    print(f"{acting} times, {reverse} reverse faults and {shown.count(None)} modules without "
          f"either, in {len(CASES)} cases")


if __name__ == "__main__":
    main()
