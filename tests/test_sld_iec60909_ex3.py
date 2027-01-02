"""Elplek's own IEC 60909 example and the pages of Elplek's report window."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python-port" / "reference-cases"))
import compare_sld_iec60909_ex3 as reference  # noqa: E402

from elplek import solve_sld_iec_fault  # noqa: E402


@pytest.mark.parametrize("name", reference.EXPORTS.values())
def test_the_whole_report_is_read(name: str) -> None:
    example = reference.diagram()
    meters = {item.label for item in example.components if item.kind == "Current Transformer"}
    currents, single = reference.read_report(name)
    assert len(meters) == 51
    assert currents.keys() == {"fault", *meters}
    assert all(len(phases) == 3 for phases in currents.values())
    assert single.keys() == {"Ip", "Ib"}


def test_currents_are_those_of_elplek() -> None:
    errors = reference.compare()
    assert sum(not name.endswith("angle") for name in errors) == 4 * (52 * 3 + 2)
    assert {name: pair for name, pair in errors.items() if not pair[0] <= pair[1]} == {}


def test_the_place_of_the_fault_counts() -> None:
    """At the station's bus another correction applies; Elplek's current is not this one."""
    fault = solve_sld_iec_fault(reference.diagram(), fault_at="G1").solution.fault
    assert abs(fault.phase_currents[0]) == pytest.approx(97918.2, abs=0.1)
