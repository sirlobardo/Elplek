"""IEC 60909 faults with nothing connected to an autotransformer's tertiary.

iec_autotransformer_open_tertiary_d.sld and ..._y.sld are the autotransformer case of
``compare_sld_iec60909_fault.py`` without the synchronous motor MS2 on the tertiary, whose
terminal is left free; the tertiary is a delta in one file and a wye in the other. The port
wrote them. Each was opened in Elplek and calculated with the button "IEC 60909": a
three-phase and a line-to-earth fault on B3 (20 kV) and on the 6 kV bus of G1, the short
circuit dragged there on the screen; the files were not saved.

Elplek 0.995, the executable of the source the port follows (``Imagopro.exe`` in
``elpleksource.zip``), gave `exports/iec_autotransformer_open_tertiary_reports.txt`. The
port's values were written down before they were read, and all agree within half a unit of
the last digit shown, Ip and Ib as well.

Elplek 0.9945, which calculated every other case of this repository, gave other values:
`exports/iec_autotransformer_open_tertiary_0.9945_reports.txt`. Its three-phase currents are
the same for the delta and the wye. All its values fit an autotransformer of two windings
whose common winding is 0.01 + j 0.01 ohm in place of the Z2 given, 3 Zn added to it in the
zero sequence, and with a delta the balance of ampere-turns left out of the zero sequence.
0.01 ohm is what ``AutoTrafoImp`` gives that winding in the 0.995 source, called only from
the old autotransformer without a tertiary, which that source has commented out. Why 0.9945
takes that model here was not found; the port keeps the 0.995 calculation.
"""

from __future__ import annotations

import re
import warnings
from pathlib import Path

import numpy as np
import pytest

from elplek.elplek_iec60909 import IecAutotransformer
from elplek.sld import read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAMS = {
    tertiary: CASES / "sld" / f"iec_autotransformer_open_tertiary_{tertiary.lower()}.sld"
    for tertiary in ("D", "Y")
}
REPORTS = CASES / "exports" / "iec_autotransformer_open_tertiary_reports.txt"
OLD_REPORTS = CASES / "exports" / "iec_autotransformer_open_tertiary_0.9945_reports.txt"
FAULT_TYPES = {
    "three_phase": "three_phase",
    "single_line_to_ground": "single_line_to_ground",
}
# B1 has no label: the fault goes to the bus of the generator G1.
PLACES = {"B3": "B3", "B1": "G1"}
CURRENT_TRANSFORMERS = ("CT1", "CT7", "CTA", "CTM")
NUMBER = re.compile(r"-?(\d+)(?:\.(\d+))?(?:E([-+]?\d+))?$")
# What Elplek 0.9945's values fit in place of the common winding.
OLD_COMMON = 0.01 + 0.01j


def _reports(path: Path) -> dict[tuple[str, str, str], str]:
    # Git may check the file out with CRLF
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (\w) tertiary, fault on (\w+): (\w+)\n", text, flags=re.MULTILINE)
    return {
        (tertiary, bus, name): body
        for tertiary, bus, name, body in zip(parts[1::4], parts[2::4], parts[3::4], parts[4::4])
    }


REPORTED = _reports(REPORTS)
OLD_REPORTED = _reports(OLD_REPORTS)


def _rows(report: str) -> dict[str, list[str]]:
    """The six numbers of the fault current and of each current transformer.

    Elplek 0.9945 adds a column for the relay time; 0.995 does not.
    """
    lines = report.splitlines()
    first = next(n for n, line in enumerate(lines) if "of the short circuit(s)" in line)
    rows = {"fault": lines[first + 2].split()}
    start = next(n for n, line in enumerate(lines) if "in the current transformers" in line)
    for line in lines[start:]:
        words = line.split()
        # Later tables of 0.9945 repeat the labels with sequence currents.
        if len(words) in (7, 8) and words[0] in CURRENT_TRANSFORMERS:
            rows.setdefault(words[0], words[1:7])
    return rows


def _half_unit(shown: str) -> float:
    match = NUMBER.match(shown)
    assert match, shown
    return 10.0 ** (int(match.group(3) or 0) - len(match.group(2) or "")) / 2


def _fault(diagrams, key):
    tertiary, bus, name = key
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return solve_sld_iec_fault(diagrams[tertiary], FAULT_TYPES[name], fault_at=PLACES[bus])


def _mine(fault) -> dict[str, tuple[complex, ...]]:
    mine = {"fault": fault.solution.fault.phase_currents}
    # CT1 and CTA warn that they show AT1's secondary current reversed, as Elplek does
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        mine.update({label: fault[label][0] for label in CURRENT_TRANSFORMERS})
    return mine


def _old_equations(self: IecAutotransformer, sequence: str) -> tuple[np.ndarray, np.ndarray]:
    """The model that Elplek 0.9945's values fit, in the form of `equations`."""
    v1, v2, _ = self.voltages
    series = self.impedances[0]
    ratio = (v1 - v2) / v2
    common = OLD_COMMON + (3 * self.neutral if sequence == "zero" else 0)
    if sequence == "zero" and self.tertiary == "D":
        currents = [[-series, 0, 0], [-common, -common, 0], [0, 0, 0]]
        voltages = [[1, -1, 0], [0, 1, 0], [0, 0, 1]]
    else:
        currents = [[-series + ratio * common, ratio * common, 0], [1, v2 / v1, 0], [0, 0, 0]]
        voltages = [[1, -v1 / v2, 0], [0, 0, 0], [0, 0, 1]]
    return np.array(currents, dtype=complex), np.array(voltages, dtype=complex)


@pytest.fixture(scope="module")
def diagrams():
    return {tertiary: read_sld(path) for tertiary, path in DIAGRAMS.items()}


def test_the_reports_are_those_expected():
    expected = sorted(
        (tertiary, bus, name)
        for tertiary in ("D", "Y")
        for bus in ("B3", "B1")
        for name in FAULT_TYPES
    )
    assert sorted(REPORTED) == expected
    assert sorted(OLD_REPORTED) == expected
    for reports in (REPORTED, OLD_REPORTED):
        for (tertiary, _, _), report in reports.items():
            title = {"D": "open delta tertiary", "Y": "open wye tertiary"}[tertiary]
            assert title in report


@pytest.mark.parametrize("key", sorted(REPORTED), ids=lambda key: " ".join(key))
def test_currents_reproduce_elplek(diagrams, key):
    mine = _mine(_fault(diagrams, key))
    rows = _rows(REPORTED[key])
    assert sorted(rows) == sorted(mine)
    for label, shown in rows.items():
        parts = [part for current in mine[label] for part in (current.real, current.imag)]
        for part, digits in zip(parts, shown, strict=True):
            assert abs(part - float(digits)) <= _half_unit(digits), (label, part, digits)


@pytest.mark.parametrize("key", sorted(REPORTED), ids=lambda key: " ".join(key))
def test_peak_and_breaking_currents_reproduce_elplek(diagrams, key):
    solution = _fault(diagrams, key).solution
    report = REPORTED[key]
    for value, label in ((solution.peak_current, "Ip"), (solution.breaking_current, "Ib")):
        shown = re.search(rf"{label} =\s*(\S+)", report).group(1)
        assert abs(value - float(shown)) <= _half_unit(shown), (label, shown)


def test_elplek_0_9945_differs():
    """0.9945 gives 33.4 kA for the three-phase fault on B3, 0.995 and the port 30.9 kA."""
    for tertiary in ("D", "Y"):
        key = (tertiary, "B3", "three_phase")
        new = abs(complex(*map(float, _rows(REPORTED[key])["fault"][:2])))
        old = abs(complex(*map(float, _rows(OLD_REPORTED[key])["fault"][:2])))
        assert abs(old / new - 1) > 0.05, (tertiary, old, new)
    # 0.9945 shows the same three-phase currents for both tertiaries.
    for bus in ("B3", "B1"):
        delta, wye = (_rows(OLD_REPORTED[(t, bus, "three_phase")]) for t in ("D", "Y"))
        assert delta == wye


@pytest.mark.parametrize("key", sorted(OLD_REPORTED), ids=lambda key: " ".join(key))
def test_a_two_winding_model_fits_elplek_0_9945(diagrams, key, monkeypatch):
    """Within half a unit, or 2e-6 of the largest current of a row for two small parts."""
    monkeypatch.setattr(IecAutotransformer, "equations", _old_equations)
    fault = _fault(diagrams, key)
    mine = _mine(fault)
    rows = _rows(OLD_REPORTED[key])
    assert sorted(rows) == sorted(mine)
    for label, shown in rows.items():
        parts = [part for current in mine[label] for part in (current.real, current.imag)]
        largest = max(abs(float(digits)) for digits in shown)
        for part, digits in zip(parts, shown, strict=True):
            limit = _half_unit(digits) + 2e-6 * largest
            assert abs(part - float(digits)) <= limit, (label, part, digits)
    report = OLD_REPORTED[key]
    solution = fault.solution
    for value, label in ((solution.peak_current, "Ip"), (solution.breaking_current, "Ib")):
        shown = re.search(rf"{label} =\s*(\S+)", report).group(1)
        assert abs(value - float(shown)) <= _half_unit(shown), (label, shown)
