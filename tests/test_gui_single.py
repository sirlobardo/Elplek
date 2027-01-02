"""A program that is started while a window is open gives its files to it."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from elplek.gui import single  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
CASE = CASES / "relay_coordination.sld"
OTHER = """
import sys
from pathlib import Path
from PySide6.QtCore import QCoreApplication
from elplek.gui import single
application = QCoreApplication([])
single.folder = lambda: Path(sys.argv[1]) / "recovery"
first = single.first_window(sys.argv[3:], sys.argv[2])
print("first" if first else "given")
"""


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def name(monkeypatch, tmp_path) -> str:
    monkeypatch.setattr(single, "folder", lambda: tmp_path / "recovery")
    return f"pyplek-test-{uuid4().hex}"


def _start(tmp_path, name, *files, cwd=None) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-c", OTHER, str(tmp_path), name, *files],
        stdout=subprocess.PIPE, text=True, cwd=cwd,
    )  # fmt: skip


def _wait(*programs) -> list[str]:
    end = time.monotonic() + 30
    while any(program.poll() is None for program in programs) and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)
    return [program.communicate(timeout=5)[0].strip() for program in programs]


def test_files_go_to_the_window_that_is_open(application, name, tmp_path) -> None:
    window = MainWindow()
    window.show()
    first = single.first_window([], name)
    first.asked.connect(window.take_files)
    # several at once, as the folder starts one program for each file; one has a relative name
    names = [CASE.name, str(CASES / "ex3.sld"), str(CASES / "distDemo.sld")]
    names = [one for one in names if (CASES / Path(one).name).exists()]
    names.append(str(CASES / "relay_parameter_groups_distance.sld"))
    programs = [_start(tmp_path, name, one, cwd=CASES) for one in names]
    assert _wait(*programs) == ["given"] * len(names)
    QApplication.processEvents()
    assert {one.path.name for one in window.open} == {Path(one).name for one in names}
    assert _wait(_start(tmp_path, name, str(CASE))) == ["given"]
    assert window.path.resolve() == CASE.resolve() and len(window.open) == len(names)
    first.close()
    window.close()
    assert _wait(_start(tmp_path, name, str(CASE))) == ["first"]  # nobody is there any more


def test_a_window_that_ended_badly_is_not_in_the_way(application, name, tmp_path) -> None:
    text = OTHER + "sys.stdout.flush()\nimport time\ntime.sleep(60)"
    program = subprocess.Popen(
        [sys.executable, "-c", text, str(tmp_path), name], stdout=subprocess.PIPE, text=True
    )
    assert program.stdout.readline().strip() == "first"
    program.kill()
    program.wait()
    first = single.first_window([], name)
    assert first is not None
    first.close()


def test_a_window_that_does_not_answer(application, name, tmp_path, monkeypatch) -> None:
    first = single.first_window([], name)  # its program does not come to read here
    monkeypatch.setattr(single, "_PATIENCE", 0.3)
    with pytest.raises(TimeoutError):
        single.first_window([str(CASE)], name)
    # the other program has opened the file itself, so this one must not do it later
    asked = []
    first.asked.connect(asked.append)
    end = time.monotonic() + 1
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)
    assert asked == []
    first.close()


def test_files_wait_for_a_dialog(application) -> None:
    window = MainWindow()
    window.show()
    window.new_diagram()
    dialog = QDialog(window)
    dialog.open()
    window.take_files([str(CASE)])
    assert window.path is None
    dialog.close()
    end = time.monotonic() + 5
    while window.path is None and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)
    assert window.path == CASE
    window.close()


def test_each_installation_has_its_own_window(monkeypatch) -> None:
    here = single.own_name()
    monkeypatch.setattr(sys, "prefix", str(Path(sys.prefix) / "other"))
    assert single.own_name() != here
