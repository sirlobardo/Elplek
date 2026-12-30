"""A component that is put on a wire opens it."""

from __future__ import annotations

import os
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek.gui import draw  # noqa: E402
from elplek.gui.edit import BREAKERS, change_breaker  # noqa: E402
from elplek.gui.insert import insert  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import SldDiagram, connect_sld  # noqa: E402

DOWN = [(240, 160), (240, 320)]


def _wired(*paths) -> SldDiagram:
    diagram = draw.new_diagram()
    for path in paths:
        diagram = draw.add_line(diagram, "wire", path)
    return diagram


def _wires(diagram: SldDiagram) -> list[tuple]:
    return sorted(c.points[:2] for c in diagram.components if c.kind == "wire")


@pytest.mark.parametrize("symbol", [
    "CurrTrafo_d_img", "Trline_d_img", "TrafoDY_d_img", "Switch_d_img", "symbolv_a_img",
])  # fmt: skip
def test_the_wire_ends_at_both_sides(symbol) -> None:
    before = _wired(DOWN)
    diagram = insert(before, symbol, 240, 208)
    new = diagram.components[-1]
    first, last = sorted(new.points[:2])
    assert new.symbol == symbol and (first[0], last[0]) == (240, 240)
    assert _wires(diagram) == [((240, 160), first), (last, (240, 320))]
    nodes = connect_sld(diagram, through_current_transformers=False)[-1][:2]
    assert (nodes[0] == nodes[1]) is (new.kind in BREAKERS)  # a new one is closed
    if new.kind in BREAKERS:
        nodes = connect_sld(change_breaker(diagram, len(diagram.components) - 1, False))[-1]
        assert nodes[0] != nodes[1]
    identifiers = [c.identifier for c in diagram.components]
    assert len(set(identifiers)) == 3 and before.components[0].identifier in identifiers


def test_a_horizontal_wire() -> None:
    diagram = insert(_wired([(160, 240), (320, 240)]), "Trline_l_img", 208, 240)
    first, last = sorted(diagram.components[-1].points[:2])
    assert _wires(diagram) == [((160, 240), first), (last, (320, 240))]


def test_at_the_end_of_a_wire_and_over_all_of_it() -> None:
    symbol = "CurrTrafo_d_img"  # 32 long
    assert _wires(insert(_wired(DOWN), symbol, 240, 160)) == [((240, 192), (240, 320))]
    assert _wires(insert(_wired(DOWN), symbol, 240, 288)) == [((240, 160), (240, 288))]
    short = [(240, 160), (240, 192)]
    assert _wires(insert(_wired(short), symbol, 240, 160)) == []


def test_a_wire_of_two_parts() -> None:
    parts = [(240, 160), (240, 224)], [(240, 224), (240, 320)]
    diagram = insert(_wired(*parts), "CurrTrafo_d_img", 240, 208)
    assert _wires(diagram) == [((240, 160), (240, 208)), ((240, 240), (240, 320))]


def test_what_is_not_all_along_the_wire_leaves_it() -> None:
    for wires, symbol, x, y in (
        ([DOWN], "CurrTrafo_d_img", 240, 304),  # beyond the end
        ([DOWN], "CurrTrafo_l_img", 240, 208),  # across
        ([DOWN], "CurrTrafo_d_img", 256, 208),  # beside
        ([DOWN], "Load_d_img", 240, 208),  # one terminal
        ([DOWN], "feeder_d_img", 240, 320),
        ([DOWN, [(240, 224), (320, 224)]], "CurrTrafo_d_img", 240, 208),  # a branch between
    ):
        before = _wired(*wires)
        assert _wires(insert(before, symbol, x, y)) == _wires(before), (symbol, x, y)
    unused = _wired(DOWN)
    unused = replace(unused, components=(replace(unused.components[0], in_use=False),))
    assert _wires(insert(unused, "CurrTrafo_d_img", 240, 208)) == _wires(unused)


def test_a_bus_is_not_opened() -> None:
    before = draw.add_line(draw.new_diagram(), "bus", DOWN)
    diagram = insert(before, "CurrTrafo_d_img", 240, 208)
    assert diagram.components[:-1] == before.components


def test_the_window_selects_the_component_and_takes_all_back() -> None:
    make_application([])
    window = MainWindow()
    window.new_diagram()
    window._add_line("wire", DOWN)
    before = window.diagram
    for y in (160, 208):  # with less, and with more wires
        window._add("CurrTrafo_d_img", 240, y)
        count = len(window.diagram.components)
        assert window.view.selected_places() == [count - 1]
        assert window.diagram.components[-1].label == "CT1"
        window.changes.undo()
        assert window.diagram == before
        window.changes.redo()
        assert len(window.diagram.components) == count
        window.changes.undo()
    for one in window.open:
        one.changes.setClean()
    window.close()
