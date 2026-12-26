"""IEC 60909 faults with power stations behind Y-Y, D-D and Y-D transformers, with Elplek.

iec_power_station_connections.sld has three power stations on one 110 kV bus: A with a Y-Y
transformer and two generators, one of them earthed through 0.2 + j0.1 ohm, B with a D-D one
and C with a Y-D one of "+30?" = 5. The port wrote it, and Elplek 0.9945 opened it and
calculated eight faults with the button "IEC 60909"; the short circuit was dragged on the
screen and the file was not saved.

``FindPowerStations`` does not look at the connection: each station has KS. Without stations
the current transformers would show 129 to 165 A more in the three-phase fault on the 110 kV
bus.

`exports/iec_power_station_connections_reports.txt` has Elplek's reports, copied from its
report window. The port's values were written down before they were read. They agree within
half a unit of the last digit shown and 5e-5 of the largest current in the row (at most 2.3 A,
in a current of 80 kA); the limit is that of iec_synchronous_motor_ends_station.sld.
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
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_power_station_connections.sld"
REPORTS = CASES / "exports" / "iec_power_station_connections_reports.txt"
FAULT_TYPES = {
    "three_phase": "three_phase",
    "single_line_to_ground": "single_line_to_ground",
    "line_to_line": "line_to_line_ab",
}
CURRENT_TRANSFORMERS = ("CTA", "CTB", "CTC")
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
            ("B3", "single_line_to_ground"),
            ("BA", "three_phase"),
            ("BA", "single_line_to_ground"),
            ("BB", "three_phase"),
            ("BB", "line_to_line"),
            ("BC", "three_phase"),
            ("BC", "line_to_line"),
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


@pytest.mark.parametrize("key", sorted(REPORTED), ids=" ".join)
def test_generators_and_transformers_with_factors_of_their_own_fail(diagram, monkeypatch, key):
    monkeypatch.setattr(elplek_iec60909._Equipment, "power_stations", lambda equipment: [])
    with pytest.raises(AssertionError):
        _assert_agrees(_fault(diagram, key), REPORTED[key])


# The shift is seen only where a current crosses TC, that is with the fault on BC.
@pytest.mark.parametrize("shift", [0, 1, 3, 7, 9, 11])
@pytest.mark.parametrize("name", ["three_phase", "line_to_line"])
def test_another_shift_of_the_wye_delta_transformer_fails(diagram, name, shift):
    tc = diagram.find("TC")
    values = list(tc.parameters)
    values[SLD_PARAMETERS[tc.kind][0].index("+30?")] = shift
    changed = dataclasses.replace(tc, parameters=tuple(values))
    components = tuple(changed if item is tc else item for item in diagram.components)
    fault = _fault(dataclasses.replace(diagram, components=components), ("BC", name))
    with pytest.raises(AssertionError):
        _assert_agrees(fault, REPORTED["BC", name])
