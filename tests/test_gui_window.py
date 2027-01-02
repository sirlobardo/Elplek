"""The window of the graphical interface, without a screen."""

from __future__ import annotations

import os
import sys
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QMessageBox  # noqa: E402

import elplek.gui.window as window_module  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import connect_sld, decode_sld  # noqa: E402
from elplek.sld_distance_relays import _iec_voltages  # noqa: E402
from elplek.sld_iec60909 import solve_sld_iec_fault  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.show()
    yield window
    window.changes.setClean()  # or it would ask whether to save
    window.close()


def test_a_new_window_cannot_calculate(window) -> None:
    assert not window.flow_action.isEnabled()
    assert not any(action.isEnabled() for action in window.fault_actions)
    assert window.bottom_dock.isHidden()
    window.run_load_flow()
    assert window.result is None


def test_the_line_of_a_result_does_not_cross_the_name_of_its_component(window) -> None:
    from PySide6.QtWidgets import QGraphicsLineItem

    window.open_file(CASES / "lf_parallel_tap_limits.sld")
    window.run_load_flow()
    scene = window.view.scene()
    lines = 0
    for index, note in scene.notes.items():
        left, top, right, bottom = scene._labels[index]
        for child in note.childItems():
            if isinstance(child, QGraphicsLineItem):
                lines += 1
                line = child.line()
                for step in range(21):
                    point = note.mapToScene(line.pointAt(step / 20))
                    inside = left < point.x() < right and top < point.y() < bottom
                    assert not inside, window.diagram.components[index].label
    assert lines


def test_an_iec_fault_on_a_bus_without_a_voltage_level(window) -> None:
    """Elplek calculates it with 0 V; the texts beside the components divided by it."""
    window.open_file(CASES / "earth_fault_r1.sld")
    feeding = next(i for i, c in enumerate(window.diagram.components) if c.label == "T1")
    components = list(window.diagram.components)
    components[feeding] = replace(components[feeding], in_use=False)
    diagram = replace(window.diagram, components=tuple(components))
    window._change("without T1", lambda _: diagram)
    window.method_actions.actions()[1].trigger()
    for fault in ("3ph", "ll", "le", "lle"):
        window.run_fault(fault)
        assert window.result is not None
        assert "0 V, which gives no current" in window.messages.toPlainText()
    result = solve_sld_iec_fault(diagram)
    assert result.data.system_voltage == 0
    assert any(abs(_iec_voltages(result, node)[0]) > 1000 for node in connect_sld(diagram)[0])


def test_a_diagram_is_shown_and_calculated(window) -> None:
    file = CASES / "relay_coordination.sld"
    before = file.read_bytes()
    assert window.open_file(file)
    scene = window.view.scene()
    assert len(scene.items_by_index) == len(window.diagram.components)
    assert window.windowTitle().startswith("relay_coordination.sld")
    assert not window.grab().isNull()

    assert window.bottom_dock.isHidden()
    dynamic, iec = window.method_actions.actions()
    iec.trigger()
    assert window.result is None
    window.place.setCurrentIndex(window.place.findData("B2"))
    window.run_fault("le")
    assert [a.data() for a in window.fault_actions if a.isChecked()] == ["le"]
    assert not window.bottom_dock.isHidden()
    assert set(scene.notes) == set(window.result.frames[0].notes)
    assert window.table.rowCount() == len(window.result.frames[0].rows)
    assert not window.form.isRowVisible(window.time)

    dynamic.trigger()  # calculates the fault that is shown again
    assert window.result.title == "Line-to-earth fault, dynamic"
    window.run_fault("3ph")
    assert window.time.count() == len(window.result.frames) > 1
    assert window.form.isRowVisible(window.time)
    first = window.table.item(0, 2).text()
    window.time.setCurrentIndex(window.time.count() - 1)
    assert window.table.item(0, 2).text() == window.result.frames[-1].rows[0][2] != first
    window.table.selectRow(0)  # the fault, which is at the bus
    assert [item.component.label for item in scene.selectedItems()] == ["B2"]

    window.run_load_flow()
    assert window.result.title == "Load flow"
    assert window.flow_action.isChecked()
    assert not any(action.isChecked() for action in window.fault_actions)
    row = next(i for i, row in enumerate(window.result.frames[0].rows) if row[0] == "T1 (2)")
    window.table.selectRow(row)
    assert [item.component.label for item in scene.selectedItems()] == ["T1"]
    window.tap_changers.click()
    assert window.result.title == "Load flow with tap changers"
    window.clear_results()
    assert not scene.notes and window.table.rowCount() == 0
    assert window.bottom_dock.isHidden()
    assert not window.grab().isNull()
    assert file.read_bytes() == before


def test_the_relays_can_use_the_single_negative_sequence(window) -> None:
    window.open_file(CASES / "relays_last_cases.sld")
    place = next(i for i, c in enumerate(window.diagram.components) if c.label == "EM1")
    assert window.single_negative.isChecked() == (window.diagram.three_times_negative is False)
    window.single_negative.setChecked(False)
    window.run_fault("ll")
    assert window.result.frames[0].notes[place] == "tQ 1.04 s"
    window.single_negative.click()  # calculates again
    assert window.result.frames[0].notes[place] == "tQ 2.48 s"


def test_a_selected_component_shows_its_parameters(window) -> None:
    window.open_file(CASES / "relay_coordination.sld")
    item = next(i for i in window.view.scene().items_by_index if i.component.label == "B2")
    item.setSelected(True)
    assert (window.heading.text(), window.name.text()) == ("bus", "B2")
    assert window.properties.item(0, 0).text() == "Vn"
    assert window.side.currentIndex() == 1


def test_a_refused_study_is_explained(window) -> None:
    window.open_file(CASES / "relays_last_cases.sld")
    window.run_load_flow()
    assert "no positive power P" in window.messages.toPlainText()
    assert window.bottom.currentIndex() == 1
    assert window.result is None


def test_a_closed_table_stays_closed_but_errors_are_shown(window) -> None:
    window.open_file(CASES / "relays_last_cases.sld")
    window.run_fault("3ph")
    window.bottom_dock.close()
    window.run_fault("ll")
    assert window.result is not None and window.bottom_dock.isHidden()
    window.run_load_flow()  # refused
    assert not window.bottom_dock.isHidden()


def test_a_large_diagram_opens_legibly_at_its_fault(window) -> None:
    window.resize(700, 500)
    window.open_file(CASES / "relay_coordination.sld")
    view = window.view
    assert view.transform().m11() == 1.0
    place = view.mapFromScene(view.scene().fault_item().boundingRect().center())
    assert view.viewport().rect().contains(place)
    view.fit()
    assert view.transform().m11() < 1.0
    fitted = view.transform().m11()
    window.resize(1200, 900)
    assert view.transform().m11() > fitted
    view.zoom(2)
    scale = view.transform().m11()
    window.resize(1000, 800)
    assert view.transform().m11() == scale


def test_a_bad_file_leaves_the_diagram(window, tmp_path, monkeypatch) -> None:
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *arguments: shown.append(arguments[-1]))
    window.open_file(CASES / "relay_coordination.sld")
    diagram = window.diagram
    bad = tmp_path / "bad.sld"
    bad.write_text("this is not a diagram")
    assert not window.open_file(bad)
    assert not window.open_file(tmp_path / "missing.sld")
    assert len(shown) == 2 and window.diagram is diagram


def test_every_reference_diagram_opens(window) -> None:
    for file in sorted(CASES.glob("*.sld")):
        assert window.open_file(file), file.name


def test_without_pyside_the_command_says_what_to_install(monkeypatch, capsys) -> None:
    from elplek.gui.__main__ import main

    monkeypatch.setitem(sys.modules, "elplek.gui.window", None)
    # `None` makes the import fail; it is not PySide6 that is missing, so it is not hidden
    with pytest.raises(ModuleNotFoundError):
        main()
    monkeypatch.delitem(sys.modules, "elplek.gui.window")
    monkeypatch.delitem(sys.modules, "elplek.gui.scene")
    monkeypatch.setitem(sys.modules, "PySide6", None)
    monkeypatch.setitem(sys.modules, "PySide6.QtCore", None)
    assert main() == 1
    assert 'pip install "pyplek[gui]"' in capsys.readouterr().err


def test_the_program_has_its_icon(application) -> None:
    icon = application.windowIcon()
    assert {size.width() for size in icon.availableSizes()} >= {16, 32, 48, 256}
    for size in (16, 256):
        image = icon.pixmap(size, size).toImage()
        assert image.pixelColor(size * 3 // 16, size * 3 // 16).name() == "#ffd43b"
        assert image.pixelColor(0, 0).alpha() == 0
    shown = Path(__file__).parents[1] / "docs" / "images" / "icon.svg"
    used = Path(window_module.__file__).with_name("icon.svg")
    assert shown.read_text() == used.read_text()


def test_the_setup_program_does_not_look_like_pyplek(application) -> None:
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    packaging = Path(__file__).parents[1] / "packaging"
    assert "SetupIconFile=..\\build\\setup.ico" in (packaging / "pyplek.iss").read_text("utf-8")
    assert '"setup": "packaging/setup.svg"' in (packaging / "build.py").read_text("utf-8")
    drawing = QSvgRenderer(str(packaging / "setup.svg"))
    assert drawing.isValid()
    image = QImage(256, 256, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    drawing.render(painter)
    painter.end()
    assert image.pixelColor(48, 48).name() == "#1d4ed8"
    assert image.pixelColor(0, 0).alpha() == 0


def test_the_window_about_pyplek_tells_its_version(window, monkeypatch) -> None:
    from importlib.metadata import version

    from elplek.gui import language, window as module

    shown = []
    monkeypatch.setattr(module.QMessageBox, "about", lambda *given: shown.append(given[2]))
    before = language.current()
    try:
        for name, words in (("en", "A Python port"), ("pt", "Uma versão do Elplek")):
            language.use(name)
            window._about()
            assert shown[-1].startswith(f"pyplek {version('pyplek')}\n\n{words}")
    finally:
        language.use(before)


def test_files_that_another_editor_changed(window, tmp_path, monkeypatch) -> None:
    text = (CASES / "relay_coordination.sld").read_text(encoding="latin-1")
    text = text.replace("\n", "\r\n")  # as Elplek writes, also where git has other line ends
    marked = tmp_path / "marked.sld"
    marked.write_bytes(text.encode("utf-8-sig"))  # as Notepad does with "UTF-8 with BOM"
    assert window.open_file(marked) and window._write(tmp_path / "saved.sld")
    assert (tmp_path / "saved.sld").read_bytes() == text.encode("latin-1")
    assert decode_sld(b"\xef\xbb\xbf" + text.encode("latin-1")) == text
    told = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *arguments: told.append(arguments[2]))
    large = tmp_path / "large.sld"
    large.write_bytes(text.replace("version 0.995", "version 1e39", 1).encode("latin-1"))
    assert not window.open_file(large) and "1e39" in told[0]
    relay = text.index("\r\nPGQ Overcurrent relay;")
    large.write_bytes((text[:relay] + text[relay:].replace("PGQ Overcurrent relay;", "wire;", 1))
                      .encode("latin-1"))  # fmt: skip
    assert not window.open_file(large) and "is not a wire" in told[1]


def test_a_low_screen_holds_the_window(application, window) -> None:
    window.open_file(CASES / "relay_coordination.sld")
    window.run_fault("le")
    for action, dock in (
        (window.curves_action, window.curves_dock), (window.phasors_action, window.phasors_dock)
    ):  # fmt: skip
        action.trigger()
        application.processEvents()
        assert not dock.visibleRegion().isEmpty()  # and not behind the other
        assert window.minimumSizeHint().height() < 690
    assert window.side.minimumSizeHint().height() < 300  # its study is scrolled
