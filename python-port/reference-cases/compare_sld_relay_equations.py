"""Compare the times of PGQ relays with user defined equations with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_relay_equations.py

`sld/relay_equations.sld` has a feeder, six current transformers in a row and the short
circuit after them. Each of the relays R1 to R6 has an equation of its own in each of its
three modules, 18 in all, which test the rules of Elplek's parser (see
`elplek.relay_equations`): the order of ``^`` and of a minus sign, ``MOD``, the number of
parentheses, the functions, names that begin like a function, numbers, a value that is not
a number, the time multiplier and adder, divisions by zero and an unknown name. The file
was written for this comparison and opened in Elplek, which read the equations from it;
the folder of Elplek has only ``InverseEPAC.equ``, so that the first equation of the file
is the second one of the relays.

Elplek calculated dynamic faults with "Use I2 (not 3*I2) in relays" not ticked and wrote
the times of the modules that act beside the relays, with two decimals. The modules of a
relay that do not act write nothing.

``M MOD 0.4`` in the Q module of R5 divides by 0.4 rounded, which stops Elplek with the
message "Division by zero": in the fault to earth it then drew no time at R6. That fault was
therefore calculated again with R5 "not in use", on the screen, and so was the fault between
lines, which was not calculated with R5; the drawing was not saved. The port refuses the
faults in which that module calculates.
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_mutual_fault import EARTH, LINES, THREE_PHASE  # noqa: E402

from elplek import read_sld, sld_relay_activations, solve_sld_dynamic_fault  # noqa: E402
from elplek.sld import SldDiagram, SldError  # noqa: E402

FILE = Path(__file__).resolve().parent / "sld" / "relay_equations.sld"
STOPPING = "R5"
NONE = (None, None, None)
# The times of the modules P, G and Q, as Elplek wrote them
ELPLEK: dict[str, dict[str, tuple[float | None, ...]]] = {
    THREE_PHASE: {
        "R1": (1.02, None, None), "R2": (2.50, None, None), "R3": NONE,
        "R4": (2.44, None, None), "R5": NONE, "R6": (2.00, None, None),
    },
    EARTH: {
        "R1": (1.02, None, 5.00), "R2": (2.50, None, 2.50), "R3": (None, 8.40, 1.20),
        "R4": (2.44, None, 2.00), "R6": (2.00, 0.96, None),
    },
    LINES: {
        "R1": (1.18, None, None), "R2": (2.43, None, 3.75), "R3": (None, None, 0.80),
        "R4": (2.65, None, 2.00), "R6": (2.00, None, None),
    },
}  # fmt: skip
STOPPED = (EARTH,)  # where Elplek stopped at the Q module of R5


def diagram(in_use: bool = True) -> SldDiagram:
    """The diagram, with R5 "not in use" if ``in_use`` is false."""
    result = read_sld(FILE)
    if in_use:
        return result
    return replace(
        result,
        components=tuple(
            replace(component, in_use=False) if component.label == STOPPING else component
            for component in result.components
        ),
    )


def port_times(fault_type: str, in_use: bool) -> dict[str, tuple[float | None, ...]]:
    """The times of the modules of each relay, rounded as Elplek writes them."""
    times: dict[str, list[float | None]] = {}
    fault = solve_sld_dynamic_fault(diagram(in_use), fault_type)
    for activation in sld_relay_activations(fault):
        time = activation.time_s
        times.setdefault(activation.relays[0], []).append(
            None if time is None else round(time, 2)
        )
    return {label: tuple(values) for label, values in times.items()}


def compare() -> dict[str, tuple[object, object]]:
    """The port's and Elplek's times of each relay in each fault."""
    results: dict[str, tuple[object, object]] = {}
    for fault_type, expected in ELPLEK.items():
        in_use = STOPPING in expected
        times = port_times(fault_type, in_use)
        for label, elplek in expected.items():
            results[f"{fault_type} {label}"] = (times.get(label), elplek)
    for fault_type in STOPPED:
        try:
            port_times(fault_type, in_use=True)
            stops = False
        except SldError:
            stops = True
        results[f"{fault_type} stops"] = (stops, True)
    return results


def main() -> None:
    results = compare()
    different = {name: pair for name, pair in results.items() if pair[0] != pair[1]}
    assert not different, different
    times = [
        time for _, elplek in results.values() if isinstance(elplek, tuple) for time in elplek
    ]
    acting = len(times) - times.count(None)
    print(f"{acting} times and {times.count(None)} modules that do not act, in "
          f"{len(ELPLEK)} faults; Elplek and the port stop at the division by zero")


if __name__ == "__main__":
    main()
