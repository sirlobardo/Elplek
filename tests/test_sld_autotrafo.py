"""Faults of `autotrafo.sld` and the pages of Elplek's report window."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python-port" / "reference-cases"))
import compare_sld_autotrafo as reference  # noqa: E402

from elplek import AutotransformerCurrentWarning, solve_sld_dynamic_fault  # noqa: E402


def test_the_whole_reports_are_read() -> None:
    for name in reference.IEC_EXPORTS.values():
        assert reference.read_report(name)[0].keys() == {"fault", "CT4", "CT5"}
    for name in reference.FLOW_EXPORTS:
        assert reference.read_dynamic(name).keys() == {"CT4", "CT5"}
    for name in reference.DYNAMIC_EXPORTS:
        assert reference.read_dynamic(name).keys() == {"fault", "CT4", "CT5"}


def test_currents_are_those_of_elplek() -> None:
    errors = reference.compare()
    sizes = [name for name in errors if not name.endswith("angle")]
    assert len(sizes) == (10 * 3 + 2 * 2) * 3 + 4 * 2
    assert {name: pair for name, pair in errors.items() if not pair[0] <= pair[1]} == {}


def test_secondary_current_is_reversed_with_a_warning() -> None:
    result = solve_sld_dynamic_fault(reference.diagram(), "line_to_line_ab", times=[0.0])
    with pytest.warns(AutotransformerCurrentWarning, match="CT5"):
        [measured] = result.currents("CT5")
    # nothing but the load is behind CT5, and the autotransformer itself gives the true current
    assert measured == pytest.approx([-value for value in result.currents("Ld3")[0]])
    assert measured == pytest.approx([-value for value in result.currents("AT2", 1)[0]])


def test_something_else_beside_the_autotransformer() -> None:
    """`AutoTrafoRes` and `TComp.SumCurr`: the sum of what the components at the first side of
    CT5 give out, the autotransformer with the wrong sign, so that its size is wrong too."""
    diagram = reference.diagram()
    behind = next(c for c in diagram.components if c.label == "Ld3")
    beside = replace(behind, label="Ld4", top=behind.top - 32)
    diagram = replace(diagram, components=(*diagram.components, beside))
    result = solve_sld_dynamic_fault(diagram, "line_to_line_ab", times=[0.0])
    with pytest.warns(AutotransformerCurrentWarning, match="CT5"):
        [measured] = result.currents("CT5")
    into_beside, into_behind, out = (
        np.array(result.currents(*end)[0]) for end in (("Ld4",), ("Ld3",), ("AT2", 1))
    )
    assert out == pytest.approx(into_beside + into_behind)  # the true currents
    assert measured == pytest.approx(-out - into_beside)
    assert abs(measured[0]) > 1.2 * abs(into_behind[0])
