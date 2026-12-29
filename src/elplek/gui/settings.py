"""The parameters of a component as the lines and columns of a table, and their changes.

Most components have a line for each parameter. The combined relays have a column for each
of their modules, as in Elplek, and a summing current transformer and a mutual impedance as
many lines as they have parts. Some values belong together, and a change keeps them so:

* The transformation ratio of a current transformer follows from its currents and its
  connection (``ParamGridKeyUp``, ``CTParam.pas``).
* A relay has its settings twice, as parameters and in its group in use; both are changed.
  Another group brings its own settings, after those of the old one were kept in it.
* A mutual impedance is as large as its number of lines (``SetMutualSizeD``).
* A user defined relay can have the curve of a fuse, with the settings of one.
* A load has a line of the file with its four values for each scenario.
* The coefficients of a summing current transformer are in the order of the components in
  the file, and move when the transformers that it adds change.

This does not use Qt.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from math import isfinite, sqrt

from ..delphi_format import remove_spaces
from ..fuse_curves import FuseCurve, fuse_curve
from ..relay_curves import USER_EQUATIONS, USER_POINTS
from ..sld import SldComponent, SldDiagram
from ..sld_load_flow import _NEW_LOAD_SCENARIO
from ..sld_own_equations import RELAY as EQUATION_RELAY
from ..sld_own_equations import module_equation, with_named_equations
from ..sld_relay_characteristics import _primary_ratio
from ..sld_relay_groups import (
    _CURVES,
    _DISTANCE_ROWS,
    _MHO,
    _PARAMETER_SETS,
    _PGQ,
    _PGQ_COPIED,
    _PGQ_GROUP,
    _POLYGONAL,
    _RECLOSER,
    _RECLOSER_COPIED,
    _RECLOSER_GROUP,
    _USER_DEFINED,
    _with_group,
)
from ..sld_relays import _relay_groups
from ..sld_summing import _IDENTIFIERS, _MOST_ADDED, SUMMING_TRANSFORMER, summed_currents
from ..sld_symbols import SLD_PARAMETERS
from .language import tr
from .parameters import MEANINGS

MUTUAL = "Mutual impedance"
TEXT = "Text"
CURRENT_TRANSFORMERS = ("Current Transformer", "Sum Current Transformer", SUMMING_TRANSFORMER)
COMBINED = (*_PGQ, *_RECLOSER)
DISTANCE = (_MHO, _POLYGONAL)
MUTUAL_LINES = 8  # gMutuLine
MUTUAL_FIRST_LINE = 91  # gMutuStrt
MUTUAL_LINE_VALUES = 7  # gMutuNpar
_LARGEST = 3.4e38  # of the single precision numbers of Elplek
_ADDED, _POINTS, _LINE, _SCENARIO = "added", "points", "line", "scenario"  # no parameters
_EQUATION = "equation"  # the name of an equation
_OF_CURVES = tuple(f"p{number}" for number in range(1, 7))  # the groups and numbers of curves
_FUSE, _OWN = "fuse", "own"  # the name of a fuse, and the points of a transformer
_OWN_POINTS = 50  # of a transformer (``DmgGrid``)
_OF_FILE = 5001  # what Elplek writes for a curve from a file
_USER_FIRST = 175  # gUD_char[1], the first point of the first curve
_USER_LAST = _USER_FIRST + 2 * USER_POINTS * _CURVES  # the numbers of the last points
_DEFAULT_COEFFICIENT = (1.0, 0.0)


@dataclass(frozen=True)
class Row:
    """A line of the table. A key is the name of a parameter or tells what else is changed."""

    name: str
    keys: tuple[str, ...]
    unit: str = ""
    meaning: str = ""
    fixed: bool = False  # calculated from others


@dataclass(frozen=True)
class Table:
    columns: tuple[str, ...]
    rows: tuple[Row, ...]


_ONE = ("Value",)
SCENARIOS = ("A", "B", "C")  # of the loads
# the settings of every module, from the second line of Elplek's window on
_MODULE_ROWS = (
    (0, "Curve", "", "number of the curve"),
    (1, "Set current", "", "set current of the curve, as the current transformer gives it"),
    (2, "Factor", "", "pickup as a multiple of the set current; above 3 it limits the time"),
    (4, "Multiplier B", "", "time multiplier of the curve, none without it: t = B·t + C"),
    (5, "Adder C", "s", "time that is added to that of the curve: t = B·t + C"),
    (6, "Least time", "s", "smallest response time of the curve"),
    (8, "Pickup 1", "", "current of the first definite time, 0 for none"),
    (9, "Delay 1", "s", "first definite time"),
    (10, "Pickup 2", "", "current of the second definite time, 0 for none"),
    (11, "Delay 2", "s", "second definite time"),
    (12, "Pickup 3", "", "current of the third definite time, 0 for none"),
    (13, "Delay 3", "s", "third definite time"),
    (14, "Pickup 4", "", "current of the fourth definite time, 0 for none"),
    (15, "Delay 4", "s", "fourth definite time"),
    (17, "Drawn up to", "A", "primary current where the curve ends on the graph; Elplek draws "
     "no curve for 0, and here it is not limited then"),
    (18, "Directional", "", "whether the direction counts: 0 is no, any other yes"),
    (19, "|Z line|", "Ω", "impedance of the line, for the direction"),
    (20, "φ line", "°", "angle of the impedance of the line, for the direction"),
)
_GROUP_IN_USE = "group of settings in use, from 1 to 6; another one brings its own settings"
_AUTOMATIC = "whether the breakers choose the group: 0 is no, any other yes"


def _transformer_rows(offset: int) -> list[Row]:
    def key(number: int) -> tuple[str]:
        return (f"p{offset + number}",)

    return [
        Row("Primary", key(1), "A", "nominal primary current"),
        Row("Secondary", key(2), "A", "nominal secondary current"),
        Row("Connection", key(3), "", "0 is Y, 1 is delta a-b, 2 is delta a-c"),
        Row("Ratio", key(4), "", "transformation ratio, from the currents and the connection",
            fixed=True),
        Row("Relays set in", key(5), "",
            "currents of the relay settings: 0 is primary, 1 secondary, 2 per unit of the "
            "nominal secondary current"),
    ]  # fmt: skip


def _summing_rows(diagram: SldDiagram, place: int) -> list[Row]:
    rows = [
        Row("Adds", (_ADDED,), "", "labels of the current transformers that it adds to its "
            "own current, up to ten, with a comma between them"),
        Row("Sum of", ("p24",), "", "what it adds: 0 is primary currents, any other secondary"),
    ]  # fmt: skip
    for number, (index, _) in enumerate(summed_currents(diagram, place)):
        label = diagram.components[index].label
        of = f"the coefficient of the current of {label}"
        rows.append(Row(f"{label} ×", (f"p{2 * number + 1}",), "", f"size of {of}"))
        rows.append(Row(f"{label} ∠", (f"p{2 * number + 2}",), "°", f"angle of {of}"))
    return [*_transformer_rows(24), *rows]


def _table(columns: Sequence[str], rows: Sequence[Row]) -> Table:
    """A table in the language of the window."""
    return Table(tuple(map(tr, columns)), tuple(
        replace(row, name=tr(row.name), meaning=tr(row.meaning)) for row in rows
    ))  # fmt: skip


def _combined_table(component: SldComponent) -> Table:
    recloser = component.kind in _RECLOSER
    columns = ("P1", "P2", "G1", "G2", "Q1", "Q2") if recloser else ("P", "G", "Q")
    width = len(columns)

    def keys(row: int) -> tuple[str, ...]:
        return tuple(f"p{width * row + module + 1}" for module in range(width))

    rows, shift = [], 0
    if not recloser:  # these have a group of curves too
        shift = 1
        rows.append(Row("Curve group", keys(0), "", "number of the group of curves"))
    for row, name, unit, meaning in _MODULE_ROWS:
        if component.kind == _USER_DEFINED and row == 0:
            # this one has its own points instead
            points = tuple(f"{_POINTS} {module}" for module in range(width))
            rows.append(Row("Points", points, "",
                            "points of the curve: a multiple of the set current and a time in "
                            "seconds, and so on, with spaces between them; the currents "
                            "rise and the times fall"))  # fmt: skip
            if any(fuse_curve(component[key]) for key in keys(0)):
                names = tuple(f"{_FUSE} {module}" for module in range(width))
                rows.append(Row("Fuse", names, "", "fuse that the points are of", fixed=True))
        else:
            rows.append(Row(name, keys(row + shift), unit, meaning))
        if component.kind == EQUATION_RELAY and row == 0:
            if USER_EQUATIONS in [round(value_or_zero(component, key)) for key in keys(0)]:
                names = tuple(f"{_EQUATION} {module}" for module in range(width))
                rows.append(Row("Equation", names, "", "own equation of the curve", fixed=True))
    place = _RECLOSER_GROUP if recloser else _PGQ_GROUP
    rows.append(Row("Settings group", (f"p{place}",), "", _GROUP_IN_USE))
    rows.append(Row("Automatic", (f"p{place + 1}",), "", _AUTOMATIC))
    return _table(columns, rows)


def _distance_rows(kind: str) -> list[Row]:
    rows = [Row("K0", ("p1",), "", "size of the factor of the earth current"),
            Row("K0 angle", ("p2",), "°", "angle of the factor of the earth current")]  # fmt: skip
    if kind == _MHO:
        rows.append(Row("Z angle", ("p3",), "°", "angle of the diameter of the circles"))
        first, values = 4, (("Z{}", "Ω", "diameter of the circle of zone {}"),)
    else:
        for number, name in enumerate(("α", "β", "γ", "δ"), 3):
            rows.append(Row(name, (f"p{number}",), "°", f"angle {name} of the polygon"))
        rows.append(Row("R-/R+", ("p7",), "", "resistance on the left side to that on the right"))
        first, values = 8, (("R{}", "Ω", "resistance of zone {}"),
                            ("X{}", "Ω", "reactance of zone {}"))  # fmt: skip
    number = first
    for suffix, between in (("", "between phases"), ("N", "to ground")):
        for zone in range(1, 6):
            for name, unit, meaning in values:
                text = f"{meaning.format(zone)}, faults {between}"
                if not (kind == _POLYGONAL and name == "R{}"):
                    text += "; a negative one looks backwards"
                rows.append(Row(name.format(zone) + suffix, (f"p{number}",), unit, text))
                number += 1
        for zone in range(1, 6):
            text = f"time of zone {zone}, faults {between}"
            rows.append(Row(f"t{zone}{suffix}", (f"p{number}",), "s", text))
            number += 1
    group = _DISTANCE_ROWS[kind][0] + 1
    return [
        *rows,
        Row("|Z line|", (f"p{number}",), "Ω", "impedance of the line"),
        Row("φ line", (f"p{number + 1}",), "°", "angle of the impedance of the line"),
        Row("Options", (f"p{group - 1}",), "", "a sum, in which 1 turns the zones around"),
        Row("Settings group", (f"p{group}",), "", _GROUP_IN_USE),
        *_shown_zones(kind),
    ]


def _mutual_count(component: SldComponent) -> int:
    return min(max(round(float(component["p1"])), 2), MUTUAL_LINES)


def _mutual_rows(component: SldComponent) -> list[Row]:
    count = _mutual_count(component)
    rows = [
        Row("Lines", ("p1",), "", "number of lines, from 2 to 8"),
        Row("Middle", (f"p{MUTUAL_FIRST_LINE - 1}",), "",
            "place of the middle of the lines, from 0 to 1"),
    ]  # fmt: skip
    values = (("length", "km", "length"), ("R", "Ω/km", "resistance"),
              ("X", "Ω/km", "reactance"), ("R0", "Ω/km", "zero sequence resistance"),
              ("X0", "Ω/km", "zero sequence reactance"), ("S", "S/km", "susceptance"))  # fmt: skip
    for line in range(count):
        first = MUTUAL_FIRST_LINE + MUTUAL_LINE_VALUES * line
        for number, (name, unit, meaning) in enumerate(values):
            rows.append(Row(f"{line + 1} {name}", (f"p{first + number}",), unit,
                            f"{meaning} of line {line + 1}"))  # fmt: skip
    pair = 0
    for second in range(2, count + 1):
        for one in range(1, second):
            of = f"between lines {one} and {second}"
            for number, (name, unit, meaning) in enumerate(
                (("length", "km", "length of the coupling"),
                 ("Rm", "Ω/km", "mutual zero sequence resistance"),
                 ("Xm", "Ω/km", "mutual zero sequence reactance"))
            ):  # fmt: skip
                rows.append(Row(f"{one}-{second} {name}", (f"p{2 + 3 * pair + number}",), unit,
                                f"{meaning} {of}"))  # fmt: skip
            pair += 1
    return rows


def table(diagram: SldDiagram, place: int, scenario: str | None = None) -> Table:
    """The lines and columns for the parameters of a component.

    A load has another column for its values in ``scenario``, if that is given.
    """
    component = diagram.components[place]
    kind = component.kind
    if kind in COMBINED:
        return _combined_table(component)
    if kind == SUMMING_TRANSFORMER:
        rows = _summing_rows(diagram, place)
    elif kind in CURRENT_TRANSFORMERS:
        rows = _transformer_rows(0)
    elif kind in DISTANCE:
        rows = _distance_rows(kind)
    elif kind == MUTUAL:
        rows = _mutual_rows(component)
    elif kind == TEXT:
        rows = [Row(f"Line {n + 1}", (f"{_LINE} {n}",), "", f"line {n + 1} of the text")
                for n in range(3)]  # fmt: skip
    else:
        rows = []
        meanings = MEANINGS.get(kind, {})
        for name in SLD_PARAMETERS[kind][0]:
            meaning, unit = meanings.get(name, ("", ""))
            rows.append(Row(name, (name,), unit, meaning))
            what, _, curve = name.rpartition("_")
            if kind == "Transformator" and what == "std_user" and component[name]:
                rows.append(Row(f"points_{curve}", (f"{_OWN} {int(curve) - 1}",), "",
                                f"withstand curve {curve}: a multiple of the nominal current "
                                "and a time in seconds, and so on, with spaces between them"))
        if kind == "Load" and scenario is not None:
            rows = [replace(row, keys=(*row.keys, f"{_SCENARIO} {scenario}{number}"))
                    for number, row in enumerate(rows)]  # fmt: skip
            return _table(("Own", f"Scenario {scenario}"), rows)
    return _table(_ONE, rows)


def _shown_zones(kind: str) -> list[Row]:
    """The load zones and the out-of-step zones, which are only for the graph."""
    rows = []
    forward, reverse, *swings = _DISTANCE_ROWS[kind][1]
    for index, title, side in (
        (forward, "Forward load zone", "from -90 to 90"),
        (reverse, "Reverse load zone", "from 90 to 270"),
    ):
        rows += [
            Row(title, (), "", "where the impedance of the load is in the R-X diagram. It has no "
                "effect on the relay, and is drawn when its power and its angles are given",
                fixed=True),
            Row("Name", (f"p{index + 1}",), "", "name of the zone in the R-X diagram"),
            Row("Largest load", (f"p{index + 2}",), "MVA",
                "largest apparent power; the zone begins at the impedance that it has at the "
                "nominal voltage"),
            Row("Angle +", (f"p{index + 3}",), "°", f"first angle of the load, {side}"),
            Row("Angle -", (f"p{index + 4}",), "°", f"second angle of the load, {side}"),
        ]  # fmt: skip
    for index, number in zip(swings, (1, 2)):
        rows += [
            Row(f"Out-of-step zone {number}", (), "", "rectangle for power swings in the R-X "
                "diagram, tilted like the impedance of the line. It has no effect on the relay, "
                "and is drawn when its four sides and the angle of the line are given",
                fixed=True),
            Row("Name", (f"p{index + 1}",), "", "name of the zone in the R-X diagram"),
            Row("X top", (f"p{index + 2}",), "Ω", "where the upper side crosses the X axis"),
            Row("X bottom", (f"p{index + 3}",), "Ω", "where the lower side crosses the X axis"),
            Row("R right", (f"p{index + 4}",), "Ω", "where the right side crosses the R axis"),
            Row("R left", (f"p{index + 5}",), "Ω", "where the left side crosses the R axis"),
        ]  # fmt: skip
    return rows


def _is_zone_name(component: SldComponent, index: int) -> bool:
    return component.kind in DISTANCE and index in _DISTANCE_ROWS[component.kind][1]


def value(diagram: SldDiagram, place: int, key: str) -> str:
    """The text of a cell."""
    component = diagram.components[place]
    what, _, number = key.partition(" ")
    if what == _LINE:
        return component.descriptions[int(number)]
    if what == _POINTS:
        points = _curve(component, int(number))
        return " ".join(f"{part:g}" for part in points)
    if what == _FUSE:
        fuse = fuse_curve(component[f"p{int(number) + 1}"])
        return fuse_name(fuse) if fuse is not None else ""
    if what == _EQUATION:
        equation = module_equation(diagram, place, int(number))
        return "" if equation is None else equation.name
    if what == _OWN:
        section = component.sections[int(number)] if component.sections else ""
        return " ".join(part.replace(",", ".") for part in _without_zeros(section.split()))
    if what == _ADDED:
        return ", ".join(diagram.components[i].label for i in _listed(diagram, component))
    if what == _SCENARIO:
        words = _scenario_line(component, number[0]).split()
        text = words[int(number[1])] if int(number[1]) < len(words) else ""
        try:
            return f"{float(text.replace(',', '.')):g}"
        except ValueError:
            return text
    found = component[key]
    if component.kind in DISTANCE and not isinstance(found, str):
        if _is_zone_name(component, int(key[1:]) - 1):
            return ""
    return found if isinstance(found, str) else f"{found:g}"


def value_or_zero(component: SldComponent, name: str) -> float:
    found = component[name]
    return found if isinstance(found, (int, float)) else 0.0


def number(text: str) -> float:
    """A number as Elplek keeps it in the file, with six digits."""
    try:
        found = float(text.strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"{text.strip()!r} is not a number") from None
    if not isfinite(found) or abs(found) > _LARGEST:
        raise ValueError(f"{text.strip()!r} is not a number that Elplek can keep")
    return float(remove_spaces(found))


def _whole(text: str, name: str, first: int, last: int) -> float:
    found = number(text)
    if found != round(found) or not first <= found <= last:
        raise ValueError(f"The {name} is a whole number from {first} to {last}")
    return found


def _with(component: SldComponent, values: dict[int, float | str]) -> SldComponent:
    """With other parameters, by their places from 0."""
    parameters = list(component.parameters)
    for index, new in values.items():
        parameters[index] = new
    return replace(component, parameters=tuple(parameters))


# -- the scenarios of the loads


def _scenario_line(load: SldComponent, scenario: str) -> str:
    """A file before version 0.9844 has none, and its loads get those of a new one."""
    number = SCENARIOS.index(scenario)
    return load.sections[number] if number < len(load.sections) else _NEW_LOAD_SCENARIO


def _with_scenario(load: SldComponent, scenario: str, values: dict[int, float]) -> SldComponent:
    lines = [_scenario_line(load, name) for name in SCENARIOS]
    number = SCENARIOS.index(scenario)
    words = lines[number].split()
    words += _NEW_LOAD_SCENARIO.split()[len(words):]
    for index, new in values.items():
        words[index] = _written(new, lines[number])
    lines[number] = "  ".join(words)
    return replace(load, sections=(*lines, *load.sections[len(SCENARIOS):]))


def loads_without(diagram: SldDiagram, scenario: str) -> list[int]:
    """The loads in use that still have the values of a new one, 1 VA at 1 V."""
    return [
        i for i, c in enumerate(diagram.components)
        if c.kind == "Load" and c.in_use
        and _scenario_line(c, scenario).split()[:4] == _NEW_LOAD_SCENARIO.split()
    ]  # fmt: skip


def fill_scenario(diagram: SldDiagram, scenario: str) -> SldDiagram:
    """Give these loads their own values in the scenario, to begin with."""
    for place in loads_without(diagram, scenario):
        load = diagram.components[place]
        own = {i: float(v) for i, v in enumerate(load.parameters[:4])}
        diagram = _replaced(diagram, place, _with_scenario(load, scenario, own))
    return diagram


# -- current transformers


def _with_transformer_setting(component: SldComponent, index: int, text: str) -> SldComponent:
    first = 24 if component.kind == SUMMING_TRANSFORMER else 0
    part = index - first
    if part == 3:
        raise ValueError("The ratio follows from the currents and the connection")
    if part in (2, 4):
        new = _whole(text, "connection" if part == 2 else "kind of current", 0, 2)
    else:
        new = number(text)
        if part in (0, 1) and new <= 0:
            raise ValueError("The current must be positive")
    component = _with(component, {index: new})
    if part in (0, 1, 2):
        # Elplek takes 1 A where there is no current
        primary, secondary, connection = (
            float(component.parameters[first + i]) for i in range(3)
        )
        primary, secondary = (v if v > 0 else 1.0 for v in (primary, secondary))
        ratio = primary / secondary / (sqrt(3) if connection else 1)
        component = _with(component, {first + 3: float(remove_spaces(ratio)),
                                      first: primary, first + 1: secondary})  # fmt: skip
    return component


def _listed(diagram: SldDiagram, summing: SldComponent) -> list[int]:
    """The current transformers in the list of a summing one, also those out of use."""
    names = [name for name in summing.descriptions[_IDENTIFIERS].split("$") if name]
    return [
        i for i, c in enumerate(diagram.components)
        if c.kind == CURRENT_TRANSFORMERS[0] and c.identifier in names
    ]  # fmt: skip


def _with_added(diagram: SldDiagram, place: int, text: str) -> SldDiagram:
    """A summing current transformer that adds those with these labels."""
    components = diagram.components
    summing = components[place]
    places = set()
    for label in filter(None, (part.strip() for part in text.split(","))):
        found = [
            i for i, c in enumerate(components)
            if c.label == label and c.kind == CURRENT_TRANSFORMERS[0]
        ]  # fmt: skip
        if len(found) != 1:
            problem = "No current transformer has" if not found else "More than one has"
            raise ValueError(f"{problem} the label {label}")
        places.add(found[0])
    if len(places) > _MOST_ADDED:
        raise ValueError(f"It adds up to {_MOST_ADDED} current transformers")
    if any(not components[i].identifier for i in places):
        raise ValueError("A current transformer of an old file has no identifier")
    old = {}
    for position, (index, _) in enumerate(summed_currents(diagram, place)):
        old[index] = summing.parameters[2 * position : 2 * position + 2]
    order = [place, *(i for i in sorted(places) if components[i].in_use)]
    values = {}
    for position in range(_MOST_ADDED + 1):
        index = order[position] if position < len(order) else None
        size, angle = old.get(index, _DEFAULT_COEFFICIENT)
        values |= {2 * position: size, 2 * position + 1: angle}
    descriptions = list(summing.descriptions)
    descriptions[_IDENTIFIERS] = "".join(f"{components[i].identifier}$" for i in sorted(places))
    summing = replace(_with(summing, values), descriptions=tuple(descriptions))
    result = _replaced(diagram, place, summing)
    if [index for index, _ in summed_currents(result, place)] != order:
        raise ValueError("The identifier of a current transformer is too short for Elplek")
    return result


def added_places(diagram: SldDiagram, place: int) -> list[int]:
    """The list of a summing current transformer, with those out of use at its end.

    Its coefficients, after its own, belong to those in use in the order of the diagram, and
    not to their names. So a change of that order has to move the coefficients too.
    """
    listed = _listed(diagram, diagram.components[place])
    return sorted(listed, key=lambda i: (not diagram.components[i].in_use, i))


def coefficients(summing: SldComponent, order: Sequence) -> dict:
    """The size and the angle for each of those that it adds, which are in this order."""
    return {one: summing.parameters[2 * n : 2 * n + 2]
            for n, one in enumerate(order[:_MOST_ADDED], 1)}  # fmt: skip


def with_coefficients(diagram: SldDiagram, place: int, pairs: Mapping) -> SldDiagram:
    """Give a summing current transformer the coefficients of those at these places."""
    values = {}
    for n, index in enumerate(added_places(diagram, place)[:_MOST_ADDED], 1):
        values[2 * n], values[2 * n + 1] = pairs.get(index, _DEFAULT_COEFFICIENT)
    return _replaced(diagram, place, _with(diagram.components[place], values))


# -- relays


def _group(relay: SldComponent) -> tuple[int, int]:
    """The place of the number of the group in use, and that group."""
    if relay.kind in _PGQ:
        place = _PGQ_GROUP - 1
    elif relay.kind in _RECLOSER:
        place = _RECLOSER_GROUP - 1
    else:
        place = _DISTANCE_ROWS[relay.kind][0]
    group = round(float(relay.parameters[place]))
    return place, group if 1 <= group <= _PARAMETER_SETS else 1


def _written(value: float | str, like: str) -> str:
    """A value for a group of settings, with the decimal sign that this text has."""
    text = value if isinstance(value, str) else remove_spaces(value)
    return text.replace(".", ",") if "," in like and not isinstance(value, str) else text


def _kept_in_group(relay: SldComponent, indices: Sequence[int]) -> SldComponent:
    """These parameters also in the group of settings in use."""
    sections = list(relay.sections)
    if len(sections) < _PARAMETER_SETS:  # a file older than the groups
        return relay
    place, group = _group(relay)
    line = sections[group - 1]
    if relay.kind in COMBINED:
        copied = _PGQ_COPIED if relay.kind in _PGQ else _RECLOSER_COPIED
        fields, end = line.split(), "  "
    else:
        copied = len(relay.parameters)
        fields, end = line.split(";"), ";"
        if fields[-1] == "":
            fields.pop()
    fields += ["0"] * (copied - len(fields))
    for index in indices:
        if index < copied and index != place:
            fields[index] = _written(relay.parameters[index], line)
    sections[group - 1] = "".join(field + end for field in fields)
    return replace(relay, sections=tuple(sections))


def _curve(relay: SldComponent, module: int) -> list[float]:
    """The currents and times of a curve of a user defined relay, one after the other."""
    first = _USER_FIRST - 1 + 2 * USER_POINTS * module
    numbers = [float(v) for v in relay.parameters[first : first + 2 * USER_POINTS]]
    while numbers and numbers[-2:] == [0, 0]:
        del numbers[-2:]
    return numbers


def _curve_in_group(relay: SldComponent, module: int) -> SldComponent:
    sections = list(relay.sections)
    index = 2 * _PARAMETER_SETS + _CURVES * (_group(relay)[1] - 1) + module
    if index < len(sections):
        points = (_written(part, sections[index]) for part in _curve(relay, module))
        sections[index] = "0" + "".join(f"{text} " for text in points)
    return replace(relay, sections=tuple(sections))


def _without_zeros(words: list[str]) -> list[str]:
    """Without the empty lines at the end of Elplek's table."""
    while words and words[-1] == "0":
        words = words[:-1]
    return words


def _with_own_points(transformer: SldComponent, curve: int, text: str) -> SldComponent:
    """The points of a withstand curve. They can go back, to draw a branch."""
    numbers = [number(part) for part in text.replace(";", " ").split()]
    if len(numbers) % 2 or len(numbers) > 2 * _OWN_POINTS:
        raise ValueError(f"A curve has pairs of a current and a time, up to {_OWN_POINTS}")
    if any(part <= 0 for part in numbers):
        raise ValueError("The currents and times of a curve must be positive")
    sections = [*transformer.sections, "0", "0", "0"][:3]
    like = sections[curve]
    numbers += [0.0] * (2 * _OWN_POINTS - len(numbers))
    sections[curve] = "".join(f"{_written(part, like)} " for part in numbers)
    return replace(transformer, sections=tuple(sections))


def fuse_name(fuse: FuseCurve) -> str:
    limit = {"min": tr("minimum melting"), "max": tr("total clearing")}.get(fuse.limit or "")
    name = f"{tr(fuse.group)} {fuse.rating:g} A"
    return f"{name}, {limit}" if limit else name


def with_fuse(
    diagram: SldDiagram, place: int, module: int, points: Sequence[tuple[float, float]],
    curve: int = _OF_FILE,
) -> SldDiagram:  # fmt: skip
    """The diagram where a module of a user defined relay is a fuse.

    The set current is 1 A on the primary side of the current transformer, whatever its relays
    are set in, and the module has neither definite times nor a direction.
    """
    relay = diagram.components[place]
    transformer = next(
        (diagram.components[i] for i, relays in _relay_groups(diagram)
         if any(one is relay for one in relays)), None,
    )  # fmt: skip
    ratio = _primary_ratio(transformer) if transformer is not None else 1.0
    if len(points) > USER_POINTS:
        raise ValueError(f"A curve has pairs of a current and a time, up to {USER_POINTS}")
    text = " ".join(f"{current:.6g} {time:.6g}" for current, time in points)
    values = dict.fromkeys((*range(5, 16), 18), 0.0) | {
        0: float(curve), 1: 1 / ratio if ratio > 0 else 1.0, 2: 1.0, 4: 1.0
    }  # fmt: skip
    diagram = changed(diagram, place, f"{_POINTS} {module}", text)
    for row, new in values.items():
        diagram = changed(diagram, place, f"p{6 * row + module + 1}", f"{new:.6g}")
    return diagram


def _with_points(relay: SldComponent, module: int, text: str) -> SldComponent:
    numbers = [number(part) for part in text.replace(";", " ").split()]
    if len(numbers) % 2 or len(numbers) > 2 * USER_POINTS:
        raise ValueError(f"A curve has pairs of a current and a time, up to {USER_POINTS}")
    currents, times = numbers[::2], numbers[1::2]
    if any(part <= 0 for part in numbers):
        raise ValueError("The currents and times of a curve must be positive")
    if currents != sorted(currents) or times != sorted(times, reverse=True):
        raise ValueError("The currents of a curve must rise and its times fall")
    first = _USER_FIRST - 1 + 2 * USER_POINTS * module
    filled = numbers + [0.0] * (2 * USER_POINTS - len(numbers))
    values = {first + i: part for i, part in enumerate(filled)}
    values[_USER_LAST - 1 + module] = float(len(currents))
    return _curve_in_group(_with(relay, values), module)


def _in_group(relay: SldComponent, group: int) -> SldComponent:
    """The relay with another group of settings, after the present ones were kept."""
    if len(relay.sections) < _PARAMETER_SETS:
        raise ValueError("A relay of an old file has no groups of settings")
    relay = _kept_in_group(relay, range(len(relay.parameters)))
    if relay.kind == _USER_DEFINED:
        for module in range(_CURVES):
            relay = _curve_in_group(relay, module)
    relay = _with_group(relay, group)
    if relay.kind in DISTANCE:  # the names of its zones, for which it gives only a flag
        fields = relay.sections[group - 1].split(";")
        names = (i for i in _DISTANCE_ROWS[relay.kind][1] if i < len(fields))
        relay = _with(relay, {i: 0.0 if fields[i] in ("", "0") else fields[i] for i in names})
    if relay.kind == _USER_DEFINED:
        counts = {_USER_LAST - 1 + module: len(_curve(relay, module)) / 2
                  for module in range(_CURVES)}  # fmt: skip
        relay = _with(relay, counts)
    return relay


def with_group(diagram: SldDiagram, place: int, group: int) -> SldDiagram:
    """The diagram with another group of settings in use in the relay at this place."""
    return _replaced(diagram, place, _in_group(diagram.components[place], group))


def _with_relay_setting(relay: SldComponent, index: int, text: str) -> SldComponent:
    place, _ = _group(relay)
    if index == place:
        return _in_group(relay, int(_whole(text, "group", 1, _PARAMETER_SETS)))
    old = relay.parameters[index]
    if _is_zone_name(relay, index):
        if ";" in text or "\xa4" in text:  # they separate the names in Elplek
            raise ValueError("The name of a zone cannot have this character")
        name = text.strip()
        return _kept_in_group(_with(relay, {index: name or 0.0}), [index])
    return _kept_in_group(
        _with(relay, {index: text if isinstance(old, str) else number(text)}), [index]
    )


# -- mutual impedances


def mutual_size(symbol: str, lines: int) -> dict[str, int]:
    """The width and height of a mutual impedance (``SetMutualSizeD`` and the others)."""
    across = (lines - 1) * 32 + 8
    beside = symbol.removesuffix("_img")[-1] in "du"
    return {"width": across, "height": 32} if beside else {"width": 32, "height": across}


def _with_mutual_setting(component: SldComponent, index: int, text: str) -> SldComponent:
    if index:
        return _with(component, {index: number(text)})
    lines = _whole(text, "number of lines", 2, MUTUAL_LINES)
    return replace(_with(component, {0: lines}), **mutual_size(component.symbol, int(lines)))


# -- all of them


def _replaced(diagram: SldDiagram, place: int, component: SldComponent) -> SldDiagram:
    components = list(diagram.components)
    components[place] = component
    return replace(diagram, components=tuple(components))


def changed(diagram: SldDiagram, place: int, key: str, text: str) -> SldDiagram:
    """The diagram with ``text`` in a cell, with a decimal point or comma."""
    component = diagram.components[place]
    kind = component.kind
    what, _, part = key.partition(" ")
    if what == _ADDED:
        return _with_added(diagram, place, text)
    if what == _LINE:
        lines = list(component.descriptions)
        lines[int(part)] = text
        component = replace(component, descriptions=tuple(lines))
    elif what == _POINTS:
        component = _with_points(component, int(part), text)
        if component[f"p{int(part) + 1}"] >= 1000:  # they were those of a fuse
            component = _with_relay_setting(component, int(part), "1")
    elif what == _OWN:
        component = _with_own_points(component, int(part), text)
    elif what == _SCENARIO:
        component = _with_scenario(component, part[0], {int(part[1]): number(text)})
    else:
        index = SLD_PARAMETERS[kind][0].index(key)
        if kind in CURRENT_TRANSFORMERS and (kind != SUMMING_TRANSFORMER or index > 23):
            component = _with_transformer_setting(component, index, text)
        elif kind in COMBINED or kind in DISTANCE:
            component = _with_relay_setting(component, index, text)
        elif kind == MUTUAL:
            component = _with_mutual_setting(component, index, text)
        else:
            old = component.parameters[index]
            component = _with(component, {index: text if isinstance(old, str) else number(text)})
    diagram = _replaced(diagram, place, component)
    if kind == EQUATION_RELAY and key in _OF_CURVES:
        diagram = with_named_equations(diagram, place)
    return diagram


def initial(kind: str) -> dict:
    """What a new component has besides the defaults of its parameters, as Elplek makes it."""
    parameters = [0.0] * len(SLD_PARAMETERS[kind][0])
    if kind in CURRENT_TRANSFORMERS:
        first = 0
        if kind == SUMMING_TRANSFORMER:  # ``ClearGrid`` and ``SaveCoeff``
            first = 24
            parameters[: 2 * _MOST_ADDED + 2] = _DEFAULT_COEFFICIENT * (_MOST_ADDED + 1)
        for index in (0, 1, 3):  # ``CurrTrafoStart`` and ``CTParamShow``
            parameters[first + index] = 1.0
        return {"parameters": tuple(parameters)}
    if kind == MUTUAL:
        # ``DefaultMutualData``, but a coupling of 0.5 and not 1 ohm/km: with it the lines
        # would have a zero sequence impedance matrix that cannot be inverted
        parameters[0] = 2.0
        pairs = MUTUAL_LINES * (MUTUAL_LINES - 1) // 2
        parameters[1 : 3 * pairs + 1] = [1.0, 0.5, 0.5] * pairs
        parameters[MUTUAL_FIRST_LINE - 2] = 0.5
        start = MUTUAL_FIRST_LINE - 1
        parameters[start : start + MUTUAL_LINES * MUTUAL_LINE_VALUES] = [
            1.0, 1.0, 1.0, 1.0, 1.0, 1e-6, 0.0
        ] * MUTUAL_LINES  # fmt: skip
        return {"parameters": tuple(parameters)}
    if kind == TEXT:  # Elplek takes the text that is in its line for parameters
        return {"label": ".", "descriptions": ("Text", *[""] * 11)}
    if kind not in COMBINED and kind not in DISTANCE:
        return {}
    # all settings are zero, in the relay and its groups (``RelayPar``, ``DistanceShow``)
    count = len(parameters)
    if kind in DISTANCE:
        parameters[_DISTANCE_ROWS[kind][0]] = 1.0
        return {"parameters": tuple(parameters), "sections": ("0;" * count,) * _PARAMETER_SETS}
    parameters[(_PGQ_GROUP if kind in _PGQ else _RECLOSER_GROUP) - 1] = 1.0
    if kind == _USER_DEFINED:
        count -= 2 * USER_POINTS * _CURVES
    sections = ["0  " * count] * _PARAMETER_SETS + ["0" + ";" * 12] * _PARAMETER_SETS
    if kind == _USER_DEFINED:
        sections += ["0"] * (_PARAMETER_SETS * _CURVES)
    if kind != _PGQ[1]:  # additional information, empty
        sections += ["..."] * (6 * _PARAMETER_SETS)
    return {"parameters": tuple(parameters), "sections": tuple(sections)}
