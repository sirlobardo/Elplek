"""Moving components with their wires: what was connected stays so, and nothing else is."""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import pytest

from elplek.gui import draw
from elplek.gui.follow import _signals, follow, moved_alone
from elplek.sld import SldDiagram, connect_sld, read_sld

FILES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
DIAGRAMS = ("relay_coordination", "eight_coupled_lines", "iec_auxiliary_breakers",
            "lf_load_scaling", "earth_fault_z2", "iec_three_winding_earthed_delta",
            "relay_parameter_groups_recloser", "iec_power_stations")  # fmt: skip


def _nodes(diagram: SldDiagram) -> set[frozenset[tuple[int, int]]]:
    """Which points are connected; components are counted without the wires."""
    nodes = connect_sld(diagram, through_current_transformers=False)
    found = defaultdict(set)
    others = [i for i, c in enumerate(diagram.components) if c.kind != "wire"]
    for number, place in enumerate(others):
        component = diagram.components[place]
        for point, node in zip(range(len(component.points)), nodes[place]):
            if node is not None and component.points[point] not in _signals(component):
                found[node].add((number, point))
    return {frozenset(points) for points in found.values()}


def _network() -> SldDiagram:
    """A bus with a feeder, and a transformer with a load on wires below it."""
    diagram = draw.new_diagram()
    diagram = draw.add(diagram, "feeder_d_img", 112, 160)
    diagram = draw.add_line(diagram, "bus", [(96, 160), (320, 160)])
    diagram = draw.add_line(diagram, "wire", [(240, 160), (240, 240)])
    diagram = draw.add(diagram, "trafoyy_d_img", 240, 240)
    diagram = draw.add_line(diagram, "wire", [(240, 272), (240, 352)])
    return draw.add(diagram, "Load_d_img", 240, 352)


BUS, UPPER, TRANSFORMER, LOWER, LOAD = 1, 2, 3, 4, 5


def _wires(diagram: SldDiagram) -> list[tuple[draw.Point, ...]]:
    return [c.points for c in diagram.components if c.kind == "wire"]


def test_wires_get_longer_and_shorter() -> None:
    after = follow(_network(), [TRANSFORMER], 0, 32)
    assert _wires(after.diagram) == [((240, 160), (240, 272)), ((240, 304), (240, 352))]
    assert after.places == (TRANSFORMER,) and after.replaced == {UPPER, LOWER}
    assert after.left == 0


def test_wires_go_aside_on_a_bus_and_get_corners_elsewhere() -> None:
    diagram = _network()
    after = follow(diagram, [TRANSFORMER], 48, 0)
    assert _wires(after.diagram)[0] == ((288, 160), (288, 240))  # moved on the bus
    assert len(_wires(after.diagram)) == 4  # and three parts to the load
    assert _nodes(after.diagram) == _nodes(diagram)
    back = follow(after.diagram, [TRANSFORMER], -48, 0)
    assert _wires(back.diagram) == _wires(diagram)  # straight again


def test_a_bus_takes_its_wires_along() -> None:
    diagram = _network()
    after = follow(diagram, [BUS], 16, -32)
    assert _wires(after.diagram)[0] == ((240, 128), (240, 240))
    assert _nodes(after.diagram) == _nodes(diagram)


def test_components_that_touched_get_a_wire() -> None:
    diagram = _network()
    away = follow(diagram, [0], 0, -32)
    assert ((112, 128), (112, 160)) in _wires(away.diagram)
    ids = [c.identifier for c in away.diagram.components]
    assert len(set(ids)) == len(ids) == 7
    onto = follow(diagram, [LOAD], 0, -80)  # and lose it when they touch again
    assert len(_wires(onto.diagram)) == 1 and onto.places == (LOAD - 1,)
    assert _nodes(onto.diagram) == _nodes(diagram)


def test_a_wire_moves_to_the_side_only() -> None:
    diagram = draw.new_diagram()
    path = [(160, 160), (160, 240), (320, 240), (320, 320)]
    diagram = draw.add_line(draw.add(diagram, "Gener_d_img", 160, 160), "wire", path)
    diagram = draw.add(diagram, "Load_d_img", 320, 320)
    middle = next(i for i, c in enumerate(diagram.components) if draw.direction(c) == "h")
    after = follow(diagram, [middle], 32, 32)
    assert after.shift == (0, 32)
    assert sorted(_wires(after.diagram)) == [
        ((160, 160), (160, 272)), ((160, 272), (320, 272)), ((320, 272), (320, 320)),
    ]  # fmt: skip


def test_relays_and_earthings_go_along() -> None:
    diagram = read_sld(FILES / "relay_coordination.sld")
    labels = [c.label for c in diagram.components]
    after = follow(diagram, [labels.index("CT118")], 16, 0)
    assert labels.index("q3") in after.moved
    alone = moved_alone(diagram, [labels.index("CT118")], 16, 0)
    assert alone.moved == {labels.index("CT118")} and not alone.wires


def test_a_fault_is_taken_from_a_bus_without_a_wire() -> None:
    diagram = draw.add(_network(), "Short_d_img", 288, 160)
    after = follow(diagram, [6], 32, 64)
    assert len(after.diagram.components) == 7 and after.left == 0


def test_a_wire_does_not_cross_others() -> None:
    diagram = draw.add_line(_network(), "bus", [(208, 304), (224, 304)])
    diagram = draw.add_line(diagram, "wire", [(224, 304), (224, 400)])
    after = follow(diagram, [LOAD], -64, 0)  # on the other side of that wire
    assert after.left == 0 and _nodes(after.diagram) == _nodes(diagram)


def test_what_is_not_in_use_connects_nothing() -> None:
    diagram = _network()
    components = list(draw.add(diagram, "Load_d_img", 416, 416).components)
    components = [*components[:-1], replace(components[-1], in_use=False)]
    diagram = replace(diagram, components=tuple(components))
    after = follow(diagram, [6], -176, -64)
    assert _nodes(after.diagram) == _nodes(diagram)


def test_wires_stay_on_a_bus_that_ends_between_two_places_of_the_grid() -> None:
    """The nearest place of the grid to the end of such a bus is beside it."""
    diagram = _network()
    components = list(diagram.components)
    components[BUS] = replace(components[BUS], left=96, width=216)  # until 312, not 320
    diagram = draw.add(replace(diagram, components=tuple(components)), "Load_d_img", 288, 160)
    assert diagram.components[BUS].points[1] == (312, 160)
    before, load = _nodes(diagram), len(diagram.components) - 1
    for place, dx, dy in ((load, 96, 16), (load, 48, 96), (BUS, -64, 80), (BUS, -32, 48)):
        after = follow(diagram, [place], dx, dy)
        assert after.left == 0 and _nodes(after.diagram) == before, (place, dx, dy)


def test_a_connection_that_cannot_follow_is_counted() -> None:
    diagram = read_sld(FILES / "earth_fault_z2.sld")
    kinds = [c.kind for c in diagram.components]
    earthing = kinds.index("Grounding Impedance")
    assert follow(diagram, [earthing], 32, 32).left  # a neutral takes no wire
    neutral = follow(diagram, [0], 0, 16)  # the component with that neutral
    assert earthing in neutral.moved


@pytest.mark.parametrize("name", DIAGRAMS)
def test_connections_stay_in_the_diagrams_of_elplek(name) -> None:
    """Each component is moved to places where it does not touch anything else."""
    diagram = read_sld(FILES / f"{name}.sld")
    chance, before, checked = random.Random(1), _nodes(diagram), 0
    for place, component in enumerate(diagram.components):
        if component.kind in ("wire", "Text", "Short Circuit", "Voltmeter"):
            continue
        if component.kind.startswith("relay") or "relay" in component.kind:
            continue
        dx, dy = (chance.choice((-64, -32, -16, 16, 32, 64)) for _ in "xy")
        after = follow(diagram, [place], dx, dy)
        if after.left:
            continue
        now = _nodes(after.diagram)
        if len(now) < len(before):
            continue  # it was put on something
        assert now == before, (component.label, dx, dy)
        checked += 1
    assert checked > 3
