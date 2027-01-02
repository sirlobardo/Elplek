"""Dynamic faults with two synchronous motors, one behind a transformer, against Elplek.

dynamic_two_synchronous_motors.sld is dynamic_unsupplied_loads.sld with the Y-D transformer
TM of 10.5/6.3 kV in place of the open breaker. M1 is at 10.5 kV, M2 behind TM with data of
its own. Elplek 0.9945 calculated faults at B3, D1 and D2, the last beside M2, from the
nominal state and from its load flow ("use old initial state"); the fault symbol was dragged
to D1 and D2, and the file was not saved. `exports/dynamic_two_synchronous_motors_reports.txt`
has the reports at 0, 0.1 and 0.5 s. The port's values were written down first, and the port
was not changed.
"""

from __future__ import annotations

import re
import sys
from cmath import rect
from dataclasses import replace
from math import radians
from pathlib import Path

import pytest

from elplek import solve_sld_dynamic_fault, solve_sld_load_flow
from elplek.sld import read_sld

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(CASES))
from compare_sld_dynamic_ex3 import _at  # noqa: E402

FROM_B3 = {"B3": (0, 0), "D1": (128, 192), "D2": (240, 192)}
CURRENT_TRANSFORMERS = ["CT", "CB1", "CL1", "CM1", "CB2", "CL2", "CM2"]
SHOWN_AS_ZERO = 0.1  # A, ``smalcur`` of ``OutputCurrents``
RELATIVE = 1e-5


def _reports() -> dict[str, str]:
    # Git may check the file out with CRLF
    path = CASES / "exports" / "dynamic_two_synchronous_motors_reports.txt"
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (.+) s\n", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


REPORTED = _reports()


def _half_unit(shown: str) -> float:
    digits, _, exponent = shown.partition("E")
    return 0.5 * 10.0 ** (int(exponent or 0) - len(digits.partition(".")[2]))


def _with_fault_at(diagram, bus):
    fault = next(c for c in diagram.components if c.kind == "Short Circuit")
    right, down = FROM_B3[bus]
    moved = replace(fault, left=fault.left + right, top=fault.top + down)
    return replace(
        diagram, components=tuple(moved if c is fault else c for c in diagram.components)
    )


def test_there_are_twelve_reports():
    assert len(REPORTED) == 12


@pytest.mark.parametrize("case", REPORTED)
def test_the_currents_are_those_of_elplek(case):
    bus, state, fault_type, _, time = case.split()
    diagram = _with_fault_at(
        read_sld(CASES / "sld" / "dynamic_two_synchronous_motors.sld"), bus
    )
    flow = {"load_flow": solve_sld_load_flow(diagram)} if state == "load_flow" else {}
    result = solve_sld_dynamic_fault(diagram, fault_type, **flow)
    rows = [row.split() for row in REPORTED[case].splitlines() if re.match(r"C[TBLM]\d? ", row)]
    assert [row[0] for row in rows] == CURRENT_TRANSFORMERS
    for label, *shown in rows:
        polar = _at(result.times, result.currents(label), float(time))
        phases = [rect(size, radians(angle)) for size, angle in polar]
        largest = max(map(abs, phases))
        for value, digits in zip((p for i in phases for p in (i.real, i.imag)), shown, strict=True):
            if digits == "0":
                assert abs(value) < SHOWN_AS_ZERO
            else:
                assert abs(value - float(digits)) <= _half_unit(digits) + RELATIVE * largest
