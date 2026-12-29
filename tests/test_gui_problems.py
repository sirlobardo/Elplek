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
from elplek.cli import main  # noqa: E402
from elplek.gui.coordination import Coordination  # noqa: E402
from elplek.gui.edit import change_parameter  # noqa: E402
from elplek.gui.problems import (  # noqa: E402
    bridged, drawing_errors, explain, loose_ends, named, no_source, unsupplied,
)  # fmt: skip
from elplek.gui.study import Study, run_study  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import SldDiagram, read_sld  # noqa: E402
from elplek.sld_write import write_sld  # noqa: E402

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


def _network() -> SldDiagram:
    """A 20 kV feeder, a line and a load."""
    drawn = draw.add(draw.new_diagram(), "feeder_d_img", 160, 160)
    drawn = draw.add_line(drawn, "bus", [(144, 160), (480, 160)])
    drawn = draw.add(drawn, "Load_d_img", 192, 160)
    values = ((0, "Vpp", 20000), (2, "VA", 1e6), (2, "Vn", 20000))
    for place, name, value in values:
        drawn = change_parameter(drawn, place, name, str(value))
    return drawn


def test_a_line_that_is_bridged() -> None:
    diagram = read_sld(FILES / "relay_coordination.sld")
    assert not bridged(diagram) and not drawing_errors(diagram)
    place = next(i for i, c in enumerate(diagram.components)
                 if c.kind == "Transmission line/km" and c.in_use)  # fmt: skip
    line = diagram.components[place]
    (x, y), (to_x, to_y) = line.points[:2]
    joined = draw.add_line(diagram, "wire", [(x, y), (to_x, to_y)])
    assert bridged(joined) == (place,)
    message, = drawing_errors(joined)
    assert message.startswith(f"Both ends of {line.label} are at the same point of the network")
    assert [name.place for name in named(joined, message)] == [place]
    off = list(joined.components)
    off[place] = replace(line, in_use=False)
    assert not bridged(replace(joined, components=tuple(off)))


@pytest.mark.parametrize(("value", "wrong"), [
    ("20000", False), ("11547", False), ("34641", False), ("20", True), ("230000", True),
])  # fmt: skip
def test_a_voltage_far_from_that_of_the_network(value, wrong) -> None:
    """Neither the voltage from phase to earth nor sqrt(3) times it is a typing error."""
    diagram = change_parameter(_network(), 2, "Vn", value)
    found = drawing_errors(diagram)
    assert bool(found) is wrong
    assert not drawing_errors(diagram, loads=False)
    if wrong:
        assert found == [f"The voltage Vn of {diagram.components[2].label} is {value} V, "
                         "but the network has 20000 V there"]  # fmt: skip
    assert not drawing_errors(change_parameter(diagram, 2, "VA", "0"))


@pytest.mark.parametrize(("name", "kind", "parameter", "factor", "text"), [
    ("relay_coordination.sld", "Transmission line/km", "X", 10, "is it that of the whole line?"),
    ("relay_coordination.sld", "Transmission line/km", "X", 0.001, "less than any real line"),
    ("relay_coordination.sld", "Transmission line/km", "X", -1, "less than any real line"),
    ("relay_coordination.sld", "Transmission line/km", "S", 1e6, "S/km, more than any real line"),
    ("relay_coordination.sld", "Transmission line/km", "len", 0, "is 0 km"),
    ("iec_auxiliary_transformers.sld", "Transformator Y D", "X", 1000, "check X, V1 and VAn"),
    ("iec_auxiliary_transformers.sld", "Transformator Y D", "VAn", 0.001, "check X, V1 and VAn"),
    ("iec_auxiliary_transformers.sld", "Generator", 'X"', 0.001, 'check X", Vn and VAn'),
    ("dynamic_two_synchronous_motors.sld", "Synch.Motor", 'X"', 1000, 'check X", Vn and VAn'),
])  # fmt: skip
def test_values_far_from_real_ones(name, kind, parameter, factor, text) -> None:
    diagram = read_sld(FILES / name)
    place = next(i for i, c in enumerate(diagram.components) if c.kind == kind and c.in_use)
    value = float(diagram.components[place][parameter]) * factor
    message, = drawing_errors(change_parameter(diagram, place, parameter, f"{value:.6g}"))
    assert text in message
    assert [one.place for one in named(diagram, message)] == [place]


def test_a_line_of_one_kilometre_may_have_total_values() -> None:
    diagram = read_sld(FILES / "relay_coordination.sld")
    place = next(i for i, c in enumerate(diagram.components)
                 if c.kind == "Transmission line/km" and c.in_use)  # fmt: skip
    total = change_parameter(change_parameter(diagram, place, "len", "1"), place, "X", "25")
    assert drawing_errors(total) == []


def test_messages_of_slips_in_a_study(tmp_path, capsys) -> None:
    diagram = change_parameter(_network(), 2, "Vn", "2000")
    text = "but the network has 20000 V there"
    assert any(text in line for line in run_study(diagram, Study("initial-state")).messages)
    write_sld(diagram, tmp_path / "slip.sld")
    assert main(["info", str(tmp_path / "slip.sld")]) == 0
    assert text in capsys.readouterr().out


def test_messages_of_slips_in_a_coordination() -> None:
    """They come after the result, which they may explain."""
    diagram = read_sld(FILES / "relay_coordination.sld")
    first, second = [c.label for c in diagram.components if "Current Transformer" in c.kind][:2]
    study = Study("coordination", coordination=Coordination(first, second, 1000.0))
    before = run_study(diagram, study)
    place = next(i for i, c in enumerate(diagram.components) if c.kind == "Load" and c.in_use)
    slip = change_parameter(change_parameter(diagram, place, "VA", "1"), place, "Vn", "1")
    result = run_study(slip, study)
    assert drawing_errors(slip) and not drawing_errors(diagram)
    assert result.messages[-1:] == tuple(drawing_errors(slip))
    assert not any("the network has" in line for line in (*before.messages, *result.summary))


def test_no_false_alarm_in_the_reference_diagrams() -> None:
    # G2 has X" = 0.11 ohm at 20 kV and 5 MVA, which its load flow does not use
    made_up = {"lf_feeder_bus_generator.sld": ['The reactance X" of G2 is']}
    for path in sorted(FILES.glob("*.sld")):
        found = [line[:25] for line in drawing_errors(read_sld(path))]
        assert found == made_up.get(path.name, []), path.name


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
