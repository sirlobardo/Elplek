"""The colors of the components, chosen and by voltage."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QPointF  # noqa: E402

from elplek.gui.colors import _levels, change_color, color_by_voltage  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import parse_sld, read_sld  # noqa: E402
from elplek.sld_write import format_sld  # noqa: E402

CASE = Path(__file__).parents[1] / "python-port/reference-cases/sld/relay_coordination.sld"


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.show()
    window.open_file(CASE)
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


def _black(diagram):
    return replace(diagram, components=tuple(replace(c, color=1) for c in diagram.components))


def _buses(diagram) -> dict[str, int]:
    return {c.label: c.color for c in diagram.components if c.kind == "bus"}


def test_the_colors_by_voltage_are_those_that_the_author_chose() -> None:
    diagram = read_sld(CASE)
    colored, text = color_by_voltage(_black(diagram))
    assert _buses(colored) == _buses(diagram)
    lines = [i for i, c in enumerate(diagram.components) if c.kind == "Transmission line/km"]
    assert {colored.components[i].color for i in lines} == {2}
    black = [c for c in colored.components if "elay" in c.kind or c.kind.startswith("Transf")]
    assert {c.color for c in black} == {1}
    assert [part.split()[-1] for part in text.split(", ")] == ["green", "blue", "violet", "red"]
    assert color_by_voltage(colored)[0] == colored
    back = parse_sld(format_sld(colored))
    assert [c.color for c in back.components] == [c.color for c in colored.components]


def test_voltages_that_are_nearly_the_same_are_one_level() -> None:
    assert _levels([10e3, 400, 10.5e3, 400, 380e3, 400e3, 11.5e3, 9.6e3]) == [
        [400e3, 380e3], [11.5e3], [10.5e3, 10e3, 9.6e3], [400]]  # fmt: skip


def test_a_diagram_without_a_voltage_is_refused() -> None:
    diagram = read_sld(CASE)
    bus = next(c for c in diagram.components if c.kind == "bus")
    with pytest.raises(ValueError, match="gives a voltage"):
        color_by_voltage(replace(diagram, components=(bus,), other_lines=()))
    with pytest.raises(ValueError, match="no color 7"):
        change_color(diagram, [0], 7)


def test_a_color_is_chosen_for_the_selected_components(window) -> None:
    places = [i for i, c in enumerate(window.diagram.components) if c.kind == "bus"][:2]
    window.view.select(places)
    menu = window.menu_for(places[0], QPointF())
    (colors,) = (a.menu() for a in menu.actions() if a.text() == "C&olor")
    names = [action.text() for action in colors.actions()]
    assert names == ["Black", "Blue", "Green", "Red", "Light blue", "Violet"]
    assert not any(action.isChecked() for action in colors.actions())  # they have two
    before = window.diagram
    colors.actions()[4].trigger()
    assert [window.diagram.components[place].color for place in places] == [5, 5]
    assert window.view.selected_places() == [] and window.changes.count() == 1
    window.view.select(places)
    window._fill_colors(window.color_menu)  # as when the Edit menu opens
    assert [a.text() for a in window.color_menu.actions() if a.isChecked()] == ["Light blue"]
    window.changes.undo()
    assert window.diagram == before
    window.view.select([])
    window._fill_colors(window.color_menu)
    assert not window.color_menu.isEnabled()


def test_the_window_colors_by_voltage_and_tells_the_levels(window) -> None:
    window._select_all()
    window._color(1)
    assert set(_buses(window.diagram).values()) == {1}
    window.run_fault("3ph")
    window.voltage_action.trigger()
    assert _buses(window.diagram) == _buses(read_sld(CASE))
    assert "220 kV green" in window.statusBar().currentMessage()
    assert window.result is not None and window.changes.count() == 2
    window.new_diagram()
    window.voltage_action.trigger()
    assert "gives a voltage" in window.statusBar().currentMessage()


def test_the_colors_need_a_diagram(application) -> None:
    window = MainWindow()
    window._fill_colors(window.color_menu)
    assert not window.color_menu.isEnabled() and not window.voltage_action.isEnabled()
    window.close()
