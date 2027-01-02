"""Tap changers that leave their limits again, and a "+30?" that is not whole, against Elplek.

In lf_tap_limit_release.sld two chains of two transformers and a Y-D transformer, T5, are on the
20 kV bus of a feeder. In the load flow with tap changers T2 reaches its upper limit and T4 its
lower one, and ``RemoveConstraintsIf`` releases them when the step without limits leads back
into the range. The port wrote the file, and Elplek 0.9945 opened it and calculated it, then
again with "+30?" of T5 changed from 1 to 2.5 on its screen; the file was not saved.
`exports/lf_tap_limit_release_reports.txt` has the reports. The port's values were written down
first, and the port was not changed.

A lead of 75 degrees is none that a wye-delta transformer can have. Elplek says "phase shift not
physically possible" and turns the secondary by it, and the port refuses it.
"""

from __future__ import annotations

import re
from cmath import rect
from dataclasses import replace
from math import pi
from pathlib import Path

import pytest

from elplek import elplek_tap_changer
from elplek.sld import read_sld
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
WHOLE, NOT_WHOLE = "T5 +30? = 1", "T5 +30? = 2.5"
TRANSFORMERS = ("T1", "T2", "T3", "T4", "T5")
RELATIVE = 1e-5


def _reports() -> dict[str, str]:
    # Git may check the file out with CRLF
    path = CASES / "exports" / "lf_tap_limit_release_reports.txt"
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (.+)\n", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


REPORTED = _reports()


def _half_unit(shown: str) -> float:
    digits, _, exponent = shown.partition("E")
    return 0.5 * 10.0 ** (int(exponent or 0) - len(digits.partition(".")[2]))


def _rows(name: str, letter: str) -> dict[str, list[str]]:
    rows = [line.split() for line in REPORTED[name].splitlines()]
    found = {"T" + row[0][1]: row[1:] for row in rows if row and re.match(letter + r"\d$", row[0])}
    assert tuple(found) == TRANSFORMERS
    return found


@pytest.fixture(scope="module")
def diagram():
    return read_sld(CASES / "sld" / "lf_tap_limit_release.sld")


@pytest.fixture(scope="module")
def result(diagram):
    return solve_sld_load_flow(diagram, tap_changers=True)


def _check(phase_a: complex, shown: list[str]) -> None:
    phases = [phase_a * rect(1, -2 * pi / 3 * phase) for phase in range(3)]
    parts = [part for value in phases for part in (value.real, value.imag)]
    for part, digits in zip(parts, shown, strict=True):
        assert abs(part - float(digits)) <= _half_unit(digits) + RELATIVE * abs(phase_a)


def _turn(name: str, label: str) -> complex:
    """What "+30?" = 2.5 adds to the angles behind T5, whose load takes the same power."""
    return rect(1, 1.5 * pi / 6) if (name, label) == (NOT_WHOLE, "T5") else 1


@pytest.mark.parametrize("name", REPORTED)
def test_the_currents_are_those_of_elplek(result, name):
    for label, shown in _rows(name, "C").items():
        _check(result[label].currents[1] * _turn(name, label), shown)


def test_the_voltages_are_those_of_elplek(result):
    for label, shown in _rows(NOT_WHOLE, "V").items():
        # the report has sqrt(3) times the voltage to earth, at its angle
        voltage = result[label].voltages[1] * rect(1, -pi / 6)
        _check(voltage * _turn(NOT_WHOLE, label), shown)


@pytest.mark.parametrize("name", REPORTED)
def test_the_taps_are_those_of_elplek(result, name):
    assert result.tap_load_flow.converged
    for tap, (ratio, percent) in zip(result.taps, _rows(name, "T").values(), strict=True):
        assert abs(1 / (1 + tap) - float(ratio)) <= 0.0005 + 1e-9
        assert abs(100 * tap - float(percent.rstrip("%"))) <= 0.005 + 1e-9


def test_without_the_release_two_taps_would_stay_at_a_limit(diagram, monkeypatch):
    monkeypatch.setattr(elplek_tap_changer, "LIMIT_RELEASE_STEP", 1e9)
    result = solve_sld_load_flow(diagram, tap_changers=True)
    limits = [changer.limits for changer in result.data.tap_changers]
    assert result.taps[1] == limits[1][1]
    assert result.taps[3] == limits[3][0]


def test_a_shift_that_is_not_whole_is_refused(diagram):
    transformer = diagram.find("T5")
    values = list(transformer.parameters)
    values[SLD_PARAMETERS[transformer.kind][0].index("+30?")] = 2.5
    changed = replace(transformer, parameters=tuple(values))
    components = tuple(changed if c is transformer else c for c in diagram.components)
    with pytest.raises(ValueError, match="2.5 is not a phase shift of a wye-delta transformer"):
        solve_sld_load_flow(replace(diagram, components=components), tap_changers=True)
