"""Reader for Elplek's single-line diagrams (``.sld`` files).

The format is documented in ``python-port/SLD_FORMAT.md``. It follows
``ReadDiagram`` (``Skemproc.pas``) and ``ReadAndRestoreComp``
(``Skemadef.pas``), including the changes Elplek makes to the parameters of
files from older versions. Where Elplek shows a message or puts a zero in
place of an unreadable value, this reader raises :class:`SldError`.

A file does not say which components are connected. Elplek finds that from the
positions on the drawing every time it calculates; :func:`connect_sld` ports
it (``nodes.pas``).

This module gives the components, their parameters and their nodes. It does not
build the networks of the solvers.
"""

from __future__ import annotations

import math
import warnings
from codecs import BOM_UTF8
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from functools import cached_property
from os import PathLike
from pathlib import Path

from .sld_symbols import SLD_PARAMETERS, SLD_SYMBOLS, SldSymbol

_GRID = 16
_COMMENT = "&"
_PARAMETER_SETS = 6
_RELAY_CURVES = 6
_LOAD_SCENARIOS = 3
_OLD_SYMBOLS = {
    "Short_a_img_m": "Short_d_img_m",
    "mutual8_a_img_m": "mutual8_r_img_m",
    "Switchv_a_img_m": "Switch_d_img_m",
    "Switchh_a_img_m": "Switch_l_img_m",
}
_TWO_WINDING = (
    "Transformator",
    "Transformator Y D",
    "Transformator D Y",
    "Transformator D D",
)
_RELAYS = (
    "relay",
    "relay (normal inverse)",
    "relay (very inverse)",
    "relay (extremely inverse)",
    "relay (long time inverse)",
)
_CURRENT_TRANSFORMERS = (
    "Sum Current Transformer",
    "Current Transformer",
    "Summing Current Transformer",
)
_WIRES = ("wire", "bus", "breaker-2", *_RELAYS)
_MUTUAL = "Mutual impedance"
_MUTUAL_NODES = 5  # ``gMutu_nOne``: upstream, downstream, middle, two for currents
_MUTUAL_INTERNAL = (1, 2, 3, 4, 6, 7, 100, 9)  # places of the last two
# Lines that this reader keeps without interpreting them: coordination lists of
# relays, conditions for their parameter groups, drawing elements, equations.
MARK = "\xa4"  # gFiltChar, at the end of the label of a component for the reports
_UNINTERPRETED = "}\xa4\x80]^\xbd"


class SldError(ValueError):
    """The file does not follow the format."""


class RelayWithoutVoltageWarning(UserWarning):
    """A directional relay has no bus at its connection point and measures zero, as in Elplek."""


class DirectionalityNotInUseWarning(UserWarning):
    """A combined relay has a directional module in an IEC 60909 calculation, where Elplek
    does not examine the direction."""


class DrawingOrderWarning(UserWarning):
    """The result depends on the order of the components in the file, as in Elplek."""


class AutotransformerCurrentWarning(UserWarning):
    """A current transformer gets the secondary current of an autotransformer reversed."""


class WyeTertiaryWarning(UserWarning):
    """An autotransformer has a wye tertiary, whose voltage and powers are wrong, as in Elplek."""


@dataclass(frozen=True)
class SldComponent:
    """One component of a diagram.

    ``status`` is Elplek's hint. It repeats ``kind``, except that a closed
    ``Breaker`` has ``wire``, an open ``breaker-2`` has ``open`` and a wire
    that is not in use has ``nowire``. ``parameters`` has Elplek's default
    values in the places that the file does not give; ``component["R1"]``
    reads one by its name. ``sections`` keeps the lines that belong to some
    types only: load scenarios, user defined damage curves and the parameter
    groups of relays. ``image_offset`` is the position of the additional image of
    some symbols, such as the arrow of a tap changer, relative to the component's.
    ``marked`` is Elplek's filter for reports, which files have as a "¤" at the end of the label.
    """

    symbol: str
    kind: str
    status: str
    identifier: str
    label: str
    descriptions: tuple[str, ...]
    comments: tuple[str, ...]
    left: int
    top: int
    width: int
    height: int
    color: int
    label_position: tuple[int, int]
    parameters: tuple[float | str, ...]
    reference_voltage: float
    reference_power: float
    extra_parameter: int
    in_use: bool
    sections: tuple[str, ...]
    image_offset: tuple[int, int] | None = None
    marked: bool = False

    def __getitem__(self, name: str) -> float | str:
        names = SLD_PARAMETERS[self.kind][0]
        if name not in names:
            raise KeyError(f"{self.kind} has no parameter {name!r}")
        return self.parameters[names.index(name)]

    @cached_property
    def points(self) -> tuple[tuple[int, int], ...]:
        """Connection points on the drawing (``CreSchCom`` and ``GetNxy``).

        The component is first moved to the grid, as Elplek does on reading.
        """
        shape = SLD_SYMBOLS[self.symbol]
        snap_x, snap_y = shape.snap
        stretches = shape.stretch_horizontal or shape.stretch_vertical
        width = self.width if stretches else shape.width
        height = self.height if stretches else shape.height
        if shape.stretch_horizontal:
            left = _nearest_grid(self.left)
            top = _nearest_grid(self.top + height // 2) - height // 2
        elif shape.stretch_vertical:
            left = _nearest_grid(self.left + width // 2) - width // 2
            top = _nearest_grid(self.top)
        else:
            left = _nearest_grid(self.left + snap_x) - snap_x
            top = _nearest_grid(self.top + snap_y) - snap_y
        points = []
        for x, y in _mutual_points(self) if self.kind == _MUTUAL else shape.points:
            extra_x = width - shape.width if shape.stretch_horizontal and x > 0 else snap_x
            extra_y = height - shape.height if shape.stretch_vertical and y > 0 else snap_y
            points.append((left + x + extra_x, top + y + extra_y))
        return tuple(points)


def _mutual_points(component: SldComponent) -> list[tuple[int, int]]:
    """The points of "Mutual impedance" (``GetNnod``), which depend on its number of lines.

    The lines are 32 apart, below each other in the symbols to the right and to
    the left and beside each other in those that go down and up.
    """
    direction = component.symbol.removesuffix("_img")[-1]
    if direction not in "rldu":
        raise NotImplementedError(f"the old symbol {component.symbol} is not ported")
    lines = min(max(round(float(component["p1"])), 2), len(_MUTUAL_INTERNAL))
    ends = (0, 32) if direction in "rd" else (32, 0)
    points: list[tuple[int, int]] = []
    for line, internal in zip(range(lines), _MUTUAL_INTERNAL, strict=False):
        along = [(position, 32 * line) for position in (*ends, 16)]
        points += along if direction in "rl" else [(x, y) for y, x in along]
        points += [(4, internal), (5, internal)]
    return points


@dataclass(frozen=True)
class SldDiagram:
    """A single-line diagram.

    ``scenarios`` has the descriptions of "use load parameters" and of the
    load scenarios A, B and C. ``three_times_negative`` is the file's setting
    for relays (3*I2 rather than I2), ``None`` when it is not there.
    ``other_lines`` has the lines that are kept without interpretation, and
    ``ignored_lines`` the number and text of those that Elplek skips, because
    they have no flag where one is expected. ``checked_three_winding_impedances``
    is Elplek's option "3w trafo impedances checked", which is not in the file and
    is off when Elplek starts.
    """

    version: float
    title: str
    frequency: float
    load_multiplier: float
    scenarios: tuple[str, ...]
    three_times_negative: bool | None
    notes: tuple[str, ...]
    components: tuple[SldComponent, ...]
    other_lines: tuple[str, ...]
    ignored_lines: tuple[tuple[int, str], ...]
    checked_three_winding_impedances: bool = False

    def find(self, label: str) -> SldComponent:
        """The only component with this label."""
        found = [component for component in self.components if component.label == label]
        if len(found) != 1:
            raise KeyError(f"{len(found)} components are labelled {label!r}")
        return found[0]

    @cached_property
    def _nodes(self) -> tuple[tuple[int | None, ...], ...]:
        """For `connect_sld`, which many results ask for again; a diagram does not change."""
        return _connect(self, _WIRES + _CURRENT_TRANSFORMERS)

    @cached_property
    def _nodes_between_current_transformers(self) -> tuple[tuple[int | None, ...], ...]:
        return _connect(self, _WIRES)


def _nearest_grid(value: int) -> int:
    """``NearestGrid`` (``routines.pas``): halves are rounded up."""
    return _GRID * ((value + _GRID // 2) // _GRID)


_TOO_LARGE = 2.0**128  # for a number of single precision


def _number(word: str, line: int) -> float:
    """A number with a decimal point or, as in old files, a decimal comma; Delphi's
    StrToFloat reads neither NaN nor infinity, and its variables have single precision."""
    try:
        value = float(word.replace(",", "."))
    except ValueError:
        value = math.nan
    if not abs(value) < _TOO_LARGE:
        raise SldError(f"line {line}: {word!r} is not a number")
    return value


class _Lines:
    """The lines of a file, with the number of the last one read."""

    def __init__(self, text: str) -> None:
        self._lines = text.replace("\r\n", "\n").split("\n")
        if self._lines[-1] == "":
            self._lines.pop()
        self.number = 0

    def __bool__(self) -> bool:
        return self.number < len(self._lines)

    def next(self) -> str:
        if not self:
            raise SldError(f"the file ends after line {self.number}, where more is needed")
        self.number += 1
        return self._lines[self.number - 1]

    def text_of_drawing(self) -> str:
        """The text of a free drawing: the lines after its first one have no ``^``.

        They end with a line feed alone in the file, so that they are one line for Elplek. The
        font comes after them.
        """
        text = self.next()
        for end in range(self.number, len(self._lines)):
            if self._lines[end] == "^9":
                text = "\n".join([text, *self._lines[self.number : end]])
                self.number = end
            if self._lines[end] in ("^9", "^10", "^1"):  # without a font, it is as it stands
                break
        return text

    def joined(self) -> str:
        """``ReadParameterLines``: a backslash continues on the next line."""
        line = self.next()
        while line.endswith("\\"):
            line = line[:-1] + self.next()
        return line

    def numbers(self, least: int) -> list[float]:
        words = self.next().split()
        if len(words) < least:
            raise SldError(f"line {self.number}: at least {least} numbers are needed")
        return [_number(word, self.number) for word in words]


def _parameter_sections(lines: _Lines, kind: str, version: int) -> Iterator[str]:
    """The lines of some component types after the "in use" flag."""
    overcurrent = kind in ("PGQ Overcurrent relay", "Electromechanical relay")
    recloser = kind in ("Recloser relay", "User defined relay")
    if (overcurrent and version > 9612) or (recloser and version > 9614):
        for _ in range(_PARAMETER_SETS):
            yield lines.joined()
        if recloser or version >= 9614:
            for _ in range(_PARAMETER_SETS):
                yield lines.next()
        if kind == "User defined relay":
            for _ in range(_PARAMETER_SETS * _RELAY_CURVES):
                yield lines.joined()
        first_with_info = {
            "User defined relay": 9740,
            "Recloser relay": 9742,
            "PGQ Overcurrent relay": 9904,
        }
        if kind in first_with_info and version > first_with_info[kind]:
            for _ in range(6 * _PARAMETER_SETS + 1):
                line = lines.next()
                if line == "end of info":
                    break
                yield line
    elif kind in ("Mho distance relay", "Polygonal distance relay") and version > 9616:
        for _ in range(_PARAMETER_SETS):
            yield lines.joined()
    elif kind == "Transformator" and version > 9700:
        for _ in range(3):
            yield lines.joined()
    elif kind == "Load" and version > 9843:
        for _ in range(_LOAD_SCENARIOS):
            yield lines.next()


_ADDED_TO_OVERCURRENT = (
    (9612, 79, (31,) * 12),  # two more definite times
    (9711, 89, (13,) * 3 + (19,) * 6),  # a spare setting, the time adder, the least time
)
# What relays got later: the first version with it, the full number of parameters, and the
# places, counted from 1, at which Elplek adds a zero, one after the other
_ADDED_TO_RELAYS = {
    "PGQ Overcurrent relay": _ADDED_TO_OVERCURRENT,
    "Electromechanical relay": _ADDED_TO_OVERCURRENT,
    "Recloser relay": ((9612, 174, (73,) * 24),),
    "User defined relay": ((9612, 1620, (73,) * 24),),
    "Mho distance relay": ((9868, 65, (20, 16, 12, 8)),),  # a fifth zone
    # the slope of the reactance line; a fifth zone and R-/R+; the angle delta
    "Polygonal distance relay": (
        (9851, 69, (5,)),
        (9869, 76, (6, 15, 16, 21, 30, 31, 36)),
        (9871, 77, (6,)),
    ),
}


def _updated_parameters(
    kind: str, values: list[float | str], version: int
) -> tuple[float | str, ...]:
    """Add Elplek's defaults and its conversions of older files."""
    for before, full, numbers in _ADDED_TO_RELAYS.get(kind, ()):
        if version < before and len(values) < full:
            for number in numbers:
                values.insert(number - 1, 0.0)
    given = len(values)
    values = values + list(SLD_PARAMETERS[kind][1][given:])
    if kind in _TWO_WINDING:
        if version < 9692:  # R and the open-circuit current changed places
            values[3], values[4] = values[4], values[3]
        if version < 9696 and kind != "Transformator D D":
            ratio = values[5] if values[5] > 0 else 1.0
            # Z0/Z1 became X0 and R0: what followed it moves by one place.
            values[7 : given + 1] = values[6:given]
            values[5], values[6] = ratio * values[2], ratio * values[3]
    if kind == "Feeder" and version < 9671:
        values[8], values[9] = values[1], values[2]
    return tuple(values)


def _read_component(lines: _Lines, version: int) -> SldComponent:
    name = lines.next()
    name = _OLD_SYMBOLS.get(name, name)
    symbol = name.removesuffix("_m")
    if not name.endswith("_m") or symbol not in SLD_SYMBOLS:
        raise SldError(f"line {lines.number}: {name!r} is not a component of Elplek 0.995")
    shape = SLD_SYMBOLS[symbol]
    place = [round(value) for value in lines.numbers(4)]
    count = round(lines.numbers(1)[0])
    values: list[float | str] = []
    if count > 0:
        words = lines.joined().split()
        if len(words) < count:
            raise SldError(f"line {lines.number}: {count} parameters are needed, not {len(words)}")
        for word in words[:count]:
            if word.startswith("T"):  # a text, in which Elplek replaces the spaces
                values.append(word[1:].replace("\xa4", " "))
            else:
                values.append(_number(word, lines.number))
    label, *descriptions = lines.next().split(";")
    label_position = [round(value) for value in lines.numbers(2)]
    status, _, identifier = lines.next().partition(";")
    # a relay or a text has no two ends; those of a mutual impedance are in its parameters
    no_wire = len(shape.points) < 2 and shape.kind != "Mutual impedance"
    if no_wire and status in _WIRES + _CURRENT_TRANSFORMERS:
        raise SldError(f"line {lines.number}: a {shape.kind} is not a {status}")
    comments = []
    line = lines.next()
    while line.startswith(_COMMENT):
        comments.append(line[1:])
        line = lines.next()
    last = [_number(word, lines.number) for word in line.split()]
    if len(last) < 2:
        raise SldError(f"line {lines.number}: the reference voltage and power are needed")
    sections = tuple(_parameter_sections(lines, shape.kind, version))
    if status == "Asynch.Motor":
        status = "Asynchronous Motor or Generator"
    return SldComponent(
        symbol=symbol,
        kind=shape.kind,
        status=status or shape.kind,
        identifier=identifier,
        label=label.removesuffix(MARK) if shape.has_label else "",
        descriptions=tuple(descriptions),
        comments=tuple(comments),
        left=place[0],
        top=place[1],
        width=place[2],
        height=place[3],
        color=place[4] if len(place) > 4 else 1,
        label_position=(label_position[0], label_position[1]),
        parameters=_updated_parameters(shape.kind, values, version),
        reference_voltage=last[0],
        reference_power=last[1],
        extra_parameter=round(last[2]) if len(last) > 2 else 0,
        in_use=len(last) < 4 or last[3] == 0,
        sections=sections,
        image_offset=(place[5], place[6]) if len(place) > 6 else None,
        marked=shape.has_label and label.endswith(MARK),
    )


def parse_sld(text: str) -> SldDiagram:
    """Read a diagram from the text of an ``.sld`` file."""
    lines = _Lines(text)
    version = 0.0
    title = ""
    frequency = 50.0
    load_multiplier = 1.0
    scenarios: list[str] = []
    three_times_negative = None
    notes: list[str] = []
    components: list[SldComponent] = []
    other_lines: list[str] = []
    ignored_lines: list[tuple[int, str]] = []
    while lines:
        line = lines.next()
        flag = line[:1]
        if flag == ";":
            components.append(_read_component(lines, round(10000 * version)))
        elif flag == "?":
            words = lines.next().split()
            if len(words) != 2:
                raise SldError(f"line {lines.number}: the version is needed")
            version = _number(words[1], lines.number)
        elif flag == ")":
            load_multiplier = lines.numbers(1)[0]
        elif flag == "\xa3":
            scenarios.append(lines.next())
        elif flag == "!":
            title = lines.next()
        elif flag == "#":
            # Elplek knows two frequencies and takes all others as 50 Hz.
            frequency = 60.0 if lines.numbers(1)[0] == 60.0 else 50.0
        elif flag == "\xa7":
            three_times_negative = lines.next().strip() == "0"
        elif flag == "%":
            notes.append(line[1:])
        elif flag and flag in _UNINTERPRETED:
            other_lines.append(line)
            # a drawing has pairs of lines, of which the first tells what the second is
            drawn = [other for other in other_lines if other[0] == "^"] if line == "^8" else []
            if len(drawn) % 2 and lines:
                other_lines.append(lines.text_of_drawing())
        elif line.strip() != "2":  # a 2 ends the components written by Elplek
            ignored_lines.append((lines.number, line))
    return SldDiagram(
        version=version,
        title=title,
        frequency=frequency,
        load_multiplier=load_multiplier,
        scenarios=tuple(scenarios),
        three_times_negative=three_times_negative,
        notes=tuple(notes),
        components=tuple(components),
        other_lines=tuple(other_lines),
        ignored_lines=tuple(ignored_lines),
    )


def read_sld(path: str | PathLike[str]) -> SldDiagram:
    """Read an ``.sld`` file, which Elplek writes in a one-byte encoding."""
    return parse_sld(decode_sld(Path(path).read_bytes()))


def decode_sld(contents: bytes) -> str:
    """The text of a file, which another editor may have saved as UTF-8 with its mark."""
    if contents.startswith(BOM_UTF8):
        try:
            return contents.decode("utf-8-sig")
        except UnicodeDecodeError:
            contents = contents.removeprefix(BOM_UTF8)
    return contents.decode("latin-1")


def _on_segment(
    point: tuple[int, int], ends: Sequence[tuple[int, int]], stretches: bool
) -> bool:
    """``ConnectedToWires``: only stretchable wires connect between their ends."""
    if not stretches:
        return point in ends
    (x1, y1), (x2, y2) = ends
    x, y = point
    inside = min(x1, x2) <= x <= max(x1, x2) and min(y1, y2) <= y <= max(y1, y2)
    return inside and (x1 == x2 or y1 == y2)


@dataclass(frozen=True)
class _Wire:
    index: int
    ends: tuple[tuple[int, int], tuple[int, int]]
    stretches: bool

    @property
    def horizontal(self) -> bool:
        return self.ends[0][1] == self.ends[1][1]

    def touches(self, other: _Wire) -> bool:
        """``ConnectWires``. Two stretchable wires that cross are connected."""
        (x1, y1), (x2, y2) = self.ends
        (m1, n1), (m2, n2) = other.ends
        if self.horizontal != other.horizontal:
            crossing = (m1, y1) if self.horizontal else (x1, n1)
            return _on_segment(crossing, self.ends, self.stretches) and _on_segment(
                crossing, other.ends, other.stretches
            )
        if not (self.stretches or other.stretches):
            return bool(set(self.ends) & set(other.ends))
        if self.horizontal:
            return y1 == n1 and max(min(x1, x2), min(m1, m2)) <= min(max(x1, x2), max(m1, m2))
        return x1 == m1 and max(min(y1, y2), min(n1, n2)) <= min(max(y1, y2), max(n1, n2))


def _wires(components: Sequence[SldComponent], kinds: Sequence[str]) -> list[_Wire]:
    wires = []
    for index, component in enumerate(components):
        if component.in_use and component.status in kinds:
            shape: SldSymbol = SLD_SYMBOLS[component.symbol]
            points = component.points
            wires.append(
                _Wire(
                    index,
                    (points[0], points[1]),
                    shape.stretch_horizontal or shape.stretch_vertical,
                )
            )
    return wires


def _wire_groups(wires: Sequence[_Wire]) -> list[int]:
    """The group of connected wires to which each wire belongs."""
    groups = list(range(len(wires)))
    for i, wire in enumerate(wires):
        for j in range(i):
            if groups[i] != groups[j] and wire.touches(wires[j]):
                old, new = groups[i], groups[j]
                groups = [new if group == old else group for group in groups]
    return groups


def connect_sld(
    diagram: SldDiagram, *, through_current_transformers: bool = True
) -> tuple[tuple[int | None, ...], ...]:
    """Node numbers of the connection points of every component.

    The result follows ``diagram.components``; each entry follows the points
    of the component's symbol. The first ones are the terminals (primary
    before secondary), the next ones belong to Elplek's internal nodes, such
    as a neutral point to which an earthing impedance can be connected. Ground
    is node 0. A transmission line has a third entry when something is
    connected to its middle. A mutual impedance has five for each of its lines:
    the upstream end, the downstream end, the middle and two internal nodes.

    ``None`` is a point without a node: those of a component that is not in
    use, of a wire that reaches no component, and the third point of a current
    transformer, which is there for its relay.

    Elplek calculates with current transformers as plain connections. It
    keeps them apart only to describe the fault's position;
    ``through_current_transformers=False`` gives those nodes.
    """
    if through_current_transformers:
        return diagram._nodes
    return diagram._nodes_between_current_transformers


def _connect(diagram: SldDiagram, kinds: Sequence[str]) -> tuple[tuple[int | None, ...], ...]:
    """`connect_sld`, with these kinds of components as wires."""
    components = diagram.components
    wires = _wires(components, kinds)
    groups = _wire_groups(wires)
    wire_indices = {wire.index for wire in wires}
    group_nodes: dict[int, int] = {}
    point_nodes: dict[tuple[int, int], int] = {}
    nodes: list[list[int | None]] = [[None] * len(c.points) for c in components]

    def is_ground(index: int) -> bool:
        return components[index].status == "Ground"

    # GroundFirst, then FaultLast (Skemadef.pas): backwards, each short circuit to the end.
    order = sorted(range(len(components)), key=lambda i: not is_ground(i))
    for place in range(len(order) - 2, -1, -1):
        if components[order[place]].kind == "Short Circuit":
            order.append(order.pop(place))
    last_node = 0
    for index in order:
        component = components[index]
        if not component.in_use or index in wire_indices:
            continue
        for place, point in enumerate(component.points):
            node = point_nodes.get(point)
            if node is None:
                group = next(
                    (
                        groups[number]
                        for number, wire in enumerate(wires)
                        if _on_segment(point, wire.ends, wire.stretches)
                    ),
                    None,
                )
                node = group_nodes.get(group) if group is not None else None
                if node is None:
                    if is_ground(index):
                        node = 0
                    else:
                        last_node += 1
                        node = last_node
                    point_nodes[point] = node
                    if group is not None:
                        group_nodes[group] = node
            nodes[index][place] = node
    for number, wire in enumerate(wires):
        nodes[wire.index][0] = nodes[wire.index][1] = group_nodes.get(groups[number])
    for index, component in enumerate(components):
        if component.in_use and component.status == "Transmission line/km":
            middle = _middle_node(component, point_nodes, wires, nodes)
            if middle is not None:
                nodes[index].append(middle)
    return tuple(tuple(entry) for entry in nodes)


def _current_transformer_side(
    diagram: SldDiagram, place: int
) -> tuple[tuple[tuple[int | None, ...], ...], set[int | None]]:
    """The nodes between current transformers, and those on one's first side.

    The side of the current transformer at ``place`` in ``diagram.components`` reaches
    as far as other current transformers lead.
    """
    nodes = connect_sld(diagram, through_current_transformers=False)
    others = [
        nodes[i][:2]
        for i, c in enumerate(diagram.components)
        if c.kind in _CURRENT_TRANSFORMERS and c.in_use and i != place
    ]
    first, second = nodes[place][:2]
    side = {first}
    while True:
        reached = {node for ends in others if side & set(ends) for node in ends}
        if reached <= side:
            break
        side |= reached
    if second in side:
        raise SldError(f"{diagram.components[place].label} is bridged by another connection")
    return nodes, side


def _warn_of_wye_tertiaries(diagram: SldDiagram) -> None:
    """`AutoTrafoeqY` has U3 = (T/P) U2 + (P - S)/S (T/P) U1, which is not T at rated voltages."""
    for component in diagram.components:
        if component.kind != "Autotrafo" or not component.in_use or component["D"] != 0:
            continue
        primary, secondary = component["V1"], component["V2"]
        if 0 < secondary < primary:  # others are refused
            factor = secondary / primary + (primary - secondary) / secondary
            warnings.warn(
                f"{component.label}: at no load the wye tertiary has {factor:.3g} times V3, as in "
                "Elplek, and with a load the powers of the three sides do not add up",
                WyeTertiaryWarning,
                stacklevel=3,
            )


def _warn_reversed_secondary(label: str) -> None:
    """`AutoTrafoRes` gives the secondary current of an autotransformer the wrong sign."""
    warnings.warn(
        f"{label} shows the secondary current of the autotransformer on its first side "
        "reversed, as in Elplek",
        AutotransformerCurrentWarning,
        stacklevel=5,
    )


def _middle_node(
    line: SldComponent,
    point_nodes: dict[tuple[int, int], int],
    wires: Sequence[_Wire],
    nodes: Sequence[Sequence[int | None]],
) -> int | None:
    """``ThirdNodeInLines``: the node at the middle of a transmission line."""
    (x1, y1), (x2, y2) = line.points[:2]
    middle = ((x1 + x2) // 2, (y1 + y2) // 2)
    if middle in point_nodes:
        return point_nodes[middle]
    for wire in wires:
        if middle in wire.ends and nodes[wire.index][0] is not None:
            return nodes[wire.index][0]
    return None


def sld_fault_position(diagram: SldDiagram) -> str:
    """The position of the fault in Elplek's words (``DetermineNodes``).

    This is the text at the head of Elplek's result files, such as
    ``Fault at the common point of Z1 CT1``, with single spaces. A fault at the
    middle of a line names no component, as in Elplek's file.
    """
    nodes = connect_sld(diagram, through_current_transformers=False)
    components = diagram.components
    faults = [i for i, c in enumerate(components) if c.kind == "Short Circuit" and c.in_use]
    if len(faults) != 1:
        raise ValueError(f"the diagram has {len(faults)} faults in use, not one")
    fault = nodes[faults[0]][0]
    order = sorted(range(len(components)), key=lambda i: components[i].status != "Ground")
    position = "Fault at"
    labels: list[str] = []
    for index in order:
        component = components[index]
        ends = 2 if component.kind == "Transmission line/km" else 4  # not its middle
        if fault not in nodes[index][:ends] or not component.label:
            continue
        if component.kind in ("bus", "Voltmeter"):  # one of these is enough
            position = f"Fault at {component.kind} {component.label}"
            labels = []
            if component.kind == "bus":
                break
        else:
            labels.append(component.label)
    if len(labels) > 1:
        position += " the common point of"
    return " ".join([position, *labels])
