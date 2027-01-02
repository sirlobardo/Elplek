"""Dynamic and IEC 60909 faults on eight mutually coupled lines, against Elplek.

eight_coupled_lines.sld was written by the port. A "Mutual impedance" with eight lines, the
most Elplek has, joins a 20 kV feeder to a bus with a generator, an induction motor and a
load. The 28 pairs have mutual impedances of their own, s1 is 0.3, and each line has a
current transformer, C1 to C8, at its upstream end. Elplek 0.9945 calculated faults at the
middle of lines 1, 5 and 8 and on the lower bus, the dynamic ones from the nominal state and
from its load flow ("use old initial state"); the fault symbol was dragged there, and the
file was not saved. `exports/eight_coupled_lines_reports.txt` has the reports. The port's
values were written down first, and the port was not changed.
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
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(CASES))
from compare_sld_dynamic_ex3 import _at  # noqa: E402

# from the middle of line 5, where the fault is drawn
FROM_LINE_5 = {"line_5": (0, 0), "line_1": (-128, 0), "line_8": (96, 0), "bus": (192, 16)}
CURRENT_TRANSFORMERS = [f"C{line}" for line in range(1, 9)] + ["CF", "CG", "CM"]
SHOWN_AS_ZERO = 0.1  # A, ``smalcur`` of ``OutputCurrents``
RELATIVE = 1e-5


def _reports() -> dict[str, str]:
    # Git may check the file out with CRLF
    path = CASES / "exports" / "eight_coupled_lines_reports.txt"
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (.+)\n", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


REPORTED = _reports()
IEC = [case for case in REPORTED if case.split()[1] == "iec"]


def _half_unit(shown: str) -> float:
    digits, _, exponent = shown.partition("E")
    return 0.5 * 10.0 ** (int(exponent or 0) - len(digits.partition(".")[2]))


def _changed(diagram, component, **changes):
    changed = replace(component, **changes)
    return replace(
        diagram,
        components=tuple(changed if c is component else c for c in diagram.components),
    )


def _with_fault_at(diagram, place):
    fault = next(c for c in diagram.components if c.kind == "Short Circuit")
    right, down = FROM_LINE_5[place]
    return _changed(diagram, fault, left=fault.left + right, top=fault.top + down)


def _currents(diagram, case):
    """The phase currents of each current transformer."""
    place, state, fault_type, _, time, _ = case.split()
    diagram = _with_fault_at(diagram, place)
    if state == "iec":
        fault = solve_sld_iec_fault(diagram, fault_type)
        return {label: fault[label][0] for label in CURRENT_TRANSFORMERS}
    flow = {"load_flow": solve_sld_load_flow(diagram)} if state == "load_flow" else {}
    result = solve_sld_dynamic_fault(diagram, fault_type, **flow)
    return {
        label: [
            rect(size, radians(angle))
            for size, angle in _at(result.times, result.currents(label), float(time))
        ]
        for label in CURRENT_TRANSFORMERS
    }


def _agrees(phases, shown) -> bool:
    largest = max(map(abs, phases))
    parts = [part for current in phases for part in (current.real, current.imag)]
    return all(
        abs(value) < SHOWN_AS_ZERO
        if digits == "0"
        else abs(value - float(digits)) <= _half_unit(digits) + RELATIVE * largest
        for value, digits in zip(parts, shown, strict=True)
    )


def _rows(case) -> dict[str, list[str]]:
    rows = [row.split() for row in REPORTED[case].splitlines() if re.match(r"C[1-8FGM] ", row)]
    assert [row[0] for row in rows] == CURRENT_TRANSFORMERS
    return {label: shown for label, *shown in rows}


@pytest.fixture(scope="module")
def diagram():
    return read_sld(CASES / "sld" / "eight_coupled_lines.sld")


def test_there_are_eight_dynamic_and_six_iec_reports():
    assert (len(REPORTED), len(IEC)) == (14, 6)


@pytest.mark.parametrize("case", REPORTED)
def test_the_currents_are_those_of_elplek(diagram, case):
    mine = _currents(diagram, case)
    for label, shown in _rows(case).items():
        assert _agrees(mine[label], shown), (label, mine[label], shown)


# the fault, peak and breaking currents were not in the first IEC report
@pytest.mark.parametrize("case", [c for c in IEC if "Peak current" in REPORTED[c]])
def test_the_iec_fault_peak_and_breaking_currents_are_those_of_elplek(diagram, case):
    place, _, fault_type, *_ = case.split()
    solution = solve_sld_iec_fault(_with_fault_at(diagram, place), fault_type).solution
    lines = REPORTED[case].splitlines()
    first = next(n for n, line in enumerate(lines) if "of the short circuit(s)" in line)
    assert _agrees(solution.fault.phase_currents, lines[first + 2].split())
    for value, label in ((solution.peak_current, "Ip"), (solution.breaking_current, "Ib")):
        shown = re.search(rf"{label} =\s*(\S+)", REPORTED[case]).group(1)
        assert abs(value - float(shown)) <= _half_unit(shown), (label, shown)


def test_the_couplings_of_lines_5_to_8_count(diagram):
    """Without them, no earth fault agrees."""
    lines = diagram.find("MU1")
    names = SLD_PARAMETERS[lines.kind][0]
    values = list(lines.parameters)
    # the pairs come in the order 1-2, 1-3, 2-3, 1-4...: six are among lines 1 to 4
    for pair in range(6, 28):
        for offset in (1, 2):  # rm0 and xm0, after the length
            values[names.index(f"p{2 + 3 * pair + offset}")] = 0.0
    loose = _changed(diagram, lines, parameters=tuple(values))
    for case in REPORTED:
        if "ground" in case:
            mine = _currents(loose, case)
            rows = _rows(case)
            assert not all(_agrees(mine[label], rows[label]) for label in rows), case
