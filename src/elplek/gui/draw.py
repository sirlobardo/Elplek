"""Moving, deleting and adding components, without Qt.

As in `edit`, every change gives a new diagram. The rules are Elplek's (``Skemadef.pas``):
connection points are on a grid of 16, wires and buses are horizontal or vertical and have a
greatest length, a label goes with its component, and a new component has the default
parameters, name and label place of its symbol.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import replace
from datetime import datetime
from math import hypot

from ..sld import SldComponent, SldDiagram
from ..sld_drawings import FLAG, drawings, with_drawings
from ..sld_load_flow import _NEW_LOAD_SCENARIO
from ..sld_own_equations import equations_of, with_equations_of
from ..sld_relays import _current_point
from ..sld_saved_graphs import without_components
from ..sld_summing import _IDENTIFIERS, SUMMING_TRANSFORMER
from ..sld_symbols import SLD_PARAMETERS, SLD_SYMBOLS
from .settings import (
    COMBINED,
    CURRENT_TRANSFORMERS,
    DISTANCE,
    MUTUAL,
    _mutual_count,
    added_places,
    coefficients,
    initial,
    mutual_size,
    with_coefficients,
)

GRID = 16
REACH = 20  # of the pointer to a connection

# Elplek's window is as large as the screen and does not scroll: what it shows on one of
# 1920 x 1080, below its buttons, and where the diagrams that are drawn in it often begin.
_SHOWN = ((0, 1904), (32, 1016))
_BEGIN = ((304, 48), (112, 48))  # the second when the diagram is too large for the first
_LONGEST = {"h": 608, "v": 448}  # gMaxWidth and gMaxHeight
_CONDITION = "]"  # RelGrup_g
_WIRE_SYMBOLS = {("wire", "h"): "wireh_a_img", ("wire", "v"): "wirev_a_img",
                 ("bus", "h"): "bush_a_img", ("bus", "v"): "busv_a_img"}  # fmt: skip
Point = tuple[int, int]

# The components that can be added: the letters of their names and, for each symbol, the
# place of the label from the corner, both from the hints of ``Imagopas.dfm``; a
# text has no name here. The symbols
# of a component follow each other when it is turned.
PALETTE: dict[str, tuple[str, dict[str, Point]]] = {
    "Feeder": ("F", {"feeder_d_img": (0, 0), "feeder_l_img": (22, 0),
                     "feeder_u_img": (0, 20), "feeder_r_img": (0, 0)}),
    "Generator": ("G", {"Gener_u_img": (0, 28), "Gener_r_img": (0, 28),
                        "Gener_d_img": (-8, 0), "Gener_l_img": (0, 28)}),
    "Synch.Motor": ("Ms", {"Moto_d_img": (0, 28), "Moto_l_img": (0, 28),
                           "Moto_u_img": (0, -10), "Moto_r_img": (0, 28)}),
    "Asynchronous Motor or Generator": ("Asm", {
        "Asmot_d_img": (-10, 32), "Asmot_l_img": (0, 30),
        "Asmot_u_img": (0, -10), "Asmot_r_img": (0, 30)}),
    "Load": ("Ld", {"Load_d_img": (0, 24), "Load_l_img": (-10, 16),
                    "Load_u_img": (32, 10), "Load_r_img": (24, 16)}),
    "Unsymmetrical load": ("U", {"unsymm_d_img": (0, 16), "unsymm_l_img": (4, 26),
                                 "unsymm_u_img": (18, 0), "unsymm_r_img": (18, 0)}),
    "Transformator": ("T", {"trafoyy_d_img": (28, 8), "trafoyy_l_img": (4, 24),
                            "trafoyy_u_img": (28, 8), "trafoyy_r_img": (4, 24)}),
    "Transformator Y D": ("T", {"TrafoYD_d_img": (28, 8), "TrafoYD_l_img": (4, 24),
                                "TrafoYD_u_img": (28, 8), "TrafoYD_r_img": (4, 24)}),
    "Transformator D Y": ("T", {"TrafoDY_d_img": (28, 8), "TrafoDY_l_img": (4, 24),
                                "TrafoDY_u_img": (28, 8), "TrafoDY_r_img": (4, 24)}),
    "Transformator D D": ("T", {"TrafoDD_d_img": (28, 8), "TrafoDD_l_img": (4, 24),
                                "TrafoDD_u_img": (28, 8), "TrafoDD_r_img": (4, 24)}),
    "Three-winding transformer": ("T", {"Trafo3w_d_img": (28, 0), "Trafo3w_l_img": (24, 24),
                                        "Trafo3w_u_img": (28, 20), "Trafo3w_r_img": (28, 0)}),
    "Autotrafo": ("AT", {"Autotrafo_a_img": (28, 18)}),
    "Ideal 1:1 YD transformer": ("yd", {"YDideal_a_img": (-8, 16)}),
    "Transmission line/km": ("TL", {"Trline_d_img": (24, 0), "Trline_l_img": (0, -2),
                                    "Trline_u_img": (24, 0), "Trline_r_img": (0, -2)}),
    "Impedance": ("Z", {"imped_d_img": (24, 0), "imped_l_img": (0, 24),
                        "imped_u_img": (24, 0), "imped_r_img": (0, 24)}),
    "Sequence Impedance": ("Zs", {"Z012_a_img": (24, 0)}),
    "Isolating impedance": ("iz", {"isol_a_img": (24, 0)}),
    "Capacitor": ("C", {"Cap_d_img": (24, 0), "Cap_l_img": (0, 24),
                        "Cap_u_img": (24, 0), "Cap_r_img": (0, 24)}),
    "Grounding Impedance": ("gr", {"GrImped_a_img": (0, 24)}),
    "Ground": ("Gr", {"ground_a_img": (0, 24)}),
    "Terminating Star": ("Y", {"wye_a_img": (0, 16)}),
    "Breaker": ("S", {"Switch_d_img": (24, 8), "Switch_l_img": (16, 24),
                      "Switch_u_img": (24, 8), "Switch_r_img": (16, 24)}),
    "breaker-2": ("br", {"symbolv_a_img": (27, 0), "symbolh_a_img": (16, -8)}),
    "Current Transformer": ("CT", {"CurrTrafo_d_img": (-16, 26), "CurrTrafo_l_img": (-22, 20),
                                   "CurrTrafo_u_img": (-16, 26), "CurrTrafo_r_img": (-22, 20)}),
    "Sum Current Transformer": ("ST", {
        "sumtrafo_d_img": (-16, 26), "sumtrafo_l_img": (-22, 20),
        "sumtrafo_u_img": (-16, 26), "sumtrafo_r_img": (-22, 20)}),
    "Summing Current Transformer": ("SCT", {
        "CTspec_d_img": (-16, 26), "CTspec_l_img": (-22, 20),
        "CTspec_u_img": (-16, 26), "CTspec_r_img": (-22, 20)}),
    "Ground current trafo": ("gct", {"GrCurrT_a_img": (-16, -16)}),
    "relay": ("d", {"Relay_a_img": (0, 33)}),
    "relay (normal inverse)": ("n", {"Relay_inv_a_img": (0, 33)}),
    "relay (very inverse)": ("v", {"Relay_vinv_a_img": (0, 33)}),
    "relay (extremely inverse)": ("e", {"Relay_einv_a_img": (0, 33)}),
    "relay (long time inverse)": ("l", {"Relay_Ltinv_a_img": (0, 33)}),
    "PGQ Overcurrent relay": ("q", {
        "PGQrelay_d_img": (0, 33), "PGQrelay_l_img": (-24, 2),
        "PGQrelay_u_img": (0, -12), "PGQrelay_r_img": (32, 2)}),
    "Electromechanical relay": ("em", {
        "EMrelay_d_img": (0, 33), "EMrelay_l_img": (-24, 2),
        "EMrelay_u_img": (0, -12), "EMrelay_r_img": (32, 2)}),
    "Recloser relay": ("rc", {
        "RCrelay_d_img": (0, 33), "RCrelay_l_img": (-24, 2),
        "RCrelay_u_img": (0, -12), "RCrelay_r_img": (32, 2)}),
    "User defined relay": ("ud", {
        "UDrelay_d_img": (0, 33), "UDrelay_l_img": (-24, 2),
        "UDrelay_u_img": (0, -12), "UDrelay_r_img": (32, 2)}),
    "Mho distance relay": ("zm", {
        "measZ_d_img": (0, 33), "measZ_l_img": (-24, 2),
        "measZ_u_img": (0, -12), "measZ_r_img": (32, 2)}),
    "Polygonal distance relay": ("pd", {
        "polyg_d_img": (0, 33), "polyg_l_img": (-24, 2),
        "polyg_u_img": (0, -12), "polyg_r_img": (32, 2)}),
    "Mutual impedance": ("M", {"mutual8_r_img": (0, -16), "mutual8_d_img": (0, -16),
                               "mutual8_l_img": (0, -16), "mutual8_u_img": (0, -16)}),
    "Text": ("", {"text_a_img": (0, 32)}),
    "Voltmeter": ("V", {"VoltMeter_a_img": (22, 22)}),
    "Short Circuit": ("SC", {"Short_d_img": (24, 24), "Short_l_img": (24, 24),
                             "Short_u_img": (24, 24), "Short_r_img": (24, 24)}),
    "Open line fault": ("O", {"OpenLine_a_img": (0, 0), "OpenLineh_a_img": (0, 0)}),
}  # fmt: skip
_LABELS = {symbol: place for _, places in PALETTE.values() for symbol, place in places.items()}


def new_diagram(frequency: float = 50.0) -> SldDiagram:
    return SldDiagram(
        version=0.995, title="", frequency=frequency, load_multiplier=1.0, scenarios=(),
        three_times_negative=None, notes=(), components=(), other_lines=(), ignored_lines=(),
    )  # fmt: skip


def nearest(value: float) -> int:
    """The nearest line of the grid."""
    return round(value / GRID) * GRID


def move(diagram: SldDiagram, places: Collection[int], dx: int, dy: int) -> SldDiagram:
    """Move components by steps of the grid, with their labels (``MoveSnap``)."""
    dx, dy = nearest(dx), nearest(dy)
    components = list(diagram.components)
    for place in places:
        components[place] = _moved(components[place], dx, dy)
    return replace(diagram, components=tuple(components))


def _moved(old: SldComponent, dx: int, dy: int) -> SldComponent:
    x, y = old.label_position
    return replace(
        old,
        left=old.left + dx,
        top=old.top + dy,
        label_position=(0, 0) if (x, y) == (0, 0) else (x + dx, y + dy),
    )


def move_label(diagram: SldDiagram, place: int, x: float, y: float) -> SldDiagram:
    """Put a label at another place, which the file keeps and Elplek uses too."""
    position = round(x), round(y)
    if position == (0, 0):  # that stands for its usual place
        position = 1, 0
    components = list(diagram.components)
    components[place] = replace(components[place], label_position=position)
    return replace(diagram, components=tuple(components))


def shown_in_elplek(diagram: SldDiagram) -> SldDiagram:
    """The diagram, moved as a whole if Elplek would open it partly or wholly out of sight.

    One that is larger than the screen begins at its upper left corner. The diagram itself
    is given when Elplek shows all of it, or no more of it at another place.
    """
    components = diagram.components
    if not components:
        return diagram
    ranges = (
        (min(c.left for c in components), max(c.left + c.width for c in components)),
        (min(c.top for c in components), max(c.top + c.height for c in components)),
    )
    away = []
    for (low, high), (first, last), begins in zip(ranges, _SHOWN, _BEGIN):
        begin = next((b for b in begins if b + high - low <= last), begins[-1])
        hidden = low < first or (high > last and low > begin)
        away.append(nearest(begin - low) if hidden else 0)
    if not any(away):
        return diagram
    diagram = with_drawings(diagram, [one.moved(*away) for one in drawings(diagram)])
    return move(diagram, range(len(components)), *away)


def delete(
    diagram: SldDiagram, places: Collection[int], drawn: Collection[int] = ()
) -> SldDiagram:
    """Take components and free drawings away, with the conditions of the relays among them, and out of the graphs
    that are saved.

    One that another relay or current transformer refers to stays: without it the file would
    mean something else.
    """
    removed = [diagram.components[place] for place in places]
    kept = [c for place, c in enumerate(diagram.components) if place not in set(places)]
    identifiers = {c.identifier: c for c in removed if c.identifier}
    diagram = without_components(diagram, identifiers)
    lines, dropping = [], False
    if drawn:
        left = [one for place, one in enumerate(drawings(diagram)) if place not in set(drawn)]
        diagram = with_drawings(diagram, left)
    for line in diagram.other_lines:
        if line.startswith(FLAG):  # a drawing, whose text says nothing about components
            lines.append(line)
            continue
        if line.startswith(_CONDITION + "0"):  # the conditions of a relay begin
            dropping = line[3:] in identifiers
        if line.startswith(_CONDITION) and dropping:
            continue
        if used := next((c for i, c in identifiers.items() if i in line), None):
            raise ValueError(f"{used.label} is used by the settings of a relay")
        lines.append(line)
    for component in kept:
        if component.kind == SUMMING_TRANSFORMER:
            text = ";".join(component.descriptions)
            if used := next((c for i, c in identifiers.items() if i in text), None):
                raise ValueError(f"{used.label} is added by {component.label}")
    return replace(diagram, components=tuple(kept), other_lines=tuple(lines))


def copy(
    diagram: SldDiagram, places: Iterable[int], drawn: Iterable[int] = ()
) -> SldDiagram:
    """A diagram of only these components, with the conditions and equations of their relays, and
    of these free drawings."""
    places = sorted(places)
    components = tuple(_with_list_in_order(diagram, place) for place in places)
    identifiers = {component.identifier for component in components}
    lines, taking = [], False
    for line in diagram.other_lines:
        if line.startswith(_CONDITION + "0"):
            taking = line[3:] in identifiers
        if line.startswith(_CONDITION) and taking:
            lines.append(line)
    lines += equations_of(diagram, tuple(places))
    chosen = [one for place, one in enumerate(drawings(diagram)) if place in set(drawn)]
    diagram = replace(
        diagram, components=components, other_lines=tuple(lines), notes=(), ignored_lines=()
    )
    return with_drawings(diagram, chosen)


def _with_list_in_order(diagram: SldDiagram, place: int) -> SldComponent:
    """The component; the list of a summing current transformer as its coefficients are, since
    those that it adds may not be copied."""
    component = diagram.components[place]
    if component.kind != SUMMING_TRANSFORMER:
        return component
    names = [diagram.components[i].identifier for i in added_places(diagram, place)]
    return _with_list(component, names)


def _with_list(summing: SldComponent, names: Iterable[str]) -> SldComponent:
    descriptions = list(summing.descriptions)
    if len(descriptions) > _IDENTIFIERS:
        descriptions[_IDENTIFIERS] = "".join(f"{name}$" for name in names)
    return replace(summing, descriptions=tuple(descriptions))


def _with_copied_sums(
    result: SldDiagram, copied: SldDiagram, before: int, new: dict[str, str]
) -> SldDiagram:
    """The pasted summing current transformers add the copies, or what was not copied if it is
    in this diagram, each with its coefficient."""
    places = {c.identifier: i for i, c in enumerate(result.components)
              if c.kind == CURRENT_TRANSFORMERS[0] and c.identifier}  # fmt: skip
    for place, old in enumerate(copied.components, before):
        if old.kind != SUMMING_TRANSFORMER or len(old.descriptions) <= _IDENTIFIERS:
            continue
        names = [name for name in old.descriptions[_IDENTIFIERS].split("$") if name]
        order = [new.get(name, name) for name in names]
        summing = _with_list(
            result.components[place], sorted((n for n in order if n in places), key=places.get)
        )
        components = list(result.components)
        components[place] = summing
        result = replace(result, components=tuple(components))
        pairs = {places[n]: pair for n, pair in coefficients(old, order).items() if n in places}
        result = with_coefficients(result, place, pairs)
    return result


def paste(diagram: SldDiagram, copied: SldDiagram, dx: int, dy: int) -> SldDiagram:
    """Add copied components, with new identifiers, and new names for those in use.

    What copied components say about each other is then about the new ones. A summing current
    transformer does not add one that is neither copied nor in this diagram.
    """
    more = [one.moved(nearest(dx), nearest(dy)) for one in drawings(copied)]
    if more:
        diagram = with_drawings(diagram, (*drawings(diagram), *more))
        copied = with_drawings(copied, ())
    diagram, copied = with_equations_of(diagram, copied)
    number = len(copied.components)
    fresh = _identifiers(diagram, number)
    new = {old.identifier: i for old, i in zip(copied.components, fresh) if old.identifier}
    used = {component.label for component in diagram.components}
    components = []
    for component, identifier in zip(copied.components, fresh):
        label = component.label
        if label in used and label not in ("", "."):
            label = _free(used, label.rstrip("0123456789") or label + "_")
        used.add(label)
        components.append(replace(component, identifier=identifier, label=label))
    lines = tuple(line[:3] + new.get(line[3:], line[3:]) for line in copied.other_lines)
    before = len(diagram.components)
    result = replace(
        diagram,
        components=(*diagram.components, *components),
        other_lines=(*diagram.other_lines, *lines),
    )
    result = _with_copied_sums(result, copied, before, new)
    return move(result, range(before, before + number), dx, dy)


def _identifiers(diagram: SldDiagram, number: int) -> list[str]:
    """New ones, as ``CreateID`` makes them: the time and a running number."""
    now = datetime.now()
    time = (f"{now.year} {now.month} {now.day} {now.hour} {now.minute} {now.second} "
            f"{now.microsecond // 1000}")  # fmt: skip
    used = {component.identifier for component in diagram.components}
    found: list[str] = []
    count = len(diagram.components)
    while len(found) < number:
        count += 1
        if f"{time} {count}" not in used:
            found.append(f"{time} {count}")
    return found


def _name(diagram: SldDiagram, letters: str) -> str:
    """The first free name with these letters."""
    return _free({component.label for component in diagram.components}, letters)


def _free(used: Collection[str], letters: str) -> str:
    number = 1
    while f"{letters}{number}" in used:
        number += 1
    return f"{letters}{number}"


def _labelled(component: SldComponent, label: str) -> SldComponent:
    """With a label at its usual place, if the component has one in the file."""
    if not SLD_SYMBOLS[component.symbol].has_label:
        return component
    snap_x, snap_y = SLD_SYMBOLS[component.symbol].snap
    dx, dy = _LABELS[component.symbol]
    place = component.left + dx + snap_x, component.top + dy + snap_y
    return replace(component, label=label, label_position=place)


def _component(symbol: str, left: int, top: int, **values) -> SldComponent:
    shape = SLD_SYMBOLS[symbol]
    sections = {"Load": (_NEW_LOAD_SCENARIO,) * 3, "Transformator": ("0",) * 3}
    settings = {
        "label": "", "width": shape.width, "height": shape.height,
        "label_position": (0, 0), "identifier": "", "descriptions": ("",) * 12,
        "parameters": tuple(SLD_PARAMETERS[shape.kind][1]),
        "sections": sections.get(shape.kind, ()),
        **(mutual_size(symbol, 2) if shape.kind == MUTUAL else {}),
        # Elplek makes a breaker open, and then a network that was just drawn has no voltage
        "status": "wire" if shape.kind == "Breaker" else shape.kind,
        **initial(shape.kind), **values,
    }  # fmt: skip
    return SldComponent(
        symbol=symbol, kind=shape.kind, comments=(),
        left=left, top=top, color=1, reference_voltage=1.0,
        reference_power=1.0, extra_parameter=0, in_use=True, **settings,
    )  # fmt: skip


def at_point(symbol: str, x: float, y: float) -> SldComponent:
    """A new component on the grid, with its first connection point near this place.

    A combined or distance relay has the point there where it gets its current.
    """
    snap_x, snap_y = SLD_SYMBOLS[symbol].snap
    component = _component(symbol, GRID * 10 - snap_x, GRID * 10 - snap_y)
    first = _anchor(component)
    dx, dy = nearest(x - first[0]), nearest(y - first[1])
    return replace(component, left=component.left + dx, top=component.top + dy)


def add(diagram: SldDiagram, symbol: str, x: float, y: float) -> SldDiagram:
    component = replace(at_point(symbol, x, y), identifier=_identifiers(diagram, 1)[0])
    letters = PALETTE[component.kind][0]
    if letters:
        component = _labelled(component, _name(diagram, letters))
    return replace(diagram, components=(*diagram.components, component))


def next_symbol(symbol: str) -> str:
    """The symbol of the same component turned by a quarter, or the same if it has no other."""
    symbols = list(PALETTE.get(SLD_SYMBOLS[symbol].kind, ("", {}))[1])
    return symbols[(symbols.index(symbol) + 1) % len(symbols)] if symbol in symbols else symbol


def turn(diagram: SldDiagram, place: int) -> SldDiagram:
    """Turn a component around its first connection point, or that of its current."""
    old = diagram.components[place]
    symbol = next_symbol(old.symbol)
    if symbol == old.symbol:
        raise ValueError(f"A {old.kind} cannot be turned")
    new = at_point(symbol, *_anchor(old))
    component = replace(
        old, symbol=symbol, left=new.left, top=new.top, width=new.width, height=new.height,
        image_offset=None,
    )  # fmt: skip
    if old.kind == MUTUAL:
        component = replace(component, **mutual_size(symbol, _mutual_count(old)))
    component = _labelled(component, old.label)
    components = list(diagram.components)
    components[place] = component
    return replace(diagram, components=tuple(components))


def direction(component: SldComponent) -> str:
    """ "h" or "v" for a wire or bus that can be stretched, else nothing."""
    shape = SLD_SYMBOLS[component.symbol]
    return "h" if shape.stretch_horizontal else "v" if shape.stretch_vertical else ""


def _straight(kind: str, start: Point, end: Point) -> list[SldComponent]:
    """A wire or bus between two points, in several parts if it is too long for one."""
    along = "h" if start[1] == end[1] else "v"
    axis = 0 if along == "h" else 1
    first, last = sorted((start[axis], end[axis]))
    if last - first > _LONGEST[along] and kind == "bus":
        raise ValueError(f"A bus is not longer than {_LONGEST[along]}")
    parts = []
    while first < last:
        length = min(last - first, _LONGEST[along])
        if along == "h":
            place, size = (first, start[1] - 4), {"width": length, "height": 8}
        else:
            place, size = (start[0] - 4, first), {"width": 8, "height": length}
        parts.append(_component(_WIRE_SYMBOLS[kind, along], *place, **size))
        first += length
    return parts


def _has_current_point(component: SldComponent) -> bool:
    return component.kind in COMBINED or component.kind in DISTANCE


def _outputs(component: SldComponent) -> tuple[Point, ...]:
    """Where a component gives a current to combined and distance relays."""
    if component.kind in CURRENT_TRANSFORMERS:
        return component.points[2:3]
    return component.points[1:2] if component.kind.startswith("relay") else ()


def _anchor(component: SldComponent) -> Point:
    """The point of a component that goes where it is added, and around which it turns."""
    if _has_current_point(component):
        return _current_point(component)
    return component.points[0] if component.points else (component.left, component.top)


def _between(value: int, one: int, other: int) -> bool:
    return min(one, other) <= value <= max(one, other)


class Targets:
    """Where wires and components can be connected to others, those at ``without`` excepted.

    ``terminals`` are the connection points on the grid, and ``lines`` the wires and buses,
    which are connected in all their length. A combined or distance relay gets its current at
    another point than its connection, which is for the voltage: ``inputs`` has those points
    and ``outputs`` those of the transformers and simple relays that give a current there.
    """

    def __init__(
        self, components: Sequence[SldComponent], without: Collection[int] = ()
    ) -> None:
        self.terminals: set[Point] = set()
        self.lines: list[tuple[Point, Point]] = []
        self.inputs: set[Point] = set()
        self.outputs: set[Point] = set()
        left_out = set(without)
        for place, component in enumerate(components):
            if place in left_out or not component.in_use:
                continue
            if direction(component):
                self.lines.append((component.points[0], component.points[1]))
            else:
                if _has_current_point(component):
                    self.inputs.add(_current_point(component))
                self.outputs.update(_outputs(component))
                self.terminals.update(
                    p for p in component.points if p[0] % GRID == p[1] % GRID == 0
                )

    def connects(self, point: Point) -> bool:
        return point in self.terminals or bool(self.lines_at([point]))

    def lines_at(self, points: Iterable[Point]) -> list[tuple[Point, Point]]:
        points = list(points)
        return [
            (a, b)
            for a, b in self.lines
            if any(_between(x, a[0], b[0]) and _between(y, a[1], b[1]) for x, y in points)
        ]

    def _best(self, points: Iterable[Point], x: float, y: float) -> Point | None:
        found = [(hypot(px - x, py - y), (px, py)) for px, py in points]
        distance, point = min(found, default=(REACH + 1, None))
        return point if distance <= REACH else None

    def start(self, x: float, y: float) -> Point:
        """Where a wire begins: at the connection near the pointer or else on the grid."""
        ends = {
            (min(max(nearest(x), min(a[0], b[0])), max(a[0], b[0])),
             min(max(nearest(y), min(a[1], b[1])), max(a[1], b[1])))
            for a, b in self.lines
        }  # fmt: skip
        found = self._best(self.terminals, x, y) or self._best(ends, x, y)
        return found or (nearest(x), nearest(y))

    def end(
        self,
        start: Point,
        x: float,
        y: float,
        since: tuple[float, float] | None = None,
        before: Point | None = None,
    ) -> Point:
        """Where a straight line from ``start`` ends, for the pointer at this place.

        It goes the way that the pointer went from ``since``, where it was when ``start`` was
        chosen, which may be beside ``start``. It is ``start`` while the pointer is still on
        the other side of it, and does not go back over the line that came from ``before``.
        """
        pointer, since = (x, y), since or start
        way = (x - since[0], y - since[1])

        def possible(along: int) -> bool:
            back = before is not None and before[1 - along] == start[1 - along]
            if back and way[along] * (start[along] - before[along]) < 0:
                return False
            return (pointer[along] - start[along]) * way[along] > 0

        ways = [along for along in (0, 1) if possible(along)]
        if not ways:
            return start
        along = max(ways, key=lambda n: abs(way[n]))
        wide = along == 0
        if wide:
            y = start[1]
        else:
            x = start[0]
        axis = 1 - along  # the coordinate that stays
        sign = 1 if way[along] > 0 else -1

        def ahead(point: Point) -> bool:
            return (point[along] - start[along]) * sign > 0

        terminals = [p for p in self.terminals if p[axis] == start[axis] and ahead(p)]
        crossings = [
            (a[0], start[1]) if wide else (start[0], a[1])
            for a, b in self.lines
            if a[1 - axis] == b[1 - axis] and _between(start[axis], a[axis], b[axis])
        ]
        found = self._best(terminals, x, y)
        found = found or self._best(filter(ahead, crossings), x, y)
        return found or (nearest(x), nearest(y))

    def of_path(self, points: Sequence[Point]) -> list[Point]:
        """Where a wire through these points is connected: also where it crosses others."""
        found = {point for point in points if self.connects(point)}
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            found.update(
                p for p in self.terminals if _between(p[0], x1, x2) and _between(p[1], y1, y2)
            )
            for a, b in self.lines:
                x, y = max(min(x1, x2), min(a[0], b[0])), max(min(y1, y2), min(a[1], b[1]))
                if x <= min(max(x1, x2), max(a[0], b[0])) and y <= min(
                    max(y1, y2), max(a[1], b[1])
                ):
                    found.add((x, y))
        return sorted(found)

    def of_components(
        self, components: Iterable[SldComponent], dx: int = 0, dy: int = 0
    ) -> list[Point]:
        """Where components are connected after a move."""
        found: set[Point] = set()
        for component in components:
            points = [(x + dx, y + dy) for x, y in component.points]
            if direction(component):
                found.update(self.of_path(points[:2]))
            elif _has_current_point(component):
                x, y = _current_point(component)
                found.update({(x + dx, y + dy)} & self.outputs)
                found.update(p for p in points if p not in self.outputs and self.connects(p))
            else:
                found.update({(x + dx, y + dy) for x, y in _outputs(component)} & self.inputs)
                found.update(point for point in points if self.connects(point))
        return sorted(found)


def wires_under(
    diagram: SldDiagram, start: Point, end: Point, branches: bool = False
) -> list[int]:
    """The wires that join these points in a straight line, or nothing.

    Without ``branches`` there are none either if something else is connected between the points:
    without the wire it would be connected to nothing.
    """
    along = 0 if start[1] == end[1] else 1
    if start == end or start[1 - along] != end[1 - along]:
        return []
    first, last = sorted((start[along], end[along]))
    found = []
    for place, wire in enumerate(diagram.components):
        if wire.kind != "wire" or not wire.in_use or direction(wire) != "hv"[along]:
            continue
        one, other = wire.points[:2]
        if one[1 - along] == start[1 - along] and one[along] < last and other[along] > first:
            found.append((one[along], other[along], place))
    reached = first
    for begin, stop, _ in sorted(found):
        if begin > reached:
            return []
        reached = max(reached, stop)
    if reached < last:
        return []
    places = [place for _, _, place in found]
    if branches:
        return places
    targets = Targets([replace(c, in_use=True) for c in diagram.components], places)
    across = start[1 - along]
    for at in range(first + GRID, last, GRID):
        if targets.connects((at, across) if along == 0 else (across, at)):
            return []
    return places


def joined(points: Sequence[Point]) -> list[Point]:
    """The corners of a path, without the points in the middle of its straight parts."""
    found: list[Point] = []
    for point in points:
        if found and point == found[-1]:
            continue
        if len(found) > 1 and any(
            found[-2][axis] == found[-1][axis] == point[axis] for axis in (0, 1)
        ):
            found.pop()
        found.append(point)
    return found


def add_line(diagram: SldDiagram, kind: str, points: Sequence[Point]) -> SldDiagram:
    """Add a wire through these points or a bus between two."""
    path = joined([(nearest(x), nearest(y)) for x, y in points])
    pairs = list(zip(path, path[1:]))
    if any(a[0] != b[0] and a[1] != b[1] for a, b in pairs):
        raise ValueError("Wires and buses are horizontal or vertical")
    parts = [part for a, b in pairs if a != b for part in _straight(kind, a, b)]
    if not parts:
        return diagram
    if kind == "bus":
        dx, dy = (0, -16) if direction(parts[0]) == "h" else (10, 0)
        name = _name(diagram, "B")
        parts = [
            replace(part, label=name, label_position=(part.left + dx, part.top + dy))
            for part in parts
        ]
    identifiers = _identifiers(diagram, len(parts))
    parts = [replace(part, identifier=i) for part, i in zip(parts, identifiers)]
    return replace(diagram, components=(*diagram.components, *parts))


def stretched(component: SldComponent, last: bool, to: float) -> SldComponent:
    """A wire or bus whose first or ``last`` end is at another place, at least a step long."""
    along = direction(component)
    axis = 0 if along == "h" else 1
    first, second = component.points[0][axis], component.points[1][axis]
    longest = _LONGEST[along]
    if last:
        second = min(max(nearest(to), first + GRID), first + longest)
    else:
        first = max(min(nearest(to), second - GRID), second - longest)
    if along == "h":
        return replace(component, left=first, width=second - first)
    return replace(component, top=first, height=second - first)


def stretch(diagram: SldDiagram, place: int, last: bool, to: float) -> SldDiagram:
    components = list(diagram.components)
    components[place] = stretched(components[place], last, to)
    return replace(diagram, components=tuple(components))
