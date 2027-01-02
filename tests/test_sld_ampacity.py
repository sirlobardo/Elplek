"""The ampacity limits A1 to A4 and Elplek's mark for the reports."""

from dataclasses import replace
from pathlib import Path

import pytest

from elplek.gui.study import Study, run_study
from elplek.sld import SldComponent, parse_sld, read_sld
from elplek.sld_ampacity import exceeded_ampacity
from elplek.sld_symbols import SLD_PARAMETERS
from elplek.sld_write import format_sld

SLD = Path(__file__).parents[1] / "python-port/reference-cases/sld"


def _with(component: SldComponent, **values: float) -> SldComponent:
    names = SLD_PARAMETERS[component.kind][0]
    parameters = list(component.parameters)
    for name, value in values.items():
        parameters[names.index(name)] = value
    return replace(component, parameters=tuple(parameters))


def _tap_changer(**values: float):
    diagram = read_sld(SLD / "lf_tap_changer.sld")
    components = tuple(_with(c, **values) if c.label == "T1" else c for c in diagram.components)
    return replace(diagram, components=components)


def test_the_largest_limit_that_is_reached_counts() -> None:
    transformer = next(c for c in _tap_changer(A1=100, A2=0, A3=200, A4=0).components
                       if c.label == "T1")  # fmt: skip
    currents = (10 + 0j, -99.0j, 50 + 0j)
    assert exceeded_ampacity(transformer, currents) == 0
    assert exceeded_ampacity(transformer, (100j, 0j, 0j)) == 1
    assert exceeded_ampacity(transformer, (100j, 250 + 0j, 0j)) == 3
    # each of two parallel ones has half of the current
    assert exceeded_ampacity(_with(transformer, parall=2), (100j, 250 + 0j, 0j)) == 1
    assert exceeded_ampacity(_with(transformer, parall=0), (100j, 250 + 0j, 0j)) == 3


def test_other_components_have_no_limits() -> None:
    load = next(c for c in _tap_changer().components if c.label == "Ld1")
    assert exceeded_ampacity(load, (1e9 + 0j,)) == 0


@pytest.mark.parametrize("study", [Study("load-flow"), Study("initial-state")])
def test_a_limit_is_in_the_diagram_and_in_the_table(study: Study) -> None:
    diagram = _tap_changer(A1=20, A2=30, A3=5000)
    place = next(i for i, c in enumerate(diagram.components) if c.label == "T1")
    frame = run_study(diagram, study).frames[0]
    assert frame.pieces[place][-1] == ("\nI > A2", "first")
    assert frame.notes[place].endswith("I > A2")
    column = frame.columns.index("Limit")
    assert [row[column] for row in frame.rows if row[column]] == ["I > A2 = 30 A"]
    assert "Limit" not in run_study(_tap_changer(), study).frames[0].columns


def test_a_short_circuit_has_no_limits() -> None:
    diagram = _tap_changer(A1=0.001)
    study = Study("iec", fault_at="B3")
    assert "Limit" not in run_study(diagram, study).frames[0].columns


def test_the_tap_is_a_factor_of_the_ratio_and_a_change_of_the_secondary_voltage() -> None:
    diagram = _tap_changer()
    place = next(i for i, c in enumerate(diagram.components) if c.label == "T1")
    frame = run_study(diagram, Study("load-flow", tap_changers=True)).frames[0]
    column = frame.columns.index("Tap")
    ratio, change = next(row[column] for row in frame.rows if row[column]).split(" (")
    assert frame.notes[place] .split("\n")[2:] == [f"tap {ratio}"]
    assert 100 * (1 / float(ratio) - 1) == pytest.approx(float(change.split()[0]), abs=0.01)
    assert "Tap" not in run_study(diagram, Study("load-flow")).frames[0].columns


def test_transformers_show_the_power_that_goes_in() -> None:
    diagram = _tap_changer()
    place = next(i for i, c in enumerate(diagram.components) if c.label == "T1")
    frame = run_study(diagram, Study("load-flow")).frames[0]
    row = next(row for row in frame.rows if row[0] == "T1 (1)")
    p, q = (row[frame.columns.index(name)] for name in "PQ")
    assert frame.notes[place] == f"{p}\n{q}"
    assert place not in run_study(diagram, Study("iec", fault_at="B3")).frames[0].notes


def test_the_mark_is_kept_in_the_file_and_not_in_the_label() -> None:
    diagram = read_sld(SLD / "lf_tap_changer.sld")
    text = format_sld(diagram)
    assert "\xa4" not in text and not any(c.marked for c in diagram.components)
    place = next(i for i, c in enumerate(diagram.components) if c.label == "T1")
    components = list(diagram.components)
    components[place] = replace(components[place], marked=True)
    text = format_sld(replace(diagram, components=tuple(components)))
    assert text.count("T1\xa4") == 1
    again = parse_sld(text)
    assert [c.label for c in again.components if c.marked] == ["T1"]
    assert format_sld(again) == text
