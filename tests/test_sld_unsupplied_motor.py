"""Dynamic faults of a diagram with an induction motor that has no supply.

In iec_auxiliary_breakers.sld the motor MA3 and its transformer are behind the open breaker
Q3. Elplek 0.9945 calculated three dynamic faults from the nominal state, with the short
circuit dragged to the far side of the relay R4 and the file not saved.
`exports/dynamic_auxiliary_breakers_reports.txt` has its reports at 0 and 0.1 s, copied from
its report window.

The motor has neither voltage nor current, before or during the fault, and changes nothing
for the others (``IsFaultFeltHere``). The port's values, written down before they were read,
agree within half a unit of the last digit shown and 1e-4 of the largest current in the row.
"""

from __future__ import annotations

import dataclasses
import re
import sys
import warnings
from cmath import rect
from math import pi, radians
from pathlib import Path

import numpy as np
import pytest

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(CASES))
from compare_sld_dynamic_ex3 import _at  # noqa: E402

from elplek import solve_sld_dynamic_fault, solve_sld_load_flow  # noqa: E402
from elplek.sld import read_sld  # noqa: E402

REPORTS = CASES / "exports" / "dynamic_auxiliary_breakers_reports.txt"
CURRENT_TRANSFORMERS = ("CT", "CA1", "CA2", "CA3", "CA4")
FAULTS = ("three_phase", "line_to_line_ab", "single_line_to_ground")
BEHIND_R4 = (832, 240)
NUMBER = re.compile(r"-?(\d+)(?:\.(\d+))?(?:E([-+]?\d+))?$")
RELATIVE = 1e-4


def _reports() -> dict[tuple[str, float], str]:
    # Git may check the file out with CRLF
    text = REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (\w+) at (\S+) s\n", text, flags=re.MULTILINE)
    keys = zip(parts[1::3], map(float, parts[2::3]))
    return dict(zip(keys, parts[3::3], strict=True))


REPORTED = _reports()


def _half_unit(shown: str) -> float:
    match = NUMBER.match(shown)
    assert match, shown
    return 10.0 ** (int(match.group(3) or 0) - len(match.group(2) or "")) / 2


@pytest.fixture(scope="module")
def diagram():
    diagram = read_sld(CASES / "sld" / "iec_auxiliary_breakers.sld")
    short = next(item for item in diagram.components if item.kind == "Short Circuit")
    (x, y), (to_x, to_y) = short.points[0], BEHIND_R4
    moved = dataclasses.replace(short, left=short.left + to_x - x, top=short.top + to_y - y)
    components = tuple(moved if item is short else item for item in diagram.components)
    return dataclasses.replace(diagram, components=components)


@pytest.fixture(scope="module")
def without_the_motor(diagram):
    """The diagram without the breaker Q3 and everything behind it."""
    behind = {"Q3", "CA3", "TA3", "MA3"}
    assert behind <= {item.label for item in diagram.components}
    components = tuple(item for item in diagram.components if item.label not in behind)
    return dataclasses.replace(diagram, components=components)


def _solve(diagram, fault_type, **options):
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        return solve_sld_dynamic_fault(diagram, fault_type, **options)


def _sequences(phases):
    turn = rect(1, 2 * pi / 3)
    a, b, c = phases
    return (
        (a + turn * b + turn**2 * c) / 3,
        (a + turn**2 * b + turn * c) / 3,
        (a + b + c) / 3,
    )


def _assert_row(values, shown):
    largest = max(map(abs, values))
    parts = [part for value in values for part in (value.real, value.imag)]
    for part, digits in zip(parts, shown, strict=True):
        assert abs(part - float(digits)) <= _half_unit(digits) + RELATIVE * largest, shown


def test_the_reports_are_those_expected():
    assert sorted(REPORTED) == sorted((name, time) for name in FAULTS for time in (0.0, 0.1))


@pytest.mark.parametrize("key", sorted(REPORTED), ids=lambda key: f"{key[0]} {key[1]}")
def test_the_currents_are_those_of_elplek(diagram, key):
    fault_type, time = key
    result = _solve(diagram, fault_type)
    phases, sequences = set(), set()
    lines = REPORTED[key].splitlines()
    for number, line in enumerate(lines):
        words = line.split()
        if "of the short circuit(s)" in line:
            _assert_row(result.fault_currents[0], lines[number + 2].split())
        if not words or words[0] not in CURRENT_TRANSFORMERS:
            continue
        own = [
            rect(size, radians(angle))
            for size, angle in _at(result.times, result.currents(words[0]), time)
        ]
        if len(words) == 8:
            phases.add(words[0])
            _assert_row(own, words[1:7])
        else:
            # Elplek takes them from the phase currents that it has interpolated
            sequences.add(words[0])
            _assert_row(_sequences(own), words[1:])
    assert phases == set(CURRENT_TRANSFORMERS)
    assert sequences == (set() if fault_type == "three_phase" else phases)


@pytest.mark.parametrize("from_load_flow", [False, True])
@pytest.mark.parametrize("fault_type", FAULTS)
def test_the_motor_has_no_current_and_changes_nothing(
    diagram, without_the_motor, fault_type, from_load_flow
):
    def solve(drawing):
        flow = {"load_flow": solve_sld_load_flow(drawing)} if from_load_flow else {}
        return _solve(drawing, fault_type, **flow)

    result, other = solve(diagram), solve(without_the_motor)
    for label in ("MA3", "CA3"):
        assert not np.any(result.currents(label))
    assert not np.any(result.voltages("MA3"))
    np.testing.assert_allclose(result.fault_currents, other.fault_currents, rtol=1e-9, atol=1e-6)
    for label in ("CT", "MA1", "MA2", "MA4", "G1", "G2"):
        np.testing.assert_allclose(
            result.currents(label), other.currents(label), rtol=1e-9, atol=1e-6
        )
