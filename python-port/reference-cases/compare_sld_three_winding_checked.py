"""Compare Elplek's option "3w trafo impedances checked" (``CheckW3Imped``).

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_three_winding_checked.py

In `sld/gai_2021_fig6.sld` X23 of T3 and T8, in ohms of side 1, is 17 times X12 + X13, so
that the option reduces it. Elplek 0.995 opened the file, and the short circuit was moved
on the screen from the 158 kV terminal of T3 to its 38.5 kV terminal, without saving. Elplek
calculated dynamic three-phase and line-to-earth faults with the option off, as when it
starts, and on, and wrote the current of phase a at the feeder F2 in its result box. The
port was not changed by the comparison. Elplek writes four or five digits.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from elplek.sld import SldDiagram, read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault

DIAGRAM = Path(__file__).resolve().parent / "sld" / "gai_2021_fig6.sld"
LIMIT = 0.05  # A, half a unit of the last digit written
# (checked, fault type): phase a at F2, as Elplek wrote it
ELPLEK = {
    (False, "three_phase"): complex(169.9, -1443.8),
    (False, "single_line_to_ground"): complex(412.2, -1491.5),
    (True, "three_phase"): complex(169.9, -1443.8),
    (True, "single_line_to_ground"): complex(125.9, -1117.9),
}


def drawing(checked: bool) -> SldDiagram:
    """The short circuit at the 38.5 kV terminal of T3."""
    diagram = read_sld(DIAGRAM)
    components = tuple(
        replace(c, left=160, top=112) if c.kind == "Short Circuit" else c
        for c in diagram.components
    )
    return replace(diagram, components=components, checked_three_winding_impedances=checked)


def compare() -> dict[tuple[bool, str], tuple[complex, complex]]:
    """The port's and Elplek's currents."""
    results = {}
    for (checked, fault_type), elplek in ELPLEK.items():
        fault = solve_sld_dynamic_fault(drawing(checked), fault_type, times=[0])
        results[checked, fault_type] = fault.currents("F2")[0][0], elplek
    return results


def main() -> None:
    results = compare()
    for (checked, fault_type), (port, elplek) in results.items():
        print(f"checked {checked}, {fault_type}: port {port:.2f}, Elplek {elplek}")
    failed = [
        key for key, (port, elplek) in results.items()
        if abs(port.real - elplek.real) > LIMIT or abs(port.imag - elplek.imag) > LIMIT
    ]  # fmt: skip
    assert not failed, failed


if __name__ == "__main__":
    main()
