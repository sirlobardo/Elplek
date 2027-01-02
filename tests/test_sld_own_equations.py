"""Own equations as the curves of relays: Elplek's list, the numbers and the names."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from elplek.relay_equations import (
    ELPLEK_EQUATIONS,
    RelayEquation,
    parse_relay_equation,
    read_relay_equation,
)
from elplek.sld import parse_sld, read_sld
from elplek.sld_own_equations import (
    RELAY,
    equation_lines,
    equation_names,
    equation_users,
    equations_of,
    module_equation,
    own_equations,
    with_equation,
    with_equations_of,
    with_named_equations,
    write_relay_equation,
)
from elplek.sld_relay_characteristics import sld_relay_characteristics
from elplek.sld_write import format_sld

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
NEW = RelayEquation(
    "Own", "TM*A/(M^P-1)+K", (("TM", 1.0), ("A", 0.14), ("M", 2.0), ("P", 0.02), ("K", 0.0)),
    current=2, multiplier=0, adder=4,
)  # fmt: skip


@pytest.fixture(scope="module")
def diagram():
    return read_sld(CASES / "sld" / "relay_equations.sld")


def _relays(diagram) -> list[int]:
    return [i for i, c in enumerate(diagram.components) if c.kind == RELAY]


def _in_use(diagram) -> dict:
    return {
        (place, module): module_equation(diagram, place, module)
        for place in _relays(diagram) for module in range(3)
    }  # fmt: skip


def _points(diagram) -> list:
    return [curve.points for curve in sld_relay_characteristics(diagram)]


def test_the_names_of_an_equation() -> None:
    assert equation_names("a*Td/(M^P-1E2)+2.5e-3*sqrt(A) mod K1") == ("a", "Td", "M", "P", "K1")
    assert equation_names("") == ()


def test_the_lines_are_those_of_an_equation_file(tmp_path) -> None:
    assert parse_relay_equation(equation_lines(NEW)) == NEW
    write_relay_equation(NEW, tmp_path / "own.equ")
    assert read_relay_equation(tmp_path / "own.equ") == NEW
    # as Elplek writes its own one, but for the drawing
    lines = (CASES / "equations" / "Alpha.equ").read_text(encoding="latin-1").splitlines()
    alpha = parse_relay_equation(lines)
    ours = equation_lines(alpha)
    kinds = lines[::2]
    assert ours[::2][:15] == kinds[:15] and ours[24:30] == lines[24:30]
    with pytest.raises(ValueError, match="characters"):
        write_relay_equation(replace(NEW, name="Ω own"), tmp_path / "x.equ")
    assert not (tmp_path / "x.equ").exists()


def test_a_new_equation_keeps_the_others(diagram) -> None:
    before, place = _in_use(diagram), _relays(diagram)[1]
    changed = parse_sld(format_sld(with_equation(diagram, place, 2, NEW)))
    after = _in_use(changed)
    assert after.pop((place, 2)) == NEW
    before.pop((place, 2))
    assert after == before  # with other numbers, since one is not used any more
    assert equation_users(changed, "Own") == (place,)
    assert NEW in own_equations(changed) and own_equations(changed)[0] == ELPLEK_EQUATIONS[0]
    # the group in use has it too, and the text by which Elplek finds those of its folder
    relay = changed.components[place]
    group = round(relay["p88"])
    assert relay.sections[group - 1].split()[2] == "12"
    at = 12 + 6 * (group - 1) + 4
    assert relay.sections[at : at + 2] == ("Own", NEW.text)
    assert len(_points(changed)) == len(_points(diagram))


def test_the_last_line_that_elplek_leaves_out(diagram) -> None:
    changed = with_equation(diagram, _relays(diagram)[0], 0, NEW)
    lines = [line for line in changed.other_lines if line[0] == "\xbd"]
    assert lines[-2:] == ["\xbd11", "\xbd0"]
    assert own_equations(changed)[-1] == NEW


def test_the_same_name_replaces_an_equation(diagram) -> None:
    one, two = _relays(diagram)[:2]
    both = with_equation(with_equation(diagram, one, 0, NEW), two, 1, NEW)
    slower = replace(NEW, values=(*NEW.values[:1], ("A", 0.5), *NEW.values[2:]))
    changed = with_equation(both, one, 0, slower)
    assert module_equation(changed, two, 1) == module_equation(changed, one, 0) == slower
    assert [e.name for e in own_equations(changed)].count("Own") == 1
    other = with_equation(changed, one, 0, replace(NEW, text="TM*A/(M^P-1)*2+K"))
    assert module_equation(other, two, 1).text == "TM*A/(M^P-1)*2+K"
    assert len(own_equations(other)) == len(own_equations(both))


def test_the_equation_of_elplek(diagram) -> None:
    place = _relays(diagram)[0]
    changed = with_equation(diagram, place, 0, ELPLEK_EQUATIONS[0])
    assert changed.components[place]["p4"] == 1
    assert module_equation(changed, place, 0) is ELPLEK_EQUATIONS[0]
    with pytest.raises(ValueError, match="needs a new name"):
        with_equation(diagram, place, 0, replace(ELPLEK_EQUATIONS[0], text="M"))
    # another number is not taken back by the name of the old equation
    components = list(changed.components)
    parameters = list(components[place].parameters)
    parameters[3] = 2.0
    components[place] = replace(components[place], parameters=tuple(parameters))
    renamed = with_named_equations(replace(changed, components=tuple(components)), place)
    assert module_equation(renamed, place, 0) == own_equations(changed)[1]


def test_relays_of_another_diagram_bring_their_equations(diagram) -> None:
    place = _relays(diagram)[0]
    other = with_equation(diagram, place, 0, NEW)
    copied = replace(other, components=(other.components[place],),
                     other_lines=equations_of(other, [place]))  # fmt: skip
    here, brought = with_equations_of(diagram, copied)
    assert _in_use(here) == _in_use(diagram)
    whole = replace(here, components=(*here.components, *brought.components))
    last = len(whole.components) - 1
    assert [module_equation(whole, last, m) for m in range(3)] == [
        module_equation(other, place, m) for m in range(3)
    ]
    line = next(i for i, c in enumerate(diagram.components) if c.kind != RELAY)
    assert equations_of(diagram, [line]) == ()


@pytest.mark.parametrize(
    ("changes", "text"),
    [
        ({"name": "12"}, "needs a letter"),
        ({"text": " "}, "is empty"),
        ({"current": None}, "must be the current"),
        ({"text": "M\xbd"}, "cannot have"),
        ({"values": NEW.values * 5}, "at most 20"),
    ],
)
def test_what_elplek_cannot_keep(diagram, changes, text) -> None:
    with pytest.raises(ValueError, match=text):
        with_equation(diagram, _relays(diagram)[0], 0, replace(NEW, **changes))
