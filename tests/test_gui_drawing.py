"""Drawing in the window with the mouse and the keyboard, without a screen."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QMouseEvent, QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import read_sld  # noqa: E402
from elplek.sld_write import format_sld  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
LEFT, SHIFT, CONTROL = (Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier,
                        Qt.KeyboardModifier.ControlModifier)  # fmt: skip
NONE, ALT = Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.AltModifier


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


def _hover(port, place: QPoint) -> None:
    """Tell the view of a move; that of QTest moves the pointer of the user on a screen."""
    QApplication.sendEvent(port, QMouseEvent(
        QEvent.Type.MouseMove, QPointF(place), QPointF(port.mapToGlobal(place)),
        Qt.MouseButton.NoButton, QApplication.mouseButtons(), NONE,
    ))  # fmt: skip


def _click(window, x: float, y: float, keys=NONE, button=LEFT) -> None:
    QTest.mouseClick(window.view.viewport(), button, keys, _at(window, x, y))


def _drag(window, start, end, keys=NONE) -> None:
    port = window.view.viewport()
    first, last = _at(window, *start), _at(window, *end)
    QTest.mousePress(port, LEFT, keys, first)
    _hover(port, (first + last) / 2)
    _hover(port, last)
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


def test_wires_follow_a_dragged_component_unless_alt_is_held(window) -> None:
    _network(window)
    window.changes.setClean()
    before = window.diagram
    wires = [c.points for c in before.components if c.kind == "wire"]
    place = next(i for i, c in enumerate(before.components) if c.kind == "Load")
    port, item = window.view.viewport(), window.view.scene().items_by_index[place]
    centre = item.boundingRect().center()
    first, last = _at(window, centre.x(), centre.y()), _at(window, centre.x() + 48, centre.y())
    QTest.mousePress(port, LEFT, NONE, first)
    _hover(port, last)
    shown = [wire.component.points for wire in window.view._new_wires]
    assert shown and window.view._contacts  # the new wires are shown while it is dragged
    _hover(port, first)
    assert not window.view._new_wires
    assert all(item.isVisible() for item in window.view.scene().items_by_index)
    _hover(port, last)
    QTest.mouseRelease(port, LEFT, NONE, last)
    after = window.diagram.components
    assert set(shown) <= {c.points for c in after}
    assert [after[i].kind for i in window.view.selected_places()] == ["Load"]
    window.run_load_flow()
    assert window.result is not None
    window.changes.undo()
    assert window.diagram == before
    _drag(window, centre.toTuple(), (centre.x() + 48, centre.y()), ALT)
    moved = window.diagram.components
    assert [c.points for c in moved if c.kind == "wire"] == wires
    assert moved[place].points[0][0] == before.components[place].points[0][0] + 48


def _label(window, place: int) -> tuple[float, float]:
    return window.view.scene().label_items[place].sceneBoundingRect().center().toTuple()


def test_a_label_is_dragged_by_itself(window, tmp_path) -> None:
    _network(window)
    before = window.diagram
    load = next(i for i, c in enumerate(before.components) if c.label == "Ld1")
    x, y = _label(window, load)
    _drag(window, (x, y), (x + 80, y + 40))
    component = window.diagram.components[load]
    assert component.points == before.components[load].points
    place = component.label_position
    old = before.components[load].label_position
    assert abs(place[0] - old[0] - 80) < 6 and abs(place[1] - old[1] - 40) < 6
    assert window.view.scene().label_items[load].pos().toTuple() == place  # as it was shown
    file = tmp_path / "label.sld"
    file.write_text(format_sld(window.diagram), encoding="latin-1", newline="")
    assert read_sld(file).components[load].label_position == place
    window.changes.undo()
    assert window.diagram == before
    bus = next(c for c in before.components if c.kind == "bus")
    _drag(window, (x, y), (sum(p[0] for p in bus.points) / 2, bus.points[0][1]))
    box = window.view.scene().label_items[load].sceneBoundingRect().adjusted(0, 3, 0, -3)
    assert not box.contains(box.center().x(), bus.points[0][1])  # it does not cover the bus


def test_a_label_is_changed_in_the_diagram(window) -> None:
    _network(window)
    load = next(i for i, c in enumerate(window.diagram.components) if c.label == "Ld1")
    field, place = window.view.field, _at(window, *_label(window, load))
    QTest.mouseClick(window.view.viewport(), LEFT, NONE, place)
    QTest.mouseDClick(window.view.viewport(), LEFT, NONE, place)
    QTest.mouseRelease(window.view.viewport(), LEFT, NONE, place)
    assert field.isVisible() and field.text() == "Ld1"
    assert not window.view.scene().label_items[load].isVisible()
    QTest.keyClicks(field, "Fan")
    QTest.keyClick(field, Qt.Key.Key_Escape)
    assert not field.isVisible() and window.view.scene().label_items[load].isVisible()
    assert window.diagram.components[load].label == "Ld1"
    window.rename_action.trigger()
    QTest.keyClicks(field, "Fan")
    QTest.keyClick(field, Qt.Key.Key_Return)
    assert window.diagram.components[load].label == "Fan" and window.name.text() == "Fan"
    window.rename_action.trigger()
    field.clear()
    window._finish_typing()  # as saving does
    assert window.diagram.components[load].label == "."
    window.rename_action.trigger()  # one without a label gets one
    assert field.isVisible() and field.text() == ""
    QTest.keyClicks(field, "Ld7")
    QTest.keyClick(field, Qt.Key.Key_Return)
    assert window.diagram.components[load].label == "Ld7"
    window.changes.undo()
    assert window.diagram.components[load].label == "."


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


def test_a_diagram_goes_left_and_up_without_a_limit(window, tmp_path) -> None:
    """Elplek moves whole diagrams with the arrows, and saves the places as they are."""
    _network(window)
    window.run_load_flow()
    current = window.result.frames[0].rows
    window._select_all()
    window._move(-3200, -1600)
    assert window.diagram.components[4].points[0] == (240 - 3200, 240 - 1600)
    assert window.result.frames[0].rows == current
    file = tmp_path / "far.sld"
    file.write_text(format_sld(window.diagram), encoding="latin-1", newline="")
    assert read_sld(file).components == window.diagram.components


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


def test_a_new_diagram_leaves_the_last_one_open(window) -> None:
    _network(window)
    window.new_diagram()
    assert not window.diagram.components
    window.close_diagram()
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
    _hover(window.view.viewport(), _at(window, 290, 172))
    assert window.view._contacts == [(288, 160)]
    _hover(window.view.viewport(), _at(window, 400, 400))
    assert window.view._contacts == []
    window.view.set_tool("Load_d_img")
    _hover(window.view.viewport(), _at(window, 112, 160))
    assert window.view._contacts == [(112, 160)]


def test_components_are_copied_cut_and_pasted(window) -> None:
    _network(window)
    window._select_all()
    window._copy()
    QApplication.sendEvent(window.view.viewport(), QEvent(QEvent.Type.Leave))
    window._paste()  # beside the original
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


def test_a_text_is_pasted_at_the_pointer(window) -> None:
    """It has no connection, whose place the others are put by."""
    saved = next(d for d in map(read_sld, sorted(CASES.glob("*.sld")))
                 if any(c.kind == "Text" for c in d.components))  # fmt: skip
    text = next(c for c in saved.components if c.kind == "Text")
    _network(window)
    alone = replace(saved, components=(text,), other_lines=())
    QGuiApplication.clipboard().setText(format_sld(alone))
    window._paste(QPointF(400, 320))
    pasted = window.diagram.components[-1]
    assert pasted.kind == "Text" and (pasted.left, pasted.top) == (400, 320)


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


def _wheel(window, place: QPoint, steps: int) -> None:
    port = window.view.viewport()
    where = QPointF(place)
    QApplication.sendEvent(port, QWheelEvent(
        where, QPointF(port.mapToGlobal(place)), QPoint(), QPoint(0, 120 * steps),
        Qt.MouseButton.NoButton, NONE, Qt.ScrollPhase.NoScrollPhase, False,
    ))  # fmt: skip


@pytest.mark.parametrize("steps", [1, 5, -1, -8])
def test_the_wheel_zooms_at_the_pointer(window, steps) -> None:
    window.open_file(CASES / "relay_coordination.sld")
    for place in (QPoint(30, 40), QPoint(500, 90), QPoint(300, 500)):
        window.view.fit()
        before, scale = window.view.mapToScene(place), window.view.transform().m11()
        _wheel(window, place, steps)
        assert (window.view.transform().m11() > scale) == (steps > 0)
        after = window.view.mapToScene(place)
        assert (after - before).manhattanLength() * window.view.transform().m11() < 4


def test_a_click_beside_the_wire_does_not_turn_it(window) -> None:
    window.tools["wire"].click()
    port = window.view.viewport()
    _click(window, 160, 160)
    _click(window, 320, 200)  # the pointer is below the wire, which is straight
    assert window.view.points == [(160, 160), (320, 160)]
    for x, y, end in (
        (322, 201, (320, 160)),  # it stays there until the pointer goes somewhere
        (320, 180, (320, 160)),  # up, but still below the wire
        (320, 100, (320, 96)),
        (400, 205, (400, 160)),  # straight on
        (330, 280, (320, 288)),
        (200, 230, (320, 224)),  # not back over itself
    ):
        _hover(port, _at(window, x, y))
        assert window.view._next_point() == end, (x, y)
    _click(window, 321, 280)
    QTest.mouseDClick(port, LEFT, NONE, _at(window, 321, 280))  # ends it there
    assert [c.points for c in window.diagram.components] == [
        ((160, 160), (320, 160)), ((320, 160), (320, 288))
    ]  # fmt: skip


def test_the_view_follows_what_is_dragged_and_moved(window) -> None:
    _network(window)
    view, port = window.view, window.view.viewport()
    start = _at(window, 240, 250)
    outside = QPoint(port.width() + 60, start.y())
    QTest.mousePress(port, LEFT, NONE, start)
    _hover(port, outside)
    corner = view.corner().x()
    QTest.qWait(200)
    assert view._edge_timer.isActive() and view.corner().x() > corner
    QTest.mouseRelease(port, LEFT, NONE, outside)
    assert not view._edge_timer.isActive()
    corner = view.corner().x()
    QTest.qWait(60)
    assert view.corner().x() == corner
    x, y = window.diagram.components[4].points[0]
    assert abs(x - view.mapToScene(outside).x()) <= 16 and y == 240
    for _ in range(12):
        QTest.keyClick(view, Qt.Key.Key_Right)
    seen = view.mapToScene(port.rect()).boundingRect()
    assert seen.contains(QPointF(*window.diagram.components[4].points[0]))


def test_a_press_at_the_edge_does_not_move_the_view(window) -> None:
    corner = window.view.corner()
    QTest.mousePress(window.view.viewport(), LEFT, NONE, QPoint(3, 200))
    _hover(window.view.viewport(), QPoint(4, 200))
    QTest.qWait(60)
    assert window.view.corner() == corner
    QTest.mouseRelease(window.view.viewport(), LEFT, NONE, QPoint(4, 200))


def test_components_are_pasted_at_the_pointer(window) -> None:
    _network(window)
    port = window.view.viewport()
    window.view.select([4])
    window._copy()
    _hover(port, _at(window, 402, 330))
    window._paste()
    window._paste()  # not on top of the first one
    _hover(port, _at(window, 480, 96))
    window._paste()
    places = [c.points[0] for c in window.diagram.components[5:]]
    # the middle of the symbol, which is below its connection, is what goes to the pointer
    assert places == [(400, 320), (432, 352), (480, 96)]
    window.view.select([0, 1, 2])  # its middle is at (208, 120)
    window._copy()
    _hover(port, _at(window, 400, 244))
    window._paste()
    moved = [
        (new.points[0][0] - old.points[0][0], new.points[0][1] - old.points[0][1])
        for new, old in zip(window.diagram.components[8:], window.diagram.components)
    ]
    assert moved == [(192, 128)] * 3


def test_a_far_diagram_is_moved_in_the_file_only(window, tmp_path, monkeypatch) -> None:
    _network(window)
    window._select_all()
    window._move(-3200, -1600)
    here, corner = window.diagram, window.view.corner()
    file = tmp_path / "far.sld"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(file), ""))
    window.save_action.trigger()
    assert "moved in the file" in window.statusBar().currentMessage()
    assert window.diagram is here and window.view.corner() == corner
    assert not window.isWindowModified()
    saved = read_sld(file)
    assert min(c.left for c in saved.components) >= 0
    window._move(16, 0)  # it can be saved again, without a question about the file
    window.save_action.trigger()
    assert read_sld(file) == saved


def test_a_new_breaker_is_closed(window, tmp_path) -> None:
    from elplek.gui.edit import is_closed, save_diagram

    window.tools["Breaker"].click()
    _click(window, 160, 80)
    breaker = window.diagram.components[0]
    assert breaker.status == "wire" and is_closed(breaker)
    assert window.breaker_button.isHidden()
    save_diagram(window.diagram, tmp_path / "breaker.sld")
    assert is_closed(read_sld(tmp_path / "breaker.sld").components[0])


def test_a_new_diagram_has_the_frequency_that_was_chosen_last(window) -> None:
    assert window.diagram.frequency == 50
    window.frequency.setCurrentIndex(1)
    window.frequency.activated.emit(1)
    window.changes.setClean()  # it is closed without a question
    window.new_diagram()
    assert window.diagram.frequency == 60 and window.frequency.currentText() == "60 Hz"


def test_the_labels_of_relays_in_two_rows_stay_at_their_relays(window) -> None:
    for y in (160, 192):
        for x, tool in ((160, "relay"), (176, "relay (very inverse)")):
            window.tools[tool].click()
            _click(window, x, y)
    scene = window.view.scene()
    boxes = [item.boundingRect() for item in scene.items_by_index]
    labels = [scene.label_items[i].sceneBoundingRect() for i in range(4)]
    for number, box in enumerate(boxes):
        middle = labels[number].center()
        assert abs(middle.x() - box.center().x()) < 16
        assert (middle.y() < box.top() + 3) == (number < 2)  # the upper ones above
        assert abs(middle.y() - box.center().y()) < 36
