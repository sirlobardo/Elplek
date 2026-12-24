"""Exporting the diagram and the table, finding, the double click and the right button."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QLocale, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QContextMenuEvent, QGuiApplication, QImage  # noqa: E402
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QToolButton  # noqa: E402

from elplek.gui import sheet  # noqa: E402
from elplek.gui.edit import is_closed  # noqa: E402
from elplek.gui.find import places  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
NAME = "relay_coordination.sld"
LEFT, RIGHT = Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application, tmp_path):
    shutil.copy(CASES / NAME, tmp_path)
    window = MainWindow()
    window.resize(1500, 900)
    window.show()
    window.open_file(tmp_path / NAME)
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


@pytest.fixture
def breakers(window, tmp_path):
    """The window with a diagram that has breakers."""
    shutil.copy(CASES / "distance_open_breakers.sld", tmp_path)
    window.open_file(tmp_path / "distance_open_breakers.sld")
    return window


def _place(window, label: str) -> int:
    return next(i for i, c in enumerate(window.diagram.components) if c.label == label)


def _of_kind(window, kind: str) -> int:
    return next(i for i, c in enumerate(window.diagram.components) if c.kind == kind)


def _at(window, place: int) -> QPoint:
    """The middle of a component on the screen, after it was brought into the view."""
    window.view.show_place(place)
    centre = window.view.scene().items_by_index[place].boundingRect().center()
    return window.view.mapFromScene(centre)


def _double_click(window, place: int) -> None:
    port, at = window.view.viewport(), _at(window, place)
    QTest.mouseClick(port, LEFT, pos=at)
    QTest.mouseDClick(port, LEFT, pos=at)  # without the last release
    QTest.mouseRelease(port, LEFT, pos=at)


def _texts(menu) -> list[str]:
    return [action.text().replace("&", "") for action in menu.actions() if action.text()]


def _item(menu, text: str):
    found = [a for a in menu.actions() if a.text().replace("&", "").startswith(text)]
    assert len(found) == 1, (text, _texts(menu))
    return found[0]


# -- the diagram for documents


def _colors(image: QImage) -> set[str]:
    steps = range(0, image.width(), 3), range(0, image.height(), 3)
    return {image.pixelColor(x, y).name() for x in steps[0] for y in steps[1]}


def _different(one: QImage, other: QImage) -> float:
    """The part of the points with another color; the edges of letters are not always the same."""
    points = [(x, y) for x in range(0, one.width(), 3) for y in range(0, one.height(), 3)]
    pairs = ((one.pixelColor(*point), other.pixelColor(*point)) for point in points)
    return sum(abs(a.lightness() - b.lightness()) > 60 for a, b in pairs) / len(points)


def test_the_diagram_is_copied_light_and_without_the_selection(window) -> None:
    window.run_fault("3ph")
    window._select_all()
    window.image_action.trigger()
    image = QGuiApplication.clipboard().image()
    area = window.view.scene().itemsBoundingRect()
    assert image.width() > 1.5 * area.width()
    assert image.width() * image.height() < 51e6
    assert abs(image.width() / image.height() - area.width() / area.height()) < 0.05
    assert image.pixelColor(0, 0).name() == "#ffffff"
    window.set_theme("dark")
    window.image_action.trigger()
    dark = QGuiApplication.clipboard().image()
    window.set_theme("light")
    assert dark.size() == image.size() and _different(dark, image) < 0.002
    assert not {"#3a2f14", "#151a23", "#161c26"} & _colors(dark)  # tags and paper of the theme
    window.clear_results()
    window.image_action.trigger()
    assert "#fef3c7" in _colors(image)  # the tags of the results
    assert "#fef3c7" not in _colors(QGuiApplication.clipboard().image())


@pytest.mark.parametrize("ending, start", [(".png", b"\x89PNG"), (".svg", b"<?xml"),
                                           (".pdf", b"%PDF")])  # fmt: skip
def test_the_diagram_is_exported(window, tmp_path, monkeypatch, ending, start) -> None:
    asked = []
    path = tmp_path / f"out{ending}"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *arguments: asked.append(arguments) or (str(path), ""))  # fmt: skip
    window.export_action.trigger()
    assert path.read_bytes().startswith(start)
    assert asked[0][1] == "Export the diagram"
    assert Path(asked[0][2]) == tmp_path / "relay_coordination-diagram.png"


def test_the_diagram_is_printed(window, tmp_path, monkeypatch) -> None:
    seen = []

    def execute(dialog) -> int:
        printer = dialog.printer()
        landscape = printer.pageLayout().orientation() == printer.pageLayout().Orientation.Landscape
        area = window.view.scene().itemsBoundingRect()
        seen.append(landscape == (area.width() > area.height()))
        file = QPrinter(QPrinter.PrinterMode.HighResolution)
        file.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        file.setOutputFileName(str(tmp_path / "sheet.pdf"))
        dialog.paintRequested.emit(file)
        return 0

    monkeypatch.setattr(QPrintPreviewDialog, "exec", execute)
    window.run_fault("3ph")
    window.print_action.trigger()
    assert seen == [True] and (tmp_path / "sheet.pdf").read_bytes().startswith(b"%PDF")


def test_an_empty_diagram_is_not_exported(window, monkeypatch) -> None:
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: pytest.fail("it asked"))
    monkeypatch.setattr(QPrintPreviewDialog, "exec", lambda _: pytest.fail("it asked"))
    window.new_diagram()
    for action in (window.image_action, window.export_action, window.print_action):
        window.statusBar().clearMessage()
        action.trigger()
        assert window.statusBar().currentMessage() == "The diagram is empty"


# -- the table


def test_values_become_numbers_with_their_unit_in_the_header() -> None:
    columns = ("Component", "Ia", "P", "tP", "Mixed")
    rows = (("CT1", "1.089 kA ∠ -12.0°", "-24.79 MW", "0.1 s", "1 A"),
            ("T1 (2)", "599.4 A ∠ 98.3°", "", "R", "2 V"),
            ("B1", "", "7 W", "", ""))  # fmt: skip
    headers, cells = sheet.numbers(columns, rows)
    assert headers == ["Component", "Ia (A)", "Ia angle (°)", "P (W)", "tP", "Mixed"]
    assert cells == [["CT1", "1089", "-12", "-24790000", "0.1 s", "1 A"],
                     ["T1 (2)", "599.4", "98.3", "", "R", "2 V"],
                     ["B1", "", "", "7", "", ""]]  # fmt: skip
    text = sheet.text(columns, rows, ";", ",")
    assert text.splitlines()[2] == "T1 (2);599,4;98,3;;R;2 V"


def test_the_table_is_copied_and_saved(window, tmp_path, monkeypatch) -> None:
    comma = QLocale(QLocale.Language.Portuguese, QLocale.Country.Brazil)
    monkeypatch.setattr(QLocale, "system", lambda: comma)
    assert not window.table_copy.isEnabled()
    window.run_load_flow()
    assert window.table_copy.isEnabled() and window.table_buttons.isVisible()
    window.table_copy.click()
    clipboard = QGuiApplication.clipboard()
    lines = clipboard.text().splitlines()
    assert len(lines) == window.table.rowCount() + 1
    assert lines[0].split("\t")[:3] == ["Component", "U (V)", "U angle (°)"]
    assert lines[1].split("\t")[:5] == ["F1", "220000", "30", "68,8", "-161"]
    window.table.selectRow(2)
    window.table.setFocus()
    window._copy_chosen()  # Ctrl+C
    assert [line.split("\t")[0] for line in clipboard.text().splitlines()] == ["Component",
                                                                               "T1 (1)"]
    window.view.setFocus()
    window._copy_chosen()
    assert "Transformator" in clipboard.text() or "T1" in clipboard.text()
    assert "\t" not in clipboard.text().splitlines()[0]
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(tmp_path / "t.csv"), ""))
    window.table_save.click()
    contents = (tmp_path / "t.csv").read_bytes().decode("utf-8-sig")
    assert contents.splitlines()[1].startswith("F1;220000;30;68,8;-161;")
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *arguments: warned.append(arguments[1]))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(tmp_path), ""))
    window.table_save.click()
    assert warned == ["The table was not saved"]
    window.bottom.setCurrentIndex(1)
    assert not window.table_buttons.isVisible()
    close = [b for b in window.bottom.cornerWidget().findChildren(QToolButton) if b.isVisible()]
    assert [button.text() for button in close] == ["✕"]
    window.clear_results()
    assert not window.table_copy.isEnabled()


# -- finding


def test_the_same_label_goes_first(window) -> None:
    components = window.diagram.components
    found = [components[place].label for place in places(components, "ct1")]
    assert found[0] == "CT1" and {"CT13", "CT14", "CT118"} <= set(found)
    assert {components[p].kind for p in places(components, "transformator")} == {
        c.kind for c in components if c.kind.startswith("Transformator")
    }
    assert places(components, " ") == [] and places(components, "nothing") == []


def test_a_component_is_found(window) -> None:
    window.view.set_tool("wire")
    window.find_action.trigger()
    bar, view = window.find_bar, window.view
    assert bar.isVisible() and view.tool == ""
    view.zoom(0.3)
    QTest.keyClicks(bar.field, "ct1")
    assert window.selected == _place(window, "CT1") and view.transform().m11() == 1.0
    box = view.scene().items_by_index[window.selected].boundingRect()
    assert view.mapToScene(view.viewport().rect()).boundingRect().contains(box)
    total = len(places(window.diagram.components, "ct1"))
    assert bar.count.text() == f"1 of {total}"
    QTest.keyClick(bar.field, Qt.Key.Key_Return)
    assert bar.count.text() == f"2 of {total}" and window.selected != _place(window, "CT1")
    QTest.keyClick(bar.field, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    bar.buttons[0].click()  # before the first one is the last
    assert bar.count.text() == f"{total} of {total}"
    QTest.keyClicks(bar.field, "xyz")
    assert bar.count.text() == "none"
    assert bar.geometry().right() < view.width()
    window._escape()
    assert not bar.isVisible()
    window.find_action.trigger()
    window.new_diagram()
    assert not bar.isVisible()


# -- the double click


def test_a_double_click_opens_and_closes_a_breaker(breakers) -> None:
    window = breakers
    place = _of_kind(window, "Breaker")
    closed = is_closed(window.diagram.components[place])
    _double_click(window, place)
    assert is_closed(window.diagram.components[place]) != closed and window.selected == place
    _double_click(window, place)
    assert is_closed(window.diagram.components[place]) == closed
    assert window.changes.count() == 2


def test_a_double_click_goes_to_the_properties(window) -> None:
    window.side_dock.hide()
    _double_click(window, _place(window, "T1"))
    assert window.side_dock.isVisible() and window.side.currentIndex() == 1
    assert window.properties.currentRow() == 0 and window.changes.count() == 0


def test_a_click_and_a_quick_drag_do_not_open(breakers) -> None:
    window = breakers
    place = _of_kind(window, "Breaker")
    port, at = window.view.viewport(), _at(window, place)
    before = window.diagram.components[place]
    QTest.mouseClick(port, LEFT, pos=at)
    window.view._double = True  # the second press, then dragged
    QTest.mousePress(port, LEFT, pos=at)
    QTest.mouseRelease(port, LEFT, pos=at + QPoint(48, 0))
    after = window.diagram.components[place]
    assert is_closed(after) == is_closed(before) and after.points != before.points


# -- the right button


def _right(window, at: QPoint) -> list:
    port, asked = window.view.viewport(), []
    window.view.menu_wanted.disconnect()
    window.view.menu_wanted.connect(lambda *what: asked.append(what))
    QTest.mouseClick(port, RIGHT, pos=at)
    event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, at, port.mapToGlobal(at))
    QApplication.sendEvent(port, event)
    return asked


def test_the_right_button_has_a_menu_only_without_a_tool(breakers) -> None:
    window = breakers
    place = _of_kind(window, "Breaker")
    at = _at(window, place)
    window.view.select([])
    ((found, point, _),) = _right(window, at)
    assert found == place == window.selected
    window.view.set_tool("wire")
    assert _right(window, at) == [] and window.view.tool == ""
    assert len(_right(window, at)) == 1


def test_the_menu_of_a_breaker(breakers) -> None:
    window = breakers
    place = _of_kind(window, "Breaker")
    window.view.show_place(place)
    closed = is_closed(window.diagram.components[place])
    menu = window.menu_for(place, QPointF())
    _item(menu, "Open the breaker" if closed else "Close the breaker").trigger()
    assert is_closed(window.diagram.components[place]) != closed
    menu = window.menu_for(place, QPointF())
    assert _item(menu, "In use").isChecked()
    _item(menu, "In use").trigger()
    assert not window.diagram.components[place].in_use
    assert not any("Fault here" in text for text in _texts(menu))
    assert {"Cut", "Copy", "Paste here", "Turn", "Delete", "Properties"} <= set(_texts(menu))


def test_a_fault_from_the_menu_of_a_bus(window) -> None:
    place = _place(window, "B2")
    window.view.show_place(place)
    faults = _item(window.menu_for(place, QPointF()), "Fault here (DYN)").menu()
    assert len(faults.actions()) == 4
    faults.actions()[2].trigger()
    assert window.study.fault == "le" and window.study.fault_at == "B2"
    assert window.place.currentData() == "B2" and window.result.place == place
    symbol = window.view.scene().fault_item().index
    window.view.show_place(symbol)
    _item(window.menu_for(symbol, QPointF()), "Fault here").menu().actions()[0].trigger()
    assert window.study.fault_at is None and window.result is not None
    window.view.show_place(place)
    window.name.setText("B1")  # another bus has it
    window._change_label()
    assert not _item(window.menu_for(place, QPointF()), "Fault here").isEnabled()


def test_the_menus_of_several_components_and_of_the_paper(window) -> None:
    window._select_all()
    menu = window.menu_for(0, QPointF())
    assert _texts(menu) == ["In use", "Properties", "Select only", "Cut", "Copy", "Paste here",
                            "Symbol", "Color", "Delete"]  # fmt: skip
    window.view.show_place(_place(window, "T1"))
    window._copy()
    before = len(window.diagram.components)
    menu = window.menu_for(None, QPointF(1600, 1600))
    _item(menu, "Paste here").trigger()
    assert len(window.diagram.components) == before + 1
    xs, ys = zip(*window.diagram.components[-1].points)
    assert abs((min(xs) + max(xs)) / 2 - 1600) <= 16 >= abs((min(ys) + max(ys)) / 2 - 1600)
    assert {"Export diagram...", "Print...", "Find..."} <= set(_texts(menu))
