"""Dynamic faults on coupled lines of two voltages, beside a line earthed at both ends.

coupled_lines_two_voltages.sld was written by the port. Three groups of three coupled lines
follow each other: MR is drawn to the right, MU upwards and ML to the left, the directions of
the symbol that were not compared before. In each group one line is of 20 kV, one of 45 kV and
the third is earthed at both ends, so that it carries only what the others induce. In ML the
45 kV line is the first. A generator and a motor are at the two voltages.

Elplek 0.9945 calculated ten faults, one of them from its load flow and read at 0 and 0.1 s;
the fault symbol was dragged there, and the file was not saved.
`exports/coupled_lines_two_voltages_reports.txt` has the reports. The port's values were written
down first, and the port was not changed.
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
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(CASES))
from compare_sld_dynamic_ex3 import _at  # noqa: E402

PLACES = {
    "C": (496, 400),
    "D": (496, 432),
    "K": (432, 304),
    "F": (544, 208),
    "MR_line_1": (416, 400),
    "MU_line_2": (592, 352),
    "ML_line_1": (480, 208),
}
CURRENT_TRANSFORMERS = ["CA", "CB", "CR", "CG", "CM", "CC", "CD", "CU", "CE", "CF", "CL"]
EARTHED_LINES = ("CR", "CU", "CL")
SHOWN_AS_ZERO = 0.1  # A, ``smalcur`` of ``OutputCurrents``
RELATIVE = 2e-5  # of the largest current of the report


def _reports() -> dict[str, dict[str, list[str]]]:
    path = CASES / "exports" / "coupled_lines_two_voltages_reports.txt"
    parts = re.split(r"^== (.+)\n", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
    result = {}
    for case, text in zip(parts[1::2], parts[2::2], strict=True):
        rows = [row.split() for row in text.splitlines() if re.match(r"C[A-Z] ", row)]
        assert [row[0] for row in rows] == CURRENT_TRANSFORMERS
        assert ("time = 0.1 s" in text) == case.endswith("at 0.1 s")
        result[case] = {label: shown for label, *shown in rows}
    return result


REPORTED = _reports()


def _currents(diagram, case) -> dict[str, list[complex]]:
    place, state, fault_type, _, time, _ = case.split()
    short = next(c for c in diagram.components if c.kind == "Short Circuit")
    (x, y), (to_x, to_y) = short.points[0], PLACES[place]
    moved = replace(short, left=short.left + to_x - x, top=short.top + to_y - y)
    diagram = replace(
        diagram, components=tuple(moved if c is short else c for c in diagram.components)
    )
    flow = {"load_flow": solve_sld_load_flow(diagram)} if state == "load_flow" else {}
    result = solve_sld_dynamic_fault(diagram, fault_type, **flow)
    return {
        label: [
            rect(size, radians(angle))
            for size, angle in _at(result.times, result.currents(label), float(time))
        ]
        for label in CURRENT_TRANSFORMERS
    }


def _agrees(mine, rows) -> bool:
    largest = max(abs(current) for phases in mine.values() for current in phases)
    for label, shown in rows.items():
        parts = [part for current in mine[label] for part in (current.real, current.imag)]
        for value, digits in zip(parts, shown, strict=True):
            half = SHOWN_AS_ZERO if digits == "0" else 10.0 ** -len(digits.partition(".")[2]) / 2
            if abs(value - float(digits)) > half + RELATIVE * largest:
                return False
    return True


@pytest.fixture(scope="module")
def diagram():
    return read_sld(CASES / "sld" / "coupled_lines_two_voltages.sld")


def test_there_are_eleven_reports():
    assert len(REPORTED) == 11
    assert {case.split()[0] for case in REPORTED} == set(PLACES)


@pytest.mark.parametrize("case", REPORTED)
def test_the_currents_are_those_of_elplek(diagram, case):
    assert _agrees(_currents(diagram, case), REPORTED[case])


def test_the_earthed_lines_carry_only_what_is_induced(diagram):
    """More than 70 A in this earth fault, and nothing in a three-phase one."""
    for case, limit in (
        ("D nominal double_line_to_ground_ab at 0 s", 70),
        ("K nominal three_phase at 0 s", 0),
    ):
        for label in EARTHED_LINES:
            a, b, c = _currents(diagram, case)[label]
            assert a == pytest.approx(b, abs=1e-6)
            assert a == pytest.approx(c, abs=1e-6)
            assert abs(a) > limit if limit else abs(a) < 1e-6


@pytest.mark.parametrize("group", ["MR", "MU", "ML"])
def test_the_coupling_between_the_voltages_counts(diagram, group):
    """Without that of lines 1 and 2 in one group, no fault at K to earth agrees."""
    lines = diagram.find(group)
    names = SLD_PARAMETERS[lines.kind][0]
    values = list(lines.parameters)
    for name in ("p3", "p4"):  # rm0 and xm0 of the first pair
        values[names.index(name)] = 0.0
    loose = replace(lines, parameters=tuple(values))
    changed = replace(
        diagram, components=tuple(loose if c is lines else c for c in diagram.components)
    )
    case = "K nominal single_line_to_ground at 0 s"
    assert not _agrees(_currents(changed, case), REPORTED[case])
