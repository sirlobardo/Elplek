"""The light and dark colors of the window."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402

from elplek.gui import theme, window as window_module  # noqa: E402
from elplek.gui.scene import BACKGROUND  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
SOURCES = Path(window_module.__file__).parent


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.resize(1500, 900)
    window.show()
    assert window.open_file(CASES / "relay_coordination.sld")
    yield window
    window.set_theme("light")
    window.close()


def _choose(window, name: str) -> None:
    next(a for a in window.theme_actions.actions() if a.data() == name).trigger()


def _shade(widget) -> int:
    """The lightness of most of it."""
    image = widget.grab().toImage().scaled(40, 40)
    shades = sorted(image.pixelColor(x, y).lightness() for x in range(40) for y in range(40))
    return shades[800]


def test_every_color_has_a_dark_one() -> None:
    theme.use(True)
    try:
        for path in SOURCES.glob("*.py"):
            # pages are documents, and the colors of drawings are those of the user
            if path.name in ("theme.py", "curves_page.py", "report.py", "drawings.py"):
                continue
            for color in re.findall(r"#[0-9A-Fa-f]{6}", path.read_text(encoding="utf-8")):
                assert theme.tone(color).isValid()
    finally:
        theme.use(False)


def test_the_window_becomes_dark_and_light_again(window) -> None:
    window.curves_action.trigger()
    window.run_fault("le")
    parts = [window, window.view, window.curves.chart, window.table]
    notes = {i: note.text() for i, note in window.view.scene().notes.items()}
    icon = window.new_action.icon().cacheKey()
    assert notes and all(_shade(part) > 220 for part in parts)
    _choose(window, "dark")
    assert all(_shade(part) < 60 for part in parts)
    assert {i: note.text() for i, note in window.view.scene().notes.items()} == notes
    assert window.new_action.icon().cacheKey() != icon
    assert window.view.scene().backgroundBrush().color() != BACKGROUND
    label = next(iter(window.view.scene().label_items.values()))
    assert label.brush().color().lightness() > 200
    _choose(window, "light")
    assert all(_shade(part) > 220 for part in parts)
    assert label.brush().color().lightness() < 80


def test_a_diagram_opened_later_is_dark_too(window) -> None:
    _choose(window, "dark")
    assert window.open_file(CASES / "relays_last_cases.sld")
    assert _shade(window.view) < 60


def test_the_choice_is_kept(window) -> None:
    _choose(window, "dark")
    assert window_module.preferences().value("theme") == "dark"
    assert [a.data() for a in window.theme_actions.actions() if a.isChecked()] == ["dark"]


def test_the_system_is_followed_only_when_asked(window) -> None:
    dark = Qt.ColorScheme.Dark
    window._follow_system(dark)
    assert not theme.is_dark()
    window.theme = "system"
    window._follow_system(dark)
    assert theme.is_dark()
    window._follow_system(Qt.ColorScheme.Light)
    assert not theme.is_dark()


def test_the_system_can_change_before_a_diagram_is_opened(application) -> None:
    window = MainWindow()
    try:
        window.theme = "system"
        window._follow_system(Qt.ColorScheme.Dark)
        assert theme.is_dark()
        window._follow_system(Qt.ColorScheme.Light)
        assert not theme.is_dark()
        assert window.messages.toPlainText() == ""
    finally:
        theme.use(False)
        window.close()


def test_documents_are_light(window, tmp_path) -> None:
    window.curves_action.trigger()
    chart = window.curves.chart
    light = chart.image()
    chart.write(tmp_path / "light.svg")
    _choose(window, "dark")
    assert chart.image() == light
    chart.write(tmp_path / "dark.svg")
    assert (tmp_path / "dark.svg").read_bytes() == (tmp_path / "light.svg").read_bytes()
    assert theme.is_dark()
