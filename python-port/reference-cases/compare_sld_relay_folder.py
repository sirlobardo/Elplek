"""Compare which equation the modules of PGQ relays take with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_relay_folder.py

`sld/relay_folder.sld` has a feeder, three current transformers in a row with the relays R1
and R2 at the first and the third, and the short circuit after them. Every module has a user
defined equation, chosen by the number of its curve, and the name and text of an equation in
the relay's information. The file has six equations: a copy of ``InverseEPAC.equ`` with
another value of A, "Two" to "Four", which give those times, and "Five" twice, with K = 5 and
K = 7.

Elplek had opened `sld/relay_equations.sld` before, and it keeps the equations of the files
that it opens until it is closed. Its list was therefore InverseEPAC.equ of its folder, the
18 equations of that file and "Two" to "Five" (K = 5) of this one, 23 in all. The modules:

* R1 P: number 4, and the name and text of InverseEPAC.equ, which Elplek takes from its
  folder with A = 0.14, and the multiplier 0.3.
* R1 G: number 3, the second equation of the other file, which has no value.
* R1 Q: number 99, the last one, "Five" with K = 5.
* R2 P: number 0, the first one, with the multiplier 0.5.
* R2 G: number 2.5, which Elplek rounds to 2: 2^3^2/(M*100) of the other file.
* R2 Q: number 4, and the name and text of "Two", which Elplek does not know yet while it
  reads the relay: 0-M^2+30 of the other file, which acts after the end of the fault.

The port gets the equations of the other file as those of the folder. Elplek calculated the
dynamic faults with "Use I2 (not 3*I2) in relays" ticked; its boxes of the relays show the
times of the modules with two decimals. The drawing was not saved. Opening the window of R2
showed the message "'2.5' is not a valid integer value."
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare_sld_relay_equations as before  # noqa: E402
from compare_sld_mutual_fault import EARTH, THREE_PHASE  # noqa: E402

from elplek import read_sld, sld_relay_activations, solve_sld_dynamic_fault  # noqa: E402
from elplek.relay_equations import ELPLEK_EQUATIONS, relay_equations  # noqa: E402

FILE = Path(__file__).resolve().parent / "sld" / "relay_folder.sld"
# The times of the modules P, G and Q, as Elplek showed them
ELPLEK: dict[str, dict[str, tuple[float | None, ...]]] = {
    THREE_PHASE: {"R1": (1.28, None, None), "R2": (2.14, None, None)},
    EARTH: {"R1": (1.28, None, 5.00), "R2": (2.14, 1.02, None)},
}


def known_equations() -> tuple:
    """Elplek's list of equations after it had opened the other file."""
    return relay_equations(read_sld(before.FILE).other_lines, ELPLEK_EQUATIONS)


def port_times(fault_type: str) -> dict[str, tuple[float | None, ...]]:
    diagram = replace(read_sld(FILE), three_times_negative=False)
    fault = solve_sld_dynamic_fault(diagram, fault_type)
    times: dict[str, list[float | None]] = {}
    for activation in sld_relay_activations(fault, folder_equations=known_equations()):
        time = activation.time_s
        times.setdefault(activation.relays[0], []).append(
            None if time is None else round(time, 2)
        )
    return {label: tuple(values) for label, values in times.items()}


def compare() -> dict[str, tuple[object, object]]:
    results: dict[str, tuple[object, object]] = {}
    for fault_type, expected in ELPLEK.items():
        times = port_times(fault_type)
        for label, elplek in expected.items():
            results[f"{fault_type} {label}"] = (times.get(label), elplek)
    return results


def main() -> None:
    results = compare()
    different = {name: pair for name, pair in results.items() if pair[0] != pair[1]}
    assert not different, different
    times = [time for _, elplek in results.values() for time in elplek]
    print(f"{len(times) - times.count(None)} times and {times.count(None)} modules that do not "
          f"act, in {len(ELPLEK)} faults, with {len(known_equations())} equations known before")


if __name__ == "__main__":
    main()
