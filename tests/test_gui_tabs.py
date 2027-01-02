"""Several diagrams in the window."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from time import monotonic

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QFileDialog, QMessageBox, QTabBar  # noqa: E402

from elplek.gui import theme, window as window_module  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
FIRST, SECOND = "relay_coordination.sld", "relays_last_cases.sld"
Button = QMessageBox.StandardButton


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def asked(monkeypatch):
    """The questions, and the answers to give, the last one again and again."""
    asked = {"texts": [], "answers": [Button.Discard]}

    def question(*arguments):
        asked["texts"].append(arguments[2])
        answers = asked["answers"]
        return answers.pop(0) if len(answers) > 1 else answers[0]

    monkeypatch.setattr(QMessageBox, "question", question)
    return asked


@pytest.fixture
def window(application, tmp_path, asked):
    for name in (FIRST, SECOND):
        shutil.copy(CASES / name, tmp_path)
    window = MainWindow()
    window.resize(1500, 900)
    window.show()
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)
    assert window.open_file(tmp_path / FIRST) and window.open_file(tmp_path / SECOND)
    yield window
    asked["answers"] = [Button.Discard]
    window.close()
    assert not window.isVisible()


def _names(window) -> list[str]:
    return [window.tabs.tabText(number) for number in range(window.tabs.count())]


def _notes(window) -> dict[int, str]:
    return {place: note.text() for place, note in window.view.scene().notes.items()}


def _table(window) -> list[str]:
    return [window.table.item(row, 1).text() for row in range(window.table.rowCount())]


def _delete(window, place: int = 0) -> None:
    window.view.scene().clearSelection()
    window.view.scene().items_by_index[place].setSelected(True)
    window.delete_action.trigger()


def test_each_diagram_has_a_tab(window) -> None:
    assert _names(window) == [FIRST, SECOND]
    assert window.path.name == SECOND and window.windowTitle().startswith(SECOND)
    window.tabs.setCurrentIndex(0)
    assert window.path.name == FIRST and window.windowTitle().startswith(FIRST)
    assert len(window.diagram.components) == len(window.view.scene().items_by_index) == 108


def test_a_selection_of_another_tab_is_not_that_of_this_one(window, monkeypatch) -> None:
    """What is shown was changed since the first tab was left with its components selected."""
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *error: errors.append(error))
    for number in (0, 1, 0, 1):
        window._select_all()
        window.label_action.trigger()
        window._select_all()
        window.tabs.setCurrentIndex(number)
    assert not errors
    assert all(place < len(window.diagram.components) for place in window._shown_places)


def test_the_results_of_each_one_come_back(window) -> None:
    window.phasors_action.trigger()
    window.curves_action.trigger()
    window.tabs.setCurrentIndex(0)
    window.place.setCurrentIndex(window.place.findData("B8"))
    window.run_fault("le")
    window.time.setCurrentIndex(5)
    label = next(i for i in window.view.scene().items_by_index if i.component.label == "CT8")
    label.setSelected(True)
    window.view.zoom(1.5)

    def state() -> tuple:
        return (
            _notes(window), _table(window), window.study, window.result, window.time.currentIndex(),
            window.place.currentData(), window.view.selected_places(), window.view.transform(),
            window.curves.shown(), window.phasors.chart.arrows, window.statusBar().currentMessage(),
            [a.isChecked() for a in window.fault_actions], window.heading.text(),
        )  # fmt: skip

    first, corner = state(), window.view.corner()
    window.tabs.setCurrentIndex(1)
    assert window.study is None and not _notes(window) and not window.curves.shown()
    assert not any(action.isChecked() for action in window.fault_actions)
    window.method_actions.actions()[1].trigger()
    window.run_fault("ll")
    second = state()
    window.tabs.setCurrentIndex(0)
    assert state()[:-3] == first[:-3] and state()[-2:] == first[-2:]
    assert (window.view.corner() - corner).manhattanLength() < 2
    assert window.method_actions.checkedAction().data() == "dynamic"
    window.tabs.setCurrentIndex(1)
    assert state()[:4] == second[:4] and window.study.method == "iec"


def test_a_refused_study_comes_back(window) -> None:
    window.new_diagram()
    window.run_fault("le")
    text = window.messages.toPlainText()
    assert text and window.result is None
    window.tabs.setCurrentIndex(0)
    assert not window.messages.toPlainText()
    window.tabs.setCurrentIndex(2)
    assert window.messages.toPlainText() == text and window.study is not None


def test_undo_is_of_the_diagram_that_is_shown(window) -> None:
    _delete(window)
    number = len(window.diagram.components)
    assert _names(window) == [FIRST, f"{SECOND} *"] and window.isWindowModified()
    window.tabs.setCurrentIndex(0)
    assert not window.isWindowModified() and not window.save_action.isEnabled()
    window.stacks.undo()
    assert len(window.diagram.components) == 108
    _delete(window)
    window.stacks.undo()
    assert len(window.diagram.components) == 108 and _names(window)[1] == f"{SECOND} *"
    window.tabs.setCurrentIndex(1)
    assert len(window.diagram.components) == number
    window.stacks.undo()
    assert len(window.diagram.components) == number + 1 and _names(window) == [FIRST, SECOND]


def test_a_file_has_one_tab(window) -> None:
    assert window.open_file(window.open[0].path)
    assert len(window.open) == 2 and window.path.name == FIRST


def test_the_last_folder_is_kept(window, tmp_path, monkeypatch) -> None:
    asked_in = []

    def choose(*arguments):
        asked_in.append(Path(arguments[2]))
        return [], ""

    monkeypatch.setattr(QFileDialog, "getOpenFileNames", choose)
    other = tmp_path / "other folder"
    other.mkdir()
    shutil.copy(CASES / FIRST, other / "third.sld")
    assert window.open_file(other / "third.sld")
    window.tabs.setCurrentIndex(0)
    window.choose_file()
    again = MainWindow()  # as when the program is started the next time
    again.choose_file()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose)
    again.new_diagram()
    again.save_as()
    assert asked_in == [other.resolve()] * 2 + [other.resolve() / "untitled.sld"]
    window._write(tmp_path / "copy.sld")
    again.choose_file()
    assert asked_in[-1] == tmp_path.resolve()
    window_module.preferences().setValue("folder", str(tmp_path / "gone"))
    again.choose_file()
    assert asked_in[-1] == Path.home()
    again.close()


def _recent(window) -> list[str]:
    return [action.toolTip() for action in window.recent_menu.actions()[:-2]]


def test_the_last_diagrams_are_in_the_menu(window, tmp_path, monkeypatch) -> None:
    first, second = (str((tmp_path / name).resolve()) for name in (FIRST, SECOND))
    assert _recent(window) == [second, first]
    window.open_file(first)  # it is open already
    assert _recent(window) == [first, second]
    again = MainWindow()  # as when the program is started the next time
    assert _recent(again) == [first, second]
    again.recent_menu.actions()[1].trigger()
    assert again.path == Path(second) and _recent(again) == [second, first]
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *arguments: warned.append(arguments[-1]))
    Path(first).unlink()
    again.recent_menu.actions()[1].trigger()
    assert len(warned) == 1 and _recent(again) == [second]
    window._fill_recent()  # as when the menu opens
    assert _recent(window) == [second]
    for number in range(12):
        shutil.copy(second, tmp_path / f"a & {number}.sld")
        assert again.open_file(tmp_path / f"a & {number}.sld")
    assert len(_recent(again)) == 10 and _recent(again)[0].endswith("a & 11.sld")
    assert "a && 11.sld" in again.recent_menu.actions()[0].text()
    again.recent_menu.actions()[-1].trigger()
    assert not again.recent_menu.isEnabled() and window_module.recent() == []
    again.close()


def test_a_new_diagram_without_anything_gives_its_tab(window, tmp_path) -> None:
    window.new_diagram()
    assert _names(window) == [FIRST, SECOND, "untitled.sld"]
    shutil.copy(CASES / FIRST, tmp_path / "third.sld")
    assert window.open_file(tmp_path / "third.sld")
    assert _names(window) == [FIRST, SECOND, "third.sld"] and window.path.name == "third.sld"


def test_saving_writes_only_the_one_that_is_shown(window, tmp_path) -> None:
    before = (tmp_path / FIRST).read_bytes()
    window.tabs.setCurrentIndex(0)
    _delete(window)
    window.tabs.setCurrentIndex(1)
    _delete(window)
    window._losses = []
    assert window.save()
    assert _names(window) == [f"{FIRST} *", SECOND]
    assert (tmp_path / FIRST).read_bytes() == before


def test_closing_a_tab_asks_about_its_changes(window, asked) -> None:
    window.tabs.tabButton(0, QTabBar.ButtonPosition.RightSide).click()
    assert _names(window) == [SECOND] and window.path.name == SECOND and not asked["texts"]
    _delete(window)
    asked["answers"] = [Button.Cancel]
    QTest.keyClick(window.view, Qt.Key.Key_W, Qt.KeyboardModifier.ControlModifier)
    assert len(asked["texts"]) == 1 and SECOND in asked["texts"][0]
    assert window.diagram is not None and len(window.open) == 1
    asked["answers"] = [Button.Discard]
    assert window.close_diagram()


def test_without_a_diagram_left(window, tmp_path) -> None:
    window.curves_action.trigger()
    window.phasors_action.trigger()
    window.run_fault("le")
    assert window.close_diagram() and window.close_diagram() and window.close_diagram()
    assert window.diagram is None and window.windowTitle() == "pyplek"
    assert not window.tabs.isVisible() and not window.flow_action.isEnabled()
    window._show_phasors()
    window.terminal.run("info")
    assert "Open a diagram first" in window.terminal.output.toPlainText()
    assert window.open_file(tmp_path / FIRST)
    assert window.flow_action.isEnabled() and _names(window) == [FIRST]


def test_closing_the_window_asks_about_every_one(window, asked) -> None:
    _delete(window)
    window.tabs.setCurrentIndex(0)
    _delete(window)
    asked["answers"] = [Button.Discard, Button.Cancel]
    window.close()
    assert window.isVisible() and len(asked["texts"]) == 2
    assert FIRST in asked["texts"][0] and SECOND in asked["texts"][1]
    assert window.path.name == SECOND  # that of the last question
    assert len(window.open) == 2


def test_the_keys_and_the_order_of_the_tabs(window) -> None:
    window.new_diagram()
    for expected in (FIRST, SECOND, "untitled.sld"):
        QTest.keyClick(window.view, Qt.Key.Key_Tab, Qt.KeyboardModifier.ControlModifier)
        assert window._file_name() == expected
    window.tabs.moveTab(2, 0)
    assert [one.path and one.path.name for one in window.open] == [None, FIRST, SECOND]
    window.tabs.setCurrentIndex(1)
    assert window._file_name() == FIRST and _names(window)[1] == FIRST
    window.close_diagram(2)
    assert window._file_name() == FIRST and _names(window) == ["untitled.sld", FIRST]


def test_components_are_copied_to_another_diagram(window) -> None:
    window._select_all()
    number = len(window.diagram.components)
    assert window._copy()
    window.new_diagram()
    window._paste()
    assert len(window.diagram.components) == number
    window.tabs.setCurrentIndex(1)
    assert len(window.diagram.components) == number and window.changes.isClean()


def test_the_theme_changes_all_of_them(window) -> None:
    window.set_theme("dark")
    try:
        window.tabs.setCurrentIndex(0)
        background = window.view.scene().backgroundBrush().color()
        assert background == theme.tone("#F8FAFC") and background.lightness() < 60
        label = next(iter(window.view.scene().label_items.values()))
        assert label.brush().color().lightness() > 200
    finally:
        window.set_theme("light")


def test_a_command_does_not_show_its_study_in_another_diagram(window) -> None:
    window.terminal.run("fault --type le")
    window.tabs.setCurrentIndex(0)
    end = monotonic() + 30
    while window.terminal.is_running() and monotonic() < end:
        QTest.qWait(10)
    assert "no results there" in window.terminal.output.toPlainText()
    assert window.study is None and not _notes(window)
