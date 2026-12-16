"""Compare the automatic change of the parameter groups of relays with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_relay_groups.py

`sld/relay_parameter_groups.sld` has the feeder, the current transformers and the short
circuit of `sld/relay_equations.sld`, with PGQ relays R1 to R6 whose module P acts after a
definite time above 100 A: 0.5 s in the relay's settings and g + 0.25 s in its group g, so
that the time tells the group in use. Breaker BR1 is open and BR2 closed, connected to
nothing. All relays but R4 are in automatic mode, and the lines of the file that begin with
``]`` give the conditions: R1 the group 2 with BR1 open, R2 none, R3 the group 2 with BR1
and BR2 open and the group 3 with BR1 open and BR2 closed, R4 the group 2 with BR1 open (not
used, in manual mode), R5 the group 2 with BR1 open, the group it has already, and R6 an
inactive condition in the group 1 and the group 2 with BR1 closed OR BR2 closed.

The file was written for this comparison and opened in Elplek, which changed the groups
while reading it, and Elplek calculated a dynamic three-phase fault and wrote the times
with two decimals.
"""

from __future__ import annotations

from pathlib import Path

from elplek import read_sld, sld_relay_activations, solve_sld_dynamic_fault

FILE = Path(__file__).resolve().parent / "sld" / "relay_parameter_groups.sld"
# The times of the modules P, as Elplek wrote them
ELPLEK = {"R1": 2.25, "R2": 1.25, "R3": 3.25, "R4": 0.50, "R5": 0.50, "R6": 2.25}


def compare() -> dict[str, tuple[float | None, float]]:
    """The port's and Elplek's time of each relay."""
    fault = solve_sld_dynamic_fault(read_sld(FILE), "three_phase")
    times = {
        a.relays[0]: round(a.time_s, 2) for a in sld_relay_activations(fault) if a.time_s
    }
    return {label: (times.get(label), elplek) for label, elplek in ELPLEK.items()}


def main() -> None:
    results = compare()
    different = {name: pair for name, pair in results.items() if pair[0] != pair[1]}
    assert not different, different
    print(f"{len(results)} relays agree with Elplek")


if __name__ == "__main__":
    main()
