"""Distance relays, sequence impedances, the network without a fault and open lines."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek.gui.study import ALL_BUSES, Study, run_study  # noqa: E402
from elplek.gui.terminal import study_of  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import read_sld  # noqa: E402
from elplek.sld_initial_state import solve_sld_initial_state  # noqa: E402
from elplek.sld_open_line import solve_sld_open_line_fault  # noqa: E402
from elplek.sld_sequence_impedances import solve_sld_sequence_impedances  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
DISTANCE, OPEN_LINE = CASES / "distance_open_breakers.sld", CASES / "open_line_load_flow.sld"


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


def _notes(diagram, frame) -> dict[str, str]:
    return {diagram.components[i].label: text for i, text in frame.notes.items()}


def _line(frame, label: str) -> dict[str, str]:
    return dict(zip(frame.columns, next(row for row in frame.rows if row[0] == label)))


# -- without the window


def test_distance_relays_are_those_of_elplek() -> None:
    """The phase impedances in exports/distance_open_breakers_reports.txt."""
    diagram = read_sld(DISTANCE)
    frame = run_study(diagram, Study("iec", "3ph")).frames[0]
    notes = _notes(diagram, frame)
    assert notes["ZB1"] == notes["ZM2"] == "zone 2\n0.2 s"
    assert "ZB2" not in notes  # neither a current nor a zone
    line = _line(frame, "ZB1")
    assert (line["Zab"], line["Zone"], line["t"]) == ("0.6811 Ω ∠ -37.3°", "2", "0.2 s")
    assert _line(frame, "ZB2")["Zab"] == "–"


def test_line_to_earth_fault_has_the_impedances_to_earth() -> None:
    frame = run_study(read_sld(DISTANCE), Study("dynamic", "le")).frames[0]
    assert "Za" in frame.columns and "Zab" not in frame.columns


def test_zone_follows_the_time() -> None:
    diagram = read_sld(CASES / "relay_parameter_groups_distance.sld")
    frames = run_study(diagram, Study("dynamic", "3ph")).frames
    zones = [_line(frame, "polygonal")["Zone"] for frame in frames]
    assert zones[0] == "3" and zones[-1] == "2"


def test_only_the_first_relay_is_marked() -> None:
    diagram = read_sld(CASES / "relay_parameter_groups_distance.sld")
    frame = run_study(diagram, Study("dynamic", "3ph")).frames[0]
    marked = {
        diagram.components[i].label
        for i, pieces in frame.pieces.items()
        if any(kind == "first" for _, kind in pieces)
    }
    assert marked == {"Mho"}


def test_sequence_impedances_at_a_place_and_at_every_bus() -> None:
    diagram = read_sld(CASES / "relay_coordination.sld")
    found = solve_sld_sequence_impedances(diagram, fault_at="B3")
    alone = run_study(diagram, Study("z012", fault_at="B3"))
    line = _line(alone.frames[0], "B3")
    assert line["Z1 (X″)"] == f"{found.positive.real:.4g} + j{found.positive.imag:.4g} Ω"
    assert line["Z0"] == f"{found.zero.real:.4g} + j{found.zero.imag:.4g} Ω"
    everywhere = run_study(diagram, Study("z012", fault_at=ALL_BUSES)).frames[0]
    assert _line(everywhere, "B3") == line
    assert _notes(diagram, everywhere)["B3"] == f"Z1 {abs(found.positive):.4g} Ω"


def test_network_without_a_fault() -> None:
    diagram = read_sld(OPEN_LINE)
    result = run_study(diagram, Study("initial-state"))
    state = solve_sld_initial_state(diagram)
    size = abs(state.currents("CT36")[0])
    assert _notes(diagram, result.frames[0])["CT36"] == f"{size:.4g} A"
    assert result.place is None
    feeder = diagram.components.index(diagram.find("F11"))
    current, voltage = result.phasors.at(feeder)
    assert current.phases == state.currents("F11") and voltage.phases == state.voltages("F11")


@pytest.mark.parametrize("phases", [1, 2])
def test_open_line(phases: int) -> None:
    diagram = read_sld(OPEN_LINE)
    result = run_study(diagram, Study("open-line", open_phases=phases))
    state = solve_sld_open_line_fault(diagram, phases)
    size = max(map(abs, state.currents("CT36")))
    assert _notes(diagram, result.frames[0])["CT36"] == f"{size:.4g} A"
    assert diagram.components[result.place].kind == "Open line fault"
    through = next(p for p in result.phasors.at(result.place) if p.unit == "A").phases
    is_open = [abs(current) < 1e-3 for current in through]
    assert is_open == [False, phases == 2, True]


def test_the_terminal_shows_them_too() -> None:
    assert study_of(["open-line", "any.sld", "--phases", "2", "--scenario", "B"]) == (
        Study("open-line", scenario="B", open_phases=2), [],
    )  # fmt: skip
    assert study_of(["initial-state", "any.sld"]) == (Study("initial-state"), [])
    assert study_of(["z012", "any.sld", "--at", "B3"]) == (Study("z012", fault_at="B3"), [])
    assert study_of(["distance", "any.sld", "--iec"])[0].method == "iec"
    assert study_of(["open-line", "any.sld", "--old-state", "load-flow"])[1] == ["--old-state"]


# -- in the window


def test_the_menu_runs_them(window) -> None:
    window.open_file(OPEN_LINE)
    window.open_line_actions[1].trigger()
    assert window.study == Study("open-line", open_phases=2) and window.result is not None
    assert not any(action.isChecked() for action in (window.flow_action, *window.fault_actions))
    window.initial_action.trigger()
    assert window.study.method == "initial-state" and window.result is not None
    window.impedances_action.trigger()
    assert window.study.method == "z012" and window.table.rowCount() == 1


def test_a_change_calculates_the_same_study_again(window) -> None:
    window.open_file(OPEN_LINE)
    window.open_line_actions[1].trigger()
    before = window.result
    window.multiplier.setText("2")
    window.multiplier.editingFinished.emit()
    assert window.study == Study("open-line", open_phases=2)
    assert window.result is not None and window.result.frames != before.frames


def test_impedances_follow_the_place(window) -> None:
    window.open_file(CASES / "relay_coordination.sld")
    window.run_sequence_impedances()
    for data in ("B3", ALL_BUSES):
        row = window.place.findData(data)
        window.place.setCurrentIndex(row)
        window.place.activated.emit(row)
        assert window.study == Study("z012", fault_at=data) and window.result is not None
    assert window.table.rowCount() > 5


def test_a_diagram_without_an_open_line_tells_so(window) -> None:
    window.open_file(DISTANCE)
    window.open_line_actions[0].trigger()
    assert window.result is None and "open line" in window.messages.toPlainText()
