"""The graphs that are saved in the diagram, in the time-current and in the R-X graph."""

from __future__ import annotations

import os
from pathlib import Path
from zipfile import ZipFile

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek.gui import saved_graphs as module  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld_saved_graphs import saved_graphs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.show()
    window.curves_dock.show()
    yield window
    for document in window.open:
        document.changes.setClean()
    window.close()


@pytest.fixture
def name(monkeypatch):
    """What is written in the dialog, and whether it would replace a graph."""
    asked = []

    def answer(text: str):
        def run(dialog):
            dialog.name.setText(text)
            asked.append(dialog.button.text())
            return True

        monkeypatch.setattr(module.SaveGraphDialog, "exec", run)
        return asked

    return answer


def _click(button, text: str) -> None:
    actions = button.fill().actions()
    more = [a for action in actions if action.menu() for a in action.menu().actions()]
    next(a for a in (*actions, *more) if a.text() == text).trigger()


def test_the_coordination_graph(window, name) -> None:
    window.open_file(ROOT / "python-port/reference-cases/sld/relays_last_cases.sld")
    panel = window.curves
    button = panel.saved_button
    save = button.fill().actions()[-1]
    assert not save.isEnabled()  # nothing is shown
    names = [panel.list.item(row).text() for row in range(panel.list.count())]
    panel._set_visible(names[:2])
    shown, relays = panel.shown(), panel.shown_relays()
    assert relays
    name("two of them")
    _click(button, "Save this graph...")
    (graph,) = saved_graphs(window.diagram)
    assert (graph.title, graph.relays) == ("two of them", relays)
    assert {*panel.shown()} == {*shown}
    panel._set_visible(names[-1:])
    _click(button, "two of them")
    assert {*shown} <= {*panel.shown()} and panel.shown_relays() == relays

    panel._set_visible(names[-1:])
    asked = name("Two of them")
    _click(button, "Save this graph...")
    assert asked == ["Save", "Replace"] and len(saved_graphs(window.diagram)) == 1
    assert saved_graphs(window.diagram)[0].relays == panel.shown_relays() != relays
    window.changes.undo()
    assert saved_graphs(window.diagram) == (graph,)
    button.removed.emit(graph)
    assert saved_graphs(window.diagram) == () and len(button.fill().actions()) == 1


def test_the_graphs_of_distance_relays(window, name, tmp_path) -> None:
    path = tmp_path / "demo.sld"
    with ZipFile(ROOT / "elplek_0995.zip") as archive:
        path.write_bytes(archive.read("ELPLEK/distDemo.sld"))
    window.open_file(path)
    panel = window.distances
    _click(panel.saved_button, "pd2 + zm6")
    assert [one.characteristic.relay for one in panel.chart.relays] == ["pd2", "zm6"]
    name("the other way")
    panel.show_only([one.characteristic.place for one in reversed(panel.chart.relays)])
    _click(panel.saved_button, "Save this graph...")
    new = saved_graphs(window.diagram)[2]
    assert (new.kind, new.title) == ("mho", "the other way")  # zm6 is the first one
    # now under the name of a graph that begins with a polygonal relay
    name("pd2 + zm6")
    _click(panel.saved_button, "Save this graph...")
    graphs = saved_graphs(window.diagram)
    assert [graph.kind for graph in graphs] == ["mho"] * 4
    assert graphs[-1].relays == new.relays
