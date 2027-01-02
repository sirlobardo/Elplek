"""The changes that are not saved, after the program did not end well."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QMessageBox  # noqa: E402

from elplek.gui import draw, recovery  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld_write import format_sld  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
NAME = "relay_coordination.sld"
# a window with a changed file, a changed new diagram and an unchanged one, which is then ended
PROGRAM = """
import os, sys, time
from pathlib import Path
from elplek.gui import recovery, window as module
from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
copies, file, other = map(Path, sys.argv[1:])
recovery.folder = lambda: copies
module.preferences = lambda: QSettings(str(file) + ".ini", QSettings.Format.IniFormat)
module.make_application([])
window = module.MainWindow()
window.open_file(other)
window.open_file(file)
window.view.scene().items_by_index[0].setSelected(True)
window.delete_action.trigger()
window.new_diagram()
window._add("feeder_d_img", 160, 160)
QTest.qWait(module._KEEP_AFTER + 300)
print("ready", flush=True)
time.sleep(60)
"""


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.resize(1500, 900)
    window.show()
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


@pytest.fixture
def answer(monkeypatch):
    """Answers the question with the button of this text, and keeps what was asked."""
    asked = []

    def give(text: str) -> list[str]:
        def execute(box) -> int:
            asked.append(box.informativeText())
            button = next(button for button in box.buttons() if button.text() == text)
            monkeypatch.setattr(QMessageBox, "clickedButton", lambda _: button)
            return 0

        monkeypatch.setattr(QMessageBox, "exec", execute)
        return asked

    return give


def _copies() -> list[Path]:
    return sorted(recovery.folder().glob("*/*.json"))


def _change(window) -> None:
    window.view.scene().clearSelection()
    window.view.scene().items_by_index[0].setSelected(True)
    window.delete_action.trigger()


@pytest.fixture
def ended(tmp_path) -> Path:
    """The file of a program that was ended by force."""
    file, other = tmp_path / NAME, tmp_path / "other.sld"
    shutil.copy(CASES / NAME, file)
    shutil.copy(CASES / "relays_last_cases.sld", other)
    program = subprocess.Popen(
        [sys.executable, "-c", PROGRAM, recovery.folder(), file, other], stdout=subprocess.PIPE
    )
    assert program.stdout.readline().strip() == b"ready"
    assert not recovery.Left().copies  # it is still running
    program.kill()
    program.wait()
    program.stdout.close()
    return file


def test_the_changes_of_a_program_that_was_ended_come_back(window, ended, answer) -> None:
    before = ended.read_bytes()
    asked = answer("Recover")
    window.recover()
    assert len(asked) == 1 and str(ended) in asked[0] and "untitled.sld" in asked[0]
    assert "other.sld" not in asked[0]
    assert [window.tabs.tabText(n) for n in range(2)] == [f"{NAME} *", "untitled.sld *"]
    assert [c.kind for c in window.diagram.components] == ["Feeder"] and window.path is None
    window.tabs.setCurrentIndex(0)
    assert len(window.diagram.components) == 107 and window.path == ended
    assert ended.read_bytes() == before and window._contents == before
    assert len(_copies()) == 2  # the new ones, if this window does not end well either
    window._losses = []
    assert window.save()
    assert ended.read_bytes() != before and len(_copies()) == 1


def test_the_changes_can_be_discarded_or_left(window, ended, answer) -> None:
    asked = answer("Ask next time")
    window.recover()
    window.recover()
    assert len(asked) == 2 and window.diagram is None
    answer("Discard the changes")
    window.recover()
    window.recover()
    assert len(asked) == 3 and window.diagram is None and not _copies()


def test_a_file_that_changed_since_then_is_not_saved_over_silently(
    window, ended, answer, monkeypatch
) -> None:
    ended.write_bytes(ended.read_bytes() + b" ")
    answer("Recover")
    window.recover()
    window.tabs.setCurrentIndex(0)
    asked = []
    monkeypatch.setattr(
        QMessageBox, "question",
        lambda *arguments: asked.append(arguments[2]) or QMessageBox.StandardButton.Cancel,
    )  # fmt: skip
    assert not window.save()
    assert "Another program changed the file" in asked[0]


def test_a_copy_is_there_only_while_there_are_changes(window, tmp_path) -> None:
    shutil.copy(CASES / NAME, tmp_path)
    window.open_file(tmp_path / NAME)
    _change(window)
    assert not _copies() and window._keep_timer.isActive()
    QTest.qWait(window._keep_timer.interval() + 300)
    (copy,) = _copies()
    first = copy.read_bytes()
    _change(window)
    window._keep_copies()
    assert _copies() == [copy] and copy.read_bytes() != first
    kept = recovery._read(copy)
    assert format_sld(kept.diagram) == format_sld(window.diagram)
    assert kept.path == (tmp_path / NAME).resolve() and kept.contents == window._contents
    window.changes.undo()
    window.changes.undo()
    assert not _copies()
    window._keep_copies()
    assert not _copies()


def test_a_tab_that_was_left_is_kept_too(window) -> None:
    window.new_diagram()
    window._add("feeder_d_img", 160, 160)
    window.new_diagram()
    window._add("feeder_d_img", 160, 160)
    window._add("feeder_d_img", 320, 160)
    window._keep_copies()
    kept = sorted(len(recovery._read(copy).diagram.components) for copy in _copies())
    assert kept == [1, 2]


def test_nothing_is_left_after_a_good_end(window, monkeypatch, answer) -> None:
    discard = QMessageBox.StandardButton.Discard
    monkeypatch.setattr(QMessageBox, "question", lambda *_: discard)
    asked = answer("Recover")
    for _ in range(2):
        window.new_diagram()
        window._add("feeder_d_img", 160, 160)
    window._keep_copies()
    assert len(_copies()) == 2
    window.close_diagram()
    assert len(_copies()) == 1
    window.close()
    assert not list(recovery.folder().iterdir())
    window.recover()
    assert not asked


def test_a_damaged_copy_is_passed_over(window, answer) -> None:
    asked = answer("Recover")
    place = recovery.folder() / "old"
    place.mkdir()
    (place / "a.json").write_text('{"format": 1, "path"')
    (place / "b.json").write_text('{"format": 99}')
    whole = {"format": 1, "diagram": "", "path": None, "losses": [], "time": 1.0, "file": ""}
    for name, wrong in (("c", {"diagram": 5}), ("d", {"losses": 3}), ("e", {"time": "x"})):
        (place / f"{name}.json").write_text(json.dumps(whole | wrong))
    (place / "f.json").write_text("[]")
    (recovery.folder() / "file").write_text("")
    window.recover()
    assert not asked and len(_copies()) == 6


def test_a_copy_whose_path_is_none_is_a_changed_file(window) -> None:
    place = recovery.folder() / "old"
    place.mkdir()
    text = format_sld(draw.new_diagram())
    kept = {"format": 1, "diagram": text, "path": "a\0b", "losses": [], "time": 1.0, "file": ""}
    (place / "a.json").write_text(json.dumps(kept))
    left = recovery.Left()
    assert [copy.contents for copy in left.copies] == [b""]
    left.leave()


def test_the_window_tells_when_no_copy_can_be_kept(window, monkeypatch, tmp_path) -> None:
    (tmp_path / "file").write_text("")
    monkeypatch.setattr(recovery, "folder", lambda: tmp_path / "file")
    window.new_diagram()
    window._add("feeder_d_img", 160, 160)
    window._keep_copies()
    assert "No copy of the changes" in window.statusBar().currentMessage()
    assert len(window.diagram.components) == 1
