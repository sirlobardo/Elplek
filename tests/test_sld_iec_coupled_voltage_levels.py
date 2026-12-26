"""IEC 60909 faults on coupled lines of different voltages, with Elplek.

iec_coupled_voltage_levels.sld was written by the port: a "Mutual impedance" of three
lines, of 45, 110 and 20 kV, each between two feeders of its own voltage and with a current
transformer at its upstream end. Nothing but the mutual impedances joins the lines.

Elplek takes the ends of all the lines for one voltage level (`TVoltComp`), and without a
transformer that level has the voltage of the first source found, here F1's 45 kV. It uses
this voltage for a fault on any of the lines, without a warning, so that its currents on
the 110 kV and the 20 kV line are not those of these lines. The port does the same, with a
`SourceVoltageWarning`.

Elplek 0.9945 opened the diagram and calculated, with the button "IEC 60909", line-to-earth
faults at the middle of lines 1 and 2, and a three-phase and a line-line-earth fault at the
middle of line 3; the short circuit was dragged there on the screen and the file was not
saved. `exports/iec_coupled_voltage_levels_reports.txt` has its report of each fault. The
port's values were written down before they were read. All agree within half a unit of the
last digit shown, Ip and Ib as well, but for the real part of CT2's 5.46 A with the fault on
line 1: the port has 0.1414515 A and Elplek shows 0.1414, 1.5e-6 A beyond the rounding.
That is 3e-7 of the current, about the resolution of single precision.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import replace
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_iec60909 import SourceVoltageWarning, sld_iec_network, solve_sld_iec_fault
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_coupled_voltage_levels.sld"
REPORTS = CASES / "exports" / "iec_coupled_voltage_levels_reports.txt"
FAULT_TYPES = {
    "three_phase": "three_phase",
    "single_line_to_ground": "single_line_to_ground",
    "double_line_to_ground": "double_line_to_ground_ab",
}
# where the short circuit is: the middle of a line
PLACES = {"line 1": (0, 2), "line 2": (1, 2), "line 3": (2, 2)}
CURRENT_TRANSFORMERS = ("CT1", "CT2", "CT3")
# of the size of a current, beside the rounding of what is shown
SINGLE_PRECISION = 5e-7
NUMBER = re.compile(r"-?(\d+)(?:\.(\d+))?(?:E([-+]?\d+))?$")


def _reports() -> dict[tuple[str, str], str]:
    # Git may check the file out with CRLF
    text = REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== fault on (.+): (\w+)\n", text, flags=re.MULTILINE)
    return {(place, name): body for place, name, body in zip(parts[1::3], parts[2::3], parts[3::3])}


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


def _differences(currents, shown: list[str]) -> list[tuple[float, str]]:
    """The parts of the phase currents that are not what Elplek shows."""
    parts = [(p, abs(current)) for current in currents for p in (current.real, current.imag)]
    return [
        (part, digits)
        for (part, size), digits in zip(parts, shown, strict=True)
        if abs(part - float(digits)) > _half_unit(digits) + SINGLE_PRECISION * size
    ]


def _short_at(diagram, place: str):
    """The diagram with its short circuit moved to a place."""
    line, terminal = PLACES[place]
    x, y = diagram.find("MU1").points[5 * line + terminal]
    short = next(c for c in diagram.components if c.symbol == "Short_d_img")
    dx, dy = x - short.points[0][0], y - short.points[0][1]
    moved = replace(short, left=short.left + dx, top=short.top + dy)
    components = tuple(moved if c is short else c for c in diagram.components)
    return replace(diagram, components=components)


def _fault(diagram, key):
    place, name = key
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return solve_sld_iec_fault(_short_at(diagram, place), FAULT_TYPES[name])


def _agrees(diagram, key) -> bool:
    fault = _fault(diagram, key)
    mine = {"fault": fault.solution.fault.phase_currents}
    mine.update({label: fault[label][0] for label in CURRENT_TRANSFORMERS})
    rows = _rows(REPORTED[key])
    return not any(_differences(mine[label], shown) for label, shown in rows.items())


@pytest.fixture(scope="module")
def diagram():
    return read_sld(DIAGRAM)


def test_the_reports_are_those_expected():
    assert sorted(REPORTED) == sorted(
        [
            ("line 1", "single_line_to_ground"),
            ("line 2", "single_line_to_ground"),
            ("line 3", "three_phase"),
            ("line 3", "double_line_to_ground"),
        ]
    )


def test_the_short_circuit_drawn_is_at_the_middle_of_line_1(diagram):
    assert _short_at(diagram, "line 1") == diagram


@pytest.mark.parametrize("key", sorted(REPORTED), ids=lambda key: " ".join(key))
def test_currents_reproduce_elplek(diagram, key):
    fault = _fault(diagram, key)
    mine = {"fault": fault.solution.fault.phase_currents}
    mine.update({label: fault[label][0] for label in CURRENT_TRANSFORMERS})
    rows = _rows(REPORTED[key])
    assert sorted(rows) == sorted(mine)
    for label, shown in rows.items():
        assert _differences(mine[label], shown) == [], label


@pytest.mark.parametrize("key", sorted(REPORTED), ids=lambda key: " ".join(key))
def test_peak_and_breaking_currents_reproduce_elplek(diagram, key):
    solution = _fault(diagram, key).solution
    report = REPORTED[key]
    for value, label in ((solution.peak_current, "Ip"), (solution.breaking_current, "Ib")):
        shown = re.search(rf"{label} =\s*(\S+)", report).group(1)
        assert abs(value - float(shown)) <= _half_unit(shown), (label, shown)


def _with(diagram, label: str, **values: float):
    """The diagram with other parameters of one component."""
    old = diagram.find(label)
    names = SLD_PARAMETERS[old.kind][0]
    parameters = list(old.parameters)
    for name, value in values.items():
        parameters[names.index(name)] = value
    new = replace(old, parameters=tuple(parameters))
    return replace(diagram, components=tuple(new if c is old else c for c in diagram.components))


def test_all_lines_have_the_voltage_of_the_first_feeder(diagram):
    for place in PLACES:
        with pytest.warns(SourceVoltageWarning, match="uses 45000 V for all of it"):
            assert sld_iec_network(_short_at(diagram, place)).system_voltage == 45e3


def test_the_voltage_of_the_other_feeders_does_not_count(diagram):
    others = _with(_with(diagram, "F2", Vpp=20e3), "F3", Vpp=110e3)
    first = _with(diagram, "F1", Vpp=110e3)
    for key in REPORTED:
        assert _agrees(others, key)
        assert not _agrees(first, key)


def test_the_couplings_count_in_earth_faults(diagram):
    """Without the mutual impedances the other lines have no current."""
    loose = _with(diagram, "MU1", **{f"p{n}": 0.0 for n in (3, 4, 6, 7, 9, 10)})
    for key in REPORTED:
        assert _agrees(loose, key) == (key[1] == "three_phase")
