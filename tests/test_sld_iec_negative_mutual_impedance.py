"""IEC 60909 faults on coupled lines with negative mutual impedances, with Elplek.

iec_negative_mutual_impedance.sld was written by the port. It has the network of the
coupled lines in `compare_sld_iec60909_fault.py`, two 20 kV feeders F8 and F9 joined by a
"Mutual impedance" of three lines. The mutual reactance of lines 1 and 2 is negative, for
lines 1 and 3 the resistance and the reactance are, and lines 2 and 3 keep positive ones.
A current transformer at each feeder shows how the current divides. Elplek 0.9945 opened
it and calculated, with the button "IEC 60909", line-to-earth faults at the middle of lines
1 and 2 and on F9's bus, and a line-line-earth fault at the middle of line 3; the short
circuit was dragged there on the screen and the file was not saved.

`exports/iec_negative_mutual_impedance_reports.txt` has Elplek's report of each fault,
copied from its report window. The port's values were written down before they were read,
and all agree within half a unit of the last digit shown, Ip and Ib as well.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import replace
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_negative_mutual_impedance.sld"
REPORTS = CASES / "exports" / "iec_negative_mutual_impedance_reports.txt"
FAULT_TYPES = {
    "single_line_to_ground": "single_line_to_ground",
    "double_line_to_ground": "double_line_to_ground_ab",
}
# where the short circuit is: the middle of a line, or the downstream end of line 1
PLACES = {"line 1": (0, 2), "line 2": (1, 2), "line 3": (2, 2), "F9's bus": (0, 1)}
CURRENT_TRANSFORMERS = ("CT8", "CT9")
NUMBER = re.compile(r"-?(\d+)(?:\.(\d+))?(?:E([-+]?\d+))?$")


def _reports() -> dict[tuple[str, str], str]:
    # Git may check the file out with CRLF
    text = REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== fault on (.+): (\w+)\n", text, flags=re.MULTILINE)
    return {(place, name): body for place, name, body in zip(parts[1::3], parts[2::3], parts[3::3])}


REPORTED = _reports()


def _rows(report: str) -> dict[str, list[str]]:
    """The six numbers of the fault current and of each current transformer."""
    lines = report.splitlines()
    first = next(n for n, line in enumerate(lines) if "of the short circuit(s)" in line)
    rows = {"fault": lines[first + 2].split()}
    for line in lines:
        words = line.split()
        # a later table repeats the labels with the sequence currents
        if len(words) == 8 and words[0] in CURRENT_TRANSFORMERS:
            rows.setdefault(words[0], words[1:7])
    return rows


def _half_unit(shown: str) -> float:
    match = NUMBER.match(shown)
    assert match, shown
    return 10.0 ** (int(match.group(3) or 0) - len(match.group(2) or "")) / 2


def _short_at(diagram, place: str):
    """The diagram with its short circuit moved to a place."""
    line, terminal = PLACES[place]
    x, y = diagram.find("MU1").points[5 * line + terminal]
    short = next(c for c in diagram.components if c.symbol == "Short_d_img")
    dx, dy = x - short.points[0][0], y - short.points[0][1]
    moved = replace(short, left=short.left + dx, top=short.top + dy)
    components = tuple(moved if c is short else c for c in diagram.components)
    return replace(diagram, components=components)


def _fault(diagram, key):
    place, name = key
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return solve_sld_iec_fault(_short_at(diagram, place), FAULT_TYPES[name])


def _agrees(diagram, key) -> bool:
    fault = _fault(diagram, key)
    mine = {"fault": fault.solution.fault.phase_currents}
    mine.update({label: fault[label][0] for label in CURRENT_TRANSFORMERS})
    for label, shown in _rows(REPORTED[key]).items():
        parts = [part for current in mine[label] for part in (current.real, current.imag)]
        if any(abs(p - float(s)) > _half_unit(s) for p, s in zip(parts, shown, strict=True)):
            return False
    return True


@pytest.fixture(scope="module")
def diagram():
    return read_sld(DIAGRAM)


def test_the_reports_are_those_expected():
    assert sorted(REPORTED) == sorted(
        [
            ("line 1", "single_line_to_ground"),
            ("line 2", "single_line_to_ground"),
            ("line 3", "double_line_to_ground"),
            ("F9's bus", "single_line_to_ground"),
        ]
    )


def test_the_short_circuit_drawn_is_at_the_middle_of_line_1(diagram):
    assert _short_at(diagram, "line 1") == diagram


@pytest.mark.parametrize("key", sorted(REPORTED), ids=lambda key: " ".join(key))
def test_currents_reproduce_elplek(diagram, key):
    fault = _fault(diagram, key)
    mine = {"fault": fault.solution.fault.phase_currents}
    mine.update({label: fault[label][0] for label in CURRENT_TRANSFORMERS})
    rows = _rows(REPORTED[key])
    assert sorted(rows) == sorted(mine)
    for label, shown in rows.items():
        parts = [part for current in mine[label] for part in (current.real, current.imag)]
        for part, digits in zip(parts, shown, strict=True):
            assert abs(part - float(digits)) <= _half_unit(digits), (label, part, digits)


@pytest.mark.parametrize("key", sorted(REPORTED), ids=lambda key: " ".join(key))
def test_peak_and_breaking_currents_reproduce_elplek(diagram, key):
    solution = _fault(diagram, key).solution
    report = REPORTED[key]
    for value, label in ((solution.peak_current, "Ip"), (solution.breaking_current, "Ib")):
        shown = re.search(rf"{label} =\s*(\S+)", report).group(1)
        assert abs(value - float(shown)) <= _half_unit(shown), (label, shown)


def test_the_signs_of_the_mutual_impedances_count(diagram):
    """With the same mutual impedances made positive, no fault agrees."""
    lines = diagram.find("MU1")
    names = SLD_PARAMETERS[lines.kind][0]
    values = list(lines.parameters)
    # rm0 and xm0 come after the length of each pair, 1-2, 1-3 and 2-3
    places = [names.index(f"p{2 + 3 * pair + offset}") for pair in range(3) for offset in (1, 2)]
    assert [values[place] for place in places] == [0.1, -0.3, -0.05, -0.2, 0.15, 0.5]
    for place in places:
        values[place] = abs(values[place])
    positive = replace(lines, parameters=tuple(values))
    changed = replace(
        diagram, components=tuple(positive if c is lines else c for c in diagram.components)
    )
    for key in REPORTED:
        assert _agrees(diagram, key)
        assert not _agrees(changed, key)
