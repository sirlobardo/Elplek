"""The free drawings and the notes in the files of Elplek."""

from __future__ import annotations

from pathlib import Path

import pytest

from elplek.sld import parse_sld, read_sld
from elplek.sld_drawings import (
    DIRECTIONS,
    SHAPES,
    SldDrawing,
    drawing_lines,
    drawings,
    parse_drawings,
    with_drawings,
)
from elplek.sld_notes import relay_note, with_relay_note
from elplek.sld_write import format_sld

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
CASE = CASES / "relay_coordination.sld"
DISTANCE = CASES / "relay_parameter_groups_distance.sld"


def test_a_drawing_has_the_lines_that_elplek_writes() -> None:
    # as `OneElementToList` of `drawmenu.pas` puts them
    arrow = SldDrawing("arrow", (10, 20), (90, 60), color="#FF0000", width=3, direction="down")
    assert drawing_lines([arrow]) == [
        "1", "5", "2", "10;20;90;60", "3", "255", "4", "16777215", "5", "3", "6", "2",
        "10", "10;20",
    ]  # fmt: skip
    text = SldDrawing("text", (0, 0), (40, 20), text="two\nlines", bold=True, italic=True,
                      font="Times New Roman", size=12, text_color="#0000FF")  # fmt: skip
    assert drawing_lines([text])[12:] == [
        "8", "two\nlines", "9", "Times New Roman;3;12;16711680", "10", "0;0"
    ]


@pytest.mark.parametrize(
    "start, end, number",
    [((0, 0), (9, 9), "0"), ((0, 9), (9, 0), "1"), ((9, 0), (0, 9), "2"), ((9, 9), (0, 0), "3")],
)
def test_a_line_keeps_the_way_it_was_drawn(start, end, number) -> None:
    lines = drawing_lines([SldDrawing("line", start, end)])
    assert lines[lines.index("7", 12) + 1] == number
    assert parse_drawings(lines)[0].start == start


@pytest.mark.parametrize("ends", ["\r\n", "\n"])
def test_drawings_are_read_as_they_were_written(ends) -> None:
    drawn = [SldDrawing(shape, (8, 16), (80, 160), origin=(8, 16)) for shape in SHAPES[:-1]]
    drawn += [
        SldDrawing("text", (0, 0), (50, 50), direction=way, origin=(3, 4),
                   text="first\n2\n;\n\n^ last")  # fmt: skip
        for way in DIRECTIONS
    ]
    diagram = with_drawings(read_sld(CASE), drawn)
    again = parse_sld(format_sld(diagram).replace("\r\n", ends))
    assert again == diagram and not again.ignored_lines
    assert drawings(again) == tuple(drawn)


def test_what_is_wrong_in_a_drawing_is_left_out() -> None:
    lines = ["1", "9", "2", "1;2;3;4", "1", "1", "2", "a;b", "3", "-16777201", "5", "x"]
    (one,) = parse_drawings(lines)
    assert one == SldDrawing("rectangle", (0, 0), (0, 0), direction="up")
    assert parse_drawings(["2", "1;2;3;4"]) == ()


def test_a_drawing_of_a_file_that_elplek_cannot_write_is_refused() -> None:
    with pytest.raises(ValueError, match="≥"):
        with_drawings(read_sld(CASE), [SldDrawing("text", (0, 0), (9, 9), text="I ≥ 5")])


def test_an_arrow_points_in_its_direction() -> None:
    tips = {way: SldDrawing("arrow", (0, 0), (40, 80), direction=way).corners()[0]
            for way in DIRECTIONS}  # fmt: skip
    assert tips == {"up": (20, 0), "right": (40, 40), "down": (20, 80), "left": (0, 40)}
    triangle = SldDrawing("triangle", (0, 0), (40, 80), direction="left")
    assert set(triangle.corners()) == {(40, 0), (40, 80), (0, 40)}


def test_the_notes_of_a_distance_relay() -> None:
    diagram = read_sld(DISTANCE)
    place, relay = next(
        (i, c) for i, c in enumerate(diagram.components) if c.kind == "Mho distance relay"
    )
    assert relay_note(relay) == ""
    noted = with_relay_note(relay, "first\nsecond\n\n")
    assert noted.descriptions[4] == "first\xa3second\xa3"  # `NotesMemoKeyUp`, `distance.pas`
    components = list(diagram.components)
    components[place] = noted
    again = parse_sld(format_sld(diagram.__class__(**{**vars(diagram),
                                                      "components": tuple(components)})))
    assert relay_note(again.components[place]) == "first\nsecond"
    assert with_relay_note(noted, "") == with_relay_note(relay, "")
    with pytest.raises(ValueError, match=";"):
        with_relay_note(relay, "one; two")


def test_the_notes_of_a_combined_relay_are_its_comments() -> None:
    relay = next(c for c in read_sld(CASE).components if c.kind == "PGQ Overcurrent relay")
    noted = with_relay_note(relay, "one; two\nthree")
    assert noted.comments == ("one; two", "three")
    assert relay_note(noted) == "one; two\nthree"
    other = next(c for c in read_sld(CASE).components if c.kind == "bus")
    with pytest.raises(ValueError, match="no notes"):
        with_relay_note(other, "x")
