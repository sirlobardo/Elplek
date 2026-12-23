"""Drawing in the window with the mouse and the keyboard, without a screen."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QFileDialog, QMessageBox  # noqa: E402

from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import read_sld  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
LEFT, SHIFT, CONTROL = (Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier,
                        Qt.KeyboardModifier.ControlModifier)  # fmt: skip
NONE = Qt.KeyboardModifier.NoModifier


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.resize(1400, 900)
    window.show()
    window.new_diagram()
    yield window
    window.changes.setClean()
    window.close()


def _at(window, x: float, y: float) -> QPoint:
    return window.view.mapFromScene(QPointF(x, y))


def _click(window, x: float, y: float, keys=NONE, button=LEFT) -> None:
    QTest.mouseClick(window.view.viewport(), button, keys, _at(window, x, y))


def _drag(window, start, end, keys=NONE) -> None:
    port = window.view.viewport()
    first, last = _at(window, *start), _at(window, *end)
    QTest.mousePress(port, LEFT, keys, first)
    QTest.mouseMove(port, (first + last) / 2)
    QTest.mouseMove(port, last)
    QTest.mouseRelease(port, LEFT, keys, last)


def _components(window) -> list[tuple[str, tuple]]:
    return [(c.kind, c.points[0]) for c in window.diagram.components]


def _network(window) -> None:
    window.tools["Feeder"].click()
    _click(window, 160, 80)
    window.tools["bus"].click()
    _click(window, 96, 160)
    _click(window, 320, 160)
    window.tools["wire"].click()
    _click(window, 160, 80)
    _click(window, 160, 160)
    _click(window, 240, 160)
    _click(window, 240, 240)
    window.tools["Load"].click()
    _click(window, 240, 240)


def test_a_network_is_drawn_saved_and_calculated(window, tmp_path, monkeypatch) -> None:
    _network(window)
    assert _components(window) == [
        ("Feeder", (160, 80)), ("bus", (96, 160)), ("wire", (160, 80)),
        ("wire", (240, 160)), ("Load", (240, 240)),
    ]  # fmt: skip
    assert window.view.tool == "" and not any(b.isChecked() for b in window.tools.values())
    assert window.name.text() == "Ld1"  # the new component is selected
    file = tmp_path / "drawn.sld"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(file), ""))
    assert window.isWindowModified()
    window.save_action.trigger()
    assert read_sld(file).components == window.diagram.components
    assert window.windowTitle().startswith("drawn.sld")
    window.run_load_flow()
    assert window.result is not None


def test_a_component_is_dragged_and_put_back(window) -> None:
    _network(window)
    before = window.diagram
    _drag(window, (240, 250), (290, 330))
    assert window.diagram.components[4].points[0] == (288, 320)
    assert window.view.selected_places() == [4]
    window.changes.undo()
    assert window.diagram is before
    window.view.setFocus()
    QTest.keyClick(window.view, Qt.Key.Key_Left)
    assert window.diagram.components[4].points[0] == (224, 240)
    window.hand_action.trigger()
    corner = window.view.corner()
    _drag(window, (240, 250), (300, 300))  # the hand moves the diagram, not the component
    assert window.view.corner() != corner and window.hand_action.isChecked()
    assert window.diagram.components[4].points[0] == (224, 240)


def test_a_bus_is_stretched_at_its_end(window) -> None:
    _network(window)
    _click(window, 200, 160)
    _drag(window, (320, 160), (430, 170))
    assert window.diagram.components[1].points == ((96, 160), (432, 160))
    _drag(window, (96, 160), (60, 160))
    assert window.diagram.components[1].points == ((64, 160), (432, 160))
    _drag(window, (300, 160), (300, 180))  # not at the end: it moves
    assert window.diagram.components[1].points == ((64, 176), (432, 176))


def test_several_components_are_selected_moved_and_deleted(window) -> None:
    _network(window)
    _click(window, 200, 160)
    _click(window, 240, 250, CONTROL)
    assert window.view.selected_places() == [1, 4]
    assert window.heading.text() == "2 components"
    _drag(window, (300, 160), (300, 192))
    assert [window.diagram.components[i].points[0][1] for i in (1, 4)] == [192, 272]
    window.changes.undo()
    _drag(window, (20, 20), (600, 400))
    assert len(window.view.selected_places()) == 5
    window.delete_action.trigger()
    assert not window.diagram.components and window.selected is None
    window.changes.undo()
    assert len(window.view.selected_places()) == 5


def test_tools_are_turned_repeated_and_cancelled(window) -> None:
    window.tools["Load"].click()
    window.turn_action.trigger()
    assert window.view.tool == "Load_l_img" and window.tools["Load"].isChecked()
    _click(window, 160, 160, SHIFT)
    _click(window, 320, 160, SHIFT)
    window._escape()
    assert window.view.tool == ""
    assert [c.symbol for c in window.diagram.components] == ["Load_l_img"] * 2
    window.turn_action.trigger()  # the selected one
    assert window.diagram.components[1].symbol == "Load_u_img"
    window.tools["wire"].click()
    _click(window, 160, 300)
    _click(window, 300, 300, button=Qt.MouseButton.RightButton)
    assert window.view.tool == "wire"  # only that wire is ended
    _click(window, 300, 300, button=Qt.MouseButton.RightButton)
    assert window.view.tool == "" and len(window.diagram.components) == 2


def test_a_wire_is_drawn_with_the_button_held(window) -> None:
    window.tools["wire"].click()
    _drag(window, (160, 160), (320, 240))
    assert window.view.points == [(160, 160), (320, 160)]  # and it can go on
    window._escape()
    assert [c.points for c in window.diagram.components] == [
        ((160, 160), (320, 160))
    ]  # fmt: skip


def test_what_goes_off_the_sheet_is_refused_and_told(window) -> None:
    _network(window)
    before = window.diagram
    window._select_all()
    window._move(-320, 0)
    assert window.diagram is before
    assert "left or up" in window.statusBar().currentMessage()


def test_a_new_short_circuit_is_the_place_of_the_fault(window) -> None:
    _network(window)
    window.run_fault("3ph")
    assert window.result is not None and window.place.currentData() == "B1"
    window.tools["Short Circuit"].click()
    _click(window, 240, 240)
    assert window.place.currentData() is None and window.result.place == 5
    window.delete_action.trigger()  # the fault does not go elsewhere by itself
    assert window.result is None and window.place.currentIndex() == -1
    window.changes.undo()
    assert window.result.place == 5


def test_the_frequency_is_changed(window) -> None:
    window.frequency.setCurrentIndex(1)
    window.frequency.activated.emit(1)
    assert window.diagram.frequency == 60 and "60 Hz" in window.where.text()
    window.changes.undo()
    assert window.frequency.currentData() == 50


def test_a_new_diagram_asks_about_the_last_one(window, monkeypatch) -> None:
    _network(window)
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Cancel)
    window.new_diagram()
    assert len(window.diagram.components) == 5


def test_dragging_in_a_real_diagram_keeps_the_place_of_the_view(window) -> None:
    window.open_file(CASES / "relay_coordination.sld")
    place = next(i for i, c in enumerate(window.diagram.components) if c.label == "Ld1")
    window.run_load_flow()
    x, y = window.diagram.components[place].points[0]
    corner = window.view.corner()
    _drag(window, (x, y + 10), (x + 48, y + 42))
    assert window.diagram.components[place].points[0] == (x + 48, y + 32)
    assert (window.view.corner() - corner).manhattanLength() < 2
    assert window.study is not None  # calculated again, or told why not


def test_a_wire_goes_on_until_it_is_connected(window) -> None:
    _network(window)
    window.tools["wire"].click()
    _click(window, 304, 163)  # near the bus
    _click(window, 304, 304)
    _click(window, 400, 306)
    assert window.view.points == [(304, 160), (304, 304), (400, 304)]
    assert len(window.diagram.components) == 5  # it is one change, when it ends
    QTest.keyClick(window.view, Qt.Key.Key_Backspace)
    _click(window, 304, 336)
    assert window.view.points == [(304, 160), (304, 336)]  # straight on is one wire
    _click(window, 180, 336)
    _click(window, 176, 170)  # the bus again
    assert window.view.points == [] and window.view.tool == "wire"
    assert [c.points for c in window.diagram.components[5:]] == [
        ((304, 160), (304, 336)), ((176, 336), (304, 336)), ((176, 160), (176, 336))
    ]  # fmt: skip
    window.changes.undo()
    assert len(window.diagram.components) == 5


def test_a_wire_is_ended_by_esc_and_by_another_tool(window) -> None:
    window.tools["wire"].click()
    _click(window, 160, 160)
    _click(window, 320, 160)
    window._escape()
    assert len(window.diagram.components) == 1 and window.view.tool == "wire"
    _click(window, 160, 240)
    _click(window, 320, 240)
    window.select_action.trigger()
    assert len(window.diagram.components) == 2 and window.view.tool == ""
    assert window.select_action.isChecked()


def test_the_connection_is_shown_while_drawing_and_moving(window) -> None:
    _network(window)
    window.tools["wire"].click()
    QTest.mouseMove(window.view.viewport(), _at(window, 290, 172))
    assert window.view._contacts == [(288, 160)]
    QTest.mouseMove(window.view.viewport(), _at(window, 400, 400))
    assert window.view._contacts == []
    window.view.set_tool("Load_d_img")
    QTest.mouseMove(window.view.viewport(), _at(window, 112, 160))
    assert window.view._contacts == [(112, 160)]


def test_components_are_copied_cut_and_pasted(window) -> None:
    _network(window)
    window._select_all()
    window._copy()
    window._paste()
    components = window.diagram.components
    assert len(components) == 10 and window.view.selected_places() == [5, 6, 7, 8, 9]
    assert components[9].points[0] == (272, 272) and components[9].label == "Ld2"
    assert len({c.identifier for c in components}) == 10
    window._paste()
    assert window.diagram.components[14].points[0] == (304, 304)
    window.changes.undo()
    window._cut()
    assert len(window.diagram.components) == 5
    window.changes.setClean()
    window.new_diagram()
    window._paste()
    assert len(window.diagram.components) == 5


def test_a_bus_covers_the_end_of_a_wire(window) -> None:
    _network(window)
    items = window.view.scene().items_by_index
    assert items[1].zValue() > items[2].zValue()


@pytest.mark.parametrize("text", ["", "Hello", "1\n2 3\nwire", "\u20ac \u0394\n" * 40])
def test_other_text_is_not_pasted(window, text) -> None:
    before = window.diagram
    QGuiApplication.clipboard().setText(text)
    window._paste()
    assert window.diagram is before
    assert "no copied components" in window.statusBar().currentMessage()
