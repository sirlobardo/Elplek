"""The page "Your first network": what it says to type gives its diagram and its results."""

from __future__ import annotations

import os
import re
from math import sqrt
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek import (  # noqa: E402
    impedance_forms,
    read_sld,
    sld_warning_kinds,
    solve_sld_dynamic_fault,
    solve_sld_iec_fault,
)
from elplek.cli import main  # noqa: E402
from elplek.gui import bases, draw  # noqa: E402
from elplek.gui.edit import change_parameter  # noqa: E402

DOCS = Path(__file__).parents[1] / "docs"
FILE = DOCS / "first-network.sld"
PAGE = (DOCS / "first-network.md").read_text(encoding="utf-8")


def _place(diagram, label: str) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.label == label)


def _table(after: str) -> list[list[str]]:
    lines = PAGE.split(after)[1].split("\n\n")[1].splitlines()
    return [[cell.strip() for cell in line[1:-1].split("|")] for line in lines]


def _typed(diagram, before: str, label: str, units: str, form: str | None):
    """The diagram with the table of this component typed from the left to the right."""
    names, _, values = _table(before)
    at = (_place(diagram, label),)
    for name, value in zip(names, values, strict=True):
        rows = bases.table_in(diagram, at, units, None, form).rows
        key = next(row.keys[0] for row in rows if row.name == name)
        diagram = bases.change_in(diagram, at, key, value, units, None, form)
    return diagram


def _drawn():
    diagram = draw.add(draw.new_diagram(60), "feeder_d_img", 240, 80)
    for y in (128, 256, 368):
        diagram = draw.add_line(diagram, "bus", [(160, y), (320, y)])
    diagram = draw.add(diagram, "TrafoDY_d_img", 240, 176)
    diagram = draw.add(diagram, "Trline_d_img", 240, 288)
    diagram = draw.add(diagram, "Load_d_img", 272, 400)
    for x, first, last in ((240, 80, 128), (240, 128, 176), (240, 208, 256), (240, 256, 288),
                           (240, 320, 368), (272, 368, 400)):  # fmt: skip
        diagram = draw.add_line(diagram, "wire", [(x, first), (x, last)])
    return diagram


def test_the_page_gives_its_diagram() -> None:
    diagram = _typed(_drawn(), "**Feeder F1.**", "F1", bases.PHYSICAL, impedance_forms.RATIOS)
    for before in ("**Transformer T1.**", "Then the no-load current"):
        diagram = _typed(diagram, before, "T1", bases.PERCENT, impedance_forms.WITH_RATIO)
    diagram = _typed(diagram, "**Line TL1.**", "TL1", bases.PHYSICAL, None)
    assert "Vn is 69000 at B1, and 13800 at B2 and B3" in PAGE
    assert "VA is 4e6, Vn is 13800 and pf is 0.92" in PAGE
    for label, name, value in (("B1", "Vn", "69000"), ("B2", "Vn", "13800"),
                               ("B3", "Vn", "13800"), ("Ld1", "VA", "4e6"),
                               ("Ld1", "Vn", "13800"), ("Ld1", "pf", "0.92")):  # fmt: skip
        diagram = change_parameter(diagram, _place(diagram, label), name, value)
    finished = read_sld(FILE)
    assert finished.frequency == 60
    labels = [c.label for c in finished.components if c.label]
    assert sorted(labels) == ["B1", "B2", "B3", "F1", "Ld1", "T1", "TL1"]
    for label in labels:
        typed = diagram.components[_place(diagram, label)]
        given = finished.components[_place(finished, label)]
        values = zip(typed.parameters, given.parameters, strict=True)
        assert all(a == b or a == pytest.approx(b, rel=1e-5) for a, b in values), label
    assert not list(sld_warning_kinds(finished))
    assert draw.shown_in_elplek(finished) is finished


def test_the_faults_of_the_table() -> None:
    kinds = {"three-phase": "three_phase", "line to earth": "single_line_to_ground"}
    diagram, rows = read_sld(FILE), _table("at the fault, for DYN at its beginning:")[2:]
    assert len(rows) == 4
    for fault, bus, dynamic, iec in rows:
        found = solve_sld_dynamic_fault(diagram, kinds[fault], times=[0], fault_at=bus)
        assert round(abs(found.fault_currents[0][0])) == int(dynamic.split()[0])
        found = solve_sld_iec_fault(diagram, kinds[fault], fault_at=bus)
        assert round(abs(found.solution.fault.phase_currents[0])) == int(iec.split()[0])


def test_the_load_flow(capsys) -> None:
    assert main(["load-flow", str(FILE), "--csv"]) == 0
    line = next(r for r in capsys.readouterr().out.splitlines() if "Ld1" in r)
    numbers = [float(n) for n in re.findall(r"-?\d+\.\d+(?:e-?\d+)?", line)]
    voltage, current = (abs(complex(*numbers[i : i + 2])) for i in (0, 2))
    assert (round(voltage / 10) / 100, round(voltage / 138, 1)) == (12.89, 93.4)
    assert round(current) == 179
    assert "12.89 kV, 93.4 % of 13.8 kV, and takes 179 A" in PAGE


def test_a_neutral_that_was_forgotten_leaves_no_current() -> None:
    diagram = read_sld(FILE)
    new = _drawn().components[_place(_drawn(), "T1")]
    assert (new["Rg2"], new["Xg2"]) == (1e6, 1e6)
    for name in ("Rg2", "Xg2"):
        other = change_parameter(diagram, _place(diagram, "T1"), name, "1e6")
        found = solve_sld_iec_fault(other, "single_line_to_ground", fault_at="B3")
        assert abs(found.solution.fault.phase_currents[0]) < 1


def test_the_check_by_hand() -> None:
    feeder, transformer = 13800**2 / 1000e6, 0.08 * 13800**2 / 10e6
    assert (round(feeder, 3), round(transformer, 3)) == (0.190, 1.524)
    assert round(feeder + transformer, 3) == 1.714
    assert round(13800 / sqrt(3) / (feeder + transformer)) == 4649
    correction = 0.95 * 1.1 / (1 + 0.6 * 0.08)
    assert round(correction, 3) == 0.997
    iec = 1.1 * 13800 / sqrt(3) / (1.1 * feeder + correction * transformer)
    assert round(iec, -1) == 5070 and "= 5070\\ \\text{A}" in PAGE
