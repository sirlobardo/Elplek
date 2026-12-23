"""Moving, deleting and adding components, without Qt.

As in `edit`, every change gives a new diagram. The rules are Elplek's (``Skemadef.pas``):
connection points are on a grid of 16, wires and buses are horizontal or vertical and have a
greatest length, a label goes with its component, and a new component has the default
parameters, name and label place of its symbol.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import replace
from datetime import datetime

from ..sld import SldComponent, SldDiagram
from ..sld_load_flow import _NEW_LOAD_SCENARIO
from ..sld_symbols import SLD_PARAMETERS, SLD_SYMBOLS

GRID = 16
_LONGEST = {"h": 608, "v": 448}  # gMaxWidth and gMaxHeight
_CONDITION = "]"  # RelGrup_g
_WIRE_SYMBOLS = {("wire", "h"): "wireh_a_img", ("wire", "v"): "wirev_a_img",
                 ("bus", "h"): "bush_a_img", ("bus", "v"): "busv_a_img"}  # fmt: skip
Point = tuple[int, int]

# The components that can be added: the letters of their names and, for each symbol, the
# place of the label from the corner, both from the hints of ``Imagopas.dfm``. The symbols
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
    "relay": ("d", {"Relay_a_img": (0, 33)}),
    "relay (normal inverse)": ("n", {"Relay_inv_a_img": (0, 33)}),
    "relay (very inverse)": ("v", {"Relay_vinv_a_img": (0, 33)}),
    "relay (extremely inverse)": ("e", {"Relay_einv_a_img": (0, 33)}),
    "relay (long time inverse)": ("l", {"Relay_Ltinv_a_img": (0, 33)}),
    "Voltmeter": ("V", {"VoltMeter_a_img": (22, 22)}),
    "Short Circuit": ("SC", {"Short_d_img": (24, 24), "Short_l_img": (24, 24),
                             "Short_u_img": (24, 24), "Short_r_img": (24, 24)}),
    "Open line fault": ("O", {"OpenLine_a_img": (0, 0), "OpenLineh_a_img": (0, 0)}),
}  # fmt: skip
_LABELS = {symbol: place for _, places in PALETTE.values() for symbol, place in places.items()}


def new_diagram() -> SldDiagram:
    return SldDiagram(
        version=0.995, title="", frequency=50.0, load_multiplier=1.0, scenarios=(),
        three_times_negative=None, notes=(), components=(), other_lines=(), ignored_lines=(),
    )  # fmt: skip


def nearest(value: float) -> int:
    """The nearest line of the grid."""
    return round(value / GRID) * GRID


def _checked(components: Iterable[SldComponent]) -> None:
    for component in components:
        if component.left < 0 or component.top < 0:
            raise ValueError("Elplek's diagrams do not go farther to the left or up")


def move(diagram: SldDiagram, places: Collection[int], dx: int, dy: int) -> SldDiagram:
    """Move components by steps of the grid, with their labels (``MoveSnap``)."""
    dx, dy = nearest(dx), nearest(dy)
    components = list(diagram.components)
    for place in places:
        old = components[place]
        x, y = old.label_position
        components[place] = replace(
            old,
            left=old.left + dx,
            top=old.top + dy,
            label_position=(0, 0) if (x, y) == (0, 0) else (x + dx, y + dy),
        )
    _checked(components[place] for place in places)
    return replace(diagram, components=tuple(components))


def delete(diagram: SldDiagram, places: Collection[int]) -> SldDiagram:
    """Take components away, with the conditions of the relays among them.

    One that another relay or current transformer refers to stays: without it the file would
    mean something else.
    """
    removed = [diagram.components[place] for place in places]
    kept = [c for place, c in enumerate(diagram.components) if place not in set(places)]
    identifiers = {c.identifier: c for c in removed if c.identifier}
    lines, dropping = [], False
    for line in diagram.other_lines:
        if line.startswith(_CONDITION + "0"):  # the conditions of a relay begin
            dropping = line[3:] in identifiers
        if line.startswith(_CONDITION) and dropping:
            continue
        if used := next((c for i, c in identifiers.items() if i in line), None):
            raise ValueError(f"{used.label} is used by the settings of a relay")
        lines.append(line)
    for component in kept:
        if component.kind == "Summing Current Transformer":
            text = ";".join(component.descriptions)
            if used := next((c for i, c in identifiers.items() if i in text), None):
                raise ValueError(f"{used.label} is added by {component.label}")
    return replace(diagram, components=tuple(kept), other_lines=tuple(lines))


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
    used = {component.label for component in diagram.components}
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
    settings = {
        "label": "", "width": shape.width, "height": shape.height,
        "label_position": (0, 0), "identifier": "", **values,
    }  # fmt: skip
    parameters = SLD_PARAMETERS[shape.kind][1]
    sections = {"Load": (_NEW_LOAD_SCENARIO,) * 3, "Transformator": ("0",) * 3}
    return SldComponent(
        symbol=symbol, kind=shape.kind, status=shape.kind, descriptions=("",) * 12, comments=(),
        left=left, top=top, color=1, parameters=tuple(parameters), reference_voltage=1.0,
        reference_power=1.0, extra_parameter=0, in_use=True,
        sections=sections.get(shape.kind, ()), **settings,
    )  # fmt: skip


def at_point(symbol: str, x: float, y: float) -> SldComponent:
    """A new component on the grid, with its first connection point near this place."""
    snap_x, snap_y = SLD_SYMBOLS[symbol].snap
    component = _component(symbol, GRID * 10 - snap_x, GRID * 10 - snap_y)
    first = component.points[0] if component.points else (component.left, component.top)
    dx, dy = nearest(x - first[0]), nearest(y - first[1])
    return replace(component, left=component.left + dx, top=component.top + dy)


def add(diagram: SldDiagram, symbol: str, x: float, y: float) -> SldDiagram:
    component = replace(at_point(symbol, x, y), identifier=_identifiers(diagram, 1)[0])
    component = _labelled(component, _name(diagram, PALETTE[component.kind][0]))
    _checked([component])
    return replace(diagram, components=(*diagram.components, component))


def next_symbol(symbol: str) -> str:
    """The symbol of the same component turned by a quarter, or the same if it has no other."""
    symbols = list(PALETTE.get(SLD_SYMBOLS[symbol].kind, ("", {}))[1])
    return symbols[(symbols.index(symbol) + 1) % len(symbols)] if symbol in symbols else symbol


def turn(diagram: SldDiagram, place: int) -> SldDiagram:
    """Turn a component around its first connection point."""
    old = diagram.components[place]
    symbol = next_symbol(old.symbol)
    if symbol == old.symbol:
        raise ValueError(f"A {old.kind} cannot be turned")
    new = at_point(symbol, *old.points[0])
    component = replace(
        old, symbol=symbol, left=new.left, top=new.top, width=new.width, height=new.height,
        image_offset=None,
    )  # fmt: skip
    component = _labelled(component, old.label)
    _checked([component])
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


def corner(start: Point, end: Point) -> Point:
    """Where a wire between two points turns: the longer way goes first."""
    wide = abs(end[0] - start[0]) >= abs(end[1] - start[1])
    return (end[0], start[1]) if wide else (start[0], end[1])


def add_line(diagram: SldDiagram, kind: str, start: Point, end: Point) -> SldDiagram:
    """Add a wire, with one corner if it needs it, or a straight bus."""
    start, end = (nearest(start[0]), nearest(start[1])), (nearest(end[0]), nearest(end[1]))
    middle = corner(start, end)
    ends = [(start, middle)] if kind == "bus" else [(start, middle), (middle, end)]
    parts = [part for a, b in ends if a != b for part in _straight(kind, a, b)]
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
    _checked(parts)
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
    _checked([components[place]])
    return replace(diagram, components=tuple(components))
