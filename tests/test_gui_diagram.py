"""What is about the whole diagram, files that are dropped, and the place of the window."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDropEvent  # noqa: E402

from elplek.gui import draw, edit  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import parse_sld, read_sld  # noqa: E402
from elplek.sld_write import format_sld  # noqa: E402

FILES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
LOADS = FILES / "lf_load_scaling.sld"
RELAYS = FILES / "relays_last_cases.sld"


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.open_file(LOADS)
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


def _type(field, text: str) -> None:
    field.setText(text)
    field.editingFinished.emit()


def test_the_title_is_changed_and_saved(window, tmp_path) -> None:
    assert window.title_line.text() == window.diagram.title != ""
    old = window.diagram.title
    _type(window.title_line, "  Subestação 3 ")
    assert window.diagram.title == window.title_line.text() == "Subestação 3"
    assert "Subestação 3" in window.tabs.tabToolTip(window.tabs.currentIndex())
    edit.save_diagram(window.diagram, tmp_path / "a.sld")
    assert read_sld(tmp_path / "a.sld").title == "Subestação 3"
    window.changes.undo()
    assert window.title_line.text() == old
    assert window.changes.isClean()


@pytest.mark.parametrize("title", ["電力", "a\nb"])
def test_a_title_that_the_file_cannot_hold(title) -> None:
    with pytest.raises(ValueError):
        edit.change_title(draw.new_diagram(), title)


def test_the_load_multiplier_is_the_same_in_the_file() -> None:
    """Elplek writes it with five digits below 1 and with six above."""
    for text, kept in (("0.123456789", 0.12346), ("1.23456789", 1.23457), ("12345.678", 12345.7),
                       ("-0.5", -0.5), ("0", 0), ("0.000123456789", 0.000123457)):  # fmt: skip
        diagram = edit.change_load_multiplier(draw.new_diagram(), text)
        assert diagram.load_multiplier == pytest.approx(kept, rel=1e-12)
        assert parse_sld(format_sld(diagram)).load_multiplier == diagram.load_multiplier


def test_the_load_multiplier_calculates_again(window) -> None:
    assert window.multiplier.text() == "1.2"
    assert "loads × 1.2" in window.where.text()
    window.run_load_flow()
    place = next(i for i, c in enumerate(window.diagram.components) if c.label == "CTM")
    before = window.result.frames[0].notes[place]
    _type(window.multiplier, "1")
    assert window.diagram.load_multiplier == 1
    assert window.result.frames[0].notes[place] != before
    assert "loads" not in window.where.text()
    window.changes.undo()
    assert window.multiplier.text() == "1.2"
    assert window.result.frames[0].notes[place] == before


def test_what_is_not_a_multiplier_is_refused(window) -> None:
    _type(window.multiplier, "much")
    assert window.multiplier.text() == "1.2"
    assert window.changes.isClean()
    assert "not a number" in window.statusBar().currentMessage()


def test_what_is_being_typed_is_saved(window) -> None:
    window.show()
    window.activateWindow()
    window.title_line.setFocus()
    window.title_line.setText("Typed")
    window._finish_typing()
    assert window.diagram.title == "Typed"


def test_open_breakers_are_listed(window) -> None:
    assert window.breaker_button.isHidden()
    assert not window.breaker_menu.isEnabled()
    window.new_diagram()
    for number, symbol in enumerate(("Switch_d_img", "Switch_r_img", "Load_d_img")):
        window._add(symbol, 160 + 96 * number, 160)
    window.view.select([0, 1])
    window._change_breaker(False)  # new ones are closed
    places = edit.open_breakers(window.diagram)
    assert places
    assert not window.breaker_button.isHidden()
    assert window.breaker_button.text().startswith(f"{len(places)} open breaker")
    window._fill_breakers()
    actions = [a for a in window.breaker_menu.actions() if not a.isSeparator()]
    assert len(actions) == len(places) + 1
    actions[0].trigger()
    assert window.view.selected_places() == [places[0]]
    actions[-1].trigger()
    assert window.view.selected_places() == places
    window._change_breaker(True)
    assert window.breaker_button.isHidden()


def test_the_drawing_stays_when_the_open_breakers_appear(application, window) -> None:
    window.show()
    window.open_file(FILES / "distance_open_breakers.sld")
    application.processEvents()
    height = window.view.height()
    assert window.breaker_button.isVisible()
    window.view.select(edit.open_breakers(window.diagram))
    window._change_breaker(True)
    application.processEvents()
    assert not window.breaker_button.isVisible()
    assert window.view.height() == height


def test_the_window_without_a_diagram(application) -> None:
    window = MainWindow()
    assert not window.title_line.isEnabled() and not window.multiplier.isEnabled()
    assert window.breaker_button.isHidden()
    window.open_file(LOADS)
    window.close_diagram()
    assert window.title_line.text() == window.multiplier.text() == ""
    window.close()


def _drop(window, *names) -> bool:
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(name)) for name in names])
    how = (Qt.DropAction.MoveAction | Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton,
           Qt.KeyboardModifier.NoModifier)  # fmt: skip
    enter = QDragEnterEvent(QPoint(400, 300), *how)
    enter.ignore()
    window.dragEnterEvent(enter)
    if enter.isAccepted():
        drop = QDropEvent(QPointF(400, 300), *how)
        drop.setDropAction(Qt.DropAction.MoveAction)
        window.dropEvent(drop)
        assert enter.dropAction() == drop.dropAction() == Qt.DropAction.CopyAction
    return enter.isAccepted()


def test_dropped_files_are_opened(application, window) -> None:
    assert _drop(window, RELAYS, FILES / "SOURCES.md")
    assert len(window.open) == 1  # not before the drop has ended
    application.processEvents()
    assert [window.tabs.tabText(i) for i in range(2)] == [LOADS.name, RELAYS.name]
    assert not _drop(window, FILES / "SOURCES.md")
    assert not window.view.acceptDrops() and not window.view.viewport().acceptDrops()


def test_the_window_is_as_it_was_left(application) -> None:
    first = MainWindow()
    first.take_place()
    first.palette_dock.hide()
    first.show()
    first.resize(760, 610)
    first.close()
    second = MainWindow()
    second.take_place()
    assert (second.width(), second.height()) == (first.width(), first.height())
    assert second.palette_dock.isHidden() and not second.side_dock.isHidden()
    assert second.curves_dock.isHidden() and second.bottom_dock.isHidden()
    second.close()


def test_the_curves_are_closed_at_the_next_start(application) -> None:
    first = MainWindow()
    first.take_place()
    first.show()
    first.curves_action.trigger()
    first._show_output()
    first.close()
    second = MainWindow()
    second.take_place()
    assert second.curves_dock.isHidden() and second.bottom_dock.isHidden()
    second.close()


def test_other_windows_keep_nothing(application) -> None:
    from elplek.gui.window import preferences

    MainWindow().close()
    assert preferences().value("window") is None


def test_the_diagram_has_the_place_of_a_closed_panel(application, monkeypatch, tmp_path) -> None:
    from PySide6.QtCore import QSettings
    from PySide6.QtTest import QTest

    from elplek.gui import window as module

    file = str(tmp_path / "kept.ini")
    monkeypatch.setattr(module, "preferences", lambda: QSettings(file, QSettings.Format.IniFormat))

    def side(window) -> int:
        QTest.qWait(50)
        return window.side_dock.width()

    def becomes(window, width: int) -> bool:  # which takes longer on a slow computer
        return any(side(window) == width for _ in range(100))

    first = MainWindow()
    first.take_place()
    first.resize(1700, 900)
    first.show()
    assert first.open_file(RELAYS)
    usual = side(first)
    assert usual < 1700 / 4
    for action in (first.curves_action, first.phasors_action):
        action.trigger()
        assert side(first) <= usual  # less if the graph needs more than there is
        action.trigger()
        assert becomes(first, usual)
    first.curves_action.trigger()  # it is open when the window is closed
    side(first)
    first._side_width = usual + 60  # as after dragging the line between the panels
    first.close()
    second = MainWindow()
    second.take_place()
    second.show()
    assert second.width() < 1000  # the screen of the tests is small, so a third is the limit
    least = second.side.minimumSizeHint().width()  # the names of the tabs
    assert second.curves_dock.isHidden() and side(second) <= max(second.width() // 3, least)
    second.resize(1700, 900)
    assert becomes(second, usual + 60), second.side_dock.width()
    second.close()
