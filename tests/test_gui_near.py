"""What finds the neighbours of a place gives the same as going through the whole diagram."""

from __future__ import annotations

import random
from pathlib import Path

import numpy as np
import pytest

from elplek.gui import layout
from elplek.gui.draw import direction
from elplek.gui.follow import _box, _touch
from elplek.gui.near import Near
from elplek.gui.problems import loose_ends, terminals
from elplek.sld import read_sld

FILES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"


def _boxes(chance: random.Random, number: int, size: int) -> list[layout.Box]:
    corners = [(chance.uniform(-900, 900), chance.uniform(-900, 900)) for _ in range(number)]
    return [(x, y, x + chance.uniform(0, size), y + chance.uniform(0, size)) for x, y in corners]


def test_all_that_touches_a_box_is_found_in_its_order() -> None:
    chance = random.Random(1)
    boxes = _boxes(chance, 300, 400)
    near = Near((box, number) for number, box in enumerate(boxes))
    for box in [*_boxes(chance, 60, 300), (128, -256, 128, -256)]:
        found = near.around(box)
        assert found == sorted(set(found))
        assert {i for i, other in enumerate(boxes) if _touch(box, other)} <= set(found)
    assert len(near.around((0, 0, 1, 1))) < 100  # and not simply all of them
    near.add((5, 5, 6, 6), 300)
    assert near.around((0, 0, 9, 9))[-1] == 300


@pytest.mark.parametrize("name", ["relay_coordination", "iec_station_neighbours", "relay_folder"])
def test_loose_ends_are_those_among_all_components(name) -> None:
    whole = read_sld(FILES / f"{name}.sld").components
    # without every fifth one there are some
    components = [one for number, one in enumerate(whole) if number % 5]
    expected = []
    for component in components:
        if not component.in_use or component.kind == "bus":
            continue
        others = [
            box for other in components if other is not component and other.in_use
            for box in ([_box(*other.points[:2])] if direction(other) else map(_box, other.points))
        ]  # fmt: skip
        ends = terminals(component)
        free = [end for end in ends if not any(_touch(_box(end), box) for box in others)]
        if component.kind != "wire" or sum(_touch(_box(*ends), box) for box in others) < 2:
            expected += free
    assert expected and loose_ends(components) == expected


def test_the_cost_of_the_places_is_kept_while_they_change() -> None:
    chance = random.Random(2)
    notes = []
    for x, y, *_ in _boxes(chance, 25, 1):
        x, y = x / 6, y / 6  # so near each other that many places are taken
        notes.append(layout.Note((x, y, x + 20, y + 20), (x + 22, y, x + 70, y + 24)))
    nothing = np.empty((0, 4))
    choices = [layout._Choice(note, nothing, nothing, np.empty(0)) for note in notes]
    places = layout._Places(choices)
    places.cost()
    for _ in range(40):
        number = chance.randrange(len(notes))
        places.put(number, chance.randrange(len(choices[number].places)))
        again = layout._Places(choices)
        for other, place in enumerate(places.chosen):
            again.put(other, place)
        assert places.cost() == again.cost()
    assert places.far.any() and places.crossed.any() and places.pairs.any()
