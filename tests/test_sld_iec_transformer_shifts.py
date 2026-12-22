"""IEC 60909 faults with the other values of "+30?" of two-winding transformers, with Elplek.

iec_transformer_shifts.sld has ten power stations on one 110 kV bus, five with a Y-D
transformer ("+30?" = 1, 3, 7, 9 and 11) and five with a D-Y one (3, 5, 7, 9 and 11), and a
current transformer on the generator's side of each. The port wrote the file, and Elplek 0.9945
opened it and calculated eight faults with the button "IEC 60909"; the short circuit was
dragged on the screen and the file was not saved. "+30?" = 0 of both connections, 1 of D-Y and
5 of Y-D are in other comparisons.

`exports/iec_transformer_shifts_reports.txt` has Elplek's reports, copied from its report
window. The port's values were written down before they were read. They agree within half a
unit of the last digit shown and 4e-5 of the largest current in the row (at most 1.8 A, in a
current of 49 kA); the limit is that of iec_synchronous_motor_ends_station.sld.
"""

from __future__ import annotations

import dataclasses
import re
import warnings
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_transformer_shifts.sld"
REPORTS = CASES / "exports" / "iec_transformer_shifts_reports.txt"
FAULT_TYPES = {
    "three_phase": "three_phase",
    "single_line_to_ground": "single_line_to_ground",
    "line_to_line": "line_to_line_ab",
    "double_line_to_ground": "double_line_to_ground_ab",
}
# The transformers TY1 to TD11, each named after its connection and "+30?"
SHIFTS = {f"Y{shift}": shift for shift in (1, 3, 7, 9, 11)}
SHIFTS |= {f"D{shift}": shift for shift in (3, 5, 7, 9, 11)}
CURRENT_TRANSFORMERS = tuple(f"C{name}" for name in SHIFTS)
NUMBER = re.compile(r"-?(\d+)(?:\.(\d+))?(?:E([-+]?\d+))?$")
RELATIVE = 1e-4


def _reports() -> dict[tuple[str, str], str]:
    # Git may check the file out with CRLF
    text = REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== fault on (\w+): (\w+)\n", text, flags=re.MULTILINE)
    return {(bus, name): body for bus, name, body in zip(parts[1::3], parts[2::3], parts[3::3])}


REPORTED = _reports()


def _rows(report: str) -> dict[str, list[str]]:
    """The six numbers of the fault current and of each current transformer."""
    lines = report.splitlines()
    first = next(n for n, line in enumerate(lines) if "of the short circuit(s)" in line)
    rows = {"fault": lines[first + 2].split()}
    for line in lines:
        words = line.split()
        if len(words) == 8 and words[0] in CURRENT_TRANSFORMERS:
            rows[words[0]] = words[1:7]
    return rows


def _half_unit(shown: str) -> float:
    match = NUMBER.match(shown)
    assert match, shown
    return 10.0 ** (int(match.group(3) or 0) - len(match.group(2) or "")) / 2


def _shown(report: str, label: str) -> str:
    return re.search(rf"{label} =\s*(\S+)", report).group(1)


def _fault(diagram, key):
    bus, name = key
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return solve_sld_iec_fault(diagram, FAULT_TYPES[name], fault_at=bus)


def _peak_agrees(value: float, shown: str) -> bool:
    return abs(value - float(shown)) <= _half_unit(shown) + RELATIVE * value


@pytest.fixture(scope="module")
def diagram():
    return read_sld(DIAGRAM)


def test_the_reports_are_those_expected():
    assert sorted(REPORTED) == sorted(
        [
            ("B3", "three_phase"),
            ("B3", "line_to_line"),
            ("B3", "single_line_to_ground"),
            ("BY9", "three_phase"),
            ("BY9", "line_to_line"),
            ("BD3", "three_phase"),
            ("BD3", "single_line_to_ground"),
            ("BD3", "double_line_to_ground"),
        ]
    )


def _with_shift(diagram, name, shift):
    unit = diagram.find(f"T{name}")
    values = list(unit.parameters)
    place = SLD_PARAMETERS[unit.kind][0].index("+30?")
    assert values[place] == SHIFTS[name]
    values[place] = shift
    changed = dataclasses.replace(unit, parameters=tuple(values))
    components = tuple(changed if item is unit else item for item in diagram.components)
    return dataclasses.replace(diagram, components=components)


def _assert_agrees(fault, report):
    solution = fault.solution
    mine = {"fault": solution.fault.phase_currents}
    mine.update({label: fault[label][0] for label in CURRENT_TRANSFORMERS})
    rows = _rows(report)
    assert sorted(rows) == sorted(mine)
    for label, shown in rows.items():
        largest = max(abs(current) for current in mine[label])
        parts = [part for current in mine[label] for part in (current.real, current.imag)]
        for part, digits in zip(parts, shown, strict=True):
            limit = _half_unit(digits) + RELATIVE * largest
            assert abs(part - float(digits)) <= limit, (label, part, digits)
    assert _peak_agrees(solution.peak_current, _shown(report, "Ip"))
    assert _peak_agrees(solution.breaking_current, _shown(report, "Ib"))


@pytest.mark.parametrize("key", sorted(REPORTED), ids=" ".join)
def test_a_fault_reproduces_elplek(diagram, key):
    _assert_agrees(_fault(diagram, key), REPORTED[key])


@pytest.mark.parametrize("name", SHIFTS)
def test_any_other_shift_fails(diagram, name):
    key = ("B3", "three_phase")
    for shift in {0, 1, 3, 5, 7, 9, 11} - {SHIFTS[name]}:
        # 0 is -30 degrees, as 11
        if {shift, SHIFTS[name]} == {0, 11}:
            continue
        with pytest.raises(AssertionError):
            _assert_agrees(_fault(_with_shift(diagram, name, shift), key), REPORTED[key])
