"""IEC 60909 faults at power stations with auxiliary transformers, with Elplek.

iec_auxiliary_transformers.sld has three power stations on one 110 kV bus: A with one
auxiliary transformer, B with three and C without any. Those of B are one on a wire of its own
and two on a bus BX, to which a wire leads from the generator's bus BB. The port wrote the
file, and Elplek 0.9945 opened it and calculated seven faults with the button "IEC 60909"; the
short circuit was dragged on the screen and the file was not saved.

On a branch to an auxiliary transformer, ``short_aux`` of ``FindPowerStations`` changes KT of
the unit transformers of all three stations. The answer is that of the station whose generator
is the last in the file, here B, so that a fault on the wire to A's auxiliary transformer
counts as one on A's bus.

`exports/iec_auxiliary_transformers_reports.txt` has Elplek's reports, copied from its report
window. The port's values were written down before they were read. They agree within half a
unit of the last digit shown and 4e-5 of the largest current in the row (at most 0.8 A, in a
current of 80 kA); the limit is that of iec_synchronous_motor_ends_station.sld.
"""

from __future__ import annotations

import dataclasses
import re
import warnings
from pathlib import Path

import pytest

from elplek import elplek_iec60909, sld_iec60909
from elplek.sld import read_sld
from elplek.sld_iec60909 import sld_iec_network, solve_sld_iec_fault

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_auxiliary_transformers.sld"
REPORTS = CASES / "exports" / "iec_auxiliary_transformers_reports.txt"
# Where the short circuit was dragged to; TB1 and TA1 are the wires to these transformers
PLACES = {
    "B3": (528, 144),
    "BB": (624, 240),
    "TB1": (656, 288),
    "BX": (736, 288),
    "TA1": (464, 288),
    "BC": (880, 240),
}
CURRENT_TRANSFORMERS = ("CTA", "CTB", "CTC", "CA1", "CB1", "CB2", "CB3")
NUMBER = re.compile(r"-?(\d+)(?:\.(\d+))?(?:E([-+]?\d+))?$")
RELATIVE = 1e-4


def _reports() -> dict[tuple[str, str], str]:
    # Git may check the file out with CRLF
    text = REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== fault on (?:the wire to )?(\w+): (\w+)\n", text, flags=re.MULTILINE)
    return {(bus, name): body for bus, name, body in zip(parts[1::3], parts[2::3], parts[3::3])}


REPORTED = _reports()
AT_AUXILIARY = [key for key in sorted(REPORTED) if key[0] in ("TB1", "BX")]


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
            ("TB1", "three_phase"),
            ("BX", "three_phase"),
            ("BX", "single_line_to_ground"),
            ("TA1", "three_phase"),
            ("BC", "three_phase"),
        ]
    )


@pytest.mark.parametrize("place", sorted(PLACES))
def test_only_faults_on_the_branches_of_the_last_station_are_at_an_auxiliary(diagram, place):
    network = sld_iec_network(_with_fault_at(diagram, place))
    assert network.fault_at_auxiliary is (place in ("TB1", "BX"))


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


@pytest.mark.parametrize("key", AT_AUXILIARY, ids=" ".join)
def test_a_factor_changed_only_in_the_station_of_the_fault_fails(diagram, monkeypatch, key):
    bus = sld_iec_network(_with_fault_at(diagram, key[0])).fault_bus_id
    factor = elplek_iec60909.IecTransformer.auxiliary_fault_factor
    monkeypatch.setattr(
        elplek_iec60909.IecTransformer,
        "auxiliary_fault_factor",
        lambda unit, generators: factor(unit, generators) if unit.to_bus == bus else 1.0,
    )
    with pytest.raises(AssertionError):
        _assert_agrees(_fault(diagram, key), REPORTED[key])
