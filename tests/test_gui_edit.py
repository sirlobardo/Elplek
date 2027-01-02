"""Changes of a diagram and their file, without Qt."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from elplek.gui import edit
from elplek.gui.parameters import MEANINGS
from elplek.sld import connect_sld, read_sld
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"


@pytest.fixture
def diagram():
    return read_sld(CASES / "relay_coordination.sld")


def _place(diagram, label: str) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.label == label)


def test_the_meanings_are_of_parameters_that_exist() -> None:
    for kind, meanings in MEANINGS.items():
        assert set(meanings) <= set(SLD_PARAMETERS[kind][0]), kind


def test_a_parameter_is_changed_in_a_new_diagram(diagram) -> None:
    place = _place(diagram, "B2")
    before = diagram.components[place]
    changed = edit.change_parameter(diagram, place, "Vn", " 10500,1234 ")
    assert changed.components[place]["Vn"] == 10500.1  # six digits, as in the file
    assert diagram.components[place] is before
    others = [i for i in range(len(diagram.components)) if i != place]
    assert all(changed.components[i] is diagram.components[i] for i in others)


@pytest.mark.parametrize("text", ["", "ten", "1e39", "nan", "inf", "1 000"])
def test_what_is_not_a_number_is_refused(diagram, text: str) -> None:
    with pytest.raises(ValueError, match="number"):
        edit.change_parameter(diagram, _place(diagram, "B2"), "Vn", text)


def test_a_text_parameter_keeps_its_spaces(diagram) -> None:
    place = _place(diagram, "T1")
    changed = edit.change_parameter(diagram, place, "name_1", "my curve")
    assert changed.components[place]["name_1"] == "my curve"


def test_labels_that_the_file_cannot_hold_are_refused(diagram) -> None:
    place = _place(diagram, "B2")
    assert edit.change_label(diagram, place, " Bus é ").components[place].label == "Bus é"
    assert edit.change_label(diagram, place, "").components[place].label == "."
    for label in ("a;b", "\N{GREEK SMALL LETTER ALPHA}", "a\nb"):
        with pytest.raises(ValueError, match="cannot hold"):
            edit.change_label(diagram, place, label)


def test_a_change_that_cannot_be_saved_is_refused(diagram) -> None:
    for wrong in ("Ω", "10 €", "a – b"):
        last = diagram.components[-1]
        texts = replace(last, descriptions=(wrong, *last.descriptions[1:]))
        for after in (
            replace(diagram, components=(*diagram.components[:-1], texts)),
            replace(diagram, other_lines=(*diagram.other_lines, "}" + wrong)),
            replace(diagram, title=wrong),
        ):
            with pytest.raises(ValueError, match="cannot hold"):
                edit.check_change(diagram, after)
    edit.check_change(diagram, replace(diagram, title="é ±", components=diagram.components[1:]))


def test_a_wire_out_of_use_does_not_connect(diagram) -> None:
    place = next(i for i, c in enumerate(diagram.components) if c.status == "wire")
    out = edit.change_use(diagram, place, False)
    assert (out.components[place].status, out.components[place].in_use) == ("nowire", False)
    assert connect_sld(out) != connect_sld(diagram)
    assert edit.change_use(out, place, True) == diagram


@pytest.mark.parametrize(
    ("label", "statuses"), [("Q1", ("wire", "Breaker")), ("Q2", ("breaker-2", "open"))]
)
def test_a_breaker_is_opened_and_closed(label: str, statuses: tuple[str, str]) -> None:
    diagram = read_sld(CASES / "iec_auxiliary_breakers.sld")
    place = _place(diagram, label)
    closed = edit.change_breaker(diagram, place, True)
    opened = edit.change_breaker(closed, place, False)
    assert (closed.components[place].status, opened.components[place].status) == statuses
    assert edit.is_closed(closed.components[place])
    assert not edit.is_closed(opened.components[place])
    assert connect_sld(opened) != connect_sld(closed)
    unused = edit.change_use(closed, place, False)
    assert edit.is_closed(unused.components[place])
    assert edit.change_use(unused, place, True) == closed
    bus = next(i for i, c in enumerate(diagram.components) if c.kind == "bus")
    with pytest.raises(ValueError, match="cannot be opened"):
        edit.change_breaker(diagram, bus, False)


def test_a_changed_diagram_is_saved_and_read_again(diagram, tmp_path) -> None:
    place = _place(diagram, "B2")
    changed = edit.change_parameter(diagram, place, "Vn", "12345")
    changed = edit.change_label(changed, place, "New bus")
    file = tmp_path / "new.sld"
    file.write_text("old")
    assert edit.save_diagram(changed, file) == file.read_bytes()
    assert read_sld(file).components == changed.components
    assert [path.name for path in tmp_path.iterdir()] == ["new.sld"]


def test_a_diagram_that_cannot_be_saved_leaves_the_file(diagram, tmp_path, monkeypatch) -> None:
    file = tmp_path / "new.sld"
    file.write_text("old")
    for title in ("\N{GREEK SMALL LETTER ALPHA}", "two\r\nlines"):
        with pytest.raises(ValueError):
            edit.save_diagram(replace(diagram, title=title), file)

    def fail(*_):
        raise PermissionError("in use")

    monkeypatch.setattr(edit.os, "replace", fail)
    with pytest.raises(PermissionError):
        edit.save_diagram(diagram, file)
    assert file.read_text() == "old"
    assert [path.name for path in tmp_path.iterdir()] == ["new.sld"]


@pytest.mark.parametrize("file", sorted(CASES.glob("*.sld")), ids=lambda file: file.stem)
def test_every_reference_diagram_can_be_saved(file: Path, tmp_path) -> None:
    diagram = read_sld(file)
    edit.save_diagram(diagram, tmp_path / file.name)
    saved = read_sld(tmp_path / file.name)
    assert not edit.losses(saved)
    rounded = any("six digits" in loss for loss in edit.losses(diagram))
    assert (saved.components == diagram.components) != rounded
