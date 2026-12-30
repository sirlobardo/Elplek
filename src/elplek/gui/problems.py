"""What is not connected in a diagram, and which components a message is about, without Qt."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from itertools import combinations

from ..sld import SldComponent, SldDiagram, connect_sld
from ..sld_symbols import SLD_PARAMETERS
from ..sld_voltage_levels import sld_node_voltages, sld_windings_at, sld_wrong_voltages
from .draw import Point, direction, wires_under
from .edit import BREAKERS, is_closed
from .follow import Box, _box, _touch
from .language import tr
from .near import Near
from .phasors import measuring_places
from .settings import COMBINED, CURRENT_TRANSFORMERS, DISTANCE, MUTUAL

_SOURCES = ("Feeder", "Generator")
_SHORT = "Short Circuit"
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


def _parts(diagram: SldDiagram, breakers: bool) -> tuple[list[list[int]], list[list[int]]]:
    """The places of the parts of the network with a feeder or generator, and of those without.

    Without ``breakers`` the open ones count as closed.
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
    supplied_parts: dict[int, list[int]] = {}
    apart: dict[int, list[int]] = {}
    for place, node in found:
        if first(node) in with_source:
            supplied_parts.setdefault(first(node), []).append(place)
        elif place not in fed:
            apart.setdefault(first(node), []).append(place)
    return list(supplied_parts.values()), list(apart.values())


def _without_source(diagram: SldDiagram, breakers: bool) -> list[list[int]]:
    return _parts(diagram, breakers)[1]


def lonely_sources(diagram: SldDiagram) -> tuple[int, ...]:
    """The feeders and generators that supply nothing, although there is more in the diagram.

    One with a short circuit is a network, and so is the only thing in a diagram.
    """
    components = diagram.components
    alone, others = [], False
    with_source, without = _parts(diagram, breakers=False)
    for places in with_source:
        equipment = [p for p in places if components[p].kind not in _NO_EQUIPMENT]
        if len(equipment) == 1 and not any(components[p].kind == _SHORT for p in places):
            alone += equipment
        else:
            others = True
    others = others or any(components[p].kind not in _NO_EQUIPMENT for ps in without for p in ps)
    return tuple(sorted(alone)) if others or len(alone) > 1 else ()


def without_transformer(diagram: SldDiagram) -> tuple[int, ...]:
    """The relays in use that are at no current transformer, and so measure nothing."""
    measured = measuring_places(diagram)
    return tuple(
        place for place, component in enumerate(diagram.components)
        if component.in_use and "relay" in component.kind.lower() and place not in measured
    )  # fmt: skip


def hidden_ones(diagram: SldDiagram) -> tuple[int, ...]:
    """The components exactly on top of another one of their kind, of which one is seen."""
    found, seen = [], set()
    for place, component in enumerate(diagram.components):
        if not component.in_use or component.kind in ("wire", "bus", "Text"):
            continue
        # turned round, two of them are still seen as one if they have the same ends
        ends = tuple(sorted(terminals(component))) or (component.left, component.top)
        if (component.kind, ends) in seen:
            found.append(place)
        seen.add((component.kind, ends))
    return tuple(found)


def unsupplied(diagram: SldDiagram, breakers: bool = True) -> tuple[int, ...]:
    """The components in use that no feeder or generator is connected to.

    Without ``breakers`` the open ones count as closed, so that what is left has no
    connection at all.
    """
    kinds = diagram.components
    return tuple(sorted({
        place for places in _without_source(diagram, breakers) for place in places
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
_LONGEST_LINE = 1000.0  # km
_LARGEST_RESISTANCE = 30.0  # ohm/km; a copper wire of 1.5 mm2 has 12
_LARGEST_SUSCEPTANCE = 1e-3  # S/km, some times that of a cable
_REACTANCES = (0.005, 1.5)  # of the nominal impedance
_LARGEST_WINDING_RESISTANCE = 0.3  # of the nominal impedance
_LARGEST_NO_LOAD_CURRENT = 0.5  # of the nominal current
_MOTOR_POWERS = (1e4, 1e8)  # W; the lower one from 1 kV on
_MOST_IN_PARALLEL = 50
_PARALLEL = ("parall", "paral", "Np")
_LARGEST_CAPACITANCE = 1.0  # F; one microfarad typed in uF is there already
_FEEDER_CURRENTS = (50.0, 1e6)  # A
_FEEDER_ZERO_SEQUENCE = 100.0  # X0 to Z1; those of the reference diagrams have up to 4
_NOT_EARTHED = 1e6  # ohm, the usual entry for a star without earth
_HARDLY_EARTHED = 1e5  # ohm; beispiel.sld has it for such a star
_NO_EARTH_CURRENT = 1.0  # A; with 1e6 ohm at the neutral of 400 kV it is 0.7 A
_NEUTRALS = {
    "Feeder": ("",), "Transformator": ("1", "2"), "Transformator Y D": ("1",),
    "Transformator D Y": ("", "2"),
}  # by winding; an empty one of a transformer is a delta
_NO_VOLTAGE = 100.0  # V; new feeders have 1 V
_VOLTAGES = (0.7, 1.3)  # of the nominal voltage
_FAR_VOLTAGES = "Without a fault, far from the nominal voltage at"
_NO_POWER = 100.0  # VA; new components have 1 VA
_TWO_WINDINGS = (
    "Transformator", "Transformator Y D", "Transformator D Y", "Transformator D D"
)  # fmt: skip
_PER_UNIT = {
    **dict.fromkeys(_TWO_WINDINGS, (("X", "V1"),)),
    "Three-winding transformer": (("X1", "V1"), ("X3", "V1"), ("X2", "V2")),
    **dict.fromkeys(("Generator", "Synch.Motor"), (('X"', "Vn"),)),
}
_LISTED = 6  # so many components are named, and the others are counted
_NO_FAULT_PLACE = re.compile("Unknown fault bus|nothing in use is connected to the fault")
_NEEDS_SOURCE = re.compile("needs a feeder|At least one feeder")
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


def over_a_wire(diagram: SldDiagram) -> tuple[int, ...]:
    """The breakers and current transformers with a wire below them that joins their two ends.

    An open breaker then opens nothing. Another way around one of them is no slip.
    """
    return tuple(
        place for place, component in enumerate(diagram.components)
        if component.in_use and component.kind in (*BREAKERS, *CURRENT_TRANSFORMERS)
        and wires_under(diagram, *component.points[:2], branches=True)
    )  # fmt: skip


def far_voltages(diagram: SldDiagram, voltage: Callable[[int], complex | None]) -> str:
    """Names the buses whose voltage without a fault is far from the nominal one, or nothing.

    ``voltage`` gives that of phase a to earth at the bus at a place. A load with a thousand
    times its power is not wrong by itself, but no network keeps its voltage with it. In the load
    flows of the reference diagrams the voltages are from 79 to 104 % of the nominal ones.
    """
    nodes, levels = connect_sld(diagram), sld_node_voltages(diagram)
    dead = {place for places in _without_source(diagram, True) for place in places}
    found, seen = [], set()
    for place, component in enumerate(diagram.components):
        if component.kind not in ("bus", "Voltmeter") or not component.in_use or place in dead:
            continue
        node = nodes[place][0]
        value = voltage(place) if node in levels and node not in seen else None
        if value is None:
            continue
        seen.add(node)
        share = abs(value) * 3**0.5 / levels[node]
        if not _VOLTAGES[0] <= share <= _VOLTAGES[1]:
            found.append(f"{_named_together(diagram, [place])} ({100 * share:.1f} %)")
    if not found:
        return ""
    if len(found) > _LISTED:
        found[_LISTED:] = [tr(f"{len(found) - _LISTED} more")]
    return (f"{_FAR_VOLTAGES} {', '.join(found)}: "
            "check the loads, sources and impedances")  # fmt: skip


def _outside(name: str, unit: str, value: float, limits: tuple[float, float]) -> str:
    """Tells of a reactance per kilometre that is outside the limits, or nothing."""
    text = f"The reactance of {name} is {value:.6g} {unit}, "
    if value > limits[1]:
        return text + "more than any real line has: is it that of the whole line?"
    return text + "less than any real line has" if value < limits[0] else ""


def _line_values(
    name: str, length: float, resistance: float, reactance: float, susceptance: float
) -> list[str]:
    if length <= 0:
        return [f"The length of {name} is {length:.6g} km"]
    if length > _LONGEST_LINE:
        return [f"The length of {name} is {length:.6g} km: is it in metres?"]
    if length == 1:  # it may have the values of the whole line
        return []
    lines = [_outside(name, "Ω/km", reactance, _LINE_REACTANCES)]
    if resistance > _LARGEST_RESISTANCE:
        lines.append(f"The resistance of {name} is {resistance:.6g} Ω/km, more than any "
                     "real line has: is it that of the whole line?")  # fmt: skip
    if susceptance > _LARGEST_SUSCEPTANCE:
        lines.append(f"The susceptance of {name} is {susceptance:.6g} S/km, more than any "
                     "real line has")  # fmt: skip
    return [line for line in lines if line]


def _zero_sequence(name: str, component: SldComponent) -> list[str]:
    """R0 or X0 below R or X, as when they were not entered: a new line has 0, one of Elplek's 1 ohm/km.

    `Transm_line_check` of Elplek tells of the same.
    """
    if all(float(component[zero]) >= float(component[n]) for n, zero in (("R", "R0"), ("X", "X0"))):
        return []
    return [f"The zero-sequence impedance of {name} is below the positive-sequence one: "
            "check R0 and X0, which the earth faults use"]  # fmt: skip


def _coupled_values(name: str, component: SldComponent) -> list[str]:
    """The lines of a mutual impedance, and the coupling between them."""
    count = round(float(component["p1"]))
    if not 2 <= count <= 8:  # the calculation refuses it
        return []
    lines, zero = [], []
    for number in range(count):
        length, resistance, reactance, _, x0, susceptance = (
            float(component[f"p{91 + 7 * number + i}"]) for i in range(6)
        )
        zero.append(length * x0)
        lines += _line_values(
            tr(f"line {number + 1} of {name}"), length, resistance, reactance, susceptance
        )
    pairs = combinations(range(count), 2)
    for pair, (one, other) in enumerate(pairs):
        mutual = float(component[f"p{2 + 3 * pair}"]) * float(component[f"p{4 + 3 * pair}"])
        # with more, a current would give out reactive power in place of taking it
        if min(zero) > 0 and mutual**2 > zero[one] * zero[other]:
            lines.append(f"The mutual reactance of lines {one + 1} and {other + 1} of {name} is "
                         "larger than their own X0 allow")  # fmt: skip
    return lines


def _feeder_values(name: str, component: SldComponent) -> list[str]:
    voltage, x = float(component["Vpp"]), float(component["X1"])
    impedance = abs(complex(float(component["R1"]), x))
    if x < 0:
        return [f"The reactance X1 of {name} is negative"]
    if voltage <= _NO_VOLTAGE or not impedance:  # in per unit, or an infinite bus
        return []
    current = voltage / 3**0.5 / impedance
    if not _FEEDER_CURRENTS[0] <= current <= _FEEDER_CURRENTS[1]:
        return [f"The short-circuit current of {name} is {current / 1000:.3g} kA: "
                "check Vpp, R1 and X1"]  # fmt: skip
    return _feeder_zero_sequence(name, component, impedance)


def _feeder_zero_sequence(name: str, component: SldComponent, positive: float) -> list[str]:
    """X0 far above Z1, as when only the three-phase fault of a new feeder was entered.

    That keeps the one-phase current of the 1 V that a new feeder has, some amperes. Nothing is
    said of a feeder that is not earthed on purpose, with 1e6 ohm in X0 or at its neutral.
    """
    x0 = float(component["X0"])
    neutral = max(abs(float(component["Rg"])), abs(float(component["Xg"])))
    if x0 <= _FEEDER_ZERO_SEQUENCE * positive or max(x0, neutral) >= _NOT_EARTHED:
        return []
    return [f"The zero-sequence reactance X0 of {name} is {x0 / positive:.0f} times its "
            "positive-sequence impedance: check R0 and X0, which the earth faults use"]  # fmt: skip


def _transformer_values(name: str, component: SldComponent) -> list[str]:
    voltage, power = float(component["V1"]), float(component["VAn"])
    if power <= _NO_POWER or voltage <= 0:  # the nominal power is not given
        return []
    share = float(component["X"]) * power / voltage**2
    if not _REACTANCES[0] <= abs(share) <= _REACTANCES[1]:  # told already
        return []
    lines = []
    share = float(component["R"]) * power / voltage**2
    if share > _LARGEST_WINDING_RESISTANCE:
        lines.append(f"The resistance R of {name} is {100 * share:.3g} % of its nominal "
                     "impedance: check R, V1 and VAn")  # fmt: skip
    share = float(component["Io1"]) * 3**0.5 * voltage / power
    if share > _LARGEST_NO_LOAD_CURRENT:
        lines.append(f"The no-load current of {name} is {100 * share:.3g} % of its nominal "
                     "current: Io1 is in amperes")  # fmt: skip
    return lines


def _motor_values(name: str, component: SldComponent) -> list[str]:
    voltage, power = float(component["Vn"]), float(component["Pn"])
    if power > _MOTOR_POWERS[1]:
        return [f"The nominal power of {name} is {power / 1e6:.4g} MW: Pn is in watts"]
    if voltage >= 1000 and 0 < power < _MOTOR_POWERS[0]:
        return [f"The nominal power of {name} is only {power:.4g} W at {voltage:.6g} V: "
                "is it in kilowatts?"]  # fmt: skip
    return []


def _parallel_values(name: str, component: SldComponent) -> list[str]:
    names = SLD_PARAMETERS.get(component.kind, ((),))[0]
    return [
        f"{name} stands for {float(component[each]):.6g} in parallel: check {each}"
        for each in _PARALLEL
        if each in names and float(component[each]) > _MOST_IN_PARALLEL
    ]


def _load_values(name: str, component: SldComponent) -> list[str]:
    """No power, or a pf typed as negative for a capacitive load, which has a negative VA too.

    A negative VA with a positive pf is no slip: Elplek's elgerd.sld has it for power that is
    supplied.
    """
    if float(component["VA"]) == 0:
        return [f"The power VA of {name} is zero"]
    if float(component["VA"]) * float(component["m"]) <= 0 or float(component["pf"]) >= 0:
        return []
    return [f"{name} supplies active power, as its pf is negative: "
            "a capacitive load has a negative VA too"]  # fmt: skip


def unusual_values(diagram: SldDiagram, loads: bool = True) -> list[str]:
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
            values = _line_values(name, *(float(component[n]) for n in ("len", "R", "X", "S")))
            lines += values or _zero_sequence(name, component)
        elif component.kind == MUTUAL:
            lines += _coupled_values(name, component)
        elif component.kind == "Feeder":
            lines += _feeder_values(name, component)
        elif component.kind in _TWO_WINDINGS:
            lines += _transformer_values(name, component)
        elif component.kind == "Asynchronous Motor or Generator":
            lines += _motor_values(name, component)
        elif component.kind == "Load" and loads:
            lines += _load_values(name, component)
        elif component.kind == "Capacitor" and float(component["C"]) >= _LARGEST_CAPACITANCE:
            lines.append(f"The capacitance of {name} is {float(component['C']):.3g} F: "
                         "is it in microfarads?")  # fmt: skip
        lines += _parallel_values(name, component)
        nominal_power = "VA" if component.kind == "Three-winding transformer" else "VAn"
        for reactance, voltage in _PER_UNIT.get(component.kind, ()):
            power, nominal = float(component[nominal_power]), float(component[voltage])
            if power <= _NO_POWER or nominal <= 0:  # the nominal power is not given
                continue
            share = float(component[reactance]) * power / nominal**2
            if not _REACTANCES[0] <= abs(share) <= _REACTANCES[1]:
                lines.append(f"The reactance {reactance} of {name} is {100 * share:.3g} % of its "
                             f"nominal impedance: check {reactance}, {voltage} "
                             f"and {nominal_power}")  # fmt: skip
    return lines


def drawing_errors(diagram: SldDiagram, loads: bool = True) -> list[str]:
    """What is probably a slip in the diagram, although it can be calculated.

    Without ``loads`` these are not looked at, as IEC 60909 does not use them.
    """
    lines = []
    if places := hidden_ones(diagram):
        lines.append(f"{_named_together(diagram, places)}: exactly on top of another component of "
                     "the same kind, and both count")  # fmt: skip
    if places := lonely_sources(diagram):
        lines.append(f"No other equipment is connected to {_named_together(diagram, places)}")
    if places := without_transformer(diagram):
        lines.append("No current transformer is at the place of "
                     f"{_named_together(diagram, places)}")  # fmt: skip
    if places := bridged(diagram):
        lines.append(f"Both ends of {_named_together(diagram, places)} are at the same point of "
                     "the network: a wire, a bus or a closed breaker joins them")  # fmt: skip
    if places := over_a_wire(diagram):
        lines.append(f"A wire goes on below {_named_together(diagram, places)} and joins both "
                     "ends: delete it there")  # fmt: skip
    wrong = [
        entry for entry in sld_wrong_voltages(diagram)
        if loads or diagram.components[entry[0]].kind != "Load"
    ]  # fmt: skip
    values = []
    for place, name, own, there in wrong:
        values.append(f"The voltage {name} of {_named_together(diagram, [place])} is "
                     f"{own:.6g} V, but the network has {there:.6g} V there")  # fmt: skip
    values += unusual_values(diagram, loads)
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


def no_earth(
    diagram: SldDiagram, fault_at: str | None, currents: Sequence[complex]
) -> list[str]:
    """Tells of a fault to earth without a current, and of the neutrals that may be the reason.

    ``currents`` are those of the phases into the fault, and ``fault_at`` is the label of its
    place, or ``None`` for the short circuit of the diagram. A network without an earthed neutral
    is no slip. One of which only Rg or only Xg was set to zero probably is.
    """
    if abs(sum(currents)) >= _NO_EARTH_CURRENT:
        return []
    lines = ["The fault has less than 1 A to earth: no neutral is earthed in its part of the "
             "network"]  # fmt: skip
    place = next((
        i for i, c in enumerate(diagram.components)
        if (c.kind == _SHORT and c.in_use if fault_at is None else c.label == fault_at)
    ), None)  # fmt: skip
    return lines + _half_earthed(diagram, [] if place is None else [place])


def no_earth_at(diagram: SldDiagram, earthed: dict[int, float]) -> list[str]:
    """`no_earth` for faults at many places, with the size of the current to earth of each."""
    apart = set(unsupplied(diagram, breakers=False))
    places = [i for i, size in earthed.items() if size < _NO_EARTH_CURRENT and i not in apart]
    if not places:
        return []
    line = (f"A fault to earth has less than 1 A at {_named_together(diagram, places)}: no neutral "
            "is earthed in that part of the network")  # fmt: skip
    return [line, *_half_earthed(diagram, places)]


def _half_earthed(diagram: SldDiagram, places: Sequence[int]) -> list[str]:
    """Tells of the neutrals at these places of which only Rg or only Xg was set to zero."""
    lines: list[str] = []
    components = tuple(
        replace(c, in_use=False) if c.kind in BREAKERS and not is_closed(c) else c
        for c in diagram.components
    )
    closed = replace(diagram, components=components)
    nodes = connect_sld(closed)
    starts = dict.fromkeys(nodes[place][0] for place in places if nodes[place])
    found = [end for start in starts if start for end in sld_windings_at(closed, start)]
    for at, winding in dict.fromkeys(found):
        component = diagram.components[at]
        sides = _NEUTRALS.get(component.kind, ())
        if winding >= len(sides) or component.kind != "Feeder" and not sides[winding]:
            continue
        names = [f"{n}{sides[winding]}" for n in ("Rg", "Xg")]
        small, large = sorted(names, key=lambda n: abs(float(component[n])))
        if abs(float(component[small])) < _HARDLY_EARTHED <= abs(float(component[large])):
            lines.append(f"The neutral of {_named_together(diagram, [at])} is not earthed: "
                         f"{large} is {float(component[large]):.0f} Ω, "
                         f"although {small} is {float(component[small]):.6g} Ω")  # fmt: skip
    return lines


def no_source(diagram: SldDiagram, places: Sequence[int]) -> str:
    """Tells which components have no source."""
    return tr(f"No feeder or generator is connected to {_named_together(diagram, places)}")


@dataclass(frozen=True)
class Problem:
    """Why there are no results, and the components to look at."""

    lines: tuple[str, ...]
    places: tuple[int, ...] = ()


def _probable_reasons(diagram: SldDiagram, error: str, scenario: str | None) -> list[str]:
    """The slips in the diagram, and the voltages that a load flow without a solution would have.

    The network without a fault is linear in Elplek, with loads that are impedances, and so it
    has a solution there too.
    """
    lines = drawing_errors(diagram)
    if "did not converge" in error:
        from .study import Study, run_study  # it needs this module

        try:
            found = run_study(diagram, Study("initial-state", scenario=scenario)).messages
        except (ArithmeticError, LookupError, ValueError, RuntimeError):
            found = ()
        lines += [line for line in found if line.startswith(_FAR_VOLTAGES)]
    return lines


def explain(diagram: SldDiagram, error: str, scenario: str | None = None) -> Problem:
    """Tell what an error of a calculation is about.

    When the equations of a network have no solution, the calculation does not know why. What
    is not connected can be the reason, and is told as something to look at, as are the slips.
    """
    kinds = ("Short Circuit",) if "has 0 short circuits" in error else (
        _SOURCES if _NEEDS_SOURCE.search(error) else ()
    )  # fmt: skip
    if kinds:
        unused = tuple(
            place for place, component in enumerate(diagram.components)
            if component.kind in kinds and not component.in_use
        )  # fmt: skip
        if kinds != _SOURCES:
            error = "The diagram has no short circuit in use: draw one, or choose a bus"
        lines = [error]
        if unused:
            lines.append(f"Not in use: {_named_together(diagram, unused)}")
        return Problem(tuple(lines), unused)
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
    if not at_fault:
        lines += _probable_reasons(diagram, error, scenario)
    return Problem(tuple(lines), apart)
