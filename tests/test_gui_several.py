"""Changing several components together, copying parameters, and other symbols."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QPointF, Qt  # noqa: E402

from elplek.gui import draw, several  # noqa: E402
from elplek.gui.edit import change_breaker, change_use, is_closed, save_diagram  # noqa: E402
from elplek.gui.follow import follow  # noqa: E402
from elplek.gui.settings import value  # noqa: E402
from elplek.gui.symbols import drawing  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import SldDiagram, read_sld  # noqa: E402

FILES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"


def _with(*symbols: str) -> SldDiagram:
    diagram = draw.new_diagram()
    for number, symbol in enumerate(symbols):
        diagram = draw.add(diagram, symbol, 160 + 96 * number, 160)
    return diagram


@pytest.fixture
def loads() -> SldDiagram:
    return _with("Load_d_img", "Load_d_img", "feeder_d_img", "Load_r_img")


def test_a_parameter_of_several(loads) -> None:
    changed = several.change_parameters(loads, (0, 1, 3), "Vn", "6300")
    assert [changed.components[i]["Vn"] for i in (0, 1, 3)] == [6300.0] * 3
    assert changed.components[2] == loads.components[2]
    one = several.change_parameters(changed, (1,), "Vn", "400")
    assert several.shared_value(one, (0, 1), "Vn") == several.VARIES
    assert several.shared_value(one, (0, 3), "Vn") == "6300"
    with pytest.raises(ValueError):
        several.change_parameters(loads, (0, 1), "Vn", "much")


def test_which_can_be_changed_together(loads) -> None:
    assert several.with_parameters(loads, (0, 1, 3)) == (0, 1, 3)
    assert several.with_parameters(loads, (0, 2)) == ()
    wired = draw.add_line(loads, "wire", [(320, 320), (400, 320)])
    assert several.with_parameters(wired, (0, 1, 4)) == (0, 1)  # a wire has none
    assert list(several.kinds(wired, range(5))) == ["Load", "Feeder", "wire"]


def test_parameters_are_copied(loads) -> None:
    source = replace(
        several.change_parameters(loads, (0,), "VA", "5e6").components[0], color=3
    )
    pasted, number = several.paste_parameters(loads, range(4), source)
    assert number == 3
    for place in (0, 1, 3):
        assert pasted.components[place].parameters == source.parameters
        old = loads.components[place]
        assert replace(pasted.components[place], parameters=old.parameters) == old
    with pytest.raises(ValueError):
        several.paste_parameters(loads, (2,), source)


@pytest.mark.parametrize("name", ["relay_parameter_groups.sld", "distance_open_breakers.sld",
                                  "iec_four_coupled_lines.sld"])  # fmt: skip
def test_parameters_of_every_kind_are_copied(name) -> None:
    diagram = read_sld(FILES / name)
    for component in diagram.components:
        if several.can_copy_parameters(component):
            places = several.of_kind(diagram, component.kind)
            pasted, _ = several.paste_parameters(diagram, places, component)
            for place in places:
                assert pasted.components[place].parameters == component.parameters
                assert pasted.components[place].label == diagram.components[place].label


SYMBOLS = {
    "Breaker": ("Switch_d_img", "Switch_l_img"),
    "breaker-2": ("symbolv_a_img", "symbolh_a_img"),
    "Transmission line/km": ("Trline_d_img", "Trline_r_img"),
}


@pytest.mark.parametrize(
    ("symbol", "number"),
    [(s, n) for kind, symbols in SYMBOLS.items() for s in symbols for n in several.SYMBOLS[kind]],
)
def test_symbols_are_drawn_and_saved(symbol, number, tmp_path) -> None:
    diagram = several.change_symbol(_with(symbol), (0,), number)
    component = diagram.components[0]
    assert several.symbol_of(component) == number
    save_diagram(diagram, tmp_path / "a.sld")
    assert read_sld(tmp_path / "a.sld").components[0].extra_parameter == number
    drawn = {drawing(component)}
    if component.kind != "Transmission line/km":
        status = "Breaker" if component.kind == "Breaker" else "open"
        other = replace(component, status=status)
        assert is_closed(other) != is_closed(component)
        drawn.add(drawing(other))
        assert len(drawn) == 2  # an open one is not taken for a closed one
    for shapes in drawn:
        ends = {point for shape in shapes for point in shape.points}
        assert set(component.points[:2]) <= ends  # it reaches what it is connected to


def test_each_symbol_is_another_one() -> None:
    for kind, symbols in SYMBOLS.items():
        diagram = _with(symbols[0])
        drawn = {drawing(several.change_symbol(diagram, (0,), n).components[0])
                 for n in several.SYMBOLS[kind]}  # fmt: skip
        assert len(drawn) == len(several.SYMBOLS[kind])
    # an open breaker whose closed contact is an arc is drawn without the arc, as in Elplek
    diagram = change_breaker(_with(SYMBOLS["Breaker"][0]), 0, False)
    drawn = {drawing(several.change_symbol(diagram, (0,), n).components[0])
             for n in several.SYMBOLS["Breaker"]}  # fmt: skip
    assert len(drawn) == len(several.SYMBOLS["Breaker"]) - 1


def test_symbols_that_elplek_does_not_have() -> None:
    diagram = _with("Switch_d_img", "symbolv_a_img")
    diagram = draw.add_line(diagram, "wire", [(320, 320), (400, 320)])
    for number, shown in ((7, (4, 7, 1)), (-1, (4, 1, 1)), (99, (4, 1, 1))):
        for component, expected in zip(diagram.components, shown):
            component = replace(component, extra_parameter=number)
            assert several.symbol_of(component) == expected
            assert drawing(component)


def test_new_wires_are_as_those_they_continue() -> None:
    diagram = draw.add_line(_with("Load_d_img"), "wire", [(160, 160), (160, 64)])
    diagram = draw.add_line(diagram, "bus", [(96, 64), (320, 64)])
    diagram = several.change_symbol(diagram, (1,), 1)
    after = follow(diagram, [0], 64, 0).diagram
    wires = [c for c in after.components if c.kind == "wire"]
    assert wires and {wire.extra_parameter for wire in wires} == {1}


@pytest.fixture
def window():
    make_application([])
    window = MainWindow()
    window.resize(1200, 800)
    window.show()
    window.open_file(FILES / "lf_load_scaling.sld")
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


def _kind(window, kind: str) -> list[int]:
    return several.of_kind(window.diagram, kind)


def _cell(window, name: str):
    rows = [row.name for row in window._cells.rows]
    return window.properties.item(rows.index(name), 1)


def test_the_panel_changes_several(window) -> None:
    loads = _kind(window, "Load")
    assert len(loads) > 1
    window.view.select(loads)
    assert window.heading.text() == f"{len(loads)} components"
    assert not window.name.isVisible()
    _cell(window, "Vn").setText("19000")
    assert {window.diagram.components[p]["Vn"] for p in loads} == {19000.0}
    assert window.view.selected_places() == loads  # to change another one
    window.changes.undo()
    assert {window.diagram.components[p]["Vn"] for p in loads} != {19000.0}

    window.in_use.click()
    assert not any(window.diagram.components[p].in_use for p in loads)
    window.changes.undo()
    window._change("use", lambda d: change_use(d, loads[0], False))
    assert window.in_use.checkState() == Qt.CheckState.PartiallyChecked
    window.in_use.click()
    assert all(window.diagram.components[p].in_use for p in loads)
    assert window.in_use.checkState() == Qt.CheckState.Checked


def test_different_values_are_not_overwritten(window) -> None:
    loads = _kind(window, "Load")
    window.view.select(loads)
    before = [window.diagram.components[p]["VA"] for p in loads]
    if len(set(before)) == 1:
        window.diagram = several.change_parameters(window.diagram, loads[:1], "VA", "12345")
        window._show_selection()
        before[0] = 12345.0
    assert _cell(window, "VA").text() == several.VARIES
    _cell(window, "VA").setText(several.VARIES)
    assert [window.diagram.components[p]["VA"] for p in loads] == before


def test_only_one_kind_of_a_mixed_selection(window) -> None:
    window.view.select(range(len(window.diagram.components)))
    assert window.properties.rowCount() == 0 and "Load" in window.kinds.text()
    window.kinds.linkActivated.emit("Load")
    assert window.view.selected_places() == _kind(window, "Load")
    assert window.properties.rowCount() > 0
    window.view.select([])
    assert window.heading.text() == "Select a component" and not window.kinds.isVisible()


def _action(menu, start: str):
    return next(a for a in menu.actions() if a.text().replace("&", "").startswith(start))


def test_the_menu_for_symbols_and_parameters(window) -> None:
    wires = _kind(window, "wire")
    window.view.select(wires[:2])
    symbols = _action(window.menu_for(wires[0], QPointF()), "Symbol").menu()
    assert [a.text() for a in symbols.actions()] == ["Solid", "Dashed", "Dotted"]
    symbols.actions()[1].trigger()
    assert [window.diagram.components[p].extra_parameter for p in wires[:3]] == [1, 1, 0]

    loads = _kind(window, "Load")
    window.view.select(loads[:1])
    menu = window.menu_for(loads[0], QPointF())
    assert not _action(menu, "Symbol").isEnabled()
    _action(menu, "Copy parameters").trigger()
    _action(menu, "Select all").trigger()
    assert window.view.selected_places() == loads
    _action(window.menu_for(loads[0], QPointF()), "Paste parameters").trigger()
    parameters = {window.diagram.components[p].parameters for p in loads}
    assert len(parameters) == 1
    window.view.select(wires[:1])
    texts = [a.text() for a in window.menu_for(wires[0], QPointF()).actions()]
    assert "Paste pa&rameters" not in texts
    window._paste_parameters()
    assert "none is selected" in window.statusBar().currentMessage()


def test_breakers_are_opened_together(window) -> None:
    window._change("adding", lambda d: draw.add(d, "Switch_d_img", 600, 400), added=True)
    window._change("adding", lambda d: draw.add(d, "symbolv_a_img", 700, 400), added=True)
    both = _kind(window, "Breaker") + _kind(window, "breaker-2")
    window.view.select(both)
    _action(window.menu_for(both[0], QPointF()), "Close the breakers").trigger()
    assert all(is_closed(window.diagram.components[p]) for p in both)
    window.closed.click()
    assert not any(is_closed(window.diagram.components[p]) for p in both)
