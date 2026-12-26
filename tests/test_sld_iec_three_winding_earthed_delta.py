"""IEC 60909 faults with an earthed feeder on the delta side of a three-winding transformer.

iec_three_winding_earthed_delta.sld is iec_three_winding_system_voltages.sld with a 10 kV
feeder on the delta bus B3, whose zero-sequence impedance earths that bus. The port wrote it,
and Elplek 0.9945 opened it and calculated, with the button "IEC 60909", a line-to-earth
fault on B1 (110 kV), a line-to-earth and a line-to-line-to-earth fault on B2 (20 kV), and a
three-phase, a line-to-earth and a line-to-line-to-earth fault on B3; the short circuit was
dragged there on the screen and the file was not saved.

`exports/iec_three_winding_earthed_delta_reports.txt` has Elplek's reports, copied from its
report window. The port's values were written down before they were read, and all agree
within half a unit of the last digit shown, Ip and Ib as well.

Without the feeder the line-to-earth fault on B3 has no current; with it 14.3 kA. In that
fault Elplek shows zero-sequence currents on the two wye sides, which a delta winding cannot
pass (``SOURCE_MAP.md``, "Three-winding transformers"); the port reproduces them.
"""

from __future__ import annotations

import re
import warnings
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_three_winding_earthed_delta.sld"
REPORTS = CASES / "exports" / "iec_three_winding_earthed_delta_reports.txt"
FAULT_TYPES = {
    "three_phase": "three_phase",
    "single_line_to_ground": "single_line_to_ground",
    "double_line_to_ground": "double_line_to_ground_ab",
}
CURRENT_TRANSFORMERS = ("CT1", "CT2", "CT3")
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
        if len(words) == 8 and words[0] in CURRENT_TRANSFORMERS:
            rows[words[0]] = words[1:7]
    return rows


def _half_unit(shown: str) -> float:
    match = NUMBER.match(shown)
    assert match, shown
    return 10.0 ** (int(match.group(3) or 0) - len(match.group(2) or "")) / 2


def _fault(diagram, key):
    bus, name = key
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return solve_sld_iec_fault(diagram, FAULT_TYPES[name], fault_at=bus)


@pytest.fixture(scope="module")
def diagram():
    return read_sld(DIAGRAM)


def test_the_reports_are_those_expected():
    assert sorted(REPORTED) == sorted(
        [
            ("B1", "single_line_to_ground"),
            ("B2", "single_line_to_ground"),
            ("B2", "double_line_to_ground"),
            ("B3", "three_phase"),
            ("B3", "single_line_to_ground"),
            ("B3", "double_line_to_ground"),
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


def test_elplek_shows_zero_sequence_currents_on_the_wye_sides():
    """CT1 and CT2 carry a zero sequence for an earth fault on the delta bus.

    The delta winding passes no zero sequence, so these currents are not physical: they
    come from the term of the delta voltage that ``TrfYYDzero`` leaves in the equation of
    winding 2. Their size shows that the comparison above includes that term.
    """
    rows = _rows(REPORTED[("B3", "single_line_to_ground")])
    for label in ("CT1", "CT2"):
        parts = [float(digits) for digits in rows[label]]
        zero = complex(sum(parts[0::2]), sum(parts[1::2])) / 3
        assert abs(zero) > 100, (label, zero)
