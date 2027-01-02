"""IEC 60909 faults with parallel transformers and the button "ideal transformer", with Elplek.

iec_ideal_parallel_transformers.sld has three power stations on one 110 kV bus, whose unit
transformers have impedances to earth and a "parall" above 1: two Y-Y ones in station A, three
D-Y ones in B and four Y-D ones with "+30?" = 5 in C. The port wrote it, and Elplek 0.9945
opened it and calculated, with the button "IEC 60909", six faults with the button "ideal
transformer" down and two with it up; the short circuit was dragged on the screen and the file
was not saved.

Of an ideal transformer the ratio, the shift and the neutral impedances are left, and Elplek
divides the latter by "parall" (``Trafozero``, ``TrfYDzero`` and ``TrfDYzero``). The
generators keep KS, with the reactance of one transformer.

`exports/iec_ideal_parallel_transformers_reports.txt` has Elplek's reports, copied from its
report window. The port's values were written down before they were read. They agree to the
last digit shown (0.0011 A beyond half a unit of it at most).
"""

from __future__ import annotations

import dataclasses
import re
import warnings
from pathlib import Path

import pytest

from elplek import elplek_iec60909
from elplek.sld import read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_ideal_parallel_transformers.sld"
REPORTS = CASES / "exports" / "iec_ideal_parallel_transformers_reports.txt"
FAULT_TYPES = {
    "three_phase": "three_phase",
    "single_line_to_ground": "single_line_to_ground",
    "line_to_line": "line_to_line_ab",
    "double_line_to_ground": "double_line_to_ground_ab",
}
CURRENT_TRANSFORMERS = ("CTA", "CTB", "CTC")
NUMBER = re.compile(r"-?(\d+)(?:\.(\d+))?(?:E([-+]?\d+))?$")
RELATIVE = 1e-5


def _reports() -> dict[tuple[str, str, str], str]:
    # Git may check the file out with CRLF
    text = REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== fault on (\w+): (\w+), button (\w+)\n", text, flags=re.MULTILINE)
    return {tuple(parts[n : n + 3]): parts[n + 3] for n in range(1, len(parts), 4)}


REPORTED = _reports()
TO_EARTH = [key for key in sorted(REPORTED) if key[1].endswith("ground")]
AWAY = [key for key in sorted(REPORTED) if key[0] == "B3"]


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
    bus, name, button = key
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return solve_sld_iec_fault(
            diagram, FAULT_TYPES[name], fault_at=bus, ideal_transformers=button == "down"
        )


def _peak_agrees(value: float, shown: str) -> bool:
    return abs(value - float(shown)) <= _half_unit(shown) + RELATIVE * value


@pytest.fixture(scope="module")
def diagram():
    return read_sld(DIAGRAM)


def test_the_reports_are_those_expected():
    assert sorted(REPORTED) == sorted(
        [
            ("B3", "single_line_to_ground", "up"),
            ("B3", "three_phase", "down"),
            ("B3", "single_line_to_ground", "down"),
            ("BA", "single_line_to_ground", "down"),
            ("BB", "single_line_to_ground", "down"),
            ("BB", "double_line_to_ground", "down"),
            ("BB", "single_line_to_ground", "up"),
            ("BC", "line_to_line", "down"),
        ]
    )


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


@pytest.mark.parametrize("key", TO_EARTH, ids=" ".join)
def test_neutral_impedances_of_one_unit_fail(diagram, monkeypatch, key):
    group = elplek_iec60909.IecTransformer.group

    def undivided(unit):
        return dataclasses.replace(group(unit), neutral=unit.neutral, to_neutral=unit.to_neutral)

    monkeypatch.setattr(elplek_iec60909.IecTransformer, "group", undivided)
    with pytest.raises(AssertionError):
        _assert_agrees(_fault(diagram, key), REPORTED[key])


# KS is used only for faults away from the generators.
@pytest.mark.parametrize("key", AWAY, ids=" ".join)
def test_generators_corrected_with_the_reactance_of_all_units_fail(diagram, monkeypatch, key):
    factor = elplek_iec60909.IecTransformer.power_station_factor
    monkeypatch.setattr(
        elplek_iec60909.IecTransformer,
        "power_station_factor",
        lambda unit, generators: factor(unit.group(), generators),
    )
    with pytest.raises(AssertionError):
        _assert_agrees(_fault(diagram, key), REPORTED[key])


@pytest.mark.parametrize("key", AWAY, ids=" ".join)
def test_generators_and_transformers_with_factors_of_their_own_fail(diagram, monkeypatch, key):
    monkeypatch.setattr(elplek_iec60909._Equipment, "power_stations", lambda equipment: [])
    with pytest.raises(AssertionError):
        _assert_agrees(_fault(diagram, key), REPORTED[key])
