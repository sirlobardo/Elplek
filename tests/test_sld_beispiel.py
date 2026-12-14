"""Faults of `beispiel.sld` and the pages of Elplek's report window."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python-port" / "reference-cases"))
import compare_sld_beispiel as reference  # noqa: E402

from elplek import solve_sld_dynamic_fault  # noqa: E402
from elplek.sld_load_flow import _load_scenarios  # noqa: E402


def test_the_whole_reports_are_read() -> None:
    example = reference.diagram()
    meters = {item.label for item in example.components if item.kind == "Current Transformer"}
    assert len(meters) == 16
    for name in reference.IEC_EXPORTS.values():
        assert reference.read_report(name)[0].keys() == {"fault", *meters}
    for name in reference.FLOW_EXPORTS:
        assert reference.read_dynamic(name).keys() == meters
    for name, (_, time, *_) in reference.DYNAMIC_EXPORTS.items():
        assert reference.read_dynamic(name).keys() == (meters if time else {"fault", *meters})


def test_currents_are_those_of_elplek() -> None:
    errors = reference.compare()
    assert sum(not name.endswith("angle") for name in errors) == (16 * 16 + 11) * 3 + 4 * 2
    assert {name: pair for name, pair in errors.items() if not pair[0] <= pair[1]} == {}


def test_a_load_of_an_old_file_has_the_scenarios_of_a_new_load() -> None:
    example = reference.diagram()
    load = example.find("Ld1")
    assert load.sections == ()
    scenarios = _load_scenarios(load)
    assert scenarios.keys() == {"A", "B", "C"}
    assert all(item.power() == pytest.approx(1 / 3) for item in scenarios.values())
    # without a scenario the load's own data count, and the current is another one
    own = solve_sld_dynamic_fault(example, "three_phase", times=[0.0])
    assert abs(own.fault_currents[0][0]) == pytest.approx(7169.8, abs=0.1)
