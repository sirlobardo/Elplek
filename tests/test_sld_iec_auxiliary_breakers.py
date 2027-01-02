"""IEC 60909 faults behind breakers and relays on the branches to auxiliary transformers.

iec_auxiliary_breakers.sld has one power station with two generators on the bus BB. Four
branches lead from it to auxiliary transformers, through a closed breaker Q1, a closed
breaker-2 Q2, an open breaker Q3 at the end of a wire, and a relay R4 in series. A PGQ relay is
connected to the first branch. The port wrote the file, and Elplek 0.9945 opened it and
calculated seven faults with the button "IEC 60909"; the short circuit was dragged on the
screen and the file was not saved.

Only the breaker or the relay is between the bus and a fault at Q1, Q2 or R4, so that these
faults show that Elplek counts each of them as a part of the branch (``FictiveVoltages``), and
changes KT. The wire that ends at the open breaker is not a branch.

`exports/iec_auxiliary_breakers_reports.txt` has Elplek's reports, copied from its report
window. The port's values were written down before they were read. They agree within half a
unit of the last digit shown and 5e-5 of the largest current in the row (at most 0.2 A, in a
current of 118 kA); the limit is that of iec_synchronous_motor_ends_station.sld.
"""

from __future__ import annotations

import dataclasses
import re
import warnings
from pathlib import Path

import pytest

from elplek import sld_iec60909
from elplek.sld import read_sld
from elplek.sld_iec60909 import sld_iec_network, solve_sld_iec_fault

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_auxiliary_breakers.sld"
REPORTS = CASES / "exports" / "iec_auxiliary_breakers_reports.txt"
# Where the short circuit was dragged to: a bus, or the far end of Q1, Q2 and R4 seen from the
# bus BB, or the near end of the open breaker Q3
PLACES = {
    "B3": (400, 144),
    "BB": (672, 240),
    "Q1": (640, 272),
    "Q2": (704, 272),
    "Q3": (768, 272),
    "R4": (832, 240),
}
AT_AUXILIARY = ("Q1", "Q2", "R4")
CURRENT_TRANSFORMERS = ("CT", "CA1", "CA2", "CA3", "CA4")
NUMBER = re.compile(r"-?(\d+)(?:\.(\d+))?(?:E([-+]?\d+))?$")
RELATIVE = 1e-4


def _reports() -> dict[tuple[str, str], str]:
    # Git may check the file out with CRLF
    text = REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== fault (?:on|at) (\w+): (\w+)\n", text, flags=re.MULTILINE)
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


def _with_fault_at(diagram, place):
    short = next(item for item in diagram.components if item.kind == "Short Circuit")
    (x, y), (to_x, to_y) = short.points[0], PLACES[place]
    moved = dataclasses.replace(short, left=short.left + to_x - x, top=short.top + to_y - y)
    components = tuple(moved if item is short else item for item in diagram.components)
    return dataclasses.replace(diagram, components=components)


def _fault(diagram, key):
    place, name = key
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return solve_sld_iec_fault(_with_fault_at(diagram, place), name)


def _peak_agrees(value: float, shown: str) -> bool:
    return abs(value - float(shown)) <= _half_unit(shown) + RELATIVE * value


@pytest.fixture(scope="module")
def diagram():
    return read_sld(DIAGRAM)


def test_the_reports_are_those_expected():
    assert sorted(REPORTED) == sorted(
        [
            ("B3", "three_phase"),
            ("BB", "three_phase"),
            ("Q1", "three_phase"),
            ("Q1", "single_line_to_ground"),
            ("Q2", "three_phase"),
            ("Q3", "three_phase"),
            ("R4", "three_phase"),
        ]
    )


@pytest.mark.parametrize("place", sorted(PLACES))
def test_a_fault_behind_a_breaker_or_a_relay_is_at_an_auxiliary(diagram, place):
    network = sld_iec_network(_with_fault_at(diagram, place))
    assert network.fault_at_auxiliary is (place in AT_AUXILIARY)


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


# Away from the generators it makes no difference
@pytest.mark.parametrize("key", [key for key in sorted(REPORTED) if key[0] != "B3"], ids=" ".join)
def test_the_other_place_of_the_fault_fails(diagram, monkeypatch, key):
    place = sld_iec60909._at_auxiliary
    monkeypatch.setattr(sld_iec60909, "_at_auxiliary", lambda *given: not place(*given))
    with pytest.raises(AssertionError):
        _assert_agrees(_fault(diagram, key), REPORTED[key])
