"""Moving, deleting and adding components, without Qt."""

from __future__ import annotations

from pathlib import Path

import pytest

from elplek.gui import draw, edit
from elplek.gui.study import Study, run_study
from elplek.sld import connect_sld, parse_sld, read_sld
from elplek.sld_summing import summed_currents
from elplek.sld_symbols import SLD_SYMBOLS
from elplek.sld_write import format_sld

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"


@pytest.fixture
def diagram():
    return read_sld(CASES / "relay_coordination.sld")


def _place(diagram, label: str) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.label == label)


def test_a_component_moves_with_its_label_to_the_grid(diagram) -> None:
    place = _place(diagram, "T3")
    old = diagram.components[place]
    moved = draw.move(diagram, [place], 30, -20).components[place]
    assert [(b[0] - a[0], b[1] - a[1]) for a, b in zip(old.points, moved.points)] == [
        (32, -16)
    ] * len(old.points)
    assert moved.label_position == (old.label_position[0] + 32, old.label_position[1] - 16)
    assert draw.move(draw.move(diagram, [place], 32, 0), [place], -32, 0) == diagram
    far = draw.move(diagram, [place], -3200, 0)  # there is no edge
    assert far.components[place].points[0][0] == old.points[0][0] - 3200


@pytest.mark.parametrize("away", [(160, 48), (-480, -320), (-4800, 3200)])
def test_the_whole_diagram_moves_without_changing_its_connections(diagram, away) -> None:
    moved = draw.move(diagram, range(len(diagram.components)), *away)
    assert connect_sld(moved) == connect_sld(diagram)
    assert connect_sld(parse_sld(format_sld(moved))) == connect_sld(diagram)


def test_a_component_is_deleted(diagram) -> None:
    place = _place(diagram, "Ld1")
    less = draw.delete(diagram, [place])
    assert less.components == diagram.components[:place] + diagram.components[place + 1 :]


def test_what_a_relay_needs_is_not_deleted() -> None:
    diagram = read_sld(CASES / "relay_parameter_groups.sld")
    relays = [
        i for i, c in enumerate(diagram.components)
        if any(line == "]0 " + c.identifier for line in diagram.other_lines)
    ]  # fmt: skip
    breaker = _place(diagram, "BR1")
    assert relays
    with pytest.raises(ValueError, match="BR1 is used by"):
        draw.delete(diagram, [breaker])
    less = draw.delete(diagram, [breaker, *relays])  # the conditions go with their relays
    assert not any(line.startswith("]0") for line in less.other_lines)
    one = draw.delete(diagram, relays[:1])
    assert sum(line.startswith("]0") for line in one.other_lines) == len(relays) - 1


def test_a_current_transformer_that_is_added_is_not_deleted() -> None:
    for file in CASES.glob("*.sld"):
        diagram = read_sld(file)
        for summing in diagram.components:
            if summing.kind != "Summing Current Transformer":
                continue
            text = ";".join(summing.descriptions)
            place = next(i for i, c in enumerate(diagram.components) if c.identifier in text)
            with pytest.raises(ValueError, match="is added by"):
                draw.delete(diagram, [place])
            return
    raise AssertionError("no diagram with a summing current transformer")


@pytest.mark.parametrize("symbol", [s for _, places in draw.PALETTE.values() for s in places])
def test_every_symbol_is_added_on_the_grid_turned_and_saved(symbol: str, tmp_path) -> None:
    diagram = draw.add(draw.new_diagram(), symbol, 330, 250)
    component = diagram.components[0]
    assert component.kind == SLD_SYMBOLS[symbol].kind
    x, y = draw._anchor(component)  # that of an earthing impedance is between two grid lines
    assert abs(x - 330) <= 8 and abs(y - 250) <= 8
    assert draw.move(diagram, [0], 0, 0) == diagram
    letters = draw.PALETTE[component.kind][0]
    named = SLD_SYMBOLS[symbol].has_label and letters
    assert component.label == (letters + "1" if named else "." if not letters else "")
    edit.save_diagram(diagram, tmp_path / "new.sld")
    (back,) = read_sld(tmp_path / "new.sld").components
    assert back == component
    if draw.next_symbol(symbol) != symbol:
        turned = draw.turn(diagram, 0).components[0]
        assert draw._anchor(turned) == (x, y) and turned.symbol != symbol


def test_the_palette_has_all_the_symbols_of_its_components_once() -> None:
    symbols = [s for _, places in draw.PALETTE.values() for s in places]
    assert len(symbols) == len(set(symbols)) and set(symbols) <= set(SLD_SYMBOLS)
    for kind, (_, places) in draw.PALETTE.items():
        assert {SLD_SYMBOLS[symbol].kind for symbol in places} == {kind}


def test_names_and_identifiers_are_new(diagram) -> None:
    for _ in range(3):
        diagram = draw.add(diagram, "Load_d_img", 800, 800)
    labels = [c.label for c in diagram.components if c.kind == "Load"]
    assert labels == ["Ld1", "Ld2", "Ld3", "Ld4"]
    identifiers = [c.identifier for c in diagram.components[-3:]]
    assert len(set(identifiers)) == 3 and all(len(i) >= 15 for i in identifiers)


@pytest.mark.parametrize("end", [(320, 160), (160, 320), (400, 240), (208, 400), (80, 96)])
def test_a_wire_connects_its_ends(end) -> None:
    diagram = draw.add(draw.new_diagram(), "feeder_d_img", 160, 160)
    diagram = draw.add(diagram, "Load_d_img", *end)
    diagram = draw.add_line(diagram, "wire", [(160, 160), (end[0], 160), end])
    wires = [c for c in diagram.components if c.kind == "wire"]
    assert len(wires) == (1 if end[0] == 160 or end[1] == 160 else 2)
    nodes = connect_sld(diagram)
    assert nodes[0][0] == nodes[1][0] is not None


def test_a_long_wire_has_several_parts() -> None:
    diagram = draw.add_line(draw.new_diagram(), "wire", [(16, 16), (1600, 16)])
    assert [c.width for c in diagram.components] == [608, 608, 368]
    with pytest.raises(ValueError, match="not longer"):
        draw.add_line(draw.new_diagram(), "bus", [(16, 16), (1600, 16)])
    assert not draw.add_line(draw.new_diagram(), "wire", [(16, 16), (18, 14)]).components


def test_a_bus_is_stretched_at_either_end() -> None:
    diagram = draw.add_line(draw.new_diagram(), "bus", [(160, 160), (320, 160)])
    (bus,) = diagram.components
    assert (bus.label, bus.points) == ("B1", ((160, 160), (320, 160)))
    longer = draw.stretch(diagram, 0, True, 405).components[0]
    assert longer.points == ((160, 160), (400, 160))
    assert draw.stretch(diagram, 0, False, 90).components[0].points == ((96, 160), (320, 160))
    assert draw.stretch(diagram, 0, False, 900).components[0].width == 16
    assert draw.stretch(diagram, 0, True, 9000).components[0].width == 608


def test_a_network_drawn_from_nothing_is_calculated(tmp_path) -> None:
    diagram = draw.add(draw.new_diagram(), "feeder_d_img", 160, 80)
    diagram = draw.add_line(diagram, "wire", [(160, 80), (160, 160)])
    diagram = draw.add_line(diagram, "bus", [(96, 160), (320, 160)])
    diagram = draw.add_line(diagram, "wire", [(240, 160), (240, 240)])
    diagram = draw.add(diagram, "Load_d_img", 240, 240)
    for label, name, value in (("F1", "Vpp", "10000"), ("Ld1", "VA", "1e6"),
                               ("Ld1", "Vn", "10000")):  # fmt: skip
        diagram = edit.change_parameter(diagram, _place(diagram, label), name, value)
    edit.save_diagram(diagram, tmp_path / "new.sld")
    result = run_study(read_sld(tmp_path / "new.sld"), Study("load-flow"))
    current = 1e6 / 3**0.5 / 10000
    row = next(row for row in result.frames[0].rows if row[0] == "Ld1")
    assert f"{current:.4g} A" in " ".join(row)


def _files():
    return sorted((Path(__file__).parents[1] / "python-port" / "reference-cases").rglob("*.sld"))


def test_copies_refer_to_each_other_and_are_read_back() -> None:
    """What copied relays and summing transformers name is the copy, in every file."""
    seen = sums = 0
    for file in _files():
        try:
            diagram = read_sld(file)
            places = range(len(diagram.components))
            text = format_sld(draw.copy(diagram, places))
        except (NotImplementedError, ValueError):
            continue
        copied = parse_sld(text)
        assert len(copied.components) == len(places), file.name
        result = draw.paste(diagram, copied, 32, 32)
        old = {c.identifier for c in diagram.components if c.identifier}
        for component in result.components[len(places) :]:
            assert component.identifier not in old
            named = {part for text in component.descriptions for part in text.split("$")}
            assert not old.intersection(named), (file.name, component.label)
            if component.kind == "Summing Current Transformer":
                sums += 1
        added = result.other_lines[len(diagram.other_lines) :]
        assert not any(line[3:] in old for line in added), file.name
        seen += 1
    assert seen > 20 and sums


def _sum(diagram, place: int) -> dict[str, complex]:
    return {diagram.components[i].label: factor for i, factor in summed_currents(diagram, place)}


def test_a_copied_sum_keeps_the_coefficient_of_each_transformer() -> None:
    """CT1 has 0.5 and CT2 has 1, also when only one of them is copied with the sum."""
    diagram = read_sld(CASES / "coordination_lists.sld")
    sct, ct1, ct2 = (
        next(i for i, c in enumerate(diagram.components) if c.label == label)
        for label in ("SCT1", "CT1", "CT2")
    )
    assert _sum(diagram, sct) == {"SCT1": 1, "CT1": 0.5, "CT2": 1}
    for chosen in ([sct], [sct, ct1], [sct, ct2], [sct, ct1, ct2]):
        copied = parse_sld(format_sld(draw.copy(diagram, chosen)))
        labels = [diagram.components[place].label for place in sorted(chosen)]
        here = draw.paste(diagram, copied, 0, 0)
        there = draw.paste(draw.new_diagram(), copied, 0, 0)
        names = dict(zip(labels, [c.label for c in here.components[len(diagram.components) :]]))
        place = labels.index("SCT1")
        assert _sum(here, len(diagram.components) + place) == {
            names["SCT1"]: 1, names.get("CT1", "CT1"): 0.5, names.get("CT2", "CT2"): 1
        }  # fmt: skip
        expected = {"SCT1": 1, "CT1": 0.5, "CT2": 1}
        assert _sum(there, place) == {label: expected[label] for label in labels}
        known = {c.identifier for c in there.components}
        named = there.components[place].descriptions[5].split("$")
        assert {name for name in named if name} <= known


def test_a_transformer_out_of_use_leaves_the_other_coefficients() -> None:
    diagram = read_sld(CASES / "coordination_lists.sld")
    sct, ct1 = (
        next(i for i, c in enumerate(diagram.components) if c.label == label)
        for label in ("SCT1", "CT1")
    )
    without = edit.change_use(diagram, ct1, False)
    assert _sum(without, sct) == {"SCT1": 1, "CT2": 1}
    again = edit.change_use(without, ct1, True)
    assert _sum(again, sct) == {"SCT1": 1, "CT1": 0.5, "CT2": 1}


def test_connections_attract_the_pointer() -> None:
    diagram = draw.add_line(draw.new_diagram(), "bus", [(96, 160), (320, 160)])
    diagram = draw.add(diagram, "Load_d_img", 400, 240)
    targets = draw.Targets(diagram.components)
    assert targets.start(206, 172) == (208, 160)  # the bus, on the grid
    assert targets.start(410, 250) == (400, 240)  # the load
    assert targets.start(206, 206) == (208, 208)  # too far from both
    assert targets.end((208, 300), 215, 178) == (208, 160)
    assert targets.end((96, 240), 385, 250) == (400, 240)
    assert targets.connects((112, 160)) and not targets.connects((112, 176))
    assert targets.of_path([(208, 96), (208, 304)]) == [(208, 160)]  # it crosses the bus


def test_diagrams_that_elplek_shows_stay_where_they_are() -> None:
    seen = 0
    for file in _files():
        try:
            diagram = read_sld(file)
        except ValueError:
            continue
        assert draw.shown_in_elplek(diagram) is diagram, file.name
        seen += 1
    assert seen > 50
    assert draw.shown_in_elplek(draw.new_diagram()).components == ()


@pytest.mark.parametrize("away", [(-3200, -1600), (-320, 0), (0, -96), (4800, 0), (1600, 3200)])
def test_a_diagram_out_of_sight_is_moved_to_where_elplek_shows_it(diagram, away) -> None:
    everything = range(len(diagram.components))
    moved = draw.shown_in_elplek(draw.move(diagram, everything, *away))
    for component in moved.components:
        assert component.left >= 0 and component.top >= 32
        assert component.left + component.width <= 1904
        assert component.top + component.height <= 1016
    assert connect_sld(moved) == connect_sld(diagram)
    assert draw.shown_in_elplek(moved) is moved


def test_a_diagram_larger_than_the_screen_begins_in_its_corner() -> None:
    wire = draw.add_line(draw.new_diagram(), "wire", [(304, 160), (3504, 160)])
    moved = draw.shown_in_elplek(wire)
    assert min(c.left for c in moved.components) == 48
    assert draw.shown_in_elplek(moved) is moved  # and is not moved each time
