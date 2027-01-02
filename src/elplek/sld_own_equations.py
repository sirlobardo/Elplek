"""The user defined equations of the "PGQ Overcurrent relays" of a diagram, to change them.

A module of the relay has the group of curves 12 and the number of an equation in Elplek's
list: those of the ``.equ`` files of its folder, by default the one that comes with it, and then
those of the file (``AddEquations``, ``skemadef.pas``). For each group of settings the relay also
has the name and the text of the equations, by which Elplek finds those of its folder again
(``FindEquations``). The numbers are therefore good only for Elplek with its own folder.

Elplek writes the equations that relays use, but keeps their numbers, which are other ones when
some of the list are left out. Here the equations that are not used are left out only when an
equation is given to a relay, and the numbers follow.

An equation of the port has one element of a drawing, its text, so that the equation window of
Elplek shows it. The lines about the drawing of an equation of Elplek stay as long as its text
does.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from .relay_curves import USER_EQUATIONS
from .relay_equations import (
    _FUNCTIONS,
    _PLACES,
    _VALUES,
    ELPLEK_EQUATIONS,
    EQUATION_FLAG,
    RelayEquation,
    parse_relay_equation,
)
from .sld import SldComponent, SldDiagram
from .sld_relay_groups import _PARAMETER_SETS, _PGQ, _PGQ_GROUP
from .sld_relays import _EQUATION_LINES, _relay_equation

RELAY = _PGQ[0]
MODULES = ("P", "G", "Q")
_TABLE = 10  # the rows of Elplek's table of names
_INFORMATION = 2 * _PARAMETER_SETS
_NONE = "..."
_WORDS = re.compile(r"(?:\d+\.?\d*|\.\d+)(?:E[+-]?\d{1,4})?|([A-Z][A-Z0-9_]*)", re.IGNORECASE)
_OF_EQUATION = ("12", "13", "14", "15")


def equation_names(text: str) -> tuple[str, ...]:
    """The names in the text of an equation that need a value, each once."""
    found: dict[str, str] = {}
    for match in _WORDS.finditer(text):
        word = match[1]
        if word and word.upper() not in (*_FUNCTIONS, "MOD"):
            found.setdefault(word.upper(), word)
    return tuple(found.values())


def equation_lines(equation: RelayEquation, drawing: Sequence[str] = ()) -> list[str]:
    """The lines of an ``.equ`` file, with those about the drawing or one text for it."""
    rows = [f"{name};{value:.15g}" for name, value in equation.values]
    rows += [";"] * (_TABLE - len(rows))
    lines = ["13", equation.name, "14", equation.text]
    for row in rows:
        lines += ["12", row]
    for title, attribute in _PLACES.items():
        place = getattr(equation, attribute)
        lines += ["15", f"{title};{-1 if place is None else place}"]
    width = 40 + 10 * len(equation.text)
    return lines + list(drawing or (
        "1", "6", "2", f"40;88;{width};120", "3", "0", "4", "16777215", "5", "2", "6", "1",
        "8", equation.text, "9", "Arial;0;16;0", "10", "40;88", "11", "0",
    ))  # fmt: skip


def write_relay_equation(equation: RelayEquation, path: str | Path) -> None:
    """Write an ``.equ`` file. Elplek reads those that are in its folder when it starts."""
    text = "".join(line + "\r\n" for line in equation_lines(equation))
    try:
        contents = text.encode("latin-1")
    except UnicodeEncodeError:
        raise ValueError("The equation has characters that Elplek's file cannot hold") from None
    Path(path).write_bytes(contents)


def _blocks(diagram: SldDiagram) -> list[list[str]]:
    """The lines of the equations of the file, as Elplek reads them."""
    blocks: list[list[str]] = []
    for line in diagram.other_lines:
        if line == EQUATION_FLAG * 2:
            blocks.append([])
        elif line.startswith(EQUATION_FLAG) and blocks:
            blocks[-1].append(line[1:])
    if blocks and blocks[-1][-2:-1] and blocks[-1][-2] in _OF_EQUATION:
        del blocks[-1][-2:]  # Elplek leaves out the last line
    return blocks


@dataclass(frozen=True)
class _Listed:
    """An equation of the list, and its lines in the file, none for one of Elplek's folder."""

    equation: RelayEquation
    lines: tuple[str, ...] = ()


def _listed(diagram: SldDiagram) -> list[_Listed]:
    """Elplek's list, as `elplek.relay_equations.relay_equations` has it."""
    found = {(e.name, e.text): _Listed(e) for e in ELPLEK_EQUATIONS}
    for lines in _blocks(diagram):
        # Elplek skips the lines without text
        equation = parse_relay_equation([line for line in lines if line])
        if equation.name and equation.text:
            found.setdefault((equation.name, equation.text), _Listed(equation, tuple(lines)))
    return list(found.values())


def own_equations(diagram: SldDiagram) -> tuple[RelayEquation, ...]:
    """The equations that the relays can have: Elplek's own, and those of the file."""
    return tuple(one.equation for one in _listed(diagram))


# The place of an equation: the relay, the group of settings or 0 for the one in use, the module
_Place = tuple[int, int, int]


def _numbers(relay: SldComponent) -> dict[tuple[int, int], int]:
    """The number of the equation of each group (0 is the one in use) and module with one."""
    lines: list[tuple[int, Sequence[float | str]]] = [(0, relay.parameters)]
    if len(relay.sections) >= _PARAMETER_SETS:
        lines += enumerate((line.split() for line in relay.sections[:_PARAMETER_SETS]), 1)
    found = {}
    for group, fields in lines:
        for module in range(len(MODULES)):
            if module + 3 < len(fields):
                curves, number = (
                    round(float(str(fields[i]).replace(",", "."))) for i in (module, module + 3)
                )
                if curves == USER_EQUATIONS:
                    found[group, module] = number
    return found


def _used(diagram: SldDiagram, listed: Sequence[_Listed]) -> dict[_Place, _Listed]:
    equations = [one.equation for one in listed]
    found = {}
    for place, relay in enumerate(diagram.components):
        if relay.kind != RELAY:
            continue
        for (group, module), number in _numbers(relay).items():
            one = relay
            if group:  # as if it were the group in use
                parameters = list(relay.parameters)
                parameters[_PGQ_GROUP - 1] = float(group)
                one = replace(relay, parameters=tuple(parameters))
            equation = _relay_equation(one, module, number, equations, ELPLEK_EQUATIONS)
            found[place, group, module] = next(o for o in listed if o.equation is equation)
    return found


def module_equation(diagram: SldDiagram, place: int, module: int) -> RelayEquation | None:
    """The equation of a module of the relay at this place, in its group in use."""
    if diagram.components[place].kind != RELAY:
        return None
    found = _used(diagram, _listed(diagram)).get((place, 0, module))
    return found and found.equation


def _group_in_use(relay: SldComponent) -> int:
    return round(float(relay.parameters[_PGQ_GROUP - 1]))


def _with_number(
    relay: SldComponent, group: int, module: int, number: int, equation: RelayEquation
) -> SldComponent:
    """The relay with an equation in a module of a group, 0 for the parameters in use."""
    if group == 0:
        parameters = list(relay.parameters)
        parameters[module], parameters[module + 3] = float(USER_EQUATIONS), float(number)
        relay, group = replace(relay, parameters=tuple(parameters)), _group_in_use(relay)
        if not 1 <= group <= _PARAMETER_SETS:
            return relay
    elif group <= len(relay.sections) and len(relay.sections) >= _PARAMETER_SETS:
        sections = list(relay.sections)
        fields = sections[group - 1].split()
        fields[module], fields[module + 3] = str(USER_EQUATIONS), str(number)
        sections[group - 1] = "".join(field + "  " for field in fields)
        relay = replace(relay, sections=tuple(sections))
    return _named(relay, group, module, equation)


def _named(
    relay: SldComponent, group: int, module: int, equation: RelayEquation | None
) -> SldComponent:
    """The relay with the name and the text of an equation in its additional information."""
    at = _INFORMATION + _EQUATION_LINES * (group - 1) + 2 * module
    if not 1 <= group <= _PARAMETER_SETS or at + 2 > len(relay.sections):
        return relay
    sections = list(relay.sections)
    named = (_NONE, _NONE) if equation is None else (equation.name, equation.text)
    sections[at : at + 2] = named
    return replace(relay, sections=tuple(sections))


def with_named_equations(diagram: SldDiagram, place: int) -> SldDiagram:
    """The diagram after the numbers of the curves in use of a relay have changed.

    The relay gets the names that belong to them: with that of another equation Elplek would
    go back to it.
    """
    relay = diagram.components[place]
    if relay.kind != RELAY:
        return diagram
    equations = own_equations(diagram)
    numbers = _numbers(relay)
    for module in range(len(MODULES)):
        number = numbers.get((0, module))
        equation = None
        if number is not None:
            equation = equations[min(max(number, 1), len(equations)) - 1]
        relay = _named(relay, _group_in_use(relay), module, equation)
    components = list(diagram.components)
    components[place] = relay
    return replace(diagram, components=tuple(components))


def _with_lines(diagram: SldDiagram, listed: Iterable[_Listed]) -> SldDiagram:
    """The diagram with only these equations in the file."""
    lines = [line for line in diagram.other_lines if not line.startswith(EQUATION_FLAG)]
    last: tuple[str, ...] = ()
    for one in listed:
        if one.lines:
            lines += [EQUATION_FLAG * 2, *(EQUATION_FLAG + line for line in one.lines)]
            last = one.lines
    if last[-2:-1] and last[-2] in _OF_EQUATION:  # Elplek leaves out the last line
        lines += [EQUATION_FLAG + line for line in ("11", "0")]
    return replace(diagram, other_lines=tuple(lines))


def _with_list(diagram: SldDiagram, used: Mapping[_Place, _Listed]) -> SldDiagram:
    """The diagram with these equations for the modules, and with no others in the file."""
    listed = [_Listed(equation) for equation in ELPLEK_EQUATIONS]
    for one in used.values():
        if one not in listed:
            listed.append(one)
    # those that stay are in the order that they had
    before = own_equations(diagram)
    listed.sort(
        key=lambda one: before.index(one.equation) if one.equation in before else len(before)
    )
    components = list(diagram.components)
    for (place, group, module), one in used.items():
        components[place] = _with_number(
            components[place], group, module, listed.index(one) + 1, one.equation
        )
    return _with_lines(replace(diagram, components=tuple(components)), listed)


def check_equation(equation: RelayEquation) -> None:
    """Whether Elplek can keep the equation. That it has a value is not asked here."""
    if not re.search("[A-Za-z]", equation.name):  # as ``AddButClick``
        raise ValueError("The name of an equation needs a letter")
    if not equation.text.strip():
        raise ValueError("The equation is empty")
    if EQUATION_FLAG in equation.name + equation.text or "\n" in equation.name + equation.text:
        raise ValueError(f"An equation cannot have {EQUATION_FLAG}")
    if len(equation.values) > _VALUES:
        raise ValueError(f"An equation has at most {_VALUES} names")
    if equation.current is None:
        raise ValueError("One of the names must be the current I/Is")


def equation_users(diagram: SldDiagram, name: str) -> tuple[int, ...]:
    """The relays that have the equation with this name in one of their groups."""
    used = _used(diagram, _listed(diagram))
    return tuple(dict.fromkeys(place for (place, _, _), one in used.items()
                               if one.equation.name == name))  # fmt: skip


def with_equation(
    diagram: SldDiagram, place: int, module: int, equation: RelayEquation
) -> SldDiagram:
    """The diagram with an equation for a module of a relay, in its group in use.

    An equation of the file with the same name is replaced, for all relays that have it.
    """
    relay = diagram.components[place]
    if relay.kind != RELAY:
        raise ValueError(f"{relay.label} cannot have an equation")
    check_equation(equation)
    listed = _listed(diagram)
    used = _used(diagram, listed)
    if equation in ELPLEK_EQUATIONS:
        new = _Listed(equation)
    elif equation.name in [one.name for one in ELPLEK_EQUATIONS]:
        raise ValueError(f"{equation.name} is an equation of Elplek; another one needs a new name")
    else:
        old = next((one for one in listed if one.equation == equation), None)
        same = [one for one in listed if one.equation.name == equation.name]
        if old is not None and same == [old]:
            new = old
        else:
            drawing = ()
            if len(same) == 1 and same[0].equation.text == equation.text:
                lines = same[0].lines
                pairs = zip(lines[::2], lines[1::2])
                drawing = [part for pair in pairs if pair[0] not in _OF_EQUATION for part in pair]
            new = _Listed(equation, tuple(equation_lines(equation, drawing)))
            used = {key: new if one in same else one for key, one in used.items()}
            diagram = _in_place_of(diagram, same, new)
    group = _group_in_use(relay)
    used[place, 0, module] = new
    if 1 <= group <= _PARAMETER_SETS:
        used[place, group, module] = new
    return _with_list(diagram, used)


def _in_place_of(diagram: SldDiagram, old: Sequence[_Listed], new: _Listed) -> SldDiagram:
    """The file with an equation where the first one of ``old`` was, for its place in the list."""
    return _with_lines(
        diagram,
        [new if one == old[0] else one for one in _listed(diagram) if one not in old[1:]],
    ) if old else diagram  # fmt: skip


def equations_of(diagram: SldDiagram, places: Sequence[int]) -> tuple[str, ...]:
    """The lines of the file about its equations, if one of these relays has one of them."""
    used = _used(diagram, _listed(diagram))
    if not any(place in places and one.lines for (place, _, _), one in used.items()):
        return ()
    return tuple(line for line in diagram.other_lines if line.startswith(EQUATION_FLAG))


def with_equations_of(
    diagram: SldDiagram, other: SldDiagram
) -> tuple[SldDiagram, SldDiagram]:
    """Both diagrams with one list of equations, before the second one is put into the first.

    The equations that relays of ``other`` have are added, and its relays get their numbers.
    """
    brought = _used(other, _listed(other))
    if not brought:
        return diagram, other
    here = {(one.equation.name, one.equation.text): one for one in _listed(diagram)}
    brought = {
        key: here.setdefault((one.equation.name, one.equation.text), one)
        for key, one in brought.items()
    }
    listed = list(here.values())
    components = list(other.components)
    for (place, group, module), one in brought.items():
        components[place] = _with_number(
            components[place], group, module, listed.index(one) + 1, one.equation
        )
    other = replace(other, components=tuple(components))
    return _with_lines(diagram, listed), _with_lines(other, ())
