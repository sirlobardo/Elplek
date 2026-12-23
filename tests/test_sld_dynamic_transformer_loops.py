"""Dynamic faults with transformers of different shifts in one loop, against Elplek.

In dynamic_transformer_loops.sld two Y-D transformers and a Y-Y one go from B1 to the 6 kV
buses B2, B3 and B4, which impedances connect. A generator and two induction motors are on
these, and a third motor, M3, is alone behind the open breaker Q1. The port wrote the file.
Elplek 0.9945 opened it and calculated five faults from the nominal state; the short circuit
was dragged to B3, and the file was not saved.

``DetermineRelativePhase`` gives every bus the phase of the first transformer that reaches it,
in the order of the file, and in a loop the limits of ``RotorDQEquations`` depend on that. The
port had started at the fault instead. Its values were written down for both ways before Elplek
was read: up to 5.8 % of a motor's current lay between them. M3 has no current, but its slip of
10 % makes the time steps shorter, which also shows, by up to 4.6 %.

`exports/dynamic_transformer_loops_reports.txt` has the reports at 0, 0.1 and 0.5 s.
"""

from __future__ import annotations

import re
import sys
import warnings
from cmath import rect
from dataclasses import replace
from math import radians
from pathlib import Path

import pytest

from elplek import solve_sld_dynamic_fault, solve_sld_load_flow
from elplek.asynchronous_fault import MachineCouplingWarning
from elplek.sld import read_sld

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(CASES))
from compare_sld_dynamic_ex3 import _at  # noqa: E402
from compare_sld_iec60909_fault import _drawn  # noqa: E402

FROM_B1 = {"B1": (0, 0), "B3": (-240, 96)}
CURRENT_TRANSFORMERS = ["CA", "CB", "CC", "CG", "CM", "CN"]
SHOWN_AS_ZERO = 0.1  # A, ``smalcur`` of ``OutputCurrents``
RELATIVE = 6e-5
ABSOLUTE = 0.004  # A; CN has fallen from 613 to 7 A in the three-phase fault at 0.5 s


def _reports() -> dict[str, str]:
    # Git may check the file out with CRLF
    path = CASES / "exports" / "dynamic_transformer_loops_reports.txt"
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (.+) s\n", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


REPORTED = _reports()


def _half_unit(shown: str) -> float:
    digits, _, exponent = shown.partition("E")
    return 0.5 * 10.0 ** (int(exponent or 0) - len(digits.partition(".")[2]))


def _solve(diagram, *args, **options):
    # Elplek shows "negative resistance !?" for the line-to-earth faults and at B3
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", MachineCouplingWarning)
        return solve_sld_dynamic_fault(diagram, *args, **options)


@pytest.fixture(scope="module")
def diagram():
    return read_sld(CASES / "sld" / "dynamic_transformer_loops.sld")


def _with_fault_at(diagram, bus):
    fault = next(c for c in diagram.components if c.kind == "Short Circuit")
    right, down = FROM_B1[bus]
    moved = replace(fault, left=fault.left + right, top=fault.top + down)
    return replace(
        diagram, components=tuple(moved if c is fault else c for c in diagram.components)
    )


def test_there_are_eight_reports():
    assert len(REPORTED) == 8


@pytest.mark.parametrize("case", REPORTED)
def test_the_currents_are_those_of_elplek(diagram, case):
    bus, fault_type, time = case.split()
    result = _solve(_with_fault_at(diagram, bus), fault_type)
    rows = [row.split() for row in REPORTED[case].splitlines() if re.match(r"C[ABCGMN] ", row)]
    assert [row[0] for row in rows] == CURRENT_TRANSFORMERS
    for label, *shown in rows:
        polar = _at(result.times, result.currents(label), float(time))
        if fault_type == "three_phase":  # ``SaveCurr`` turns the angle of phase a
            size, angle = polar[0]
            polar = [(size, angle), (size, angle - 120), (size, angle + 120)]
        phases = [rect(size, radians(angle)) for size, angle in polar]
        largest = max(map(abs, phases))
        for value, digits in zip((p for i in phases for p in (i.real, i.imag)), shown, strict=True):
            if digits == "0":
                assert abs(value) < SHOWN_AS_ZERO
            else:
                allowed = _half_unit(digits) + max(RELATIVE * largest, ABSOLUTE)
                assert abs(value - float(digits)) <= allowed


@pytest.mark.parametrize("fault_type", ["three_phase", "line_to_line_ab", "single_line_to_ground"])
@pytest.mark.parametrize("with_load_flow", [False, True])
def test_a_synchronous_motor_alone_behind_a_breaker_changes_nothing(
    diagram, fault_type, with_load_flow
):
    """The port had refused a motor whose bus has nothing else, of either kind."""
    other = read_sld(CASES / "sld" / "dynamic_unsupplied_loads.sld").find("M2")
    dead = diagram.find("M3")
    motor = replace(_drawn("Moto_d", "M3", dead.points[0], {}), parameters=other.parameters)
    results = []
    for components in (
        tuple(motor if c is dead else c for c in diagram.components),
        tuple(c for c in diagram.components if c is not dead),
    ):
        drawing = replace(diagram, components=components)
        flow = {"load_flow": solve_sld_load_flow(drawing)} if with_load_flow else {}
        results.append(_solve(drawing, fault_type, **flow))
    for label in CURRENT_TRANSFORMERS:
        for one, two in zip(*(result.currents(label) for result in results), strict=True):
            assert one == pytest.approx(two, abs=1e-6)
