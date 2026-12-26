"""IEC 60909 faults with two power stations, one of them with two generators, with Elplek.

iec_power_stations.sld was written by the port: a 110 kV bus with a feeder and two power
stations, A with two generators of 50 MVA and B with one of 100 MVA, each behind a step-up
transformer of 100 MVA with a current transformer on its 110 kV side. Elplek 0.9945 opened it
and calculated, with the button "IEC 60909", the four faults on the 110 kV bus and the
three-phase and line-to-line faults on the generator bus of each station; the short circuit
was dragged there on the screen and the file was not saved. Earth faults on a generator bus
have no current: the stations' low-voltage windings are deltas.

`exports/iec_power_stations_reports.txt` has Elplek's report of each fault, copied from its
report window. The port's values were written down before they were read. They agree within
half a unit of the last digit shown, or 3e-5 of the largest current of the row: CTA's
currents in the faults on the 110 kV bus differ by up to 0.06 A in 2500 A, a part of the
size that the comparison of power stations in `compare_sld_iec60909_fault.py` allows.

The faults on the 110 kV bus check KS with two generators, whose xd'' Elplek divides by their
number; without that, CTA's current would change by 15 A. The faults on a generator bus check
that every station of the network then has KT = 1 and the ordinary Kg.
"""

from __future__ import annotations

import re
import warnings
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_power_stations.sld"
REPORTS = CASES / "exports" / "iec_power_stations_reports.txt"
FAULT_TYPES = {
    "three_phase": "three_phase",
    "line_to_line": "line_to_line_ab",
    "single_line_to_ground": "single_line_to_ground",
    "double_line_to_ground": "double_line_to_ground_ab",
}
NUMBER = re.compile(r"-?(\d+)(?:\.(\d+))?(?:E([-+]?\d+))?$")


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
        if len(words) == 8 and words[0] in ("CTA", "CTB"):
            rows[words[0]] = words[1:7]
    return rows


def _unit(shown: str) -> float:
    match = NUMBER.match(shown)
    assert match, shown
    return 10.0 ** (int(match.group(3) or 0) - len(match.group(2) or ""))


@pytest.fixture(scope="module")
def diagram():
    return read_sld(DIAGRAM)


def test_the_reports_are_those_expected():
    assert sorted(REPORTED) == sorted(
        [("B3", name) for name in FAULT_TYPES]
        + [(bus, name) for bus in ("BA", "BB") for name in ("three_phase", "line_to_line")]
    )


@pytest.mark.parametrize("key", sorted(REPORTED), ids=lambda key: " ".join(key))
def test_currents_reproduce_elplek(diagram, key):
    bus, name = key
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fault = solve_sld_iec_fault(
            diagram, FAULT_TYPES[name], fault_at=None if bus == "B3" else bus
        )
    mine = {
        "fault": fault.solution.fault.phase_currents,
        "CTA": fault["CTA"][0],
        "CTB": fault["CTB"][0],
    }
    rows = _rows(REPORTED[key])
    assert sorted(rows) == ["CTA", "CTB", "fault"]
    for label, shown in rows.items():
        parts = [part for current in mine[label] for part in (current.real, current.imag)]
        largest = max(abs(part) for part in parts)
        for part, digits in zip(parts, shown, strict=True):
            limit = _unit(digits) / 2 + 3e-5 * largest
            assert abs(part - float(digits)) <= limit, (label, part, digits)


@pytest.mark.parametrize("key", sorted(REPORTED), ids=lambda key: " ".join(key))
def test_peak_and_breaking_currents_reproduce_elplek(diagram, key):
    bus, name = key
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        solution = solve_sld_iec_fault(
            diagram, FAULT_TYPES[name], fault_at=None if bus == "B3" else bus
        ).solution
    report = REPORTED[key]
    for value, label in ((solution.peak_current, "Ip"), (solution.breaking_current, "Ib")):
        shown = re.search(rf"{label} =\s*(\S+)", report).group(1)
        assert abs(value - float(shown)) <= _unit(shown) / 2 + 3e-5 * value, (label, shown)
