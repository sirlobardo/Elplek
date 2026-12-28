"""The R-X diagram of the distance relays in the window."""

from __future__ import annotations

import os
from cmath import rect
from dataclasses import replace
from math import radians
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog  # noqa: E402

from elplek.gui.distance_chart import DistanceChart, Placed, outline  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import read_sld  # noqa: E402
from elplek.sld_distance_relays import sld_distance_characteristics  # noqa: E402

ROOT = Path(__file__).parents[1]
CASES = ROOT / "python-port" / "reference-cases" / "sld"


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture(scope="module")
def demo(tmp_path_factory) -> Path:
    """Elplek's own example with seven distance relays."""
    path = tmp_path_factory.mktemp("demo") / "distDemo.sld"
    with ZipFile(ROOT / "elplek_0995.zip") as archive:
        path.write_bytes(archive.read("ELPLEK/distDemo.sld"))
    return path


@pytest.fixture
def window(application, demo):
    window = MainWindow()
    window.resize(1500, 900)
    window.show()
    assert window.open_file(demo)
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


def _select(window, label: str) -> None:
    scene = window.view.scene()
    scene.clearSelection()
    next(i for i in scene.items_by_index if i.component.label == label).setSelected(True)


def _near(chart: DistanceChart, impedance: complex) -> bool:
    at = chart.place(impedance)
    return chart.area().contains(at)


def test_a_click_chooses_the_relay_and_the_tab(window) -> None:
    window.curves_action.trigger()
    assert window.curve_tabs.currentWidget() is window.curves  # d1 has a curve
    _select(window, "zm6")
    panel, chart = window.distances, window.distances.chart
    assert window.curve_tabs.currentWidget() is panel
    assert panel.relays.currentText() == "zm6" and chart.heading == "zm6 (21)"
    assert [zone.reach for _, zone in chart.zones()] == [1, 2, -3, 4]
    assert panel.table.isHidden() and not chart.impedances()
    _select(window, "d1")
    assert window.curve_tabs.currentWidget() is window.curves
    _select(window, "B1")  # it has neither, so that nothing changes
    assert window.curve_tabs.currentWidget() is window.curves


def test_the_impedances_of_a_fault(window) -> None:
    window.curves_action.trigger()
    _select(window, "zm6")
    window.run_fault("3ph")
    panel, chart = window.distances, window.distances.chart
    assert chart.heading == "zm6 (21) · zone 4, 1 s · t = 0 s"
    one, two, three = chart.impedances()
    assert (one.name, two.name, three.name) == ("Zab", "Zbc", "Zca")
    assert abs(one.value - rect(2.545, radians(42.1))) < 0.01  # as on Elplek's screen
    assert panel.table.item(0, 3).text() == "2.545 Ω" and panel.table.isVisible()
    assert chart.characteristic.zone_at(one.value).number == 4
    # a line-to-earth fault has the other settings, unless they are chosen
    window.run_fault("le")
    _select(window, "pd2")
    assert chart.heading.startswith("pd2 (21N) · zone 1, 0 s")
    assert [measured.name for measured in chart.impedances()] == ["Za", "Zb", "Zc"]
    panel.function.setCurrentIndex(panel.function.findData("phase"))
    panel.function.activated.emit(1)
    assert chart.heading.startswith("pd2 (21) · ")
    assert [zone.time_s for _, zone in chart.zones()] == [1, 2, 3, 4]


def test_the_impedances_follow_the_time(window) -> None:
    window.curves_action.trigger()
    _select(window, "zm6")
    window.run_fault("3ph")
    window.time.setCurrentIndex(window.time.count() - 1)
    chart = window.distances.chart
    last = window.result.frames[-1]
    assert last.distances and chart.measurement in [relay.phase for relay in last.distances]
    assert f"t = {last.time:g} s" in chart.heading
    window.clear_results()
    assert chart.measurement is None and chart.heading == "zm6 (21)"


def test_the_scale(window, application) -> None:
    window.curves_action.trigger()
    _select(window, "zm6")
    window.run_fault("3ph")
    chart = window.distances.chart
    for _, zone in chart.zones():
        assert all(_near(chart, point) for point in outline(zone))
    right, up = chart.place(1) - chart.place(0), chart.place(1j) - chart.place(0)
    assert right.x() == pytest.approx(-up.y()) and right.y() == up.x() == 0
    at = QPointF(chart.width() / 3, chart.height() / 3)
    before = chart.impedance_at(at)
    chart.wheelEvent(SimpleNamespace(position=lambda: at, angleDelta=lambda: QPoint(0, 240)))
    assert chart.impedance_at(at) == pytest.approx(before)  # it stays under the pointer
    assert (chart.place(1) - chart.place(0)).x() > right.x()
    start = at.toPoint()
    QTest.mousePress(chart, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(chart, start + QPoint(30, 20))
    QTest.mouseRelease(chart, Qt.MouseButton.LeftButton, pos=start + QPoint(30, 20))
    assert chart.place(before).x() == pytest.approx(at.x() + 30, abs=1.5)
    seen = chart.view
    window.time.setCurrentIndex(3)
    assert chart.view == seen  # the same relay
    window.distances.fit_button.click()
    assert chart.view is None
    chart.wheelEvent(SimpleNamespace(position=lambda: at, angleDelta=lambda: QPoint(0, 120)))
    _select(window, "zm4")
    assert chart.view is None


def test_the_pointer_reads_the_zone(window) -> None:
    window.curves_action.trigger()
    _select(window, "zm6")
    QApplication.processEvents()  # the graph has its size then
    chart = window.distances.chart
    for impedance, number in ((0.4j, 1), (1.5j, 2), (-1j, 3), (3j, 4), (3 + 0j, None)):
        chart.pointer = chart.place(impedance)
        value, (zone,) = chart.reading()
        assert value == pytest.approx(impedance)
        assert (zone.number if zone else None) == number
        assert not chart.grab().isNull()
    chart.pointer = QPointF(2, 2)
    assert chart.reading() is None


def test_hidden_zones_and_other_diagrams(window) -> None:
    window.curves_action.trigger()
    _select(window, "zm6")
    panel = window.distances
    assert [box.isHidden() for box in panel.zones] == [False] * 4 + [True]
    panel.zones[2].click()
    assert [zone.number for _, zone in panel.chart.zones()] == [1, 2, 4]
    assert window.open_file(CASES / "relay_parameter_groups_distance.sld")
    assert all(box.isChecked() for box in panel.zones)
    assert panel.relays.findText("zm6") < 0
    window.tabs.setCurrentIndex(0)
    assert panel.relays.currentText() == "zm6" and not panel.zones[2].isChecked()
    assert window.curve_tabs.currentWidget() is panel


def test_a_change_of_a_setting_moves_the_zone(window) -> None:
    window.curves_action.trigger()
    _select(window, "zm6")
    chart = window.distances.chart
    names = [window.properties.item(row, 0).text() for row in range(window.properties.rowCount())]
    window.properties.item(names.index("Z1"), 1).setText("1.5")
    assert chart.zones()[0][1].reach == 1.5
    window.changes.undo()
    assert chart.zones()[0][1].reach == 1


def test_far_impedances_and_marks_of_the_file(application, demo) -> None:
    diagram = read_sld(demo)
    zm6 = next(c for c in sld_distance_characteristics(diagram) if c.relay == "zm6")
    chart = DistanceChart()
    chart.resize(500, 500)
    measurement = SimpleNamespace(impedances=(3 + 1j, 500 + 80j, 1e6 + 0j), zone=None, time_s=None)
    chart.show_relays([Placed(zm6, measurement)], heading="zm6 (21)")
    assert [measured.name for measured in chart.impedances()] == ["Zab", "Zbc"]
    assert _near(chart, 3 + 1j) and not _near(chart, 500 + 80j)  # which has an arrow
    assert not chart.grab().isNull()
    assert zm6.load_zones[0].name == "xxx"


def test_it_is_copied_and_exported(window, tmp_path, monkeypatch) -> None:
    window.curves_action.trigger()
    _select(window, "zm6")
    window.run_fault("3ph")
    panel, asked = window.distances, []
    panel.copy_button.click()
    image = QGuiApplication.clipboard().image()
    assert image.width() == 1800 and image.height() > 1800
    for name in ("graph.png", "graph.svg", "graph.pdf"):
        path = tmp_path / name

        def ask(parent, title, proposed, kinds, path=path):
            asked.append(proposed)
            return str(path), ""

        monkeypatch.setattr(QFileDialog, "getSaveFileName", ask)
        panel.export_button.click()
        assert path.stat().st_size > 1000
    assert Path(asked[0]).name == "distDemo-R-X.png"
    assert not QImage(str(tmp_path / "graph.png")).isNull()


def test_without_relays_and_without_zones(application, demo) -> None:
    window = MainWindow()
    window.curves_action.trigger()
    panel = window.distances
    assert panel.chart.message == "The diagram has no distance relay in use."
    assert not panel.copy_button.isEnabled() and not panel.has_relays()
    diagram = read_sld(demo)
    components = tuple(
        replace(c, parameters=(0.0,) * len(c.parameters)) if c.label == "zm6" else c
        for c in diagram.components
    )
    panel.show_diagram(replace(diagram, components=components))
    panel.show_places([next(i for i, c in enumerate(components) if c.label == "zm6")])
    assert panel.chart.message == "No zone is set in zm6."
    assert not panel.export_button.isEnabled() and not panel.chart.grab().isNull()
    window.close()


def test_only_distance_relays_open_their_tab(application) -> None:
    window = MainWindow()
    window.show()
    assert window.open_file(CASES / "relay_parameter_groups_distance.sld")
    window.curves_action.trigger()
    assert window.curve_tabs.currentWidget() is window.distances
    # the breakers choose another group than that of the properties
    _select(window, "polygonal")
    assert window.distances.chart.heading == "polygonal (21) · settings group 1"
    window.changes.setClean()
    window.close()


def test_the_panels_are_side_by_side(window) -> None:
    window.splitDockWidget(  # as on a screen that is not low, which the one of the tests can be
        window.curves_dock, window.phasors_dock, Qt.Orientation.Vertical
    )
    window.curves_action.trigger()
    curves, side = window.curves_dock.geometry(), window.side_dock.geometry()
    assert curves.right() < side.left() and abs(curves.height() - side.height()) < 3
    window.phasors_action.trigger()
    QGuiApplication.processEvents()
    assert window.phasors_dock.geometry().top() > window.curves_dock.geometry().bottom()


def test_several_relays_are_at_the_impedances_between_them(window) -> None:
    window.curves_action.trigger()
    _select(window, "zm6")
    scene, panel = window.view.scene(), window.distances
    chart = panel.chart
    for label in ("pd2", "zm5"):  # with Ctrl
        next(i for i in scene.items_by_index if i.component.label == label).setSelected(True)
    names = [one.characteristic.relay for one in chart.relays]
    assert names == ["zm6", "zm5", "pd2"]  # the first one that was there stays
    zm6, zm5, pd2 = chart.relays
    assert zm6.offset == 0 and (zm5.offset, zm5.factor) == (pytest.approx(1 + 1j), -1)
    assert (pd2.offset, pd2.factor) == (pytest.approx(-2 - 5j), 1)
    assert [step.label for step in chart.steps] == ["Z1", "TL5", "TL4"]
    assert len({one.color for one in chart.relays}) == 3 and chart.heading == "(21)"
    assert panel.note.isHidden()
    window.run_fault("3ph")
    assert panel.table.rowCount() == 9 and panel.table.item(3, 0).text() == "zm5 Zab"
    places = [measured.at for measured in chart.impedances()]  # all see the fault at one place
    assert max(abs(place - places[0]) for place in places) < 0.15
    chart.pointer = chart.place(places[0])
    assert [zone.number if zone else None for zone in chart.reading()[1]] == [4, 1, None]
    assert not chart.grab().isNull() and not chart.image().isNull()
    _select(window, "zm6")
    assert len(chart.relays) == 1 and not chart.steps


def test_the_menu_adds_relays(window) -> None:
    window.curves_action.trigger()
    _select(window, "zm1")
    panel, chart = window.distances, window.distances.chart
    menu = {action.data(): action for action in panel.others_menu.actions()}
    assert "zm1" not in menu and len(menu) == 6
    menu["zm4"].trigger()
    assert [one.characteristic.relay for one in chart.relays] == ["zm1", "zm4"]
    window.run_fault("3ph")  # they stay
    assert len(chart.relays) == 2
    # another diagram has its own ones
    assert window.open_file(CASES / "distance_open_breakers.sld")
    assert len(chart.relays) == 1
    window.tabs.setCurrentIndex(0)
    assert [one.characteristic.relay for one in chart.relays] == ["zm1", "zm4"]
    for label in ("zm3", "zm5", "zm6", "zm7", "pd2"):
        next(a for a in panel.others_menu.actions() if a.data() == label).trigger()
    assert len(chart.relays) == 5 and "first 5" in panel.note.text()


def test_a_relay_that_nothing_leads_to(window) -> None:
    assert window.open_file(CASES / "distance_open_breakers.sld")
    window.curves_action.trigger()
    _select(window, "ZB2")
    panel = window.distances
    next(a for a in panel.others_menu.actions() if a.data() == "ZB1").trigger()
    assert panel.note.isVisible()
    assert panel.note.text() == "No line or transformer leads from ZB2 to ZB1."
    assert len(panel.chart.relays) == 1 and not panel.chart.relays[0].color
