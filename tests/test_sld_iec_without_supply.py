"""IEC 60909 faults, "Z012" and faults at all buses with a branch behind an open breaker.

In dynamic_unsupplied_loads.sld a load and a synchronous motor are at the bus D2, behind the
open breaker Q2. `exports/iec_unsupplied_loads_reports.txt` has the reports of Elplek 0.9945:
the four IEC 60909 faults at B3, and the three methods of "Short Circuit all buses". The
values at the button "Z012" were read from its text box.

D2 has the voltage level of BB, 10.5 kV, because Elplek looks for it through the open breaker.
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import numpy as np
import pytest

from elplek.sld import read_sld
from elplek.sld_all_buses import (
    solve_sld_sequence_impedances_all_buses,
    solve_sld_superposition_all_buses,
)
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_iec_all_buses import solve_sld_iec_all_buses
from elplek.sld_sequence_impedances import solve_sld_sequence_impedances

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
FAULTS = (
    "three_phase",
    "line_to_line_ab",
    "single_line_to_ground",
    "double_line_to_ground_ab",
)
BUSES = ("B3", "BB", "D1", "D2")
TRANSFORMERS = ("CT", "CB1", "CL1", "CM1", "CB2", "CL2", "CM2")
WITHOUT_SUPPLY = {"Q2", "CB2", "D2", "CL2", "L2", "CM2", "M2"}
NUMBER = re.compile(r"-?(\d+)(?:\.(\d+))?(?:E([-+]?\d+))?$")
RELATIVE = 5e-5  # the largest difference read is 4.1e-5


def _reports() -> dict[str, str]:
    # Git may check the file out with CRLF
    path = CASES / "exports" / "iec_unsupplied_loads_reports.txt"
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (.+)\n", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


REPORTED = _reports()


@pytest.fixture(scope="module")
def diagram():
    return read_sld(CASES / "sld" / "dynamic_unsupplied_loads.sld")


def _assert_shown(values, shown, relative=RELATIVE):
    largest = max(map(abs, values))
    for value, digits in zip(values, shown, strict=True):
        match = NUMBER.match(digits)
        assert match, digits
        half = 10.0 ** (int(match.group(3) or 0) - len(match.group(2) or "")) / 2
        assert abs(value - float(digits)) <= half + relative * largest, shown


def _parts(phases):
    return [part for value in phases for part in (value.real, value.imag)]


def _rows(text: str) -> dict[str, list[str]]:
    words = [line.split() for line in text.splitlines()]
    return {row[0]: row[1:] for row in words if row and row[0] in BUSES}


def _tables(report: str) -> dict[str, dict[str, list[str]]]:
    """The rows of the phase currents, by the type of the fault."""
    tables = report.split("short circuit currents")[1:]
    # the zero sequence currents of the superposition follow the last one
    tables[-1] = tables[-1].split("sequence currents")[0]
    return dict(zip(FAULTS, map(_rows, tables), strict=True))


def _by_label(diagram, result) -> dict[str, tuple]:
    values = result.currents if hasattr(result, "currents") else result.values
    return {diagram.components[place].label: value for place, value in values.items()}


@pytest.mark.parametrize("fault_type", FAULTS)
def test_iec_faults_are_those_of_elplek(diagram, fault_type):
    fault = solve_sld_iec_fault(diagram, fault_type)
    lines = REPORTED[f"iec {fault_type}"].splitlines()
    at = next(i for i, line in enumerate(lines) if "of the short circuit(s)" in line)
    _assert_shown(_parts(fault.solution.fault.phase_currents), lines[at + 2].split())
    found = set()
    for words in map(str.split, lines):
        if len(words) == 8 and words[0] in TRANSFORMERS:  # the last word is the relay's time
            found.add(words[0])
            _assert_shown(_parts(fault[words[0]][0]), words[1:7])
        if words[:1] in (["Peak"], ["Breaking"]):
            found.add(words[0])
            peak = words[0] == "Peak"
            value = fault.solution.peak_current if peak else fault.solution.breaking_current
            _assert_shown([value], words[-1:])
    assert found == {*TRANSFORMERS, "Peak", "Breaking"}
    for label in ("CB2", "CL2", "CM2"):
        assert np.allclose(fault[label][0], 0, atol=1e-6)


@pytest.mark.parametrize("fault_type", FAULTS)
def test_iec_faults_at_all_buses_are_those_of_elplek(diagram, fault_type):
    found = _by_label(diagram, solve_sld_iec_all_buses(diagram, fault_type))
    shown = _tables(REPORTED["iec all buses"])[fault_type]
    assert sorted(shown) == sorted(BUSES)
    for bus, digits in shown.items():
        _assert_shown([abs(value) for value in found[bus]], digits)


@pytest.mark.parametrize("fault_type", FAULTS)
def test_superposition_at_all_buses_is_that_of_elplek(diagram, fault_type):
    found = _by_label(diagram, solve_sld_superposition_all_buses(diagram, fault_type))
    shown = _tables(REPORTED["superposition all buses"])[fault_type]
    assert sorted(shown) == sorted(BUSES)
    for bus, digits in shown.items():
        _assert_shown(_parts(found[bus]), digits)
    assert np.allclose(found["D2"], 0, atol=1e-6)


def test_impedances_at_all_buses_are_those_of_elplek(diagram):
    found = _by_label(diagram, solve_sld_sequence_impedances_all_buses(diagram))
    shown = _rows(REPORTED["z012 all buses"])
    assert sorted(shown) == sorted(BUSES)
    for bus, words in shown.items():
        digits = [word.rstrip("j") for word in words[:6]]
        for number in range(2 if bus == "D2" else 3):
            _assert_shown(_parts(found[bus][number : number + 1]), digits[2 * number :][:2])
    # D2 has no earth: Elplek shows 1E8 + j5.51E9 ohm, which comes from its small pivots
    assert abs(found["D2"][2]) > 1e9


def test_impedances_at_the_fault_are_those_of_elplek(diagram):
    found = solve_sld_sequence_impedances(diagram)
    for name, shown in {
        "thevenin": ("0.3928", "3.9032"),
        "transient": ("0.3435", "3.6426"),
        "transient_negative": ("0.3239", "3.5085"),
        "positive": ("0.3236", "3.5064"),
        "negative": ("0.3239", "3.5085"),
        "zero": ("0.6196", "4.1259"),
    }.items():
        _assert_shown(_parts([getattr(found, name)]), shown)


@pytest.mark.parametrize("fault_type", FAULTS)
def test_the_branch_changes_nothing_at_the_other_buses(diagram, fault_type):
    components = tuple(c for c in diagram.components if c.label not in WITHOUT_SUPPLY)
    other = dataclasses.replace(diagram, components=components)
    for solve in (solve_sld_iec_all_buses, solve_sld_superposition_all_buses):
        found = _by_label(diagram, solve(diagram, fault_type))
        expected = _by_label(other, solve(other, fault_type))
        for bus in ("B3", "BB", "D1"):
            assert np.allclose(found[bus], expected[bus], rtol=1e-9, atol=1e-6)
