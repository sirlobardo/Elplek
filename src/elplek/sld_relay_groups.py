"""The automatic change of the parameter groups of relays by the breakers (``condition.pas``).

The combined overcurrent relays ("PGQ", electromechanical, recloser and user defined) and
the distance relays (Mho and polygonal) have six groups of settings. One of them is in use,
and with the relay "in automatic mode" Elplek picks it from the positions of breakers.
It does so after reading a file (``AutoChangeParamGroup``, called at the end of
``ReadFromFile`` in ``skemproc.pas``) and, while "Parameters changed automatically" is
ticked under "Relay parameter groups...", whenever a breaker opens or closes. The port's
diagram is the file as Elplek has read it, so that `sld_relay_parameter_groups` gives the
settings that its relays use, and `sld_relay_activations` and `sld_distance_relays` use
them.

* A relay is in automatic mode when its parameter 89 (PGQ and electromechanical) or 170
  (recloser and user defined) is not zero, or when the additional parameter of a distance
  relay is 2 (``GetGroupIf``).
* Each group has up to four conditions, each one a breaker with its position, "closed" or
  "open", and whether it is active. A breaker is closed when its hint is ``wire`` or
  ``breaker-2`` (a closed "Breaker" or "breaker-2", or a wire), open otherwise. The first
  two active conditions are combined with AND, so are the last two, and these two results
  with AND or, if the group says so, OR (``TGroupChanger.GetGroup``). The first group whose
  result is true is chosen, the first group if none is, and also the first group for a
  relay in automatic mode without conditions.
* When the chosen group is not the one in use (parameter 88, 169, or 58 of a Mho and 72 of
  a polygonal relay), its settings replace the relay's: the first 87 parameters of a PGQ or
  electromechanical relay, the first 168 of a recloser or user defined relay together with
  the points of the curves of the latter, and the parameters of a distance relay that its
  group gives, the names of its load and additional zones becoming Elplek's flag
  ``Improbg`` (``ParamFromSetToComp``, ``FromGroupToCurrTime``,
  ``TDist.FromParamGroupToComp``). A distance relay whose group is empty keeps its settings.
* The conditions are the lines of the file that begin with ``]`` (``RestoreRelConditions``).
  Their relay and breaker are found by identifier. As in Elplek, the indices of the group
  and of the condition are one digit, and the lines of a relay that is not found go to the
  relay before.
* `relay_conditions` and `with_relay_conditions` read and change them; ``SaveRelConditions``
  gives the lines.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from .sld import SldComponent, SldDiagram

_PARAMETER_SETS = 6  # gParSet
_CONDITIONS = 4  # gBreGrup
_CONDITION_FLAG = "]"  # RelGrup_g
_PGQ = ("PGQ Overcurrent relay", "Electromechanical relay")
_RECLOSER = ("Recloser relay", "User defined relay")
_USER_DEFINED = "User defined relay"
_MHO, _POLYGONAL = "Mho distance relay", "Polygonal distance relay"
_RELAYS = (*_PGQ, *_RECLOSER, _MHO, _POLYGONAL)
_BREAKERS = ("Breaker", "wire", "breaker-2", "open")  # gBrkr, gWire, gSymbol and 'open'
_CLOSED = ("wire", "breaker-2")  # the hints of a closed breaker
_AUTOMATIC_DISTANCE = 2
# copied from a group: rows 1 to 29 of three modules, rows 2 to 29 of six
_PGQ_COPIED, _RECLOSER_COPIED = 29 * 3, 28 * 6
_PGQ_GROUP, _RECLOSER_GROUP = 88, 169  # gPQ_set, gRC_set; gPQ_auto and gRC_auto follow
_CURVES = 6  # gReCurv
_CURVE_POINTS = 120  # (gUD_2 - gUD_1) div 2
_FIRST_POINT = 175  # gUD_char[1]
# parGroupRow and the rows of the names of the load zones and of zones 6 and 5
_DISTANCE_ROWS = {_MHO: (57, (27, 34, 41, 49)), _POLYGONAL: (71, (41, 48, 55, 63))}
_IMPROBABLE = 1.015625  # Improbg


@dataclass
class GroupConditions:
    """``TGroupChanger``: the conditions of a relay.

    ``breakers`` has for each of the six groups its four conditions, which are None or the
    place of the breaker among the components, whether it is to be closed, and whether the
    condition is active. ``either`` has for each group whether its first two or its last two
    conditions are enough.
    """

    breakers: list[list[tuple[int, bool, bool] | None]] = field(
        default_factory=lambda: [[None] * _CONDITIONS for _ in range(_PARAMETER_SETS)]
    )
    either: list[bool] = field(default_factory=lambda: [False] * _PARAMETER_SETS)

    def group(self, components: tuple[SldComponent, ...]) -> int:
        """``GetGroup``: the first group whose conditions hold, else 1."""
        for number, conditions in enumerate(self.breakers):
            states = []
            for condition in conditions:
                if condition is None or not condition[2]:
                    states.append(-1)
                    continue
                breaker, closed, _ = condition
                states.append(int((components[breaker].status in _CLOSED) == closed))
            first, last = _both(states[0], states[1]), _both(states[2], states[3])
            if first >= 0 and last >= 0:
                result = first + last if self.either[number] else first * last
            else:
                result = max(first, last)
            if result > 0:
                return number + 1
        return 1


def relay_conditions(diagram: SldDiagram, place: int) -> GroupConditions:
    """The conditions of the relay at this place among the components, maybe none."""
    return _conditions(diagram).get(place) or GroupConditions()


def is_automatic(relay: SldComponent) -> bool:
    """Whether the breakers choose the group of this relay."""
    return relay.kind in _RELAYS and _automatic(relay)


def other_groups(diagram: SldDiagram) -> dict[int, int]:
    """The groups that the breakers choose for relays that have another one in the diagram,
    by the place of the relay."""
    relays = zip(diagram.components, sld_relay_parameter_groups(diagram).components)
    return {
        place: round(_in_use(chosen))
        for place, (own, chosen) in enumerate(relays)
        if own.kind in _RELAYS and _in_use(own) != _in_use(chosen)
    }


def with_relay_conditions(
    diagram: SldDiagram, place: int, conditions: GroupConditions, automatic: bool
) -> SldDiagram:
    """The diagram with these conditions for the relay at this place, and with the relay in
    automatic mode or not. Its group in use stays until the breakers choose another one."""
    components = list(diagram.components)
    relay = components[place]
    if relay.kind not in _RELAYS:
        raise ValueError(f"{relay.label} is not a relay with groups of settings")
    if automatic != _automatic(relay):
        if relay.kind in (_MHO, _POLYGONAL):
            relay = replace(relay, extra_parameter=_AUTOMATIC_DISTANCE if automatic else 0)
        else:
            parameters = list(relay.parameters)
            index = _PGQ_GROUP if relay.kind in _PGQ else _RECLOSER_GROUP
            parameters[index] = float(automatic)
            relay = replace(relay, parameters=tuple(parameters))
        components[place] = relay
    own = []
    if any(condition for group in conditions.breakers for condition in group):
        own = _lines(components, relay, conditions)
    # the lines of a relay that is not there go to the one before, so they leave with it
    known = {c.identifier for c in components if c.kind in _RELAYS} - {relay.identifier}
    lines, dropping = [], False
    for line in diagram.other_lines:
        if line.startswith(_CONDITION_FLAG + "0"):
            dropping = line[3:] not in known
        if not (dropping and line.startswith(_CONDITION_FLAG)):
            lines.append(line)
    return replace(diagram, components=tuple(components), other_lines=(*lines, *own))


def _lines(
    components: list[SldComponent], relay: SldComponent, conditions: GroupConditions
) -> list[str]:
    """``SaveRelConditions``: the lines of the conditions of a relay."""

    def identifier(component: SldComponent) -> str:
        found = component.identifier
        # Elplek takes shorter ones for none, and finds the first component with it
        if len(found) <= 12 or sum(c.identifier == found for c in components) > 1:
            raise ValueError(
                f"{component.label or component.kind} has no identifier of its own in the file"
            )
        return found

    lines = [f"0 {identifier(relay)}"]
    for number, group in enumerate(conditions.breakers):
        lines.append(f"1 {number + 1}")
        for index, condition in enumerate(group, 1):
            if condition is not None:
                breaker, closed, active = condition
                lines += [f"2 {identifier(components[breaker])}", f"3 {index}",
                          f"4 {int(closed)}", f"5 {int(active)}"]  # fmt: skip
        lines.append(f"6 {int(conditions.either[number])}")
    return [_CONDITION_FLAG + line for line in lines]


def _both(one: int, two: int) -> int:
    """Two conditions with AND, or the one that is active, or -1 for none."""
    if one >= 0 and two >= 0:
        return one * two
    return one if one >= 0 else two


def _digit(line: str) -> int:
    """``GetIntegerFromLine``: the fourth character as a digit, or 0."""
    return int(line[3]) if len(line) >= 4 and line[3].isdigit() else 0


def _conditions(diagram: SldDiagram) -> dict[int, GroupConditions]:
    """``RestoreRelConditions``: the conditions of the file, by the place of the relay."""
    components = diagram.components
    found: dict[int, GroupConditions] = {}
    current: GroupConditions | None = None
    group = condition = 0
    closed, breaker = True, None
    for line in diagram.other_lines:
        if not line.startswith(_CONDITION_FLAG) or len(line) < 2:
            continue
        flag, text = line[1], line[3:]
        if flag == "0" and len(line) > 15:
            place = next(
                (
                    i
                    for i, c in enumerate(components)
                    if c.kind in _RELAYS and c.identifier == text
                ),
                None,
            )
            if place is not None:
                current = found.setdefault(place, GroupConditions())
        elif flag == "1":
            group = _digit(line)
        elif flag == "2" and len(line) > 15:
            breaker = next(
                (
                    i
                    for i, c in enumerate(components)
                    if c.kind in _BREAKERS and c.identifier == text
                ),
                None,
            )
        elif flag == "3":
            condition = _digit(line)
        elif flag == "4":
            closed = _digit(line) == 1
        elif flag == "5":
            active = _digit(line) == 1
            if (
                current is not None
                and breaker is not None
                and 1 <= condition <= _CONDITIONS
                and 1 <= group <= _PARAMETER_SETS
            ):
                current.breakers[group - 1][condition - 1] = (breaker, closed, active)
        elif flag == "6" and current is not None and 1 <= group <= _PARAMETER_SETS:
            current.either[group - 1] = _digit(line) == 1
    return found


def _automatic(relay: SldComponent) -> bool:
    if relay.kind in _PGQ:
        return float(relay.parameters[_PGQ_GROUP]) != 0
    if relay.kind in _RECLOSER:
        return float(relay.parameters[_RECLOSER_GROUP]) != 0
    return relay.extra_parameter == _AUTOMATIC_DISTANCE


def _in_use(relay: SldComponent) -> float:
    """The number of the group in use."""
    if relay.kind in _PGQ:
        return float(relay.parameters[_PGQ_GROUP - 1])
    if relay.kind in _RECLOSER:
        return float(relay.parameters[_RECLOSER_GROUP - 1])
    return float(relay.parameters[_DISTANCE_ROWS[relay.kind][0]])


def _number(text: str) -> float | None:
    """A number as Elplek writes it, with a decimal point or comma; None if it is none."""
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        return None


def _numbers(line: str) -> list[float]:
    """The numbers at the beginning of a line, until the first that is not one."""
    values = []
    for word in line.split():
        value = _number(word)
        if value is None:
            break
        values.append(value)
    return values


def _with_group(relay: SldComponent, group: int) -> SldComponent:
    """The relay with the settings of ``group`` (``ParamFromSetToComp`` and the others)."""
    parameters = list(relay.parameters)
    if len(relay.sections) < _PARAMETER_SETS:  # a file older than the groups
        return relay
    if relay.kind in _PGQ or relay.kind in _RECLOSER:
        copied = _PGQ_COPIED if relay.kind in _PGQ else _RECLOSER_COPIED
        values = _numbers(relay.sections[group - 1])
        for index in range(min(copied, len(values))):
            parameters[index] = values[index]
        if relay.kind == _USER_DEFINED:
            curves = relay.sections[2 * _PARAMETER_SETS :][: _PARAMETER_SETS * _CURVES]
            for curve in range(_CURVES):
                line = curves[_CURVES * (group - 1) + curve] if curves else ""
                points = _numbers(line)
                first = _FIRST_POINT + 2 * _CURVE_POINTS * curve - 1
                pairs = min(len(points) // 2, _CURVE_POINTS)
                for point in range(_CURVE_POINTS):
                    current, time = points[2 * point : 2 * point + 2] if point < pairs else (0, 0)
                    parameters[first + 2 * point] = current
                    parameters[first + 2 * point + 1] = time
        place = _PGQ_GROUP if relay.kind in _PGQ else _RECLOSER_GROUP
        parameters[place - 1] = float(group)
        return replace(relay, parameters=tuple(parameters))
    line = relay.sections[group - 1]
    if not line:
        return relay
    row, names = _DISTANCE_ROWS[relay.kind]
    fields = line.split(";")
    for index in range(len(parameters)):
        if index in names:
            parameters[index] = _IMPROBABLE
            continue
        value = _number(fields[index]) if index < len(fields) else None
        if value is not None:
            parameters[index] = value
    parameters[row] = float(group)
    return replace(relay, parameters=tuple(parameters))


def sld_relay_parameter_groups(diagram: SldDiagram) -> SldDiagram:
    """The diagram with each relay in automatic mode in the group that its breakers choose,
    as Elplek has it after reading the file (``AutoChangeParamGroup``)."""
    conditions = _conditions(diagram)
    components = list(diagram.components)
    changed = False
    for place, relay in enumerate(diagram.components):
        if relay.kind not in _RELAYS or not _automatic(relay):
            continue
        own = conditions.get(place)
        group = own.group(diagram.components) if own is not None else 1
        if _in_use(relay) != group:
            components[place] = _with_group(relay, group)
            changed = True
    return replace(diagram, components=tuple(components)) if changed else diagram
