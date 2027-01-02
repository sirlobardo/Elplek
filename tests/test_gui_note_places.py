"""The places of the results beside their components."""

from __future__ import annotations

import os
from itertools import combinations
from math import hypot
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek.gui.layout import TEXT, WIRE, Note, _overlap, note_places  # noqa: E402
from elplek.gui.scene import DiagramScene  # noqa: E402
from elplek.gui.study import Study, run_study  # noqa: E402
from elplek.gui.window import make_application  # noqa: E402
from elplek.sld import read_sld  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
AREA = (100.0, 100.0, 120.0, 120.0)
WANTED = (123.0, 105.0, 153.0, 115.0)


@pytest.fixture(scope="module")
def application():
    return make_application([])


def _gap(a, b) -> float:
    return hypot(max(a[0] - b[2], b[0] - a[2], 0), max(a[1] - b[3], b[1] - a[3], 0))


def test_a_result_stays_where_it_is_wanted() -> None:
    assert note_places([], []) == []
    assert note_places([Note(AREA, WANTED)], []) == [WANTED]
    assert note_places([Note(AREA, WANTED)], [((0.0, 0.0, 9.0, 9.0), TEXT)]) == [WANTED]


def test_a_result_goes_to_another_side_and_not_away() -> None:
    label = ((122.0, 60.0, 180.0, 160.0), TEXT)
    (place,) = note_places([Note(AREA, WANTED)], [label])
    assert _overlap(place, label[0]) == 0 and _gap(place, AREA) <= 3


def test_a_wire_is_covered_rather_than_a_symbol() -> None:
    around = [((90.0, 60.0, 98.0, 160.0), 1.0), ((60.0, 90.0, 160.0, 98.0), 1.0),
              ((60.0, 122.0, 160.0, 130.0), 1.0), ((130.0, 60.0, 131.0, 160.0), WIRE)]  # fmt: skip
    assert note_places([Note(AREA, WANTED)], around) == [WANTED]


def test_what_is_far_away_changes_nothing() -> None:
    near = [((122.0, 60.0, 180.0, 160.0), TEXT), ((90.0, 60.0, 98.0, 160.0), 1.0)]
    far = [((x, y, x + 50, y + 50), 1.0) for x in (900.0, 2000.0) for y in (-800.0, 100.0)]
    notes = [Note(AREA, WANTED), Note((100.0, 124.0, 120.0, 144.0), WANTED)]
    distant = Note((900.0, 900.0, 920.0, 920.0), (923.0, 905.0, 953.0, 915.0))
    assert note_places([*notes, distant], near + far)[:2] == note_places(notes, near)


def test_results_that_want_the_same_place_are_both_at_their_components() -> None:
    below = (100.0, 124.0, 120.0, 144.0)
    notes = [Note(AREA, WANTED), Note(below, WANTED)]
    first, second = note_places(notes, [])
    assert _overlap(first, second) == 0
    assert _gap(first, AREA) < _gap(first, below) and _gap(second, below) < _gap(second, AREA)


@pytest.mark.parametrize(
    ("name", "study"),
    [("lf_tap_changer", Study("load-flow", tap_changers=True)),
     ("relay_coordination", Study("load-flow")),
     ("relay_coordination", Study("dynamic", "le")),
     ("relays_last_cases", Study("dynamic", "le")),
     ("relays_directional_pgq_em_ud", Study("dynamic", "le"))],
)  # fmt: skip
def test_results_cover_neither_each_other_nor_the_labels(application, name, study) -> None:
    diagram = read_sld(CASES / f"{name}.sld")
    result = run_study(diagram, study)
    scene = DiagramScene(diagram)
    scene.show_notes(result.frames[0].notes, result.place, result.frames[0].pieces)
    boxes = []
    for note in scene.notes.values():
        box = note.mapRectToScene(note.boundingRect()).adjusted(-2, 2, 2, -2)
        boxes.append((box.left(), box.top(), box.right(), box.bottom()))
    assert boxes and all(_overlap(a, b) < 1 for a, b in combinations(boxes, 2))
    labels = scene._labels.values()
    assert not [1 for box in boxes for label in labels if _overlap(box, label) >= 1]
