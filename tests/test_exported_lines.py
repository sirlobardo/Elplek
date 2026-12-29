"""The capacitance of lines in the ATP and EMTP files.

Both programs take it in the third field of a pi section, as the susceptance of the whole section
in micromho. Elplek reads the susceptance in place of the number of parallel lines, and so
writes its square: practically nothing.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from elplek.gui import draw, edit
from elplek.sld import read_sld
from elplek.sld_atp import format_atp
from elplek.sld_emtp import format_emtp
from elplek.sld_initial_state import solve_sld_initial_state

ROOT = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
# TL1 has 3 uS/km and 10 km, and a load at its middle node, s1 = 0.3
DIAGRAM = ROOT / "sld" / "lf_transformer_connections.sld"


def _diagram(**values):
    diagram = read_sld(DIAGRAM)
    place = next(i for i, c in enumerate(diagram.components) if c.label == "TL1")
    for name, value in values.items():
        diagram = edit.change_parameter(diagram, place, name, str(value))
    return diagram


def _sections(text: str) -> list[list[float]]:
    """The capacitance of the three phases of each section."""
    lines = text.split("\r\n")
    return [
        [float(line[-6:]) for line in lines[number + 1 : number + 4]]
        for number, line in enumerate(lines)
        if "transmission line" in line
    ]


@pytest.mark.parametrize(
    ("values", "whole"),
    [({}, 30), ({"parall": 3}, 90), ({"len": 25}, 75), ({"S": 0}, 0), ({"S": 2.5e-4}, 2500)],
    ids=str,
)
def test_susceptance_of_the_whole_line(values, whole) -> None:
    diagram = _diagram(**values)
    first, second = _sections(format_atp(diagram))
    assert first == pytest.approx([0.3 * whole] * 3, rel=1e-3)
    assert second == pytest.approx([0.7 * whole] * 3, rel=1e-3)
    assert _sections(format_emtp(diagram)) == [pytest.approx([whole] * 3, rel=1e-3)]


def test_charging_current_of_the_calculation() -> None:
    """An open line takes the current of the capacitance in the file from its feeder."""
    diagram = draw.add(draw.new_diagram(), "feeder_d_img", 160, 80)
    diagram = draw.add(diagram, "Trline_d_img", 160, 80)
    for name, value in {"len": 50, "S": 4e-6, "parall": 2}.items():
        diagram = edit.change_parameter(diagram, 1, name, str(value))
    ((whole, *_),) = _sections(format_emtp(diagram))
    assert whole == pytest.approx(400, rel=1e-3)
    state = solve_sld_initial_state(diagram)
    voltage, current = (abs(q("F1")[0]) for q in (state.voltages, state.currents))
    # half of the capacitance is behind the impedance of the line, which raises the voltage there
    assert current == pytest.approx(voltage * whole * 1e-6, rel=5e-3)
