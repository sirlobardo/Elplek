"""The points and lines that the user adds to the R-X diagram of a distance relay."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QPointF  # noqa: E402

from elplek.gui.distance_chart import MarkerDialog  # noqa: E402
from elplek.gui.settings import with_group  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import parse_sld, read_sld  # noqa: E402
from elplek.sld_distance_markers import (  # noqa: E402
    DistanceLine,
    DistancePoint,
    distance_markers,
    with_distance_markers,
)
from elplek.sld_write import format_sld  # noqa: E402

CASE = (Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
        / "relay_parameter_groups_distance.sld")  # fmt: skip
# as Elplek has written them in files of its own
OF_ELPLEK = (
    "mrk1\\ R = 2 Ohm\\ X = 3 Ohm\\   ( 1 )\\both\\point\\-12\\3\\"
    "xxx\\ R = 3 Ohm\\ X = 5 Ohm\\   ( 4 )\\both\\point\\-11\\3\\"
    "marker 1\\ Z = -5 Ohm\\ \xd8 = 30 deg\\   ( 1 )\\both\\point\\-21\\3\\"
)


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


def _relay(points: str = "", lines: str = ""):
    relay = read_sld(CASE).find("Mho")
    descriptions = [""] * 12
    descriptions[7], descriptions[2] = points, lines
    return replace(relay, descriptions=tuple(descriptions))


def test_the_text_of_elplek_is_read_and_written() -> None:
    relay = _relay(OF_ELPLEK)
    markers = distance_markers(relay)
    assert [marker.name for marker in markers] == ["mrk1", "xxx", "marker 1"]
    assert markers[0].impedance == 2 + 3j and markers[1].symbol == 4
    assert markers[2].polar and markers[2].values == (-5, 30)
    assert with_distance_markers(relay, markers) == relay


def test_the_texts_of_older_files() -> None:
    old = "point\\ R = 1 Ohm\\ X = 4 Ohm\\   ( 10 )\\b\\ R = 1,5 Ohm\\ X = -4 Ohm\\   ( 2 )\\"
    first, second = distance_markers(_relay(old))
    assert first.name == "point" and first.impedance == 1 + 4j and first.function == "both"
    assert second.values == (1.5, -4)
    (newer,) = distance_markers(_relay("m\\ R = 1 Ohm\\ X = 4 Ohm\\   ( 10 )\\point\\-21\\-18\\"))
    assert newer.name_at == ("-21", "-18")
    for middle, ends in (("", (-100, 100)), ("both\\", (-100, 100)),
                         ("21N\\Xstart = -1\\Xend = 2\\", (-1, 2))):  # fmt: skip
        text = f"lineA\\ R = -1,5 Ohm\\ \\   ( 5 )\\{middle}line\\4\\334\\"
        (line,) = distance_markers(_relay(lines=text))
        assert (line.vertical, line.at, line.color, line.width) == (True, -1.5, 5, 2)
        assert (line.start, line.end) == ends


def test_lines_are_kept_in_a_file() -> None:
    diagram = read_sld(CASE)
    place = diagram.components.index(diagram.find("polygonal"))
    markers = (
        DistancePoint("p", (1.25, -3), symbol=15, function="21"),
        DistanceLine("reach", False, 7.5, -2, 9, 16, 5, "21N"),
        DistanceLine("", True, 0.5, color=2, width=1),
    )
    components = list(diagram.components)
    components[place] = with_distance_markers(components[place], markers)
    back = parse_sld(format_sld(replace(diagram, components=tuple(components))))
    found = distance_markers(back.components[place])
    assert [replace(m, name_at=markers[0].name_at) for m in found] == [
        replace(m, name_at=markers[0].name_at) for m in markers
    ]
    with pytest.raises(ValueError, match="name"):
        with_distance_markers(back.components[place], [DistancePoint("a;b", (1, 1))])


def test_the_dialog_keeps_both_forms_together(application) -> None:
    dialog = MarkerDialog(DistancePoint("", (3, 4)), True)
    assert dialog.size.text() == "5"
    dialog.size.setText("10")
    dialog.angle.setText("90")
    dialog.angle.textEdited.emit("90")
    assert float(dialog.x.text()) == 10 and abs(float(dialog.r.text())) < 1e-9
    marker = dialog.marker()
    assert marker.polar and marker.values == (10, 90)
    dialog.x.setText("?")
    dialog.x.textEdited.emit("?")
    dialog._check()
    assert dialog.problem.isVisibleTo(dialog) and not dialog.result()


def test_the_window_adds_changes_and_removes_one(window, monkeypatch) -> None:
    assert window.open_file(CASE)
    window.curves_action.trigger()
    diagram, panel = window.diagram, window.distances
    place = diagram.components.index(diagram.find("Mho"))
    window.view.select([place])
    chart = panel.chart
    monkeypatch.setattr(MarkerDialog, "exec", lambda self: 1)
    monkeypatch.setattr(MarkerDialog, "removed", False, raising=False)
    at = chart.area().center() + QPointF(37, -21)
    texts = [action.text() for action in panel.menu_at(at).actions()]
    assert [text.split(" here")[0] for text in texts] == [
        "Point", "Vertical line", "Horizontal line"
    ]
    panel.menu_at(at).actions()[0].trigger()
    (marker,) = distance_markers(window.diagram.components[place])
    shown = chart.place(marker.impedance)
    assert (shown - at).manhattanLength() < 3
    assert chart.marker_at(shown) == 0
    assert not chart.for_document().grab().isNull()
    remove = panel.menu_at(shown).actions()[1]
    assert remove.text() == "Remove (no name)"
    remove.trigger()
    assert not distance_markers(window.diagram.components[place])
    window.changes.undo()
    assert distance_markers(window.diagram.components[place]) == (marker,)
    window.changes.undo()
    assert window.diagram == diagram


def test_a_name_that_the_file_cannot_hold_is_refused_at_once(window) -> None:
    window.open_file(CASE)
    before = window.diagram
    window.view.select([next(i for i, c in enumerate(before.components) if c.label == "Mho")])
    window._change_markers(window.selected, (DistancePoint("10 Ω", (1.0, 2.0)),), "add marker")
    assert window.diagram is before and window.changes.isClean()
    assert "cannot hold" in window.statusBar().currentMessage()
    dialog = MarkerDialog(DistancePoint("", (1.0, 2.0)), True)
    dialog.name.setText("10 Ω")
    dialog._check()
    assert not dialog.result() and "cannot hold" in dialog.problem.text()


def test_a_marker_is_with_its_function(window) -> None:
    diagram = read_sld(CASE)
    place = diagram.components.index(diagram.find("Mho"))
    window.open_file(CASE)
    window.curves_action.trigger()
    window.view.select([place])
    window._change_markers(
        place, (DistancePoint("a", (1, 1), function="21N"), DistanceLine("b", True, 1)), "add"
    )
    assert [m.name for _, m in window.distances.chart.markers()] == ["b"]
    window.distances.function.setCurrentIndex(2)
    window.distances._update()
    assert [m.name for _, m in window.distances.chart.markers()] == ["a", "b"]


def test_the_properties_tell_of_another_group(window) -> None:
    assert window.open_file(CASE)
    place = window.diagram.components.index(window.diagram.find("Mho"))
    window.view.select([place])
    assert window.group_note.isVisibleTo(window) and "group 2" in window.group_note.text()
    window.group_note.linkActivated.emit("2")
    assert window.diagram.components[place]["p58"] == 2
    assert not window.group_note.isVisibleTo(window)


def test_only_the_reading_is_drawn_when_the_pointer_moves(window, monkeypatch) -> None:
    window.open_file(CASE)
    window.curves_dock.show()
    place = [c.label for c in window.diagram.components].index("Mho")
    window._change("group", lambda d: with_group(d, place, 2))
    window._show_curves()
    window.distances.show_only([place])
    for panel in (window.distances, window.curves):
        window.curve_tabs.setCurrentWidget(panel)
        if panel is window.curves:
            panel._check_all(True)
        chart, drawn = panel.chart, []
        chart.grab()
        draw = chart.draw
        monkeypatch.setattr(chart, "draw", lambda painter: (drawn.append(1), draw(painter)))
        assert not chart.message or panel is window.curves
        without = chart.grab().toImage()
        middle = chart.area().center().toPoint()
        chart.pointer = QPointF(middle)
        chart.follow_pointer()
        assert chart.grab().toImage() != without and not drawn
        chart.pointer = None
        chart.follow_pointer()
        assert chart.grab().toImage() == without and not drawn
        chart.update()  # as after any change
        chart.grab()
        assert drawn
