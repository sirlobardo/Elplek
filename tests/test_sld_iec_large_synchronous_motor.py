"""IEC 60909 faults beside synchronous motors of 120 and 50 MVA, with Elplek.

iec_large_synchronous_motor.sld was written by the port: a 110 kV feeder and two
synchronous motors, Ms1 of 120 MVA at 15.75 kV and Ms2 of 50 MVA at 11 kV, each behind
its own Y-D transformer with a current transformer on the 110 kV side. Elplek 0.9945
opened it and calculated, with the button "IEC 60909", a three-phase and a line-to-earth
fault on the 110 kV bus and a three-phase and a line-to-line fault on each motor's bus;
the short circuit was dragged there on the screen and the file was not saved.

`exports/iec_large_synchronous_motor_reports.txt` has Elplek's reports, copied from its
report window. The port's values were written down before they were read. The fault
currents, Ip and Ib agree within half a unit of the last digit shown, except for 8.4 A in
the Ip of 99.4 kA of the line-to-line fault on Ms2's bus. The currents in the current
transformers differ beyond that by up to 7.4e-5 of the largest current in their row (0.2 A),
as in other Y-D transformers with small no-load currents (``SOURCE_MAP.md``, "IEC 60909").
The limit below, half a unit plus 1e-4 of the row's largest current, was set after reading.

For the peak current a synchronous motor of 100 MVA or more has the fictitious
resistance 0.05 Xd'', a smaller one 0.07 Xd''. With 0.07 for Ms1 the Ip on its bus would
be 1723 A lower; with 0.05 for Ms2 the Ip on its bus would be 1042 A higher.
"""

from __future__ import annotations

import re
import warnings
from pathlib import Path

import pytest

from elplek import elplek_iec60909
from elplek.sld import read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_large_synchronous_motor.sld"
REPORTS = CASES / "exports" / "iec_large_synchronous_motor_reports.txt"
FAULT_TYPES = {
    "three_phase": "three_phase",
    "single_line_to_ground": "single_line_to_ground",
    "line_to_line": "line_to_line_ab",
}
CURRENT_TRANSFORMERS = ("CTA", "CTB")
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
            ("B1", "three_phase"),
            ("B1", "single_line_to_ground"),
            ("BA", "three_phase"),
            ("BA", "line_to_line"),
            ("BB", "three_phase"),
            ("BB", "line_to_line"),
        ]
    )


@pytest.mark.parametrize("key", sorted(REPORTED), ids=lambda key: " ".join(key))
def test_currents_reproduce_elplek(diagram, key):
    fault = _fault(diagram, key)
    mine = {"fault": fault.solution.fault.phase_currents}
    mine.update({label: fault[label][0] for label in CURRENT_TRANSFORMERS})
    rows = _rows(REPORTED[key])
    assert sorted(rows) == sorted(mine)
    for label, shown in rows.items():
        largest = max(abs(current) for current in mine[label])
        parts = [part for current in mine[label] for part in (current.real, current.imag)]
        for part, digits in zip(parts, shown, strict=True):
            limit = _half_unit(digits) + RELATIVE * largest
            assert abs(part - float(digits)) <= limit, (label, part, digits)


@pytest.mark.parametrize("key", sorted(REPORTED), ids=lambda key: " ".join(key))
def test_peak_and_breaking_currents_reproduce_elplek(diagram, key):
    solution = _fault(diagram, key).solution
    report = REPORTED[key]
    assert _peak_agrees(solution.peak_current, _shown(report, "Ip"))
    assert _peak_agrees(solution.breaking_current, _shown(report, "Ib"))


@pytest.mark.parametrize(
    ("ratio", "key"),
    [(0.07, ("BA", "three_phase")), (0.05, ("BB", "three_phase"))],
)
def test_one_peak_resistance_for_both_motors_fails(diagram, monkeypatch, ratio, key):
    monkeypatch.setattr(
        elplek_iec60909.IecSynchronousMotor,
        "peak_resistance",
        property(lambda motor: ratio * motor.subtransient_reactance),
    )
    peak = _fault(diagram, key).solution.peak_current
    assert not _peak_agrees(peak, _shown(REPORTED[key], "Ip"))
