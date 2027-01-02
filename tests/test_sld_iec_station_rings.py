"""IEC 60909 faults on a ring of wires at a power station, and at a bus without voltage level.

iec_station_rings.sld has a power station whose wires make a ring, with one auxiliary
transformer below it and another on a wire that crosses the wire to the first. Beside it, a
synchronous motor is alone on the bus BS. The port wrote the file, and Elplek 0.9945 opened it
and calculated eight three-phase faults with the button "IEC 60909"; the short circuit was
dragged on the screen and the file was not saved.

``NodesNearPowerStation`` connects each component once, so that the ring is open somewhere. For
a fault on the upper wire that is not at the ends of others, it is then between the generator
and the unit transformer, and for one on the rest of the ring on the branch to the auxiliary
transformers. The port had connected the whole ring, and would have changed KT for the faults
A32 and Aend too (76.6 instead of 81.2 kA). The values for both answers were written down before
Elplek was read. Nothing gives BS a voltage level, and Elplek shows no current there.

`exports/iec_station_rings_reports.txt` has the reports. The values agree within half a unit of
the last digit shown and 1e-4 of the largest current in the row.
"""

from __future__ import annotations

import dataclasses
import re
import warnings
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_iec60909 import NoVoltageLevelWarning, sld_iec_network, solve_sld_iec_fault
from elplek.sld_iec_all_buses import solve_sld_iec_all_buses

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_station_rings.sld"
REPORTS = CASES / "exports" / "iec_station_rings_reports.txt"
# Where the short circuit was dragged to
PLACES = {
    "O": (560, 240),  # the generator, the unit transformer, the upper and the left wire
    "A32": (592, 240),  # on the upper wire
    "Aend": (816, 240),  # its end
    "AC": (752, 240),  # where the right wire begins, between the ends of the upper one
    "B": (560, 272),  # on the left wire
    "X": (624, 368),  # where the wires to the two auxiliary transformers cross
    "H": (688, 368),  # the free end of one of these
    "BS": (944, 144),  # the bus of the synchronous motor
}
AT_AUXILIARY = ("AC", "B", "X", "H")
CURRENT_TRANSFORMERS = ("CT", "CA1", "CA2", "CS")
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
        if len(words) == 7 and words[0] in CURRENT_TRANSFORMERS:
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
    assert sorted(REPORTED) == sorted((place, "three_phase") for place in PLACES)


@pytest.mark.parametrize("place", sorted(set(PLACES) - {"BS"}))
def test_the_ring_is_open_where_elplek_opens_it(diagram, place):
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


def test_a_bus_without_a_voltage_level_has_no_current(diagram):
    with pytest.warns(NoVoltageLevelWarning):
        fault = solve_sld_iec_fault(_with_fault_at(diagram, "BS"))
    assert fault.solution.fault.phase_currents == (0, 0, 0)
    # and does not keep the other buses from being calculated
    with pytest.warns(NoVoltageLevelWarning):
        faults = solve_sld_iec_all_buses(diagram)
    currents = {
        diagram.components[place].label: values for place, values in faults.currents.items()
    }
    assert currents["BS"] == (0, 0, 0)
    assert all(min(currents[label]) > 1000 for label in ("B3", "DA1", "DA2"))
