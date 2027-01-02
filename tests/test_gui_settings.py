"""The parameters that belong together: transformers, relays, coupled lines and texts."""

from __future__ import annotations

from cmath import phase
from dataclasses import replace
from math import degrees, sqrt
from pathlib import Path

import pytest

from elplek.gui import draw, edit, settings
from elplek.sld import read_sld
from elplek.sld_distance_relays import sld_distance_relays
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_relay_groups import _with_group
from elplek.sld_relays import _current_point, _current_sources, sld_relay_activations
from elplek.sld_summing import SUMMING_TRANSFORMER, summed_currents

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
FILES = sorted(CASES.glob("*.sld"))
RELAYS = (*settings.COMBINED, *settings.DISTANCE)


def _place(diagram, label: str) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.label == label)


def _set(diagram, place: int, **cells):
    for key, text in cells.items():
        diagram = edit.change_parameter(diagram, place, key.replace("_", " "), str(text))
    return diagram


def _cells(diagram, place: int) -> dict[str, str]:
    """The text of every cell by its key, without what is calculated."""
    rows = settings.table(diagram, place).rows
    keys = [key for row in rows if not row.fixed for key in row.keys]
    assert len(keys) == len(set(keys))
    return {key: settings.value(diagram, place, key) for key in keys}


@pytest.mark.parametrize("file", FILES, ids=lambda file: file.stem)
def test_every_cell_takes_its_own_text(file: Path) -> None:
    diagram = read_sld(file)
    kinds = (*RELAYS, *settings.CURRENT_TRANSFORMERS, settings.MUTUAL)
    seen = set()
    for place, component in enumerate(diagram.components):
        if component.kind not in kinds or component.kind in seen:
            continue
        seen.add(component.kind)  # one of each is enough
        changed, before = diagram, _cells(diagram, place)
        for key, text in before.items():
            if key == "added" and file.stem == "relays_at_sum_transformers":
                continue  # its identifiers are too short, which is refused
            if text == "0":  # some files have no currents and no number of the group
                continue
            changed = settings.changed(changed, place, key, text)
        assert _cells(changed, place) == before


def _transformers():
    for file in FILES:
        for component in read_sld(file).components:
            if component.kind == "Current Transformer":
                yield component


def test_the_ratio_is_that_of_the_files() -> None:
    """Elplek wrote the ratio beside the currents and the connection."""
    checked = set()
    for transformer in _transformers():
        if min(transformer.parameters[:2]) <= 0:
            continue
        alone = replace(draw.new_diagram(), components=(transformer,))
        kept = settings.changed(alone, 0, "p1", f"{transformer['p1']:g}").components[0]
        assert kept["p4"] == pytest.approx(transformer["p4"], rel=1e-5)
        checked.add(transformer["p3"])
    assert checked  # the connections that the files have


def test_the_ratio_follows_the_currents_and_the_connection() -> None:
    diagram = draw.add(draw.new_diagram(), "CurrTrafo_d_img", 320, 320)
    assert diagram.components[0].parameters[:5] == (1, 1, 0, 1, 0)
    diagram = _set(diagram, 0, p1=400, p2=5)
    assert diagram.components[0]["p4"] == 80
    assert _set(diagram, 0, p3=1).components[0]["p4"] == pytest.approx(80 / sqrt(3), rel=1e-5)
    for key, text in (("p4", "3"), ("p1", "0"), ("p2", "-5"), ("p3", "3"), ("p5", "0.5")):
        with pytest.raises(ValueError):
            edit.change_parameter(diagram, 0, key, text)


def _three_transformers():
    diagram = draw.new_diagram()
    for number in range(3):
        diagram = draw.add(diagram, "CurrTrafo_d_img", 320 + 96 * number, 320)
    return draw.add(diagram, "CTspec_d_img", 640, 320), 3


def test_the_coefficients_stay_with_their_transformers() -> None:
    diagram, summing = _three_transformers()
    assert diagram.components[summing].kind == SUMMING_TRANSFORMER
    assert summed_currents(diagram, summing) == ((summing, 1),)
    diagram = _set(diagram, summing, added="CT3, CT2")
    assert settings.value(diagram, summing, "added") == "CT2, CT3"  # as in the file
    diagram = _set(diagram, summing, p1=0.5, p3=2, p5=3)
    diagram = _set(diagram, summing, added="CT1,CT3")
    factors = [(place, factor.real) for place, factor in summed_currents(diagram, summing)]
    assert factors == [(summing, 0.5), (0, 1), (2, 3)]
    names = [row.name for row in settings.table(diagram, summing).rows]
    assert "CT3 ×" in names and "CT2 ×" not in names
    diagram = _set(diagram, summing, added="")
    assert summed_currents(diagram, summing) == ((summing, 0.5),)
    for text, problem in (("CT9", "No current"), ("SCT1", "No current")):
        with pytest.raises(ValueError, match=problem):
            _set(diagram, summing, added=text)


def test_a_transformer_in_a_sum_is_not_deleted() -> None:
    diagram, summing = _three_transformers()
    diagram = _set(diagram, summing, added="CT1")
    with pytest.raises(ValueError, match="CT1 is added by SCT1"):
        draw.delete(diagram, [0])


def _copied_by_hand(diagram, place: int):
    """The diagram with a new relay in place of this one, typed cell by cell."""
    old = diagram.components[place]
    new = draw.add(draw.new_diagram(), old.symbol, *draw._anchor(old)).components[0]
    assert new.points == old.points
    components = list(diagram.components)
    components[place] = replace(new, label=old.label)
    result = replace(diagram, components=tuple(components), other_lines=())
    groups = {f"p{n}" for n in (88, 89, 169, 170)} if old.kind in settings.COMBINED else {"p58"}
    groups = {"p72"} if old.kind == "Polygonal distance relay" else groups
    for key, text in _cells(diagram, place).items():
        if key not in groups:
            result = edit.change_parameter(result, place, key, text)
    return result


@pytest.mark.parametrize(
    "file", ["relays_last_cases", "relay_coordination", "relays_directional_pgq_em_ud"]
)
def test_relays_drawn_here_act_as_those_of_the_file(file: str) -> None:
    diagram = replace(read_sld(CASES / f"{file}.sld"), other_lines=())
    drawn, count = diagram, 0
    for place, component in enumerate(diagram.components):
        if component.kind in settings.COMBINED:
            drawn, count = _copied_by_hand(drawn, place), count + 1
    assert count
    expected, found = (
        sld_relay_activations(solve_sld_dynamic_fault(d, "three_phase")) for d in (diagram, drawn)
    )
    assert any(entry.time_s for entry in expected)
    assert len(found) == len(expected)
    for one, other in zip(found, expected):
        assert replace(one, time_s=None) == replace(other, time_s=None)
        assert one.time_s == (other.time_s and pytest.approx(other.time_s, rel=1e-4))


def test_distance_relays_drawn_here_measure_as_those_of_the_file() -> None:
    diagram = read_sld(CASES / "distance_open_breakers.sld")
    drawn = diagram
    for place, component in enumerate(diagram.components):
        if component.kind in settings.DISTANCE:
            drawn = _copied_by_hand(drawn, place)
    expected, found = (sld_distance_relays(solve_sld_iec_fault(d)) for d in (diagram, drawn))
    assert len(expected) == 3 and found == expected


@pytest.mark.parametrize("symbol", ["PGQrelay_d_img", "EMrelay_r_img", "RCrelay_l_img",
                                    "UDrelay_u_img", "measZ_d_img", "polyg_d_img"])  # fmt: skip
def test_a_change_is_also_in_the_group_in_use(symbol: str) -> None:
    diagram = draw.add(draw.new_diagram(), symbol, 320, 320)
    group = {"P": "p88", "E": "p88", "R": "p169", "U": "p169", "m": "p58", "p": "p72"}[symbol[0]]
    diagram = _set(diagram, 0, p8="2,5")
    if symbol[0] == "U":
        diagram = _set(diagram, 0, points_1="1.5 0.5 3 0.02")
    first = diagram.components[0]
    assert first["p8"] == 2.5 and _with_group(first, 1)["p8"] == 2.5
    diagram = _set(diagram, 0, **{group: 3})
    assert diagram.components[0]["p8"] == 0  # the new group is empty
    diagram = _set(diagram, 0, p8=7)
    again = _set(diagram, 0, **{group: 1})
    assert _cells(again, 0) == _cells(replace(again, components=(first,)), 0)
    assert _set(again, 0, **{group: 3}).components[0]["p8"] == 7
    for text in ("0", "7", "1.5"):
        with pytest.raises(ValueError, match="whole number from 1 to 6"):
            _set(diagram, 0, **{group: text})


@pytest.mark.parametrize(
    "text, problem",
    [("1 2 3", "pairs"), ("1 0", "positive"), ("2 1 1 0.5", "rise"), ("1 1 2 3", "fall"),
     ("1 a", "not a number"), ("1 1 " * 121, "up to 120")],
)  # fmt: skip
def test_points_that_are_no_curve_are_refused(text: str, problem: str) -> None:
    diagram = draw.add(draw.new_diagram(), "UDrelay_d_img", 320, 320)
    with pytest.raises(ValueError, match=problem):
        _set(diagram, 0, points_0=text)


@pytest.mark.parametrize("symbol", ["mutual8_r_img", "mutual8_d_img"])
def test_a_mutual_impedance_has_as_many_lines_as_it_says(symbol: str, tmp_path) -> None:
    diagram = draw.add(draw.new_diagram(), symbol, 320, 320)
    assert len(settings.table(diagram, 0).rows) == 2 + 2 * 6 + 3
    diagram = _set(diagram, 0, p1=4)
    component = diagram.components[0]
    assert len(settings.table(diagram, 0).rows) == 2 + 4 * 6 + 6 * 3
    assert len(component.points) == 4 * 5
    assert sorted((component.width, component.height)) == [32, 104]
    turned = draw.turn(diagram, 0).components[0]
    assert (turned.width, turned.height) == (component.height, component.width)
    for text in ("1", "9", "2.5"):
        with pytest.raises(ValueError, match="from 2 to 8"):
            _set(diagram, 0, p1=text)


def test_a_drawn_mutual_impedance_carries_current() -> None:
    """Two lines from one bus to another, with the values that Elplek begins with."""
    diagram = draw.add(draw.new_diagram(), "feeder_d_img", 160, 160)
    left, top = diagram.components[0].points[0]
    diagram = draw.add(diagram, "mutual8_r_img", left + 64, top + 32)
    (x1, y1), (x2, _) = diagram.components[1].points[:2]
    diagram = draw.add_line(diagram, "bus", [(x1, y1), (x1, y1 + 32)])
    diagram = draw.add_line(diagram, "bus", [(x2, y1), (x2, y1 + 32)])
    diagram = draw.add_line(diagram, "wire", [(left, top), (left, y1), (x1, y1)])
    diagram = draw.add(diagram, "Load_d_img", x2, y1 + 32)
    feeder = _place(diagram, "F1")
    load = _place(diagram, "Ld1")
    diagram = _set(diagram, feeder, Vpp=10000)
    result = solve_sld_load_flow(_set(diagram, load, Vn=10000, VA=1e6))
    assert result is not None


def test_a_text_has_three_lines_and_no_name(tmp_path) -> None:
    diagram = draw.add(draw.new_diagram(), "text_a_img", 320, 320)
    assert _cells(diagram, 0) == {"line 0": "Text", "line 1": "", "line 2": ""}
    diagram = _set(diagram, 0, line_0="Substation é", line_2="10 kV")
    edit.save_diagram(diagram, tmp_path / "text.sld")
    assert read_sld(tmp_path / "text.sld").components == diagram.components
    with pytest.raises(ValueError, match="cannot hold"):
        _set(diagram, 0, line_1="a;b")


@pytest.mark.parametrize("symbol", [s for kind in RELAYS for s in draw.PALETTE[kind][1]])
def test_a_new_relay_does_not_act(symbol: str) -> None:
    diagram = read_sld(CASES / "relays_last_cases.sld")
    before = sld_relay_activations(solve_sld_dynamic_fault(diagram, "three_phase"))
    added = draw.add(diagram, symbol, 1600, 1600)
    after = sld_relay_activations(solve_sld_dynamic_fault(added, "three_phase"))
    assert after == before


@pytest.mark.parametrize("symbol", [s for kind in RELAYS for s in draw.PALETTE[kind][1]])
def test_a_relay_at_the_arrow_of_a_transformer_gets_its_current(symbol: str) -> None:
    """The contact is shown just where the calculation finds one."""
    alone = draw.add(draw.new_diagram(), "CurrTrafo_d_img", 320, 320)
    arrow = alone.components[0].points[2]
    targets = draw.Targets(alone.components)
    for dx, dy in ((0, 0), (16, 0), (0, 16), (-16, 16), (0, -16)):
        diagram = draw.add(alone, symbol, arrow[0] + dx, arrow[1] + dy)
        relay = diagram.components[1]
        connected = _current_sources(diagram).get(_current_point(relay)) == 0
        assert connected == ((dx, dy) == (0, 0))
        assert (arrow in targets.of_components([relay])) == connected
        around = draw.Targets(diagram.components, without=[0])
        assert (arrow in around.of_components([alone.components[0]])) >= connected
    assert _current_point(draw.turn(draw.add(alone, symbol, *arrow), 1).components[1]) == arrow


def test_a_diagram_drawn_here_has_the_results_that_elplek_shows() -> None:
    """Read on the screen of Elplek 0.9945: a three-phase dynamic fault."""
    fault = solve_sld_dynamic_fault(read_sld(CASES / "drawn_new_components.sld"), "three_phase")
    times = {a.relays[0]: a.time_s for a in sld_relay_activations(fault) if a.time_s}
    assert {k: f"{v:.2f}" for k, v in times.items()} == {
        "q1": "0.93", "em1": "0.20", "rc1": "0.02", "ud1": "0.58"
    }  # fmt: skip
    distances = sld_distance_relays(fault)
    assert [d.relay for d in distances] == ["zm1", "pd1"]
    for relay in distances:
        impedance = relay.phase.impedances[0]
        assert abs(impedance) == pytest.approx(3.01, abs=0.0051)
        assert degrees(phase(impedance)) == pytest.approx(84.3, abs=0.051)
