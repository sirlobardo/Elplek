from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

COMPARATOR = (
    Path(__file__).resolve().parents[1]
    / "python-port"
    / "reference-cases"
    / "compare_load_flow_generator.py"
)


def _load_comparator():
    spec = importlib.util.spec_from_file_location(COMPARATOR.stem, COMPARATOR)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_generator_feeder_and_load_match_elplek_result_boxes() -> None:
    comparator = _load_comparator()
    for name, (magnitude_error, angle_error) in comparator.compare().items():
        magnitude_limit, angle_limit = comparator.TOLERANCES[name]
        assert magnitude_error <= magnitude_limit, name
        assert angle_error <= angle_limit, name


def test_generator_holds_its_power_and_set_voltage() -> None:
    comparator = _load_comparator()
    values = comparator.solve()
    assert values["G1 power"].real == pytest.approx(comparator.GENERATOR_POWER)
    assert abs(values["G1 terminal voltage"]) == pytest.approx(
        comparator.GENERATOR_TERMINAL_LL
    )
