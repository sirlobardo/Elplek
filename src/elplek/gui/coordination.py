"""Elplek's relay coordination calculator for the window, without Qt.

One relay is set already, and another one, nearer to the source, has to act later than it. The
fault is moved along a line until the first relay is just about to act; the current of the second
one is then what it is set with. In Elplek the short circuit of the diagram is dragged to the
middle of the line first. Here the line is chosen, and the diagram stays as it is.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from ..sld import SldComponent, SldDiagram, SldError, connect_sld
from ..sld_relay_between_buses import (
    _CT_IN_LINE,
    _PARALLEL,
    _short_at,
    sld_relay_coordination_between_buses_fault_impedance,
    solve_sld_relay_coordination_between_buses,
)
from ..sld_relay_characteristics import sld_relay_characteristics
from ..sld_relay_coordination import (
    _LINE,
    _MUTUAL,
    _MUTUAL_NODES,
    _NO_END,
    _SHORT,
    _at,
    _fault_line,
    sld_relay_coordination_fault_impedance,
    solve_sld_relay_coordination,
)
from . import draw
from .phasors import measuring_places

# what is compared in the unsymmetrical faults
COMPARED = {
    "largest": "Largest phase",
    "phase_a": "Phase a",
    "positive": "Positive sequence",
    "negative": "Negative sequence",
    "zero": "3 × zero sequence",
}
_TOO_LARGE = "current setting too large"


@dataclass(frozen=True)
class Coordination:
    """What to calculate, with the labels of current transformers and buses.

    ``downstream`` is that of the relay with the ``setting``, in primary amperes, and
    ``upstream`` that of the relay to be set. The fault is on ``line``, the place of a
    transmission line and which of the lines of a mutual impedance, or somewhere ``between`` two
    buses, on a way that does not touch the buses to ``avoid``. Without both it is on the line
    at whose middle the short circuit is drawn. ``more_impedance`` is Elplek's "multi Z".
    """

    downstream: str
    upstream: str
    setting: float
    line: tuple[int, int] | None = None
    between: tuple[str, str] | None = None
    avoid: tuple[str, ...] = ()
    current: str = "largest"
    more_impedance: bool = False


@dataclass(frozen=True)
class Found:
    """``summary`` has the result in words, with what the other relay is set with at the end.

    ``diagram`` has the short circuit where it was found, on the line at ``place``, ``share`` of
    its length from its first end. There is none if it was not found. ``currents`` are those of
    the two current transformers, in the order of `Coordination`.
    """

    summary: tuple[str, ...]
    diagram: SldDiagram | None = None
    place: int | None = None
    share: float | None = None
    currents: tuple[float, float] | None = None
    can_increase: bool = False


def lines(diagram: SldDiagram) -> dict[tuple[int, int], str]:
    """The names of the transmission lines, also of those of mutual impedances."""
    found = {}
    for place, component in enumerate(diagram.components):
        if not component.in_use:
            continue
        if component.kind == _LINE:
            found[place, 0] = component.label
        elif component.kind == _MUTUAL:
            for index in range(len(component.points) // _MUTUAL_NODES):
                found[place, index] = f"{component.label}, line {index + 1}"
    return found


def drawn_line(diagram: SldDiagram) -> tuple[int, int] | None:
    """The line at whose middle the short circuit of the diagram is, if it is at one."""
    try:
        return _fault_line(diagram)[1:]
    except SldError:
        return None


def transformers(diagram: SldDiagram) -> dict[str, tuple[str, ...]]:
    """The current transformers with a label of their own, and the relays at each of them."""
    labels = [c.label for c in diagram.components if c.label]
    found: dict[str, tuple[str, ...]] = {
        c.label: ()
        for c in diagram.components
        if "Current Transformer" in c.kind and c.in_use and labels.count(c.label) == 1
    }
    for relay, place in measuring_places(diagram).items():
        label = diagram.components[place].label
        if label in found:
            found[label] += (diagram.components[relay].label,)
    return found


def named(label: str, relays: tuple[str, ...]) -> str:
    return f"{', '.join(relays)} ({label})" if relays else label


def settings_of(diagram: SldDiagram, label: str) -> list[tuple[float, str]]:
    """The primary currents at which the relays of a current transformer begin to act or act
    faster, the largest one first, with the relay and its module."""
    try:
        curves = sld_relay_characteristics(diagram)
    except (ArithmeticError, LookupError, ValueError):
        return []
    found: dict[float, str] = {}
    for curve in curves:
        if curve.current_transformer != label or not curve.points:
            continue
        steps = [a[0] for a, b in zip(curve.points, curve.points[1:]) if a[0] == b[0]]
        for current in {curve.points[0][0], *steps}:
            found.setdefault(current, " ".join(filter(None, (*curve.relays, curve.quantity))))
    return sorted(found.items(), reverse=True)


def _middle(component: SldComponent, index: int) -> tuple[int, int]:
    if component.kind == _MUTUAL:
        return component.points[index * _MUTUAL_NODES + 2]
    (x1, y1), (x2, y2) = component.points[:2]
    return (x1 + x2) // 2, (y1 + y2) // 2


def _with_short(diagram: SldDiagram, line: tuple[int, int]) -> SldDiagram:
    """The diagram with one short circuit, at the middle of a line."""
    shorts = [i for i, c in enumerate(diagram.components) if c.kind == _SHORT]
    in_use = [i for i in shorts if diagram.components[i].in_use]
    if not shorts:
        diagram = draw.add(diagram, next(iter(draw.PALETTE[_SHORT][1])), 0, 0)
        shorts = [len(diagram.components) - 1]
    chosen = (in_use or shorts)[0]
    components = list(diagram.components)
    for place in shorts:
        components[place] = replace(components[place], in_use=place == chosen)
    diagram = replace(diagram, components=tuple(components))
    return _short_at(diagram, chosen, _middle(diagram.components[line[0]], line[1]))


def _where(diagram: SldDiagram, line: tuple[int, int], share: float) -> str:
    """Where the fault is, from the bus at the first end of the line if there is one."""
    place, index = line
    end = connect_sld(diagram)[place][index * _MUTUAL_NODES]
    buses = [
        c.label
        for c, nodes in zip(diagram.components, connect_sld(diagram))
        if c.kind == "bus" and c.label not in ("", ".") and nodes[0] == end
    ]
    text = f"Fault at {100 * share:.1f} % of {lines(diagram)[line]}"
    return f"{text}, from {buses[0]}" if buses else text


def coordinate(
    diagram: SldDiagram,
    wanted: Coordination,
    fault_type: str,
    scenario: str | None,
    quantity: Callable[[float, str], str],
) -> Found:
    """Find the fault. ``quantity`` writes a value with its unit."""
    if not wanted.setting > 0:
        raise ValueError("Give the setting of the relay that is set already, in primary amperes.")
    if wanted.downstream == wanted.upstream:
        raise ValueError("Choose two different current transformers.")
    at = transformers(diagram)
    for label in (wanted.downstream, wanted.upstream):
        if label not in at:
            raise ValueError(f"No current transformer in use has the label {label} for itself.")
    first, second = (named(label, at[label]) for label in (wanted.downstream, wanted.upstream))
    options = {"current": wanted.current, "scenario": scenario}
    values = wanted.downstream, wanted.upstream, wanted.setting
    known = lines(diagram)
    if not known:
        raise ValueError("The diagram has no transmission line in use.")
    line = wanted.line or drawn_line(diagram)
    if wanted.between:
        if wanted.between[0] == wanted.between[1]:
            raise ValueError("Choose two different buses.")
        network = _with_short(diagram, line if line in known else next(iter(known)))
        search = solve_sld_relay_coordination_between_buses
        increase = sld_relay_coordination_between_buses_fault_impedance
        values += wanted.between
        options["forbidden"] = wanted.avoid
    elif line not in known:
        raise ValueError("Choose the line where the fault is.")
    else:
        network = _with_short(diagram, line)
        search, increase = solve_sld_relay_coordination, sld_relay_coordination_fault_impedance

    if wanted.more_impedance:
        more = increase(network, *values, fault_type, **options)
        if more.fault_impedance is None:
            return Found((f"{first} still acts with a very large fault impedance.",))
        impedance = f"{more.fault_impedance.real:.4g} + j{more.fault_impedance.imag:.4g} Ω"
        return Found(
            (
                f"Fault at the end, with an impedance of {impedance}",
                f"{first} has a current of {quantity(more.reference_current, 'A')}",
                f"{second} has a current of {quantity(more.measured_current, 'A')}",
            ),
            currents=(more.reference_current, more.measured_current),
        )

    result = search(network, *values, fault_type, **options)
    notes: tuple[str, ...] = ()
    if getattr(result, "warning", "") == _CT_IN_LINE:
        notes = ("One of the current transformers is between the buses.",)
    if result.position is None:
        return _not_found(result, first, second, quantity, notes)
    if wanted.between:
        link = result.lines[result.line]
        line = link.place, link.up // _MUTUAL_NODES if (
            diagram.components[link.place].kind == _MUTUAL
        ) else 0  # fmt: skip
    if not result.converged:
        notes += ("The current at the relay is not quite the setting: use this with care.",)
    return Found(
        (
            *notes,
            _where(diagram, line, result.position),
            f"{first} has a current of {quantity(result.reference_current, 'A')}",
            f"{second} has a current of {quantity(result.measured_current, 'A')}",
        ),
        _at(_with_short(diagram, line), line[0], result.position),
        line[0],
        result.position,
        (result.reference_current, result.measured_current),
    )


def _not_found(result, first: str, second: str, quantity, notes: tuple[str, ...]) -> Found:
    """Why there is no such fault, for each of Elplek's messages."""
    message = result.message
    if message == _NO_END:
        text = (
            f"{first} acts for a fault anywhere there, also at the far end. Try the next line, "
            "or increase the fault impedance."
        )
        return Found((*notes, text), can_increase=True)
    if message == _TOO_LARGE:
        text = f"{first} does not act for any fault there: its setting is too large."
        return Found((*notes, text))
    if "increases" in message:
        found = (
            *notes,
            f"The current of {second} increases while that of {first} decreases, so they cannot "
            "be coordinated in this way.",
        )
        if result.measured_current is not None:
            largest = quantity(result.measured_current, "A")
            found += (f"The largest current of {second} is {largest}",)
        return Found(found)
    if message == _PARALLEL:
        return Found(("There are several ways between the buses. Choose buses to avoid.",))
    if not getattr(result, "lines", True):
        return Found(("No lines alone lead from one bus to the other. Choose buses that do.",))
    return Found((*notes, message))
