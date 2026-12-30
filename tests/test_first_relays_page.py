"""The page "Your first relays": what it says to draw and to type gives its diagram and times."""

from __future__ import annotations

import os
import re
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek import (  # noqa: E402
    read_sld,
    sld_relay_activations,
    sld_warning_kinds,
    solve_sld_dynamic_fault,
    solve_sld_iec_fault,
)
from elplek.gui import draw  # noqa: E402
from elplek.gui.edit import set_value  # noqa: E402
from elplek.gui.problems import drawing_errors  # noqa: E402
from elplek.gui.study import Study, run_study  # noqa: E402
from elplek.sld import SldError  # noqa: E402

DOCS = Path(__file__).parents[1] / "docs"
PAGE = (DOCS / "first-relays.md").read_text(encoding="utf-8")
KINDS = {"three-phase": "three_phase", "line to earth": "single_line_to_ground"}


@pytest.fixture
def finished():
    return read_sld(DOCS / "first-relays.sld")


def _table(first: str) -> list[list[str]]:
    lines = PAGE[PAGE.index(f"| {first} |") :].split("\n\n")[0].splitlines()
    return [[cell.strip() for cell in line[1:-1].split("|")] for line in lines]


def _times(fault) -> dict[str, float]:
    return {a.relay: a.time_s for a in sld_relay_activations(fault) if a.time_s is not None}


def _current(fault) -> float:
    return abs(fault.solution.fault.phase_currents[0])


def _inverse(multiplier: float, current: float, setting: float) -> float:
    return multiplier * 0.14 / ((current / setting) ** 0.02 - 1)


def test_the_page_gives_its_diagram(finished) -> None:
    before = read_sld(DOCS / "first-network.sld")
    wires = ((240, 256), (240, 288)), ((272, 368), (272, 400))
    diagram = replace(before, components=tuple(
        c for c in before.components if c.points not in wires
    ))  # fmt: skip
    assert len(diagram.components) == len(before.components) - 2
    for x, y in (wires[0][0], wires[1][0]):
        diagram = draw.add(diagram, "CurrTrafo_d_img", x, y)
        diagram = draw.add(diagram, "PGQrelay_r_img", *diagram.components[-1].points[2])
    diagram = draw.add_line(diagram, "bus", [(208, 400), (320, 400)])
    assert "300 for *Primary*, 5 for *Secondary* and 0 for *Relays set in*" in PAGE
    typed = ["B4.Vn=13800"]
    for label in ("CT1", "CT2"):
        typed += [f"{label}.Primary=300", f"{label}.Secondary=5", f"{label}.Relays set in=0"]
    (_, *relays), _, *rows = _table("Line")
    assert relays == ["q1", "q2"]
    for name, *values in rows:
        typed += [f"{relay}.{name} P={v}" for relay, v in zip(relays, values, strict=True)]
    for text in typed:
        diagram = set_value(diagram, text)
    assert sorted(c.label for c in diagram.components) == sorted(
        c.label for c in finished.components
    )
    for label in {c.label for c in finished.components if c.label}:
        drawn, given = diagram.find(label), finished.find(label)
        assert drawn.points == given.points and drawn.kind == given.kind
        assert drawn.sections == given.sections
        assert drawn.parameters == pytest.approx(given.parameters)
    assert not list(sld_warning_kinds(finished)) and not drawing_errors(finished)
    assert draw.shown_in_elplek(finished) is finished


def test_the_times_of_the_table(finished) -> None:
    rows = _table("Fault")[2:]
    assert len(rows) == 3
    for kind, bus, current, load, line, between in rows:
        fault = solve_sld_iec_fault(finished, KINDS[kind], fault_at=bus)
        times = _times(fault)
        assert round(_current(fault)) == int(current.split()[0])
        assert f"{times['q1']:.3f} s" == line
        if bus == "B3":
            assert "q2" not in times and (load, between) == ("does not act", "")
        else:
            assert f"{times['q2']:.3f} s" == load
            assert f"{times['q1'] - times['q2']:.3f} s" == between


def test_the_times_of_a_dynamic_fault(finished) -> None:
    fault = solve_sld_dynamic_fault(finished, "three_phase", fault_at="B4")
    times = _times(fault)
    assert round(abs(fault.fault_currents[0][0])) == 1968
    assert (round(times["q2"], 3), round(times["q1"], 3)) == (0.163, 0.511)
    assert "take 0.163 and\n0.511 s" in PAGE


def test_the_check_by_hand(finished) -> None:
    times = _times(solve_sld_iec_fault(finished, "three_phase", fault_at="B4"))
    first, second = _inverse(0.05, 2158, 240), _inverse(0.14, 2158, 300)
    assert (times["q2"], times["q1"]) == pytest.approx((first, second), rel=1e-4)
    assert (round(first, 3), round(second, 3)) == (0.156, 0.487)
    assert round((0.156 + 0.3) / _inverse(1, 2158, 300), 3) == 0.131


def test_how_far_the_fast_stage_reaches(finished) -> None:
    for length, current, fast in ((3.3, 2704, True), (3.4, 2665, False)):
        shorter = set_value(finished, f"TL1.len={length}")
        fault = solve_sld_iec_fault(shorter, "three_phase", fault_at="B3")
        assert round(_current(fault)) == current
        assert re.search(rf"{length} km .*?{current} A", PAGE)
        time = _times(fault)["q1"]
        assert time == pytest.approx(0.05 if fast else _inverse(0.14, current, 300), rel=1e-3)


@pytest.mark.parametrize("method", ["iec", "dynamic"])
def test_a_wire_under_a_current_transformer(finished, method) -> None:
    diagram = draw.add_line(finished, "wire", [(240, 256), (240, 288)])
    with pytest.raises(SldError, match="CT1 is bridged by another connection"):
        run_study(diagram, Study(method, "3ph", "B4"))
