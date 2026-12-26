"""Elplek's option "3w trafo impedances checked" (``CheckW3Imped``)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from elplek.elplek_iec60909 import _checked_leakages
from elplek.sld import read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault

SLD = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases" / "sld"


def test_consistent_leakages_are_kept() -> None:
    assert _checked_leakages(10.0, 8.0, 3.0, 2.0, 2.0) == (10.0, 3.0, 2.0)


@pytest.mark.parametrize(
    ("leakages", "expected"),
    [
        # X12 = 30 against 8 + 3*4 = 20
        ((30.0, 8.0, 3.0, 2.0, 2.0), (30.0 * 0.99 * 20 / 30, 3.0, 2.0)),
        # X23 = 10*4 = 40 against 5 + 8 = 13, reduced in ohms of side 2
        ((5.0, 8.0, 10.0, 2.0, 2.0), (5.0, 10.0 * 0.99 * 13 / 40, 2.0)),
        # X13 = 20 against 5 + 4 = 9, X31 is reduced
        ((5.0, 20.0, 1.0, 2.0, 2.0), (5.0, 1.0, 2.0 * 0.99 * 9 / 20)),
        # equal to the sum is reduced too, and of equal ones the last
        ((10.0, 10.0, 0.0, 1.0, 1.0), (10.0, 0.0, 0.99)),
    ],
)
def test_the_largest_is_reduced(leakages, expected) -> None:
    assert _checked_leakages(*leakages) == pytest.approx(expected)


def test_without_reactances_nothing_changes() -> None:
    assert _checked_leakages(0.0, 0.0, 0.0, 0.0, 1.0) == (0.0, 0.0, 0.0)


def test_the_option_changes_a_fault_behind_the_transformer() -> None:
    """X23 of T3 in `gai_2021_fig6.sld` is 17 times X12 + X13 in ohms of side 1. It is
    in the zero sequence of side 2, behind the delta, but not in a three-phase fault."""
    diagram = read_sld(SLD / "gai_2021_fig6.sld")
    diagram = replace(
        diagram,
        components=tuple(
            replace(c, left=160, top=112) if c.kind == "Short Circuit" else c
            for c in diagram.components
        ),
    )
    currents = {}
    for checked in (False, True):
        network = replace(diagram, checked_three_winding_impedances=checked)
        for fault_type in ("single_line_to_ground", "three_phase"):
            fault = solve_sld_dynamic_fault(network, fault_type, times=[0])
            currents[checked, fault_type] = abs(fault.fault_currents[0][0])
    assert currents[True, "three_phase"] == pytest.approx(currents[False, "three_phase"])
    assert currents[True, "single_line_to_ground"] > currents[False, "single_line_to_ground"] + 50


def test_agrees_with_elplek() -> None:
    import sys

    sys.path.insert(0, str(SLD.parent))
    import compare_sld_three_winding_checked as reference

    for port, elplek in reference.compare().values():
        assert abs(port.real - elplek.real) <= reference.LIMIT
        assert abs(port.imag - elplek.imag) <= reference.LIMIT
