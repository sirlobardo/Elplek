"""IEC 60909 faults beside a three-winding transformer whose Vs1 is 1000 V, with Elplek.

iec_three_winding_low_voltage_primary.sld was written by the port. It is
iec_three_winding_system_voltages.sld with a primary at low voltage: the Y-Y-D transformer
of 2 MVA is rated 1050 V / 21 kV / 10.5 kV, its system voltages are 1000 V / 20 kV / 10 kV,
and the feeder on the primary bus has 1000 V. Elplek 0.9945 opened it and calculated, with
the button "IEC 60909", a three-phase and a line-to-earth fault on the 1000 V and the 20 kV
bus and a three-phase and a line-to-line fault on the 10 kV bus; the short circuit was
dragged there on the screen and the file was not saved.

`exports/iec_three_winding_low_voltage_primary_reports.txt` has Elplek's report of each
fault, copied from its report window. The port's values were written down before they were
read, and all agree within half a unit of the last digit shown, Ip and Ib as well.

KT takes c from the lower of Vs1 and the rated voltage of side 2. Vs1 = 1000 V gives the
low-voltage c of 1.05, where the rated 1050 V would give 1.1. The feeder at 1000 V also
has c = 1.05, and so have the faults on its bus: c is 1.1 only above 1000 V.
"""

from __future__ import annotations

import re
from dataclasses import replace
import warnings
from pathlib import Path

import pytest

from elplek import elplek_iec60909
from elplek.elplek_iec60909 import IecThreeWindingTransformer
from elplek.sld import read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_three_winding_low_voltage_primary.sld"
REPORTS = CASES / "exports" / "iec_three_winding_low_voltage_primary_reports.txt"
FAULT_TYPES = {
    "three_phase": "three_phase",
    "single_line_to_ground": "single_line_to_ground",
    "line_to_line": "line_to_line_ab",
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
        # a later table repeats the labels with the sequence currents
        if len(words) == 8 and words[0] in CURRENT_TRANSFORMERS:
            rows.setdefault(words[0], words[1:7])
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
            ("B1", "three_phase"),
            ("B1", "single_line_to_ground"),
            ("B2", "three_phase"),
            ("B2", "single_line_to_ground"),
            ("B3", "three_phase"),
            ("B3", "line_to_line"),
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


def _three_phase_on_b3_agrees(diagram) -> bool:
    key = ("B3", "three_phase")
    shown = _rows(REPORTED[key])["fault"]
    current = _fault(diagram, key).solution.fault.phase_currents[0]
    return all(
        abs(part - float(digits)) <= _half_unit(digits)
        for part, digits in zip((current.real, current.imag), shown[:2])
    )


def test_kt_takes_c_from_vs1(diagram, monkeypatch):
    """With the rated 1050 V in place of Vs1, c is 1.1 and the fault on B3 changes."""
    assert _three_phase_on_b3_agrees(diagram)
    rated = IecThreeWindingTransformer.correction_factors.fget

    def without_vs1(self):
        return rated(replace(self, primary_system_voltage=None))

    monkeypatch.setattr(IecThreeWindingTransformer, "correction_factors", property(without_vs1))
    assert not _three_phase_on_b3_agrees(diagram)


def test_c_is_low_voltage_at_1000_v(diagram, monkeypatch):
    """Taking 1000 V as high voltage changes the faults on the 1000 V bus."""
    factor = elplek_iec60909.iec_voltage_factor
    monkeypatch.setattr(
        elplek_iec60909, "iec_voltage_factor", lambda v: 1.1 if v >= 1000 else factor(v)
    )
    key = ("B1", "three_phase")
    shown = _rows(REPORTED[key])["fault"]
    current = _fault(diagram, key).solution.fault.phase_currents[0]
    assert abs(current.imag - float(shown[1])) > _half_unit(shown[1])
