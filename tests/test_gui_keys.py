"""The keys of the window."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QDesktopServices  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QMessageBox, QToolBar  # noqa: E402

from elplek.gui.window import _KEYS, DOCUMENTATION, MainWindow, make_application  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
Key, Modifier = Qt.Key, Qt.KeyboardModifier


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.resize(1500, 900)
    window.show()
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)
    assert window.open_file(CASES / "relay_coordination.sld")
    yield window
    window.changes.setClean()
    window.close()


def _taken(window) -> list[str]:
    return [kind for kind, button in window.tools.items() if button.isChecked()]


def test_every_component_has_a_key(window) -> None:
    kinds = [kind for kinds in _KEYS.values() for kind in kinds]
    assert sorted(kinds) == sorted(window.tools)
    assert not {"V", "H"} & set(_KEYS)
    assert window.tools["wire"].toolTip() == "wire (W)"
    assert window.tools["Transformator Y D"].toolTip() == "Transformator Y D (T, pressed 2 times)"


def test_no_two_actions_have_one_key(window) -> None:
    keys = [key.toString() for action in window.findChildren(type(window.flow_action))
            for key in action.shortcuts()]  # fmt: skip
    assert len(keys) == len(set(keys))


def test_the_function_keys_have_the_order_of_the_buttons(window) -> None:
    actions = window.findChild(QToolBar, "Tools").actions()
    keys = [action.shortcut().toString() for action in actions]
    assert [key for key in keys if key.startswith("F")] == [f"F{n}" for n in range(3, 13)]
    assert all(action.isSeparator() or key for action, key in zip(actions, keys))
    assert window.flow_action.toolTip() == "Load flow (F9)"


def test_letters_take_the_components(window) -> None:
    for key, kinds in _KEYS.items():
        window.view.set_tool("")
        for kind in (*kinds, kinds[0]):
            QTest.keyClick(window.view, getattr(Key, f"Key_{key}"))
            assert _taken(window) == [kind]
    QTest.keyClick(window.view, Key.Key_H)
    assert window.view.hand and not _taken(window)
    QTest.keyClick(window.view, Key.Key_V)
    assert not window.view.hand and window.select_action.isChecked()


def test_letters_are_typed_in_the_panel(window) -> None:
    window.view.scene().items_by_index[2].setSelected(True)
    window.name.setFocus()
    window.name.selectAll()
    QTest.keyClicks(window.name, "twb")
    assert window.name.text() == "twb" and not _taken(window)
    window.properties.setFocus()
    QTest.keyClick(window.properties, Key.Key_W)
    assert not _taken(window)


@pytest.mark.parametrize(
    ("key", "modifiers"),
    [
        (Key.Key_Plus, Modifier.ControlModifier),
        (Key.Key_Plus, Modifier.ControlModifier | Modifier.ShiftModifier),
        (Key.Key_Equal, Modifier.ControlModifier),
        (Key.Key_Plus, Modifier.ControlModifier | Modifier.KeypadModifier),
    ],
)
def test_the_plus_zooms_in(window, key, modifiers) -> None:
    before = window.view.transform().m11()
    QTest.keyClick(window.view, key, modifiers)
    assert window.view.transform().m11() == pytest.approx(1.25 * before)


def test_the_minus_zooms_out(window) -> None:
    before = window.view.transform().m11()
    QTest.keyClick(window.view, Key.Key_Minus, Modifier.ControlModifier)
    assert window.view.transform().m11() == pytest.approx(0.8 * before)


def test_the_method_keys_calculate_again(window) -> None:
    QTest.keyClick(window.view, Key.Key_F5)
    assert window.study.method == "dynamic"
    QTest.keyClick(window.view, Key.Key_F4)
    assert window.study.method == "iec"
    QTest.keyClick(window.view, Key.Key_F3)
    assert window.study.method == "dynamic"


@pytest.mark.parametrize("opens", [True, False])
def test_the_documentation(window, monkeypatch, opens) -> None:
    addresses, told = [], []
    monkeypatch.setattr(
        QDesktopServices, "openUrl", lambda url: addresses.append(url.toString()) or opens
    )
    monkeypatch.setattr(QMessageBox, "information", lambda *texts: told.append(texts[-1]))
    entries = [action for menu in window.menuBar().actions() for action in menu.menu().actions()]
    (entry,) = [action for action in entries if action.text() == "&Documentation"]
    entry.trigger()
    assert addresses == [DOCUMENTATION]
    assert [DOCUMENTATION in text for text in told] == ([] if opens else [True])
    settings = (Path(__file__).parents[1] / "mkdocs.yml").read_text(encoding="utf-8")
    assert f"site_url: {DOCUMENTATION}\n" in settings


def test_the_list_of_keys(window) -> None:
    QTest.keyClick(window.view, Key.Key_F1)
    (box,) = window.findChildren(QMessageBox)
    assert "transformers (7)" in box.text() and "F11" in box.text()
    box.close()
