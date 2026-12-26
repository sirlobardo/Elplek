"""Free drawings, notes and the labels that are shown."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog  # noqa: E402

from elplek.gui import theme  # noqa: E402
from elplek.gui.labels import Display  # noqa: E402
from elplek.gui.language import use  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.gui.written_notes import RelayNoteDialog  # noqa: E402
from elplek.sld import read_sld  # noqa: E402
from elplek.sld_drawings import SldDrawing, drawings, with_drawings  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
CASE = CASES / "relay_coordination.sld"
DISTANCE = CASES / "relay_parameter_groups_distance.sld"
LEFT, NONE = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier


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
    for one in window.open:
        one.changes.setClean()
    window.close()


def _at(window, x: float, y: float) -> QPoint:
    return window.view.mapFromScene(QPointF(x, y))


def _drag(window, start, end, keys=NONE) -> None:
    port = window.view.viewport()
    first, last = _at(window, *start), _at(window, *end)
    QTest.mousePress(port, LEFT, keys, first)
    for place in ((first + last) / 2, last):
        QApplication.sendEvent(port, QMouseEvent(
            QEvent.Type.MouseMove, QPointF(place), QPointF(port.mapToGlobal(place)),
            Qt.MouseButton.NoButton, QApplication.mouseButtons(), NONE,
        ))  # fmt: skip
    QTest.mouseRelease(port, LEFT, keys, last)


def _click(window, x: float, y: float, keys=NONE) -> None:
    QTest.mouseClick(window.view.viewport(), LEFT, keys, _at(window, x, y))


def _drawn(window):
    return drawings(window.diagram)


def _draw(window, shape: str, start, end) -> None:
    window.drawings.tools[shape].click()
    _drag(window, start, end)


def test_a_rectangle_is_drawn_changed_moved_and_deleted(window) -> None:
    _draw(window, "rectangle", (200, 160), (104, 80))
    (one,) = _drawn(window)
    assert (one.shape, one.box) == ("rectangle", (104, 80, 200, 160))
    assert one.start == (104, 80)  # the upper left corner, as Elplek has it
    assert not window.view.tool and window.view.selected_drawings() == [0]
    window.drawings.fill_color.buttons["#FFFF00"].click()
    window.drawings.line_color.buttons["#FF0000"].click()
    assert (_drawn(window)[0].fill, _drawn(window)[0].color) == ("#FFFF00", "#FF0000")
    window.palette_tabs.setCurrentIndex(1)
    _drag(window, (150, 120), (182, 136))  # inside, as it has a fill
    assert _drawn(window)[0].box == (136, 96, 232, 176)
    _drag(window, (232, 176), (264, 200))  # a corner
    assert _drawn(window)[0].box == (136, 96, 264, 200)
    window.changes.undo()
    assert _drawn(window)[0].box == (136, 96, 232, 176)
    assert window.view.selected_drawings() == [0]
    window._delete()
    assert not _drawn(window)
    window.changes.undo()
    assert len(_drawn(window)) == 1


def test_a_click_adds_one_of_the_usual_size_and_shift_adds_several(window) -> None:
    window.drawings.tools["ellipse"].click()
    _drag(window, (200, 200), (200, 200), Qt.KeyboardModifier.ShiftModifier)
    assert window.view.tool == "draw ellipse"
    _drag(window, (400, 200), (480, 264))
    assert [one.box for one in _drawn(window)] == [(152, 176, 248, 224), (400, 200, 480, 264)]
    assert not window.view.tool
    window.drawings.tools["line"].click()
    window._escape()
    assert not window.view.tool and len(_drawn(window)) == 2


def test_a_text_is_written_at_its_place_and_changed(window) -> None:
    window.drawings.tools["text"].click()
    _click(window, 160, 96)
    field = window.view.text_field
    assert field.isVisible()
    field.setPlainText("Subestação\n13,8 kV")
    field.finish()
    (one,) = _drawn(window)
    assert (one.text, one.anchor, one.direction) == ("Subestação\n13,8 kV", (160, 96), "right")
    assert one.box[0] == 160 and one.box[2] > 200
    window._turn()
    assert _drawn(window)[0].direction == "down" and _drawn(window)[0].anchor == (160, 96)
    window.view.write_text(0, _drawn(window)[0])
    field.finish(take=False)  # Esc
    assert _drawn(window)[0].text == one.text
    assert window.view.scene().drawing_items[0].isVisible()
    window.view.write_text(0, _drawn(window)[0])
    field.clear()
    field.finish()
    assert not _drawn(window)
    window.drawings.tools["text"].click()
    _click(window, 160, 96)
    field.setPlainText("I ≥ 5")
    field.finish()  # the file cannot hold it
    assert not _drawn(window) and "≥" in window.statusBar().currentMessage()


def test_a_filled_drawing_does_not_stop_the_selection_of_components(window) -> None:
    window.open_file(CASE)
    left, top, right, bottom = -40, -40, 2000, 2000
    fill = SldDrawing("rectangle", (left, top), (right, bottom), fill="#00FFFF")
    window._change_drawn("adding a drawing", (fill,), ())
    window.view.fit()
    window.palette_tabs.setCurrentIndex(0)
    empty = window.view.mapFromScene(QPointF(right - 30, bottom - 30))
    assert window.view._drawing_at(empty) is None
    window.palette_tabs.setCurrentIndex(1)
    assert window.view._drawing_at(empty) is not None


def test_drawings_go_with_components_and_through_the_clipboard(window) -> None:
    window.tools["Load"].click()
    _click(window, 240, 240)
    _draw(window, "arrow", (304, 96), (352, 160))
    window.view.select([0], [0])
    window._move(32, 16)
    assert window.diagram.components[0].points[0] == (272, 256)
    assert _drawn(window)[0].box == (336, 112, 384, 176)
    window._copy()
    window._paste(QPointF(400, 400))
    assert len(window.diagram.components) == 2 and len(_drawn(window)) == 2
    assert window.view.selected_places() == [1] and window.view.selected_drawings() == [1]
    first, second = (c.points[0] for c in window.diagram.components)
    away = second[0] - first[0], second[1] - first[1]
    assert _drawn(window)[1] == _drawn(window)[0].moved(*away)
    window.view.select([], [0])
    window._copy()
    window._paste(QPointF(100, 100))
    assert len(window.diagram.components) == 2 and len(_drawn(window)) == 3


def test_the_order_of_drawings(window) -> None:
    for x in (100, 200, 300):
        _draw(window, "rectangle", (x, 100), (x + 40, 140))
    lefts = [one.box[0] for one in _drawn(window)]
    window.view.select([], [0])
    window._bring(True)
    assert [one.box[0] for one in _drawn(window)] == [*lefts[1:], lefts[0]]
    assert window.view.selected_drawings() == [2]
    window._bring(False)
    assert [one.box[0] for one in _drawn(window)] == lefts


def test_a_drawing_leaves_the_results_as_they_are(window) -> None:
    window.open_file(CASE)
    window.run_load_flow()
    result, scene = window.result, window.view.scene()
    window._add_drawing(SldDrawing("line", (0, 0), (80, 0)))
    window._change_notes(("a", "b"))
    assert window.result is result and window.view.scene() is scene
    window.changes.undo()
    window.changes.undo()
    assert window.diagram == read_sld(CASE)


def test_drawings_are_saved_and_moved_with_the_diagram(window, tmp_path) -> None:
    window.tools["Load"].click()
    _click(window, -320, -160)  # Elplek would not show it there
    before = window.diagram.components[0].points[0]
    window._add_drawing(SldDrawing("rectangle", (-400, -240), (-240, -80)))
    assert window._write(tmp_path / "drawn.sld")
    saved = read_sld(tmp_path / "drawn.sld")
    x, y = saved.components[0].points[0]
    away = x - before[0], y - before[1]
    assert away != (0, 0)
    assert drawings(saved)[0].start == (-400 + away[0], -240 + away[1])


def test_the_file_with_drawings_of_elplek(window, tmp_path, monkeypatch) -> None:
    window._add_drawing(SldDrawing("ellipse", (0, 0), (80, 40)))
    window._add_drawing(SldDrawing("text", (0, 0), (80, 40), text="two\nlines", origin=(0, 0)))
    before = _drawn(window)
    name = str(tmp_path / "some.grf")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (name, ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (name, ""))
    window._save_drawings()
    assert Path(name).read_bytes().startswith(b"1\r\n2\r\n2\r\n0;0;80;40\r\n")
    window._open_drawings()
    assert _drawn(window) == (*before, *before)
    assert window.view.selected_drawings() == [2, 3]


def test_a_drawing_is_seen_on_a_dark_paper(application) -> None:
    theme.use(True)
    try:
        assert theme.adapted("#000000").lightnessF() > 0.8
        assert theme.adapted("#0000FF").lightnessF() > 0.6
        assert theme.adapted("#FFFF00", surface=True).lightnessF() < 0.35
    finally:
        theme.use(False)
    assert theme.adapted("#123456").name() == "#123456"


# -- notes


def test_the_notes_of_the_diagram_are_one_change(window, tmp_path) -> None:
    window.open_file(CASE)
    notes = window.notes
    notes.field.setPlainText("first")
    notes.take()
    notes.field.setPlainText("first\nsecond")
    window._finish_typing()
    assert window.diagram.notes == ("first", "second")
    assert "•" in window.side.tabText(2)
    window._write(tmp_path / "noted.sld")
    assert read_sld(tmp_path / "noted.sld").notes == ("first", "second")
    window.changes.undo()
    assert window.diagram.notes == () and notes.field.toPlainText() == ""
    notes.field.setPlainText("I ≥ 5")
    notes.take()
    assert "≥" in notes.problem.text() and window.diagram.notes == ()
    assert notes.field.toPlainText() == "I ≥ 5"  # it is not lost


def test_each_diagram_has_its_own_notes(window) -> None:
    window.open_file(CASE)
    window.notes.field.setPlainText("of the first")
    window.open_file(DISTANCE)
    assert window.notes.field.toPlainText() == ""
    window._step_tab(-1)
    assert window.notes.field.toPlainText() == "of the first"


@pytest.mark.parametrize("case, kind", [(DISTANCE, "Mho distance relay"),
                                        (CASE, "PGQ Overcurrent relay")])  # fmt: skip
def test_the_notes_of_a_relay_are_in_its_box(window, case, kind) -> None:
    window.open_file(case)
    place = next(i for i, c in enumerate(window.diagram.components) if c.kind == kind)
    window.view.select([place])
    assert window.note_button.isVisibleTo(window)
    dialog = RelayNoteDialog(window.diagram.components[place], window)
    dialog.field.setPlainText("set by <me>\nin 2026")
    dialog.accept()
    assert dialog.result()
    window._use_relay_note(place, dialog)
    assert "set by &lt;me&gt;<br>in 2026" in window._tip(place)
    assert "•" in window.note_button.text()
    dialog.field.setPlainText("≥")
    dialog.setResult(0)
    dialog.accept()
    assert not dialog.result() and "≥" in dialog.problem.text()


# -- labels


def test_labels_are_hidden_by_kind(window) -> None:
    window.open_file(CASE)
    window.run_load_flow()
    components = window.diagram.components
    labels = window.view.scene().label_items
    assert labels and not window.label_button.isVisibleTo(window)
    window._choose_labels()
    dialog = window.labels_dialog
    dialog.kinds["Current Transformer"].setCheckState(0, Qt.CheckState.Unchecked)
    shown = window.view.scene().label_items
    assert set(shown) == {i for i in labels if components[i].kind != "Current Transformer"}
    assert window.view.scene().notes  # the results are still there
    assert window.label_button.isVisibleTo(window)
    dialog.none.click()
    assert not window.view.scene().label_items
    dialog.reject()
    assert set(window.view.scene().label_items) == set(labels)
    window.label_action.trigger()
    assert not window.view.scene().label_items
    window.open_file(DISTANCE)  # in every diagram
    assert not window.view.scene().label_items
    window.label_action.trigger()
    window._step_tab(-1)
    assert set(window.view.scene().label_items) == set(labels)


def test_only_the_labels_of_the_components_in_the_report(window) -> None:
    window.open_file(CASE)
    place = next(iter(window.view.scene().label_items))
    window.view.select([place])
    window._change_marked(True)
    window._show_display(Display(only_marked=True))
    assert set(window.view.scene().label_items) == {place}
    window._show_display(Display())


def test_hidden_texts_and_drawings_are_not_in_a_document(window) -> None:
    window.diagram = with_drawings(window.diagram, [SldDrawing("ellipse", (0, 0), (80, 40))])
    window._show_display(Display(drawings=False))
    assert window._paper()._scene.drawing_items == []
    window._show_display(Display())
    assert len(window._paper()._scene.drawing_items) == 1


@pytest.mark.parametrize("language", ["en", "pt"])
def test_the_names_of_the_tabs_are_never_cut(application, language) -> None:
    use(language)
    try:
        window = MainWindow()
        window.resize(1400, 900)
        window.show()
        window.new_diagram()
        window._change_notes(("a note",))  # its mark makes the name longer
        docks = [window.palette_dock, window.side_dock]
        window.resizeDocks(docks, [10, 10], Qt.Orientation.Horizontal)
        QApplication.processEvents()
        for tabs in (window.palette_tabs, window.side):
            bar = tabs.tabBar()
            assert bar.width() >= bar.sizeHint().width()
            assert bar.geometry().right() < tabs.cornerWidget().geometry().left()
        window.changes.setClean()
        window.close()
    finally:
        use("en")


def test_a_panel_opened_in_the_view_menu_has_the_width_of_its_pages(window) -> None:
    window.resize(1900, 980)
    for dock, least in ((window.coordination_dock, 310), (window.calculators_dock, 370)):
        dock.toggleViewAction().trigger()
        QApplication.processEvents()
        assert dock.width() >= least
    assert window.coordination_dock.isHidden()  # the other one took its place
    tabs = window.calculators
    window.resizeDocks([window.calculators_dock], [10], Qt.Orientation.Horizontal)
    for number in range(tabs.count()):
        tabs.setCurrentIndex(number)
        QApplication.processEvents()
        area = tabs.widget(number)
        assert area.viewport().width() >= area.widget().minimumSizeHint().width()


def test_an_empty_diagram_stays_when_the_window_changes(window) -> None:
    corner = window.view.corner()
    window.resize(1200, 800)
    QApplication.processEvents()
    assert window.view.corner() == corner
