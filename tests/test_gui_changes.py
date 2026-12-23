"""Changing, undoing and saving in the window, without a screen."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QFileDialog, QLineEdit, QMessageBox  # noqa: E402

from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import read_sld  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
BUTTONS = QMessageBox.StandardButton


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def asked(monkeypatch):
    """The questions, which are answered with the first of ``answers`` or Cancel."""
    asked = type("Asked", (), {"answers": [], "texts": []})()
    asked.answers, asked.texts = [], []

    def question(*arguments):
        asked.texts.append(arguments[2])
        return asked.answers.pop(0) if asked.answers else BUTTONS.Cancel

    monkeypatch.setattr(QMessageBox, "question", question)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: asked.texts.append(a[2]))
    return asked


@pytest.fixture
def window(application, asked, tmp_path):
    shutil.copy(CASES / "relay_coordination.sld", tmp_path / "case.sld")
    window = MainWindow()
    window.show()
    window.activateWindow()
    assert window.open_file(tmp_path / "case.sld")
    yield window
    window.changes.setClean()
    window.close()


def _select(window, label: str) -> int:
    item = next(i for i in window.view.scene().items_by_index if i.component.label == label)
    window.view.scene().clearSelection()
    item.setSelected(True)
    return item.index


def _cell(window, name: str):
    table = window.properties
    row = next(r for r in range(table.rowCount()) if table.item(r, 0).text() == name)
    return table.item(row, 1)


def test_a_value_is_changed_calculated_and_undone(window) -> None:
    place = next(i for i, c in enumerate(window.diagram.components) if c.kind == "Feeder")
    window.view.scene().items_by_index[place].setSelected(True)
    window.run_fault("3ph")
    window.time.setCurrentIndex(5)
    window.view.zoom(1.5)
    corner = window.view.corner()
    current, before = window.table.item(0, 2).text(), window.diagram
    _cell(window, "X1").setText("50,5")
    assert window.diagram.components[place]["X1"] == 50.5
    assert _cell(window, "X1").text() == "50.5"
    assert window.table.item(0, 2).text() != current
    assert window.time.currentIndex() == 5
    assert window.selected == place
    assert [i.index for i in window.view.scene().selectedItems()] == [place]
    moved = window.view.corner() - corner
    assert abs(moved.x()) <= 1 and abs(moved.y()) <= 1
    assert window.isWindowModified() and window.save_action.isEnabled()

    window.changes.undo()
    assert window.diagram is before
    assert window.table.item(0, 2).text() == current
    assert not window.isWindowModified() and not window.save_action.isEnabled()
    window.changes.redo()
    assert window.diagram.components[place]["X1"] == 50.5


def test_a_wrong_value_is_explained_and_put_back(window) -> None:
    _select(window, "B2")
    value = _cell(window, "Vn").text()
    _cell(window, "Vn").setText("ten")
    assert _cell(window, "Vn").text() == value
    assert "not a number" in window.problem.text()
    assert window.changes.isClean()
    _select(window, "T1")
    assert window.problem.text() == ""


def test_the_fault_stays_at_a_bus_that_gets_another_label(window) -> None:
    window.place.setCurrentIndex(window.place.findData("B2"))
    window.run_fault("3ph")
    current = window.table.item(0, 2).text()
    _select(window, "B2")
    window.name.setText("Main")
    window.name.editingFinished.emit()
    assert window.place.currentData() == "Main"
    assert window.table.item(0, 2).text() == current


def test_a_fault_out_of_use_does_not_move_elsewhere(window) -> None:
    window.run_fault("3ph")
    place = window.result.place
    window.view.scene().items_by_index[place].setSelected(True)
    window.in_use.click()
    assert window.result is None
    assert "Choose the place" in window.messages.toPlainText()
    window.changes.undo()
    assert window.place.currentData() is None


def test_a_refused_study_comes_back_when_the_change_is_undone(window) -> None:
    window.run_load_flow()
    place = next(i for i, c in enumerate(window.diagram.components) if c.kind == "Feeder")
    window.view.scene().items_by_index[place].setSelected(True)
    _cell(window, "Vpp").setText("0")
    assert window.result is None and "Vpp" in window.messages.toPlainText()
    window.changes.undo()
    assert window.result is not None and window.flow_action.isChecked()


def test_a_breaker_has_a_position_and_others_have_not(window) -> None:
    window.open_file(CASES / "iec_auxiliary_breakers.sld")
    place = _select(window, "Q1")
    assert not window.closed.isHidden()
    closed = window.closed.isChecked()
    window.closed.click()
    assert window.closed.isChecked() != closed
    assert (window.diagram.components[place].status == "wire") != closed
    bus = next(i for i in window.view.scene().items_by_index if i.component.kind == "bus")
    window.view.scene().clearSelection()
    bus.setSelected(True)
    assert window.closed.isHidden()


def test_a_value_is_typed_with_the_keyboard(application, window) -> None:
    _select(window, "B2")
    table, row = window.properties, _cell(window, "Vn").row()
    table.setFocus()
    table.setCurrentCell(row, 1)
    QTest.keyClicks(table, "9")
    editor = table.findChild(QLineEdit)
    QTest.keyClicks(editor, "000")
    QTest.keyClick(editor, Qt.Key.Key_Return)
    application.processEvents()  # Qt takes the value after the key
    assert window.diagram.find("B2")["Vn"] == 9000
    assert "nominal voltage" in window.meaning.text()


def test_combined_relays_are_shown_but_not_changed(window) -> None:
    window.open_file(CASES / "relays_last_cases.sld")
    _select(window, "EM1")
    assert not window.properties.item(0, 1).flags() & Qt.ItemFlag.ItemIsEditable
    assert "cannot be changed" in window.meaning.text()


def test_saving_writes_the_change(window, asked) -> None:
    window._losses = []
    _select(window, "B2")
    _cell(window, "Vn").setText("9000")
    before = window.path.read_bytes()
    assert window.path.read_bytes() == before
    assert window.save()
    assert read_sld(window.path).find("B2")["Vn"] == 9000
    assert not window.isWindowModified() and not asked.texts
    window.changes.undo()  # what the file has is now the change
    assert window.isWindowModified()


def test_what_a_file_would_lose_is_asked_first(window, asked) -> None:
    _select(window, "B2")
    _cell(window, "Vn").setText("9000")
    window._losses = []
    changed = window.path.read_bytes() + b"x\r\n"
    window.path.write_bytes(changed)
    assert not window.save()
    assert "Another program" in asked.texts[0]
    assert window.path.read_bytes() == changed and window.isWindowModified()
    asked.answers = [BUTTONS.Save]
    assert window.save()
    assert read_sld(window.path).find("B2")["Vn"] == 9000


def test_older_files_and_lines_that_are_left_out_are_told(window, asked, tmp_path) -> None:
    lines = (CASES / "relay_coordination.sld").read_text("latin-1").splitlines()
    number = next(i for i, line in enumerate(lines) if line.startswith("version"))
    lines[number] = "version 0.9945"
    old = tmp_path / "old.sld"
    old.write_bytes("\r\n".join([*lines, "a stray line", ""]).encode("latin-1"))
    window.open_file(old)
    _select(window, "B2")
    _cell(window, "Vn").setText("9000")
    assert not window.save()
    assert "0.995, not 0.9945" in asked.texts[0]
    assert ("left out" in asked.texts[0]) == bool(window.diagram.ignored_lines)


def test_save_as_leaves_the_first_file(window, asked, monkeypatch, tmp_path) -> None:
    first, before = window.path, window.path.read_bytes()
    _select(window, "B2")
    _cell(window, "Vn").setText("9000")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: ("", ""))
    assert not window.save_as()
    new = tmp_path / "other.sld"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(new), ""))
    assert window.save_as()
    assert first.read_bytes() == before
    assert window.path == new and read_sld(new).find("B2")["Vn"] == 9000
    assert window.windowTitle().startswith("other.sld")


def test_closing_asks_about_changes(window, asked) -> None:
    window._losses = []
    _select(window, "B2")
    window.name.setText("Main")
    window.name.setFocus()
    before = window.path.read_bytes()
    assert not window.close()  # Cancel, also for a label that is still being typed
    assert len(asked.texts) == 1 and window.isVisible()
    assert window.path.read_bytes() == before
    asked.answers = [BUTTONS.Save]
    assert window.close()
    assert read_sld(window.path).find("Main")


def test_a_value_that_is_being_typed_is_saved(window) -> None:
    window._losses = []
    _select(window, "B2")
    table = window.properties
    table.setFocus()
    table.setCurrentCell(_cell(window, "Vn").row(), 1)
    table.editItem(table.currentItem())
    table.findChild(QLineEdit).setText("9000")
    assert window.save()
    assert read_sld(window.path).find("B2")["Vn"] == 9000


def test_discarding_leaves_the_file(window, asked) -> None:
    _select(window, "B2")
    _cell(window, "Vn").setText("9000")
    before = window.path.read_bytes()
    asked.answers = [BUTTONS.Discard]
    assert window.close()
    assert window.path.read_bytes() == before


def test_the_option_of_the_relays_is_part_of_the_file(window) -> None:
    single = window.single_negative.isChecked()
    window.single_negative.click()
    assert (window.diagram.three_times_negative is False) != single
    window.changes.undo()
    assert window.single_negative.isChecked() == single
