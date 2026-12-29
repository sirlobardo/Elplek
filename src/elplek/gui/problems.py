"""What is not connected in a diagram, and which components a message is about, without Qt."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from ..sld import SldComponent, SldDiagram, connect_sld
from ..sld_voltage_levels import sld_wrong_voltages
from .draw import Point, direction
from .edit import BREAKERS, is_closed
from .follow import Box, _box, _touch
from .language import tr
from .near import Near
from .settings import COMBINED, CURRENT_TRANSFORMERS, DISTANCE, MUTUAL

_SOURCES = ("Feeder", "Generator")
_ONE_TERMINAL = (
    *_SOURCES, "Synch.Motor", "Asynchronous Motor or Generator", "Load", "Unsymmetrical load",
    "Grounding Impedance", "Ground", "Terminating Star", "Short Circuit", "Voltmeter",
)  # fmt: skip
# without anything else they are only a drawing
_NO_EQUIPMENT = ("wire", "bus", "Short Circuit", "Voltmeter", *BREAKERS, *CURRENT_TRANSFORMERS)
_THREE_TERMINALS = ("Three-winding transformer", "Autotrafo")
_NOT_CONNECTED = ("Text", "Ground current trafo", *COMBINED, *DISTANCE)  # or not always
_PARAMETERS = re.compile(
    r"\b(voltage|power|current|tensão|potência|corrente) (V[123n]|Vpp|P|Io1)\b"
)


def terminals(component: SldComponent) -> tuple[Point, ...]:
    """The points of a component that are there to be connected."""
    kind, points = component.kind, component.points
    if kind in _NOT_CONNECTED or kind.startswith("relay"):
        return ()
    if kind == MUTUAL:  # five for each line, of which two are its ends
        return tuple(point for i, point in enumerate(points) if i % 5 < 2)
    return points[: 1 if kind in _ONE_TERMINAL else 3 if kind in _THREE_TERMINALS else 2]


def loose_ends(components: Sequence[SldComponent]) -> list[Point]:
    """Terminals that touch nothing, and the ends of wires that lead nowhere.

    A wire that goes on a little behind a connection leads somewhere.
    """
    parts: Near[tuple[int, Box]] = Near()
    for place, component in enumerate(components):
        if component.in_use:
            points = component.points
            line = direction(component)
            for box in [_box(*points[:2])] if line else [_box(point) for point in points]:
                parts.add(box, (place, box))
    found = []
    for place, component in enumerate(components):
        if not component.in_use or component.kind == "bus":
            continue
        ends = terminals(component)

        def touching(here: Box) -> int:
            return sum(index != place and _touch(here, box) for index, box in parts.around(here))

        free = [end for end in ends if not touching(_box(end))]
        if free and component.kind == "wire" and touching(_box(*ends)) > 1:
            continue
        found += free
    return found


def unsupplied(diagram: SldDiagram, breakers: bool = True) -> tuple[int, ...]:
    """The components in use that no feeder or generator is connected to.

    Without ``breakers`` the open ones count as closed, so that what is left has no
    connection at all.
    """
    nodes = connect_sld(diagram)
    group: dict[int, int] = {}

    def first(node: int) -> int:
        while group.setdefault(node, node) != node:
            node = group[node]
        return node

    found: list[tuple[int, int]] = []  # places, each with one of its nodes
    supplied = set()
    for place, component in enumerate(diagram.components):
        if not component.in_use or not terminals(component):
            continue
        own = nodes[place]
        # each line of a mutual impedance is by itself; the nodes inside belong to it
        size = 5 if component.kind == MUTUAL else max(len(own), 1)
        for begin in range(0, len(own), size):
            line = [node for node in own[begin : begin + size] if node]  # not 0, the earth
            if not line:
                continue
            found.append((place, line[0]))
            if component.kind in _SOURCES:
                supplied.add(line[0])
            opened = component.kind in BREAKERS and not is_closed(component)
            if not (opened and breakers):
                for node in line[1:]:
                    group[first(node)] = first(line[0])
    with_source = {first(node) for node in supplied}
    fed = {place for place, node in found if first(node) in with_source}
    apart: dict[int, list[int]] = {}
    for place, node in found:
        if place not in fed:
            apart.setdefault(first(node), []).append(place)
    kinds = diagram.components
    return tuple(sorted({
        place for places in apart.values() for place in places
        if any(kinds[p].kind not in _NO_EQUIPMENT for p in places)
    }))  # fmt: skip


@dataclass(frozen=True)
class Named:
    """A component in a text: which one, and where its label is."""

    place: int
    start: int
    end: int


def named(diagram: SldDiagram, text: str) -> list[Named]:
    """The components whose labels are in a message of a calculation.

    What follows a colon tells what is wrong with them, with the names of parameters.
    """
    text = text.partition(":")[0]
    hidden = [match.span() for match in _PARAMETERS.finditer(text)]
    found: list[Named] = []
    labels = {}
    for place, component in enumerate(diagram.components):
        if component.label not in ("", ".") and not component.label.isdigit():
            labels.setdefault(component.label, place)
    for label in sorted(labels, key=len, reverse=True):
        for match in re.finditer(rf"(?<![\w.]){re.escape(label)}(?![\w])", text):
            start, end = match.span()
            taken = [*hidden, *((n.start, n.end) for n in found)]
            if not any(start < b and a < end for a, b in taken):
                found.append(Named(labels[label], start, end))
    return sorted(found, key=lambda n: n.start)


_LINE_REACTANCES = (0.01, 1.5)  # ohm/km
_LARGEST_SUSCEPTANCE = 1e-3  # S/km, some times that of a cable
_REACTANCES = (0.005, 1.5)  # of the nominal impedance
_NO_POWER = 100.0  # VA; new components have 1 VA
_PER_UNIT = {
    **dict.fromkeys(
        ("Transformator", "Transformator Y D", "Transformator D Y", "Transformator D D"),
        ("X", "V1"),
    ),
    **dict.fromkeys(("Generator", "Synch.Motor"), ('X"', "Vn")),
}
_LISTED = 6  # so many components are named, and the others are counted
_NO_FAULT_PLACE = re.compile("Unknown fault bus|nothing in use is connected to the fault")
_NO_SOLUTION = re.compile("[Ss]ingular|no connection to a source|did not converge")


def bridged(diagram: SldDiagram) -> tuple[int, ...]:
    """The lines, transformers and impedances whose two ends are joined in the drawing."""
    nodes = connect_sld(diagram)
    found = []
    for place, component in enumerate(diagram.components):
        if (
            not component.in_use
            or component.kind in (*_NO_EQUIPMENT, *_NOT_CONNECTED, *_ONE_TERMINAL)
            or len(terminals(component)) < 2
        ):
            continue
        size = 5 if component.kind == MUTUAL else max(len(nodes[place]), 1)
        for begin in range(0, len(nodes[place]), size):
            first, second = nodes[place][begin : begin + 2]
            if first and first == second:  # not 0, the earth
                found.append(place)
                break
    return tuple(found)


def unusual_values(diagram: SldDiagram) -> list[str]:
    """Data far from those of any real line or machine, as after an error of the unit.

    The limits are wide. The lines of the reference diagrams have from 0.077 to 1 ohm/km, their
    transformers from 2.5 to 116 % and their machines a subtransient reactance from 5 to 20 %.
    A line of 1 km may have the values of the whole line in place of those per kilometre.
    """
    lines = []
    for place, component in enumerate(diagram.components):
        if not component.in_use:
            continue
        name = _named_together(diagram, [place])
        if component.kind == "Transmission line/km":
            length, reactance = float(component["len"]), float(component["X"])
            if length <= 0:
                lines.append(f"The length of {name} is {length:.6g} km")
            elif length != 1 and reactance > _LINE_REACTANCES[1]:
                lines.append(f"The reactance of {name} is {reactance:.6g} Ω/km, more than any real "
                             "line has: is it that of the whole line?")  # fmt: skip
            elif length != 1 and reactance < _LINE_REACTANCES[0]:
                lines.append(f"The reactance of {name} is {reactance:.6g} Ω/km, less than any real "
                             "line has")  # fmt: skip
            if length != 1 and (susceptance := float(component["S"])) > _LARGEST_SUSCEPTANCE:
                lines.append(f"The susceptance of {name} is {susceptance:.6g} S/km, more than any "
                             "real line has")  # fmt: skip
            continue
        reactance, voltage = _PER_UNIT.get(component.kind, ("", ""))
        if not reactance:
            continue
        power, nominal = float(component["VAn"]), float(component[voltage])
        if power <= _NO_POWER or nominal <= 0:  # the nominal power is not given
            continue
        share = float(component[reactance]) * power / nominal**2
        if not _REACTANCES[0] <= abs(share) <= _REACTANCES[1]:
            lines.append(f"The reactance {reactance} of {name} is {100 * share:.3g} % of its nominal "
                         f"impedance: check {reactance}, {voltage} and VAn")  # fmt: skip
    return lines


def drawing_errors(diagram: SldDiagram, loads: bool = True) -> list[str]:
    """What is probably a slip in the diagram, although it can be calculated.

    Without ``loads`` their voltages are not looked at, as IEC 60909 does not use them.
    """
    lines = []
    if places := bridged(diagram):
        lines.append(f"Both ends of {_named_together(diagram, places)} are at the same point of "
                     "the network: a wire, a bus or a closed breaker joins them")  # fmt: skip
    wrong = [
        entry for entry in sld_wrong_voltages(diagram)
        if loads or diagram.components[entry[0]].kind != "Load"
    ]  # fmt: skip
    values = []
    for place, name, own, there in wrong:
        values.append(f"The voltage {name} of {_named_together(diagram, [place])} is "
                     f"{own:.6g} V, but the network has {there:.6g} V there")  # fmt: skip
    values += unusual_values(diagram)
    if len(values) > _LISTED:
        values[_LISTED:] = [f"{len(values) - _LISTED} more values are unusual"]
    return lines + values


def _named_together(diagram: SldDiagram, places: Sequence[int]) -> str:
    """The names of these components in a sentence."""
    components = diagram.components
    chosen = [place for place in places if components[place].kind != "wire"]
    names = list(dict.fromkeys(
        c.label if c.label not in ("", ".") else tr(f"a {c.kind.lower()}")
        for c in (components[place] for place in chosen)
    )) or [tr("a wire")]  # fmt: skip
    if len(names) > _LISTED:
        names[_LISTED:] = [tr(f"{len(names) - _LISTED} more")]
    return tr(" and ").join(filter(None, (", ".join(names[:-1]), names[-1])))


def no_source(diagram: SldDiagram, places: Sequence[int]) -> str:
    """Tells which components have no source."""
    return tr(f"No feeder or generator is connected to {_named_together(diagram, places)}")


@dataclass(frozen=True)
class Problem:
    """Why there are no results, and the components to look at."""

    lines: tuple[str, ...]
    places: tuple[int, ...] = ()


def explain(diagram: SldDiagram, error: str) -> Problem:
    """Tell what an error of a calculation is about.

    When the equations of a network have no solution, the calculation does not know why. What
    is not connected can be the reason, and is told as something to look at.
    """
    places = tuple(dict.fromkeys(name.place for name in named(diagram, error)))
    if places:
        return Problem((error,), places)
    at_fault, no_solution = _NO_FAULT_PLACE.search(error), _NO_SOLUTION.search(error)
    if not at_fault and not no_solution:
        return Problem((error,))
    apart, loose = unsupplied(diagram), loose_ends(diagram.components)
    if at_fault:
        lines = ["The fault is at a part of the diagram that is not connected to a source"
                 if apart else error]  # fmt: skip
    elif "ingular" in error:
        lines = ["The equations of the network have no solution"]
    else:
        lines = [error]
    if apart:
        lines.append(no_source(diagram, apart))
    if loose:
        ends = "One end is" if len(loose) == 1 else f"{len(loose)} ends are"
        lines.append(f"{ends} not connected: see the orange rings in the diagram")
    return Problem(tuple(lines), apart)
