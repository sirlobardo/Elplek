"""Faults at every bus and the load scenarios in the window."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek.gui import settings  # noqa: E402
from elplek.gui.study import ALL_BUSES, NO_LABEL, Study, run_study  # noqa: E402
from elplek.gui.terminal import study_of  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import parse_sld, read_sld  # noqa: E402
from elplek.sld_all_buses import solve_sld_superposition_all_buses  # noqa: E402
from elplek.sld_iec_all_buses import solve_sld_iec_all_buses  # noqa: E402
from elplek.sld_load_flow import solve_sld_load_flow  # noqa: E402
from elplek.sld_write import format_sld  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.show()
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


def _everywhere(window) -> None:
    window.place.setCurrentIndex(window.place.findData(ALL_BUSES))


def _place(diagram, label: str) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.label == label)


# -- without the window


@pytest.mark.parametrize("fault", ["3ph", "ll", "le", "lle"])
def test_every_bus_has_the_current_of_a_fault_there(fault: str) -> None:
    diagram = read_sld(CASES / "relay_coordination.sld")
    frame = run_study(diagram, Study("dynamic", fault, ALL_BUSES)).frames[0]
    buses = [i for i, c in enumerate(diagram.components) if c.kind == "bus" and c.in_use]
    assert set(buses) <= set(frame.notes)
    for label in ("B2", "B7"):
        alone = run_study(diagram, Study("dynamic", fault, label))
        assert frame.notes[_place(diagram, label)] == alone.frames[0].notes[alone.place]


def test_the_values_are_those_of_the_port() -> None:
    diagram = read_sld(CASES / "relay_coordination.sld")
    place = _place(diagram, "B8")
    result = run_study(diagram, Study("iec", "3ph", ALL_BUSES))
    current = solve_sld_iec_all_buses(diagram)["B8"][0]
    row = result.frames[0].rows[result.frames[0].places.index(place)]
    assert row == ("B8", *[f"{current / 1000:.4g} kA"] * 3)
    assert result.title == "Three-phase fault at every bus, IEC 60909"
    assert result.traces == () and result.phasors is None


def test_the_short_circuit_of_the_diagram_is_not_there_twice() -> None:
    diagram = read_sld(CASES / "relay_coordination.sld")
    frame = run_study(diagram, Study("dynamic", "3ph", ALL_BUSES)).frames[0]
    everything = solve_sld_superposition_all_buses(diagram).values
    left_out = [diagram.components[i].kind for i in everything if i not in frame.places]
    assert left_out in ([], ["Short Circuit"])
    assert len({row[0] for row in frame.rows}) == len(frame.rows)


def test_a_scenario_changes_the_load_flow() -> None:
    diagram = read_sld(CASES / "lf_load_scaling.sld")
    own = run_study(diagram, Study("load-flow"))
    other = run_study(diagram, Study("load-flow", scenario="B"))
    assert other.title == "Load flow, scenario B"
    assert own.frames != other.frames and not other.messages
    expected = solve_sld_load_flow(diagram, scenario="B")
    place = _place(diagram, "Ld1")
    power = expected.states[place].powers[0].real
    assert other.frames[0].notes[place].startswith(f"{power / 1e6:.4g} MW")


def test_loads_without_values_in_a_scenario_are_named() -> None:
    diagram = read_sld(CASES / "lf_load_scaling.sld")
    assert settings.loads_without(diagram, "B") == []
    assert len(settings.loads_without(diagram, "A")) == 2
    result = run_study(diagram, Study("dynamic", fault_at=ALL_BUSES, scenario="A"))
    assert any(m.startswith("Without values in scenario A") for m in result.messages)
    assert "scenario" not in run_study(diagram, Study("iec", fault_at=ALL_BUSES,
                                                      scenario="A")).title  # fmt: skip


def test_a_filled_scenario_is_as_the_own_values_and_is_saved() -> None:
    diagram = settings.fill_scenario(read_sld(CASES / "lf_load_scaling.sld"), "A")
    diagram = parse_sld(format_sld(diagram))
    assert settings.loads_without(diagram, "A") == []
    own, filled = (run_study(diagram, Study("load-flow", scenario=s)) for s in (None, "A"))
    assert own.frames == filled.frames


def test_a_value_of_a_scenario_changes_only_that_one() -> None:
    diagram = read_sld(CASES / "lf_load_scaling.sld")
    place = _place(diagram, "Ld1")
    rows = settings.table(diagram, place, "B").rows
    assert [settings.value(diagram, place, row.keys[1]) for row in rows] == [
        "4e+06", "20000", "0.8", "1"
    ]  # fmt: skip
    changed = settings.changed(diagram, place, rows[2].keys[1], "0,95")
    old, new = diagram.components[place], changed.components[place]
    assert new.parameters == old.parameters
    assert new.sections[0] == old.sections[0] and new.sections[2] == old.sections[2]
    assert settings.value(changed, place, rows[2].keys[1]) == "0.95"
    with pytest.raises(ValueError):
        settings.changed(diagram, place, rows[0].keys[1], "much")


def test_the_terminal_shows_them_too() -> None:
    study, others = study_of(["all-buses", "any.sld", "--type", "le"])
    assert (study.method, study.fault, study.fault_at, others) == ("iec", "le", ALL_BUSES, [])
    words = ["all-buses", "any.sld", "--method", "superposition", "--scenario", "C"]
    study, others = study_of(words)
    assert (study.method, study.scenario, others) == ("dynamic", "C", [])
    assert study_of(["all-buses", "any.sld", "--method", "z012"]) == (None, [])
    assert study_of(["all-buses", "any.sld", "--fault-impedance", "1"])[1] == ["--fault-impedance"]


# -- in the window


def test_every_bus_in_the_window(window) -> None:
    window.open_file(CASES / "relay_coordination.sld")
    _everywhere(window)
    window.run_fault("3ph")
    assert window.table.rowCount() == len(window.result.frames[0].places)
    assert window.table.columnCount() == 4
    window.curves_action.trigger()
    window.phasors_action.trigger()
    window.table.selectRow(3)
    assert window.selected == window.result.frames[0].places[3]
    window.method_actions.actions()[1].trigger()  # IEC 60909
    assert window.result.title.endswith("every bus, IEC 60909")
    window._delete()  # the place stays after a change of the diagram
    assert window.place.currentData() == ALL_BUSES


def test_buses_without_a_label_are_found_by_their_line(window) -> None:
    window.open_file(CASES / "earth_fault_base.sld")
    buses = [i for i, c in enumerate(window.diagram.components) if c.kind == "bus"]
    window._rename(buses[0], "")
    _everywhere(window)
    window.run_fault("le")
    row = window.result.frames[0].places.index(buses[0])
    assert window.table.item(row, 0).text() == NO_LABEL
    window.table.selectRow(row)
    assert window.selected == buses[0]


def test_scenarios_in_the_window(window) -> None:
    window.open_file(CASES / "lf_load_scaling.sld")
    place = _place(window.diagram, "Ld2")
    window.view.show_place(place)
    window.run_load_flow()
    own = window.result
    assert window.properties.columnCount() == 3 and window.fill_button.isHidden()

    window.scenario.setCurrentIndex(1)
    window.scenario.activated.emit(1)
    assert window.study.scenario == "A" and window.properties.columnCount() == 4
    assert not window.fill_button.isHidden() and "2 loads" in window.fill_button.text()
    window.fill_button.click()
    assert window.fill_button.isHidden()
    assert window.result.frames == own.frames
    window.properties.item(0, 2).setText("1e6")
    assert window.result.frames != own.frames
    assert window.diagram.components[place]["VA"] == own_power(window, place)

    window.changes.undo()
    window.changes.undo()
    assert not window.fill_button.isHidden()


def own_power(window, place: int) -> float:
    return read_sld(window.path).components[place]["VA"]


def test_each_diagram_keeps_its_scenario(window) -> None:
    window.open_file(CASES / "lf_load_scaling.sld")
    window._choose_scenario("B")
    window._change_scenario()
    window.open_file(CASES / "lf_two_loads.sld")
    assert window.scenario.currentData() is None
    window._choose_tab(0)
    assert window.scenario.currentData() == "B"
