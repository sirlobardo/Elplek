"""Changes to several components at once, and the symbols that some kinds can have.

This does not use Qt. As in `edit`, each change gives a new diagram, or none at all if one of
the components cannot have it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

from ..sld import SldComponent, SldDiagram
from .edit import _changed, change_parameter
from .language import tr
from .settings import MUTUAL, SUMMING_TRANSFORMER, TEXT, Table, table, value

VARIES = "varies"  # shown where the components have different values

# the additional parameter of a component is the number of its symbol (``ChangeBreakerSymbol``,
# ``ChangeWireSymbol``, ``ChangeTrLineSymbol`` and ``ChangeSymbolSymbol``); the names are ours
SYMBOLS: dict[str, dict[int, str]] = {
    "wire": {0: "Solid", 1: "Dashed", 2: "Dotted"},
    "Transmission line/km": {0: "Overhead line", 1: "Cable"},
    "Breaker": {
        0: "With a cross", 1: "Square", 2: "Withdrawable", 3: "Without a cross", 4: "Arc",
    },
    "breaker-2": {
        1: "Filled", 2: "Switch in a box", 3: "Motor switch", 4: "Bridged contacts", 5: "Fuse",
        6: "Lamp", 7: "One quarter", 8: "Two quarters", 9: "Two quarters and a mark",
        10: "Diagonal", 11: "Filled middle", 12: "Converter", 13: "Two squares",
        14: "Two squares, withdrawable", 15: "Two circles", 16: "Crossed box",
        17: "Circles in a box", 18: "Recloser",
    },
}  # fmt: skip


def symbol_of(component: SldComponent) -> int:
    """The number in `SYMBOLS` of what Elplek draws for a component."""
    number, kind = component.extra_parameter, component.kind
    if kind == "wire":
        return number if number in (0, 2) else 1
    if kind == "Transmission line/km":
        return int(number != 0)
    if kind == "Breaker":
        return number if 0 <= number <= 3 else 4
    return number if number in SYMBOLS[kind] else 1


def change_symbol(diagram: SldDiagram, places: Sequence[int], number: int) -> SldDiagram:
    """Give those of these components that have such a symbol another one."""
    components = list(diagram.components)
    for place in places:
        if number in SYMBOLS.get(components[place].kind, ()):
            components[place] = replace(components[place], extra_parameter=number)
    return replace(diagram, components=tuple(components))


def kinds(diagram: SldDiagram, places: Sequence[int]) -> dict[str, int]:
    """How many there are of each kind, the wires last."""
    found = Counter(diagram.components[place].kind for place in places)
    return dict(sorted(found.items(), key=lambda item: item[0] == "wire"))


def of_kind(diagram: SldDiagram, kind: str, places: Sequence[int] | None = None) -> list[int]:
    chosen = range(len(diagram.components)) if places is None else places
    return [place for place in chosen if diagram.components[place].kind == kind]


def with_parameters(diagram: SldDiagram, places: Sequence[int]) -> tuple[int, ...]:
    """The components whose parameters can be changed together: those of the only kind here
    that has any, or none."""
    found = [place for place in places if table(diagram, place).rows]
    alike = len({diagram.components[place].kind for place in found}) == 1
    return tuple(found) if alike else ()


def shared_table(
    diagram: SldDiagram, places: Sequence[int], scenario: str | None = None
) -> Table:
    """The lines that the tables of all these components have."""
    if not places:
        return Table((), ())
    first, *others = (table(diagram, place, scenario) for place in places)
    if any(other.columns != first.columns for other in others):
        return Table((), ())
    return Table(first.columns, tuple(
        row for row in first.rows if all(row in other.rows for other in others)
    ))  # fmt: skip


def shared_value(diagram: SldDiagram, places: Sequence[int], key: str) -> str:
    texts = {value(diagram, place, key) for place in places}
    return texts.pop() if len(texts) == 1 else tr(VARIES)


def change_parameters(
    diagram: SldDiagram, places: Sequence[int], key: str, text: str
) -> SldDiagram:
    """Give a parameter of all these components the same value."""
    for place in places:
        if value(diagram, place, key) == text:  # not to round it
            continue
        try:
            diagram = change_parameter(diagram, place, key, text)
        except (ValueError, NotImplementedError) as error:
            if len(places) == 1:
                raise
            label = diagram.components[place].label
            raise type(error)(f"{label}: {error}" if label else str(error)) from error
    return diagram


def can_copy_parameters(component: SldComponent) -> bool:
    """A text has none, and those of a summing current transformer belong to those it adds."""
    return bool(component.parameters) and component.kind not in (TEXT, SUMMING_TRANSFORMER)


def paste_parameters(
    diagram: SldDiagram, places: Sequence[int], source: SldComponent
) -> tuple[SldDiagram, int]:
    """Give those of the kind of ``source`` all its parameters, and tell how many they are.

    They keep their label, place, color, symbol and whether they are in use.
    """
    found = of_kind(diagram, source.kind, places)
    if not found:
        raise ValueError(f"The parameters are those of a {source.kind}, and none is selected")
    for place in found:
        old = diagram.components[place]
        if old.kind == MUTUAL and old["p1"] != source["p1"]:
            raise ValueError("The mutual impedances do not have the same number of lines")
        new = replace(
            old, parameters=source.parameters, sections=source.sections,
            reference_voltage=source.reference_voltage, reference_power=source.reference_power,
        )  # fmt: skip
        if old.kind not in SYMBOLS:  # of a distance relay it chooses the group
            new = replace(new, extra_parameter=source.extra_parameter)
        diagram = _changed(diagram, place, new)
    return diagram, len(found)
