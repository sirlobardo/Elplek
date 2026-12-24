"""The graph of the relay curves in the window."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402
from PySide6.QtWidgets import QFileDialog, QMessageBox  # noqa: E402

from elplek.gui.curves import COLORS, CurvePanel, _inside  # noqa: E402
from elplek.gui.curves_page import curves_page  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import read_sld  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
DRAWN = CASES / "drawn_new_components.sld"


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.resize(1500, 900)
    window.show()
    assert window.open_file(DRAWN)
    yield window
    window.changes.setClean()
    window.close()


def _select(window, *labels: str) -> None:
    scene = window.view.scene()
    scene.clearSelection()
    for label in labels:  # one after another, as with Ctrl
        for item in scene.items_by_index:
            if item.component.label == label:
                item.setSelected(True)


def _check(panel: CurvePanel, name: str, checked: bool) -> None:
    items = [panel.list.item(row) for row in range(panel.list.count())]
    item = next(item for item in items if item.text() == name)
    item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)


def test_the_curves_are_those_of_the_selection(window) -> None:
    assert window.curves_dock.isHidden()
    _select(window, "q1")
    window.curves_action.trigger()
    assert window.curves.shown() == ("q1 P",)
    _select(window, "CT4", "rc1")  # a transformer stands for its relays
    assert window.curves.shown() == ("rc1 P1", "ud1 P1")
    _select(window, "Z1")  # which has no relay
    assert window.curves.shown() == ("rc1 P1", "ud1 P1")
    names = [window.curves.list.item(row).text() for row in range(window.curves.list.count())]
    assert names == ["q1 P", "em1 P", "rc1 P1", "ud1 P1"]


def test_checked_curves_keep_their_colors(window) -> None:
    window.curves_action.trigger()
    panel = window.curves
    _check(panel, "em1 P", True)
    _check(panel, "ud1 P1", True)
    assert [c.color for c in panel.chart.curves] == list(COLORS[:2])
    _check(panel, "em1 P", False)
    assert [c.color for c in panel.chart.curves] == [COLORS[1]]
    panel.all_button.click()
    assert len({c.color for c in panel.chart.curves}) == 4
    assert next(c.color for c in panel.chart.curves if c.name == "ud1 P1") == COLORS[1]
    panel.none_button.click()
    assert panel.shown() == () and panel.chart.message == panel.HINT


def test_a_fault_marks_where_the_relays_act(window) -> None:
    window.curves_action.trigger()
    window.curves.all_button.click()
    assert all(shown.trace is None for shown in window.curves.chart.curves)
    window.run_fault("3ph")
    acting = {shown.name: shown for shown in window.curves.chart.curves}
    times = {"q1 P": 0.93, "em1 P": 0.2, "rc1 P1": 0.02, "ud1 P1": 0.58}
    for name, time in times.items():
        trace = acting[name].trace
        assert round(trace.time, 2) == time
        assert trace.current == pytest.approx(883.8, abs=0.1)
        assert acting[name].curve.time(trace.current) == pytest.approx(trace.time, rel=0.01)
    window.run_load_flow()
    assert all(shown.trace is None for shown in window.curves.chart.curves)
    window.run_fault("3ph")
    window.clear_results()
    assert all(shown.trace is None for shown in window.curves.chart.curves)


def test_a_change_and_undo_move_the_curve(window) -> None:
    _select(window, "q1")
    window.curves_action.trigger()
    (before,) = window.curves.chart.curves
    row = window.properties.findItems("Set current", Qt.MatchFlag.MatchExactly)[0].row()
    window.properties.item(row, 1).setText("400")
    (after,) = window.curves.chart.curves
    assert after.curve.points[0][0] == pytest.approx(2 * before.curve.points[0][0])
    window.changes.undo()
    assert window.curves.chart.curves == (before,)


def test_the_pointer_reads_the_times(window, application) -> None:
    window.curves_action.trigger()
    window.curves.all_button.click()
    application.processEvents()
    chart = window.curves.chart
    chart.pointer = QPointF(chart.place(3000, 1).x(), chart.area().center().y())
    current, times = chart.readings()
    assert current == pytest.approx(3000)
    assert [shown.name for shown, _ in times] == ["rc1 P1", "q1 P", "ud1 P1", "em1 P"]
    for shown, time in times:
        assert time == shown.curve.time(current)
    assert not chart.grab().isNull()
    chart.pointer = QPointF(1, 1)  # beside the axes
    assert chart.readings() is None


def test_small_currents_do_not_stretch_the_axis(window) -> None:
    assert window.open_file(CASES / "relay_coordination.sld")
    window.curves_action.trigger()
    window.run_fault("3ph")
    window.curves.all_button.click()
    assert window.curves.chart.currents == (2, 5)


def test_relays_at_different_voltages_are_referred_to_one(window, application) -> None:
    window.curves_action.trigger()
    panel = window.curves
    assert panel.voltages.isHidden()  # all at 10 kV
    assert window.open_file(CASES / "relay_coordination.sld")
    window.run_fault("3ph")
    _select(window, "ud1")
    assert not panel.voltages.isHidden()
    assert panel.voltages.currentText() == "5.5 kV"
    (own,) = panel.chart.curves
    assert panel.chart.at_voltage == " at 5.5 kV"
    _select(window, "ud1", "q3")  # the voltage stays with a relay that is still shown
    assert panel.voltages.currentText() == "5.5 kV"
    _select(window, "q3")
    assert panel.voltages.currentText() == "65 kV"

    panel.voltages.setCurrentText("65 kV")
    panel.voltages.activated.emit(panel.voltages.currentIndex())
    _select(window, "ud1")  # a voltage that was chosen stays
    assert panel.voltages.currentText() == "65 kV"
    (referred,) = panel.chart.curves
    share = 5.5 / 65
    assert referred.curve.points[0][0] == pytest.approx(share * own.curve.points[0][0])
    assert referred.trace.points[0][0] == pytest.approx(share * own.trace.points[0][0])

    panel.all_button.click()
    q3 = next(shown for shown in panel.chart.curves if shown.name == "q3 P")
    assert q3.curve.time(q3.trace.current) == pytest.approx(q3.trace.time, rel=0.01)
    panel.voltages.setCurrentIndex(panel.voltages.count() - 1)
    panel.voltages.activated.emit(panel.voltages.currentIndex())
    assert panel.chart.at_voltage == ", each at its own voltage"
    assert next(s for s in panel.chart.curves if s.name == "ud1 P1").curve == own.curve
    application.processEvents()
    panel.chart.pointer = panel.chart.area().center()
    assert not panel.chart.grab().isNull()

    assert window.open_file(DRAWN)
    assert panel.voltages.isHidden() and panel.chart.at_voltage == ""


def test_the_graph_is_copied_as_an_image(window) -> None:
    window.curves_action.trigger()
    assert not window.curves.copy_button.isEnabled()
    assert not window.curves.export_button.isEnabled()
    window.curves.all_button.click()
    window.curves.chart.pointer = QPointF(200, 200)  # which is not in the image
    window.curves.copy_button.click()
    image = QGuiApplication.clipboard().image()
    assert image.width() > 1900 and image.height() == 3 * 560
    colors = {
        image.pixelColor(x, y).name().upper()
        for x in range(image.width() - 420, image.width()) for y in range(0, 300, 3)
    }  # fmt: skip
    assert set(COLORS[:4]) <= colors  # the legend


def test_the_graph_is_exported(window, tmp_path, monkeypatch) -> None:
    window.curves_action.trigger()
    window.run_fault("3ph")
    window.curves.all_button.click()
    asked = []

    def save_as(name: str) -> Path:
        path = tmp_path / name

        def ask(parent, title, proposed, kinds):
            asked.append(proposed)
            return str(path), ""

        monkeypatch.setattr(QFileDialog, "getSaveFileName", ask)
        window.curves.export_button.click()
        return path

    assert not QImage(str(save_as("graph.png"))).isNull()
    assert Path(asked[0]).name == "drawn_new_components-curves.png"
    drawing = save_as("graph.svg").read_text(encoding="utf-8")
    assert "<svg" in drawing and "ud1 P1" in drawing and "Primary current (A)" in drawing
    assert save_as("graph.pdf").read_bytes().startswith(b"%PDF")

    page = save_as("graph.html").read_text(encoding="utf-8")
    assert "<title>graph</title>" in page and "http" not in page.replace(
        "http://www.w3.org/2000/svg", ""
    )
    data = json.loads(page.split('type="application/json">')[1].split("</script>")[0])
    curves = window.curves.chart.curves
    assert [entry["name"] for entry in data["curves"]] == [shown.name for shown in curves]
    for entry, shown in zip(data["curves"], curves):
        assert entry["points"] == [list(point) for point in shown.curve.points]
        assert entry["acts"] == (
            [shown.trace.current, shown.trace.time] if shown.trace.time is not None else None
        )
    assert any(entry["acts"] for entry in data["curves"])

    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *texts: warnings.append(texts[-1]))
    diagram = tmp_path / "diagram.sld"
    diagram.write_text("kept")
    save_as("diagram.sld")
    assert diagram.read_text() == "kept" and "not as .sld" in warnings[0]
    save_as("no folder/graph.png")
    assert len(warnings) == 2


def test_a_label_cannot_end_the_data_of_the_page() -> None:
    page = curves_page("a <b>", {"name": "</script>@TITLE@"})
    assert page.count("</script>") == 2 and "<title>a &lt;b&gt;</title>" in page
    assert "\\u003c/script>@TITLE@" in page


def test_a_line_is_cut_at_the_edges() -> None:
    area = QRectF(0, 0, 10, 10)

    def cut(*points):
        parts = _inside([QPointF(*point) for point in points], area)
        return [[(p.x(), p.y()) for p in part] for part in parts]

    assert cut((1, 1), (5, 5), (9, 1)) == [[(1, 1), (5, 5), (9, 1)]]
    assert cut((-5, 5), (15, 5)) == [[(0, 5), (10, 5)]]
    assert cut((5, 5), (5, 20), (8, 20), (8, 5)) == [[(5, 5), (5, 10)], [(8, 10), (8, 5)]]
    assert cut((-5, 1), (-5, 9)) == []


def test_the_reasons_for_an_empty_graph(window) -> None:
    window.curves_action.trigger()
    assert window.open_file(CASES / "relay_coordination.sld")
    _select(window, "d1")  # its current is 0
    assert window.curves.chart.message == "No curve is set in d1."
    assert window.open_file(CASES / "relay_parameter_groups_distance.sld")
    _select(window, "Mho")  # a distance relay has no such curve
    assert "at a current transformer" in window.curves.chart.message
    window.new_diagram()
    assert window.curves.shown() == ()
    window.open_file(CASES / "iec_open_line.sld")
    assert not window.curves.chart.grab().isNull()


@pytest.mark.parametrize(
    "name", ["relay_coordination", "relay_equations", "relay_parameter_groups_recloser",
             "relays_at_sum_transformers", "relays_directional_pgq_em_ud", "relays_last_cases"]
)  # fmt: skip
def test_all_curves_of_the_references_are_drawn(application, name: str) -> None:
    panel = CurvePanel()
    panel.resize(600, 500)
    panel.show_diagram(read_sld(CASES / f"{name}.sld"))
    panel.all_button.click()
    assert panel.shown()
    first, last = panel.chart.currents
    assert 2 <= last - first <= 6
    panel.chart.pointer = panel.chart.area().center()
    assert not panel.grab().isNull()
