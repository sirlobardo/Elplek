"""Elplek's relay coordination calculator, for a fault somewhere between two buses.

This is the button "calculate 1" ("Fault somewhere between buses") of the window "Relay
coordination calculator" (``LinesCalcButClick``, ``FindFaultPositionEtc`` of
``relcalc.pas``). The upstream and downstream buses are given, and the transmission lines
between them are found:

* The lines are the ordinary lines in use and each line of a "Mutual impedance"
  (``FindLineSections``). The first search leaves out the lines with an end on any other
  bus, or only on the "forbidden" buses when there are any (``FindBuses``,
  ``FlagLinesConnectedToOtherBuses``); without a path between the buses a second search
  keeps all lines. With forbidden buses there is no second search.
* The lines that the upstream bus reaches through lines are collected
  (``FindConnectedLines``); each line is then a resistance of one ohm, a voltage of
  270720 V is put at the upstream bus and 0 V at the downstream one
  (``CalculateFictiveCurrents``). The path is found when the current of each line is
  either that of the buses or zero, within 1/512 of it, and ordered by the voltages from
  the upstream bus (``FindLinkBetweenBuses``). A line whose current flows against its
  own direction is reversed.

The short circuit is then put on the ends of the lines in turn, from the upstream bus
(``PutFaultOnNode``), with the voltage before the fault at that end of the line, until
the current at the reference current transformer goes from above the setting to below it;
on that line the fault is put at its middle point and moved by bisection as "calculate 2"
does (``IterateFaultPosition``). Where a current transformer of the two is at the
upstream end of a line other than the first, the fault is also calculated there
(Elplek's warning "Current transformer between buses").

Each fault is a fault by superposition on the state before the fault, as in
`sld_relay_coordination`. As in Elplek, the lines of a mutual impedance share the position
of their middle points, and the impedance of such a line for "multi Z" is that of its
line chosen in the calculator, the line of the drawn short circuit or else the first
(``Iline_r``, ``GetLineImpedance``).

Not ported: the choice of the lines to use where there are parallel paths (the markers
of ``CreateMarkers`` and the button "check parallel paths").
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace

import numpy as np

from .delphi_format import single
from .sld import SldDiagram, SldError, connect_sld
from .sld_relay_coordination import (
    _FAR,
    _ITERATIONS,
    _LARGEST_ERROR,
    _LINE,
    _MUTUAL,
    _MUTUAL_NODES,
    _NEAR,
    _NO_END,
    _SHORT,
    CURRENTS,
    OLD_INITIAL_STATES,
    SldFaultImpedanceSearch,
    SldFaultOnLine,
    _at,
    _Faults,
    _fault_impedance_search,
    _fault_line,
    _line_impedance,
    _seen,
    _smallest_line,
)

_BUS = "bus"
_FICTIVE_VOLTAGE = 270720.0  # Eup of FindLinkBetweenBuses
_BUS_IN_PATH = "No direct connection. Maybe bus(es) in path?"
_NO_LINES = "No transmission lines ! ?"
_NO_PATH = "No transmission line-path between buses found"
_PARALLEL = "Error. Probably parallel paths between buses"
_CT_IN_LINE = "Warning: Current transformer between buses"


@dataclass
class _Section:
    """A line, or one line of a mutual impedance (``TLineSection``): its place, the
    indices of its terminals in the component and their nodes."""

    place: int
    up: int
    down: int
    up_node: int | None
    down_node: int | None
    up_index: int = -1
    down_index: int = -1
    new: bool = False
    in_list: bool = False
    unconnected: str = ""
    up_voltage: float = 0.0
    down_voltage: float = 0.0
    current: float = 0.0
    in_link: bool = False
    included: bool = False


@dataclass(frozen=True)
class SldLinkLine:
    """A line of the path between the buses, from the upstream bus: its label and place
    in the diagram, the terminals of the component at its upstream and downstream ends
    (with respect to the buses) and whether that is against its own direction."""

    label: str
    place: int
    up: int
    down: int
    reversed: bool


@dataclass(frozen=True)
class SldRelayCoordinationBetweenBuses:
    """The result of the button "calculate 1".

    ``lines`` is the path from the upstream bus. ``line`` is the place in it of the line
    with the fault and ``position`` the relative position of the fault on that line, from
    its first end; ``measured_current`` is the current at the measuring current
    transformer. ``message`` has Elplek's text where there is no position, and
    ``warning`` its warning about a current transformer between the buses.
    """

    lines: tuple[SldLinkLine, ...]
    line: int | None
    position: float | None
    reference_current: float | None
    measured_current: float | None
    converged: bool
    message: str
    warning: str = ""
    _end: tuple[int, float] | None = field(default=None, repr=False, compare=False)
    _total: complex = field(default=0j, repr=False, compare=False)


def _sections(diagram: SldDiagram, nodes) -> list[_Section]:
    sections = []
    for place, component in enumerate(diagram.components):
        if not component.in_use:
            continue
        if component.kind == _LINE:
            sections.append(_Section(place, 0, 1, nodes[place][0], nodes[place][1]))
        elif component.kind == _MUTUAL:
            lines = round(float(component["p1"]))
            for line in range(lines):
                up, down = _MUTUAL_NODES * line, _MUTUAL_NODES * line + 1
                sections.append(_Section(place, up, down, nodes[place][up], nodes[place][down]))
    return sections


def _without_other_buses(
    sections: list[_Section], buses: list[int], up: int, down: int
) -> list[_Section]:
    """``FlagLinesConnectedToOtherBuses``."""
    others = {bus for bus in buses if bus not in (up, down)}
    return [s for s in sections if not ({s.up_node, s.down_node} & others)]


def _connected(sections: list[_Section], up: int, down: int) -> tuple[list[_Section], str]:
    """``FindConnectedLines``: the lines that ``up`` reaches, and Elplek's message when
    they do not reach ``down``."""
    if not sections:
        return [], _NO_LINES
    connected = []
    for section in sections:
        section.up_index = section.down_index = -1
        section.new = section.in_list = False
        section.unconnected = ""
    for section in sections:
        if up in (section.up_node, section.down_node):
            connected.append(section)
            section.new = section.in_list = True
            section.unconnected = "down" if section.up_node == up else "up"
    if not connected:
        return [], _BUS_IN_PATH
    for _ in range(2 * len(sections)):
        count = len(connected)
        for section in sections:
            if section.in_list:
                continue
            for other in connected[:count]:
                if not other.new:
                    continue
                loose = {"up": other.up_node, "down": other.down_node}.get(other.unconnected)
                if section.up_node == loose or section.down_node == loose:
                    connected.append(section)
                    section.new = section.in_list = True
                    section.unconnected = "down" if section.up_node == loose else "up"
                    break
        for other in connected[:count]:
            other.new = False
    reaches = any(down in (s.up_node, s.down_node) for s in connected)
    return connected, "" if reaches else _BUS_IN_PATH


def _number_nodes(connected: list[_Section]) -> int:
    """``FindNodeIndices``: the nodes numbered from 1 in the order of the lines."""
    count = 0
    for i, section in enumerate(connected):
        if i == 0:
            section.up_index, section.down_index, count = 1, 2, 2
            continue
        found_up = found_down = False
        for other in connected[:i]:
            if section.up_node == other.up_node:
                section.up_index, found_up = other.up_index, True
            elif section.up_node == other.down_node:
                section.up_index, found_up = other.down_index, True
            if section.down_node == other.up_node:
                section.down_index, found_down = other.up_index, True
            elif section.down_node == other.down_node:
                section.down_index, found_down = other.down_index, True
        if not found_up:
            count += 1
            section.up_index = count
        if not found_down:
            count += 1
            section.down_index = count
    return count


def _link(
    connected: list[_Section], count: int, up: int, down: int, diagram: SldDiagram
) -> tuple[list[SldLinkLine], str]:
    """``FindUpDownIndices``, ``CalculateFictiveCurrents`` and ``FindLinkBetweenBuses``."""
    first = last = -1
    for section in connected:
        if first < 0:
            first = {section.up_node: section.up_index, section.down_node: section.down_index}.get(
                up, -1
            )
        if last < 0:
            last = {section.up_node: section.up_index, section.down_node: section.down_index}.get(
                down, -1
            )
    if first < 0 or last < 0:
        return [], ""
    size = count + 2
    matrix = np.zeros((size, size))
    for section in connected:
        i, j = section.up_index - 1, section.down_index - 1
        matrix[i, i] += 1
        matrix[i, j] -= 1
        matrix[j, j] += 1
        matrix[j, i] -= 1
    matrix[size - 2, first - 1] += 1
    matrix[first - 1, size - 2] -= 1
    matrix[size - 1, last - 1] -= 1
    matrix[last - 1, size - 1] += 1
    rhs = np.zeros(size)
    rhs[size - 2] = _FICTIVE_VOLTAGE
    solution = np.linalg.solve(matrix, rhs).astype(np.float32).astype(float)
    for section in connected:
        section.up_voltage = solution[section.up_index - 1]
        section.down_voltage = solution[section.down_index - 1]
        section.current = section.up_voltage - section.down_voltage
    into, out = solution[count], solution[count + 1]
    if not (abs(into) > 2 and abs(out) > 2):
        return [], _NO_PATH
    tolerance = abs(into) / 512.0
    if abs(abs(into) - abs(out)) >= tolerance:
        return [], _PARALLEL
    zero = through = 0
    for section in connected:
        if abs(section.current) < tolerance:
            zero += 1
            section.in_link = section.included = False
        elif abs(abs(section.current) - abs(into)) < tolerance:
            through += 1
            section.in_link, section.included = True, False
    if zero + through != len(connected):
        return [], _PARALLEL
    places: list[int] = []
    ends: list[tuple[int, int, bool]] = []  # LinkUp_r, LinkDown_r and LinkRev_r
    voltage = _FICTIVE_VOLTAGE
    for _ in range(through):
        for section in connected:
            if not section.in_link or section.included:
                continue
            if abs(section.up_voltage - voltage) < tolerance:
                places.append(section.place)
                section.included = True
                voltage = section.down_voltage
            elif abs(section.down_voltage - voltage) < tolerance:
                places.append(section.place)
                section.included = True
                voltage = section.up_voltage
            # Elplek adds the ends also for a line it does not add yet
            if section.current < 0:
                ends.append((section.down, section.up, True))
            else:
                ends.append((section.up, section.down, False))
    components = diagram.components
    return [
        SldLinkLine(components[place].label, place, *end)
        for place, end in zip(places, ends, strict=False)
    ], ""


def _short_at(diagram: SldDiagram, short: int, point: tuple[int, int]) -> SldDiagram:
    """``PutFaultOnNode``: the short circuit with its point at ``point``."""
    component = diagram.components[short]
    x, y = component.points[0]
    moved = replace(component, left=component.left + point[0] - x, top=component.top + point[1] - y)
    components = list(diagram.components)
    components[short] = moved
    return replace(diagram, components=tuple(components))


class _Path(_Faults):
    """The faults at the ends of the lines of the path and at the middle of one."""

    def __init__(self, diagram: SldDiagram, labels: tuple[str, str], *options) -> None:
        super().__init__(diagram, *labels, *options)
        shorts = [i for i, c in enumerate(diagram.components) if c.kind == _SHORT and c.in_use]
        if len(shorts) != 1:
            raise SldError(f"the diagram has {len(shorts)} short circuits in use, not one")
        self.short = shorts[0]
        try:
            self.chosen = _fault_line(diagram)[2]  # Iline_r of ToRelayCalc
        except SldError:
            self.chosen = 0

    def at_end(self, line: SldLinkLine, terminal: int) -> SldFaultOnLine:
        """The fault at the end ``terminal`` of the line, with the voltage before the
        fault there (``FaultNodeU`` up or down)."""
        place = line.place
        component = self.diagram.components[place]
        index = terminal // _MUTUAL_NODES if component.kind == _MUTUAL else 0
        ends = self.ends(place, index)
        own_up = terminal % _MUTUAL_NODES == 0 if component.kind == _MUTUAL else terminal == 0
        diagram = _short_at(self.diagram, self.short, component.points[terminal])
        return self.solve(diagram, self.short, ends[0 if own_up else 1], float("nan"))

    def impedance(self, line: SldLinkLine) -> complex:
        component = self.diagram.components[line.place]
        index = self.chosen if component.kind == _MUTUAL else 0
        return _smallest_line(*_line_impedance(component, index))


def _value(fault: SldFaultOnLine, fault_type: str, current: str, setting: float):
    at_reference = single(_seen(fault.reference, fault_type, current))
    measured = single(_seen(fault.measurement, fault_type, current))
    return single(at_reference - setting), at_reference, measured


def _find_link(
    diagram: SldDiagram, upstream: str, downstream: str, forbidden: tuple[str, ...]
) -> tuple[list[SldLinkLine], str]:
    nodes = connect_sld(diagram)
    found = [(c.label, i) for i, c in enumerate(diagram.components) if c.kind == _BUS]
    places, count = dict(found), Counter(label for label, _ in found)
    for label in (upstream, downstream, *forbidden):
        if label not in places:
            raise ValueError(f"{label} is not a bus")
        if count[label] > 1:
            raise ValueError(f"{count[label]} buses are labelled {label!r}")
    up, down = (nodes[places[label]][0] for label in (upstream, downstream))
    buses = [
        nodes[i][0]
        for i, c in enumerate(diagram.components)
        if c.kind == _BUS and (not forbidden or c.label in forbidden)
    ]
    message = ""
    for search in (1, 2):
        sections = _sections(diagram, nodes)
        if search == 1:
            sections = _without_other_buses(sections, buses, up, down)
        connected, message = _connected(sections, up, down)
        link: list[SldLinkLine] = []
        if connected:
            count = _number_nodes(connected) if not message else 0
            link, found = _link(connected, count, up, down, diagram) if count else ([], "")
            message = found or message
        if link or forbidden:
            return link, message
    return [], message


def solve_sld_relay_coordination_between_buses(
    diagram: SldDiagram,
    reference: str,
    measurement: str,
    setting: float,
    upstream: str,
    downstream: str,
    fault_type: str = "three_phase",
    *,
    current: str = "positive",
    fault_impedance: complex = 0j,
    forbidden: tuple[str, ...] = (),
    scenario: str | None = None,
    old_initial_state: str | None = None,
) -> SldRelayCoordinationBetweenBuses:
    """The button "calculate 1": where between the buses ``upstream`` and ``downstream``
    the current at ``reference`` is ``setting``.

    ``forbidden`` has the labels of the "forbidden" buses. The other arguments are as
    in `solve_sld_relay_coordination`.
    """
    if current not in CURRENTS:
        raise ValueError(f"current must be one of {', '.join(CURRENTS)}")
    if old_initial_state is not None and old_initial_state not in OLD_INITIAL_STATES:
        raise ValueError(f"old_initial_state must be one of {', '.join(OLD_INITIAL_STATES)}")
    lines, message = _find_link(diagram, upstream, downstream, tuple(forbidden))
    if not lines:
        return SldRelayCoordinationBetweenBuses((), None, None, None, None, False, message)
    path = _Path(
        diagram, (reference, measurement), fault_type, fault_impedance, scenario,
        old_initial_state,
    )  # fmt: skip
    nodes = connect_sld(diagram)
    places = {c.label: i for i, c in enumerate(diagram.components)}
    ct_nodes = [nodes[places[label]][0] for label in (measurement, reference)]

    def evaluate(fault: SldFaultOnLine) -> tuple[float, float, float]:
        return _value(fault, fault_type, current, setting)

    minus, plus = (-1.0, 1.0), (-1.0, -1.0)  # (x, f): xm, fm and xp, fp
    ratio = "m"  # MorP
    first_value = last_value = 0.0
    found = None
    strange = in_line = False
    total = 0j
    measured = 0.0
    end: tuple[int, float] | None = None

    def record(x: float, value: float) -> None:
        nonlocal minus, plus, ratio
        if value >= 0:
            plus, ratio = (x, value), "p"
        else:
            minus, ratio = (x, value), "m"

    for number, line in enumerate(lines):
        total += path.impedance(line)
        place = line.place
        own = nodes[place]
        start, finish = (_FAR, _NEAR) if line.reversed else (_NEAR, _FAR)
        for end_number in ((1, 2) if number == 0 else (2,)):
            if number > 0 and own[line.up] in ct_nodes:
                minus, plus = (-1.0, 1.0), (-1.0, -1.0)
                value, _, measured = evaluate(path.at_end(line, line.up))
                record(start, value)
                in_line = True
            elif number > 0:
                if ratio == "m":
                    minus, plus = (start, minus[1]), (-1.0, plus[1])
                else:
                    plus, minus = (start, plus[1]), (-1.0, minus[1])
            terminal = line.up if end_number == 1 else line.down
            x = start if end_number == 1 else finish
            value, _, measured = evaluate(path.at_end(line, terminal))
            record(x, value)
            end = (number, x)
            if end_number == 1 and number == 0:
                first_value = value
            if number == len(lines) - 1:
                last_value = value
            if minus[1] <= 0 and plus[1] >= 0 and minus[0] >= 0 and plus[0] >= 0:
                found = number
                strange = minus[0] < plus[0] if not line.reversed else minus[0] > plus[0]
                break
        if found is not None:
            break
    warning = _CT_IN_LINE if in_line else ""
    if found is not None and not strange:
        line = lines[found]
        place = line.place
        component = diagram.components[place]
        if component.kind == _MUTUAL:
            point = component.points[line.up - line.up % _MUTUAL_NODES + 2]
        else:  # ThirdNodeInLines
            (x1, y1), (x2, y2) = component.points[:2]
            point = ((x1 + x2) // 2, (y1 + y2) // 2)
        moved = _short_at(diagram, path.short, point)
        index = line.up // _MUTUAL_NODES if component.kind == _MUTUAL else 0
        ends = path.ends(place, index)
        position = at_reference = 0.0
        for _ in range(_ITERATIONS):
            position = single(0.5 * (plus[0] + minus[0]))
            s = single(position)
            fault = path.solve(
                _at(moved, place, position), path.short, (1 - s) * ends[0] + s * ends[1], s
            )
            value, at_reference, measured = evaluate(fault)
            record(position, value)
        converged = abs(minus[1]) <= _LARGEST_ERROR and abs(plus[1]) <= _LARGEST_ERROR
        return SldRelayCoordinationBetweenBuses(
            tuple(lines), found, position, at_reference, measured, converged,
            "" if converged else "Solution NOT found", warning,
        )  # fmt: skip
    if first_value < last_value:
        message = f"Warning: Current increases in {measurement} and decreases in {reference}"
        return SldRelayCoordinationBetweenBuses(
            tuple(lines), None, None, None, measured, False, message, warning
        )
    if last_value < 0:
        message = "current setting too large"
    elif last_value > 0:
        message = _NO_END
    else:
        message = "No solution, reason unknown"
    return SldRelayCoordinationBetweenBuses(
        tuple(lines), None, None, None, None, False, message, warning, end, total
    )


def sld_relay_coordination_between_buses_fault_impedance(
    diagram: SldDiagram,
    reference: str,
    measurement: str,
    setting: float,
    upstream: str,
    downstream: str,
    fault_type: str = "three_phase",
    *,
    current: str = "positive",
    forbidden: tuple[str, ...] = (),
    scenario: str | None = None,
    old_initial_state: str | None = None,
) -> SldFaultImpedanceSearch:
    """The button "multi Z" after "calculate 1" (``MultiZButClick``): the fault at the last
    end calculated, the downstream bus, with x times the impedance of all the lines."""
    search = solve_sld_relay_coordination_between_buses(
        diagram, reference, measurement, setting, upstream, downstream, fault_type,
        current=current, forbidden=forbidden, scenario=scenario,
        old_initial_state=old_initial_state,
    )  # fmt: skip
    if search.message != _NO_END or search._end is None:
        raise SldError('"multi Z" is offered only after "End of zone not found"')
    path = _Path(
        diagram, (reference, measurement), fault_type, 0j, scenario, old_initial_state
    )
    line = search.lines[search._end[0]]
    return _fault_impedance_search(
        path, lambda: path.at_end(line, line.down), search._total, setting, current, None
    )
