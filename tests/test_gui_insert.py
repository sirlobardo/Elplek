"""A component that is put on a wire opens it."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek.gui import draw  # noqa: E402
from elplek.gui.edit import BREAKERS, change_breaker  # noqa: E402
from elplek.gui.insert import insert  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.gui.problems import over_a_wire  # noqa: E402
from elplek.sld import SldDiagram, connect_sld, parse_sld, read_sld  # noqa: E402
from elplek.sld_write import format_sld  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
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


def _loose_on_paper(symbol: str) -> tuple[MainWindow, int]:
    """A window with the wire, and beside it a component that is connected to nothing."""
    make_application([])
    window = MainWindow()
    window.new_diagram()
    window._add(symbol, 400, 208)
    window._add_line("wire", DOWN)
    window.view.select([0])
    return window, len(window.diagram.components)


def _close(window: MainWindow) -> None:
    for one in window.open:
        one.changes.setClean()
    window.close()


@pytest.mark.parametrize("symbol", ["CurrTrafo_d_img", "Trline_d_img", "Switch_d_img"])
def test_a_loose_component_that_is_dragged_onto_a_wire(symbol) -> None:
    window, count = _loose_on_paper(symbol)
    before = window.diagram
    window._move(-160, 0)
    (place,) = window.view.selected_places()
    moved = window.diagram.components[place]
    first, last = sorted(moved.points[:2])
    assert moved.symbol == symbol and first == (240, 208)
    assert _wires(window.diagram) == [((240, 160), first), (last, (240, 320))]
    window._move(0, 32)  # it is connected now, and keeps its two wires
    assert len(_wires(window.diagram)) == 2 and over_a_wire(window.diagram) == ()
    window.changes.undo()
    window.changes.undo()
    assert window.diagram == before
    window._move(-160, 0, True)  # with Alt, as in Elplek
    assert _wires(window.diagram) == [tuple(DOWN)] and len(window.diagram.components) == count
    _close(window)


def test_a_wire_as_long_as_what_is_dragged_there_is_gone() -> None:
    window, _ = _loose_on_paper("CurrTrafo_d_img")
    window._add_line("wire", [(320, 208), (320, 240)])
    window._add("Switch_d_img", 480, 208)
    window.view.select([3])
    window._move(-160, 0)
    (place,) = window.view.selected_places()
    assert place == 2 and window.diagram.components[place].kind == "Breaker"
    assert _wires(window.diagram) == [tuple(DOWN)]
    _close(window)


def _joined(diagram: SldDiagram) -> set[frozenset]:
    """Which terminals of everything but the wires are connected with each other."""
    found: dict[int, set] = {}
    others = [i for i, c in enumerate(diagram.components) if c.kind != "wire"]
    nodes = connect_sld(diagram)
    for number, place in enumerate(others):
        for terminal, node in enumerate(nodes[place]):
            if node is not None:
                found.setdefault(node, set()).add((number, terminal))
    return {frozenset(ends) for ends in found.values()}


@pytest.mark.parametrize("path", sorted(CASES.glob("*.sld")), ids=lambda path: path.stem)
def test_nothing_is_connected_otherwise_in_the_reference_diagrams(path) -> None:
    """A closed breaker in the middle of a wire changes no connection, wherever it is put."""
    diagram = read_sld(path)
    number = sum(c.kind != "wire" for c in diagram.components)
    before = _joined(diagram)
    for wire in diagram.components:
        if wire.kind != "wire" or not wire.in_use:
            continue
        (x1, y1), (x2, y2) = wire.points[:2]
        x, y = draw.nearest((x1 + x2) / 2), draw.nearest((y1 + y2) / 2)
        after = insert(diagram, "Switch_d_img" if x1 == x2 else "Switch_l_img", x, y)
        if after.components[:-1] == diagram.components:
            continue  # too short, or connected there
        ends = {frozenset(e for e in one if e[0] != number) for one in _joined(after)}
        assert ends - {frozenset()} == before, wire.points[:2]
        assert over_a_wire(after) == ()
        back = parse_sld(format_sld(after))
        assert [c.points for c in back.components] == [c.points for c in after.components]
