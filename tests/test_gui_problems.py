"""What is not connected, and the components that a message is about."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QUrl  # noqa: E402

from elplek.gui import draw  # noqa: E402
from elplek.gui.problems import explain, loose_ends, named, no_source, unsupplied  # noqa: E402
from elplek.gui.study import Study, run_study  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import SldDiagram, read_sld  # noqa: E402

FILES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"


def _place(diagram: SldDiagram, label: str) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.label == label)


def _labels(diagram: SldDiagram, places) -> list[str]:
    return [diagram.components[i].label for i in places if diagram.components[i].label]


@pytest.fixture
def diagram() -> SldDiagram:
    return read_sld(FILES / "lf_load_scaling.sld")


def _apart(diagram: SldDiagram) -> SldDiagram:
    """T1 put elsewhere without its wires, and with it what it feeds without a source."""
    return draw.move(diagram, [_place(diagram, "T1")], 160, 0)


def test_loose_ends_are_found(diagram) -> None:
    ends = loose_ends(diagram.components)
    assert (528, 240) not in ends
    apart = set(loose_ends(_apart(diagram).components)) - set(ends)
    assert {(528, 240), (528, 272)} <= apart
    drawn = draw.add_line(draw.new_diagram(), "bus", [(96, 160), (320, 160)])
    drawn = draw.add_line(drawn, "wire", [(160, 160), (160, 240)])
    assert loose_ends(drawn.components) == [(160, 240)]
    drawn = draw.add_line(drawn, "wire", [(112, 224), (208, 224)])  # goes on behind it
    assert (160, 240) not in loose_ends(drawn.components)


def test_what_has_no_source_is_found(diagram) -> None:
    assert not unsupplied(diagram)
    apart = _apart(diagram)
    assert _labels(apart, unsupplied(apart)) == ["T1", "CT1", "Ld2"]
    text = no_source(apart, unsupplied(apart))
    assert text == "No feeder or generator is connected to T1, CT1 and Ld2"
    assert [name.place for name in named(apart, text)] == [
        _place(apart, label) for label in ("T1", "CT1", "Ld2")
    ]


def test_an_open_breaker_is_not_a_mistake() -> None:
    diagram = read_sld(FILES / "dynamic_unsupplied_loads.sld")
    assert "L2" in _labels(diagram, unsupplied(diagram))
    assert not unsupplied(diagram, breakers=False)


@pytest.mark.parametrize("name", ["earth_fault_z2", "lf_yd_earthed_fault",
                                  "iec_four_coupled_lines", "z012_synchronous_motor"])  # fmt: skip
def test_neutrals_and_coupled_lines_belong_to_the_network(name) -> None:
    assert not unsupplied(read_sld(FILES / f"{name}.sld"))


def test_a_study_tells_what_it_leaves_out(diagram) -> None:
    assert not run_study(diagram, Study("load-flow")).messages
    components = list(diagram.components)
    place = _place(diagram, "CT1")
    components[place] = replace(components[place], in_use=False)
    try:
        messages = run_study(
            replace(diagram, components=tuple(components)), Study("load-flow")
        ).messages
    except ValueError as error:
        messages = explain(replace(diagram, components=tuple(components)), str(error)).lines
    assert "No feeder or generator is connected to Ld2" in messages


def test_errors_are_explained(diagram) -> None:
    problem = explain(diagram, "transformer T1: the voltage V1 must be above 0")
    assert problem.places == (_place(diagram, "T1"),)
    assert not explain(diagram, "the load flow needs a feeder").places
    apart = _apart(diagram)
    problem = explain(apart, "Singular matrix")
    assert _labels(apart, problem.places) == ["T1", "CT1", "Ld2"]
    assert problem.lines[0] == "The equations of the network have no solution"
    assert "orange rings" in problem.lines[-1]
    fault = explain(apart, "Unknown fault bus id: 12")
    assert fault.lines[0].startswith("The fault is at a part")
    names = named(apart, "generator P: the voltage of Ld1 is wrong")
    assert not names  # what follows a colon has the names of parameters


@pytest.fixture
def window():
    make_application([])
    window = MainWindow()
    window.resize(1200, 800)
    window.show()
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


def test_the_window_shows_where_the_problem_is(window) -> None:
    window.open_file(FILES / "lf_load_scaling.sld")
    before = window.view._loose
    window.run_load_flow()
    assert window.result is not None and not window.view._marked
    window.view.select([_place(window.diagram, "T1")])
    window._move(160, 0, True)
    place = _place(window.diagram, "T1")
    assert window.result is not None and place in window.view._marked  # the rest has results
    assert window.view._loose != before
    assert "T1, CT1 and Ld2" in window.messages.toPlainText()
    assert "T1, CT1 and Ld2" in window.statusBar().currentMessage()
    window.view.select([])
    window.messages.anchorClicked.emit(QUrl(str(place)))
    assert window.view.selected_places() == [place]
    text = window.messages.toPlainText()
    window.set_theme("dark")
    window.set_theme("light")
    assert window.messages.toPlainText() == text
    window.view.grab()  # the marks are drawn
    window.changes.undo()
    assert window.result is not None and not window.view._marked
    window._show_error("generator T1 has no positive power P", window.study)
    assert window.view._marked == (place,)
    assert window.statusBar().currentMessage().startswith("Not calculated: generator T1")
    window.clear_results()
    assert not window.view._marked
    window.loose_action.trigger()
    assert not window.view.loose_shown
    other = MainWindow()
    assert not other.view.loose_shown  # it is remembered
    other.close()
