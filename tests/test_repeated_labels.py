"""Elplek lets the labels of a diagram repeat: every component keeps its own results."""

from __future__ import annotations

import os
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from elplek.cli import main
from elplek.sld import SldDiagram, read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_relay_between_buses import solve_sld_relay_coordination_between_buses
from elplek.sld_relay_coordination import solve_sld_relay_coordination
from elplek.sld_results_export import format_currents_with_time, format_impedances_with_time
from elplek.sld_write import write_sld

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
RELAYS = "drawn_new_components.sld"  # overcurrent and distance relays
DISTANCE = "relay_parameter_groups_distance.sld"
SIMPLE = "relays_last_cases.sld"


def _repeated(diagram: SldDiagram, kept: tuple[str, ...] = ()) -> SldDiagram:
    """The diagram with one label for all, except those that are kept."""
    return replace(diagram, components=tuple(
        replace(c, label="same") if c.label and c.label not in kept else c
        for c in diagram.components
    ))  # fmt: skip


@pytest.mark.parametrize(("method", "fault"), [
    ("dynamic", "3ph"), ("dynamic", "le"), ("iec", "3ph"), ("iec", "le"),
    ("load-flow", "3ph"), ("initial-state", "3ph"),
])  # fmt: skip
@pytest.mark.parametrize("name", [RELAYS, DISTANCE, SIMPLE])
@pytest.mark.filterwarnings("ignore")
def test_results_in_the_window(name, method, fault) -> None:
    from elplek.gui.study import Study, run_study

    if name == SIMPLE and method == "load-flow":
        name = "coordination_ground_current.sld"  # that one has no load flow
    diagram = read_sld(CASES / name)
    study = Study(method, fault)
    own, same = (run_study(d, study) for d in (diagram, _repeated(diagram)))
    assert len(own.frames) == len(same.frames)
    for one, other in zip(own.frames, same.frames):
        assert one.notes and one.notes == other.notes and one.pieces == other.pieces
        assert one.columns == other.columns and one.row_places == other.row_places
        assert [row[1:] for row in one.rows] == [row[1:] for row in other.rows]
        assert [r.shown for r in one.distances] == [r.shown for r in other.distances]
    assert own.traces == same.traces
    for place in (None, *range(len(diagram.components))):
        values = [[(p.unit, p.phases) for p in r.phasors.at(place)] for r in (own, same)]
        assert values[0] == values[1]


@pytest.mark.filterwarnings("ignore")
@pytest.mark.parametrize("command", [
    ["fault", "--ct"], ["iec", "--ct"], ["load-flow"], ["initial-state"], ["relays"], ["distance"],
])  # fmt: skip
def test_command_line(command, tmp_path, capsys) -> None:
    diagram = read_sld(CASES / RELAYS)
    paths = tmp_path / "own.sld", tmp_path / "same.sld"
    for path, one in zip(paths, (diagram, _repeated(diagram))):
        write_sld(one, path)
    outputs = []
    for path in paths:
        assert main([command[0], str(path), *command[1:], "--csv"]) == 0
        outputs.append(capsys.readouterr().out)
    labels = {c.label for c in diagram.components if c.label}

    def without_labels(text: str) -> list[list[str]]:
        cells = [line.split(",") for line in text.splitlines()]
        return [["-" if {*cell.split()} & (labels | {"same"}) else cell for cell in line]
                for line in cells]  # fmt: skip

    assert len(outputs[0].splitlines()) > 2
    assert without_labels(outputs[0]) == without_labels(outputs[1])


@pytest.mark.filterwarnings("ignore")
def test_files_with_time() -> None:
    diagram = read_sld(CASES / RELAYS)
    faults = [solve_sld_dynamic_fault(d, "single_line_to_ground")
              for d in (diagram, _repeated(diagram))]  # fmt: skip
    for write in (format_currents_with_time, format_impedances_with_time):
        own, same = (
            [line for line in write(f, when=datetime(2026, 1, 1)).splitlines()
             if line[:7].strip().replace(".", "").isdigit()]
            for f in faults
        )  # fmt: skip
        assert own and own == same


@pytest.mark.filterwarnings("ignore")
def test_coordination() -> None:
    """Only the current transformers and the buses that are named need labels of their own."""
    diagram = read_sld(CASES / "relay_coordination.sld")
    cts = [c.label for c in diagram.components if "Current Transformer" in c.kind][:2]
    same = _repeated(diagram, tuple(cts))
    own, other = (solve_sld_relay_coordination(d, *cts, 1000.0) for d in (diagram, same))
    assert own == other


def test_a_bus_that_is_not_the_only_one() -> None:
    """The calculation took the last one of them without a word."""
    diagram = read_sld(CASES / "relay_coordination.sld")
    buses = [c.label for c in diagram.components if c.kind == "bus" and c.label][:2]
    cts = [c.label for c in diagram.components if "Current Transformer" in c.kind][:2]
    assert len(buses) == 2
    same = _repeated(diagram, tuple(cts))
    with pytest.raises(ValueError, match="buses are labelled 'same'"):
        solve_sld_relay_coordination_between_buses(same, *cts, 1000.0, "same", "same")


@pytest.fixture(scope="module")
def application():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from elplek.gui.window import make_application

    return make_application([])


def test_names_in_lists() -> None:
    from elplek.gui.names import distinct_names

    diagram = read_sld(CASES / RELAYS)
    labels = ["R1", "R1", "R1 [2]", "", "", "R1"]
    components = [replace(diagram.components[0], label=label) for label in labels]
    names = distinct_names(replace(diagram, components=tuple(components)), range(6))
    assert [*names.values()] == ["R1", "R1 [3]", "R1 [2]", "–", "– [2]", "R1 [4]"]


@pytest.mark.filterwarnings("ignore")
def test_curves_in_the_window(application) -> None:
    from elplek.gui.curves import CurvePanel

    diagram = read_sld(CASES / RELAYS)
    panels = CurvePanel(), CurvePanel()
    for panel, one in zip(panels, (diagram, _repeated(diagram))):
        panel.show_diagram(one)
        names = [name for name, curve in panel._all]
        assert len(names) == len({*names})
    own, same = panels
    relays = {i for _, curve in own._all for i in getattr(curve, "relay_places", ())}
    assert len(relays) > 1
    for place in relays:
        assert own.show_places([place]) and same.show_places([place])
        assert own.shown_relays() == same.shown_relays()
        assert [c.curve.points for c in own.chart.curves] == [
            c.curve.points for c in same.chart.curves
        ]


@pytest.mark.filterwarnings("ignore")
def test_distance_relays_in_the_window(application) -> None:
    from elplek.gui.distance_chart import DistancePanel
    from elplek.gui.study import Study, run_study

    diagram = read_sld(CASES / DISTANCE)
    panels = []
    for one in (diagram, _repeated(diagram)):
        panel = DistancePanel()
        panel.show_diagram(one, run_study(one, Study("dynamic")).frames[0].distances)
        panels.append(panel)
    count = panels[0].relays.count()
    assert count > 1
    for row in range(count):
        place = panels[0].relays.itemData(row)
        for panel in panels:
            assert panel.show_places([place])
        shown = [panel.chart.relays[0] for panel in panels]
        assert [one.characteristic.place for one in shown] == [place, place]
        assert shown[0].measurement == shown[1].measurement
