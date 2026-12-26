"""Fuses, and the curves of equipment beside those of the relays, in the window."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek.fuse_curves import fuse_curve  # noqa: E402
from elplek.gui import settings  # noqa: E402
from elplek.gui.curves import COLORS  # noqa: E402
from elplek.gui.edit import change_parameter  # noqa: E402
from elplek.gui.fuses import FuseDialog  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import parse_sld, read_sld  # noqa: E402
from elplek.sld_relay_characteristics import sld_relay_characteristics  # noqa: E402
from elplek.sld_write import format_sld  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
MOTORS = CASES / "relay_coordination.sld"  # ud1 is the relay of Asm1


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.show()
    yield window
    for document in window.open:
        document.changes.setClean()
    window.close()


def _place(diagram, label: str) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.label == label)


def _select(window, *labels: str) -> None:
    scene = window.view.scene()
    scene.clearSelection()
    for item in scene.items_by_index:
        if item.component.label in labels:
            item.setSelected(True)


def test_a_motor_beside_its_relay(window) -> None:
    assert window.open_file(MOTORS)
    window.curves_action.trigger()
    _select(window, "ud1", "Asm1")
    relay, motor = window.curves.chart.curves
    assert (relay.name, motor.name) == ("ud1 P1", "Asm1")
    assert relay.color != motor.color and relay.pen().style() != motor.pen().style()
    window.fault_actions[0].trigger()  # only relays have a current that they measure
    assert window.curves.chart.curves[1].trace is None
    _select(window, "Asm2")
    assert window.curves.shown() == ("Asm2",)


def test_a_transformer_with_its_second_line(window) -> None:
    assert window.open_file(CASES / "relays_at_sum_transformers.sld")
    window.curves_action.trigger()
    _select(window, "T33")
    (shown,) = window.curves.chart.curves
    assert shown.color == COLORS[0] and len(shown.frequent()) == 3
    assert '"frequent": [[' in window.curves.chart.page("")
    item = next(
        window.curves.list.item(row) for row in range(window.curves.list.count())
        if window.curves.list.item(row).text() == "T33"
    )  # fmt: skip
    assert item.toolTip().startswith("withstand curve of T33")


def test_curves_that_elplek_shows_are_there_at_once(window, tmp_path) -> None:
    diagram = read_sld(MOTORS)
    diagram = change_parameter(diagram, _place(diagram, "Asm3"), "Cdisp", "1")
    path = tmp_path / "chosen.sld"
    path.write_text(format_sld(diagram), encoding="latin-1", newline="")
    assert window.open_file(path)
    window.curves_action.trigger()
    assert window.curves.shown() == ("Asm3",)


def test_own_points_of_a_transformer() -> None:
    diagram = read_sld(CASES / "distance_open_breakers.sld")
    place = _place(diagram, "T3")
    keys = [row.keys[0] for row in settings.table(diagram, place).rows]
    assert "own 0" not in keys
    diagram = settings.changed(diagram, place, "std_user_1", "1")
    keys = [row.keys[0] for row in settings.table(diagram, place).rows]
    assert "own 0" in keys and settings.value(diagram, place, "own 0") == ""
    diagram = settings.changed(diagram, place, "own 0", "2 100 10 1.5")
    diagram = parse_sld(format_sld(diagram))
    assert settings.value(diagram, place, "own 0") == "2 100 10 1.5"
    for text, message in (("1 2 3", "pairs"), ("1 0", "positive")):
        with pytest.raises(ValueError, match=message):
            settings.changed(diagram, place, "own 0", text)


@pytest.mark.parametrize("number", [1007, 2003, 3005, 4010])
def test_a_relay_is_a_fuse(number) -> None:
    diagram = read_sld(MOTORS)
    place = _place(diagram, "ud1")
    fuse = fuse_curve(number)
    diagram = parse_sld(format_sld(settings.with_fuse(diagram, place, 0, fuse.points, number)))
    curves = sld_relay_characteristics(diagram)
    curve = next(c for c in curves if c.relays == ("ud1",) and c.quantity == "P")
    # in primary amperes, whatever the ratio of the current transformer is; Elplek adds a time
    # to a user's curve that ends below 0.011 s
    added = max(0.011 - fuse.points[-1][1], 0)
    for current, time in fuse.points[5:-5:9]:
        near = [t for i, t in fuse.points if abs(i / current - 1) < 0.003]
        assert min(near) * 0.99 < curve.time(current) - added < max(near) * 1.01
    assert settings.value(diagram, place, "fuse 0") == settings.fuse_name(fuse)
    assert settings.value(diagram, place, "fuse 1") == ""


def test_points_by_hand_are_no_fuse() -> None:
    diagram = read_sld(MOTORS)
    place = _place(diagram, "ud1")
    diagram = settings.with_fuse(diagram, place, 0, fuse_curve(3005).points, 3005)
    diagram = settings.changed(diagram, place, "points 0", "1 10 2 5")
    assert float(diagram.components[place]["p1"]) == 1
    assert all(row.name != "Fuse" for row in settings.table(diagram, place).rows)


def test_the_window_for_fuses(window, tmp_path) -> None:
    assert window.open_file(MOTORS)
    _select(window, "Asm1")
    assert window.fuse_button.isHidden()
    _select(window, "ud1")
    assert not window.fuse_button.isHidden()
    dialog = FuseDialog("ud1", window)
    dialog.group.setCurrentIndex(2)
    dialog.rating.setCurrentText("25 A")
    dialog.limit.setCurrentText("Total clearing")
    name, points, number = dialog.chosen()
    assert name == "K 25 A, total clearing" and fuse_curve(number).points == points
    dialog.rating.setCurrentText("40 A")
    assert dialog.chosen()[0] == "K 40 A, total clearing"  # the time stays
    before = window.diagram
    dialog.module.setCurrentText("P2")
    window._use_fuse(window.selected, dialog)
    assert settings.value(window.diagram, window.selected, "fuse 1") == "K 40 A, total clearing"
    window.changes.undo()  # one change
    assert window.diagram == before

    path = tmp_path / "bad.csv"
    path.write_text("nothing")
    dialog.read(path)
    assert not dialog.problem.isHidden() and dialog.chosen()[0].startswith("K 40")
    path = tmp_path / "maker.csv"
    path.write_text("A5;;A7\nCurrent;Time;Current;Time\n80,5;0,1;90;0,2\n10;5;12;6\n")
    dialog.read(path)
    assert dialog.problem.isHidden() and dialog.group.currentText() == "maker.csv"
    assert dialog.chosen() == ("A5", ((10, 5), (80.5, 0.1)), None)
    window._use_fuse(window.selected, dialog)
    assert settings.value(window.diagram, window.selected, "points 1") == "10 5 80.5 0.1"
