"""Activation times of the overcurrent relays of a diagram, in a dynamic fault.

`sld_relay_activations` gives for every current transformer with relays the time that
Elplek shows beside them (``TRelGroup.ActivationTime``, ``shortcmp.pas``). Its five simple
relays are the definite time one ("relay", I0 and t) and the normal, very, extremely and
long time inverse ones (Is and k), with ``t = k*beta/((I/Is)^alpha - 1)``.

* The relays stand side by side, the first one at the third point of its current
  transformer (``ConnectCurrTrafosAndRelays``, ``nodes.pas``). They act as one.
* Their current is the largest of the phase currents or, behind a "Sum Current
  Transformer", the sum of the three, at the calculated instants and on straight lines
  between them. The transformer gives it as it is, divided by its ratio, or as a
  fraction of its secondary current, and with a delta as the difference of two phases
  divided by sqrt(3) (``GetCurrMagn``, ``SecondaryCTCurrents``).
* The definite times are examined from the largest current downwards. One acts when the
  current at its time is not below I0, or else when the current crosses I0 later, but
  before the next one's time. The first that acts gives the result, even when another
  one would be faster.
* If none acts, the inverse time is where the current meets its curve, beginning at the
  smallest I0. A relay does not add up the current of the instants before.

The combined relays, "PGQ", electromechanical and recloser, follow the same rules, but each
of their modules acts alone, with up to four definite times and a curve of `relay_curves`.
The modules get the largest phase current (P), the sum of the phases (G) or the negative
sequence current (Q), which counts three times unless the file says otherwise; a recloser
relay has two modules of each. Their time is not below the smallest response time.

This is Elplek's rule, also where it differs from a real relay. The fault is never cleared
by the relays.

Refused are two inverse times at one current transformer, of which Elplek uses the first
after a warning; a definite time that is not within the calculated instants, for which
Elplek uses the current of the first one; a delta behind a sum current transformer; a
combined relay that would act but is directional; and user defined equations. Only the
main group of a combined relay's settings is used. The distance and user defined relays
are left out.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import sqrt

import numpy as np

from .relay_curves import USER_EQUATIONS, ElectromechanicalCurve, PgqCurve, RecloserCurve
from .sld import SldComponent, SldDiagram, SldError
from .sld_dynamic_fault import SldDynamicFault
from .sld_symbols import SLD_SYMBOLS
from .symmetrical_components import sequence_to_phase_currents

_DEFINITE_TIME = "relay"
# alpha and beta (``InvTimePar``)
_INVERSE_TIMES = {
    "relay (normal inverse)": (0.02, 0.14),
    "relay (very inverse)": (1.0, 13.5),
    "relay (extremely inverse)": (2.0, 80.0),
    "relay (long time inverse)": (1.0, 120.0),
}
_SIMPLE = (_DEFINITE_TIME, *_INVERSE_TIMES)
_PGQ = "PGQ Overcurrent relay"
_ELECTROMECHANICAL = "Electromechanical relay"
_RECLOSER = "Recloser relay"
_COMBINED = (_PGQ, _ELECTROMECHANICAL, _RECLOSER)
_QUANTITIES = ("P", "G", "Q")  # phase, ground and negative sequence
_SUM_TRANSFORMER = "Sum Current Transformer"
_CURRENT_TRANSFORMERS = ("Current Transformer", _SUM_TRANSFORMER)
_LAST_TIME = 100.0  # s, the end of the search after the last definite time


@dataclass(frozen=True)
class SldRelayActivation:
    """The relays at one current transformer and when they act.

    ``time_s`` and ``relay``, the label of the relay that acts, are ``None`` when none
    does. ``relays`` has the labels in the order of the drawing's components.

    A combined relay has one entry for each of its modules: ``quantity`` is "P", "G" or
    "Q", and ``unit`` 2 for the second one of a recloser relay.
    """

    current_transformer: str
    relays: tuple[str, ...]
    time_s: float | None
    relay: str | None
    quantity: str | None = None
    unit: int = 1


def _relay_groups(diagram: SldDiagram) -> list[tuple[int, list[SldComponent]]]:
    """The places of the current transformers with relays, and these in file order.

    The simple relays of a current transformer are one group, a combined relay is another.
    """
    components = diagram.components
    ends = {
        place: (component.points[2], None)
        for place, component in enumerate(components)
        if component.kind in _CURRENT_TRANSFORMERS and component.in_use
    }
    free = [i for i, c in enumerate(components) if c.kind in _SIMPLE and c.in_use]
    groups: dict[int, list[int]] = {place: [] for place in ends}
    changed = True
    while changed:
        changed = False
        for place, (first, last) in ends.items():
            for index in free:
                left, right = components[index].points
                if last is None:
                    if left != first:
                        continue
                    last = right
                elif left == last:
                    last = right
                elif right == first:
                    first = left
                else:
                    continue
                ends[place] = first, last
                groups[place].append(index)
                free.remove(index)
                changed = True
                break
    result = [
        (place, [components[i] for i in sorted(group)]) for place, group in groups.items() if group
    ]
    # a combined relay is at a current transformer or at the right end of a simple relay
    points: dict[tuple[int, int], int] = {}
    for place in ends:
        points.setdefault(components[place].points[2], place)
    chained = sorted((i, place) for place, group in groups.items() for i in group)
    for index, place in chained:
        points.setdefault(components[index].points[1], place)
    for component in components:
        if component.kind in _COMBINED and component.in_use:
            place = points.get(_current_point(component))
            if place is not None:
                result.append((place, [component]))
    return sorted(result, key=lambda entry: entry[0])


def _current_point(relay: SldComponent) -> tuple[int, int]:
    """Where a combined relay gets its current (``FindCTcurr``, ``elplex.pas``).

    It is the same point of the picture in every direction. The connection point of the
    symbol is for the voltage.
    """
    (x, y), (inner_x, inner_y) = relay.points[0], SLD_SYMBOLS[relay.symbol].points[0]
    return x - inner_x, y - inner_y + 16


def _setting(component: SldComponent, name: str) -> float:
    value = component[name]
    if not isinstance(value, (int, float)):
        raise SldError(f"{component.label}: {name} is not a number")
    return float(value)


def _relay_currents(
    transformer: SldComponent, sequences: np.ndarray, triple_negative: bool
) -> dict[str, np.ndarray]:
    """The currents that relays get at every instant, by quantity (``GetCurrMagn``).

    ``sequences`` has the positive, negative and zero current of each instant. "Q" is
    three times the negative sequence current if ``triple_negative``, and always behind a
    delta, which leaves nothing for "G".
    """
    _, secondary, connection, ratio, mode = (
        _setting(transformer, f"p{number}") for number in range(1, 6)
    )
    # ``GetCTmainPar`` replaces what makes no sense
    ratio = ratio if ratio > 0 else 1.0
    secondary = secondary if secondary > 0 else 1.0
    connection = connection if 0 <= connection <= 2 else 0.0
    mode = mode if 0 <= mode <= 2 else 0.0
    scale = 1.0 if mode == 0 else 1 / ratio if mode == 1 else 1 / (ratio * secondary)
    phases = np.array(
        [sequence_to_phase_currents(zero, one, two) for one, two, zero in sequences]
    )
    delta = _has_delta(transformer)
    ground = np.abs(phases.sum(axis=1))
    largest = np.abs(phases).max(axis=1)
    negative = np.abs(sequences[:, 1]) * (3 if triple_negative or delta else 1)
    if transformer.kind == _SUM_TRANSFORMER:
        if delta:
            raise SldError(f"{transformer.label}: a delta behind a sum current transformer")
        largest = ground
    if delta:
        # a - b or a - c, and so on
        phases = (phases - np.roll(phases, -1 if connection == 1 else 1, axis=1)) / sqrt(3)
        largest, ground = np.abs(phases).max(axis=1), np.zeros(len(phases))
    return {"P": scale * largest, "G": scale * ground, "Q": scale * negative}


def _crossing(
    times: Sequence[float], currents: Sequence[float], level: float, start: float, end: float
) -> float | None:
    """When the current first is ``level`` between two times (``GetTime``).

    Elplek does not look into the interval before the last instant.
    """
    start, end = min(start, end), max(start, end)
    for i in range(1, len(times) - 1):
        before, after = currents[i - 1], currents[i]
        if min(before, after) <= level <= max(before, after):
            time = times[i - 1]
            if before != after:
                time += (level - before) * (times[i] - times[i - 1]) / (after - before)
            if start <= time <= end:
                return time if time > 0 else None
    return None


def _definite_time(
    times: Sequence[float],
    currents: Sequence[float],
    settings: Sequence[tuple[float, float]],
    crossing_currents: Sequence[float] | None = None,
) -> tuple[float | None, int]:
    """The time of the first (I0, t) that acts, and its index.

    ``crossing_currents`` are those searched after t, if they are not the same.
    """
    crossing_currents = currents if crossing_currents is None else crossing_currents
    for i, (level, delay) in enumerate(settings):
        if level <= 0 or delay <= 0:
            continue
        if np.interp(delay, times, currents) >= level:
            return delay, i
        end = _LAST_TIME
        if i + 1 < len(settings) and min(settings[i + 1]) > 0:
            end = settings[i + 1][1]
        time = _crossing(times, crossing_currents, level, delay, end)
        if time is not None:
            return time, i
    return None, -1


def _simple_curve(
    alpha: float, beta: float, start: float, multiplier: float
) -> Callable[[float], float]:
    """The time of a simple relay at a current, -1 up to Is (``TimeAtInvCurr``)."""

    def time_at(current: float) -> float:
        if current <= start:
            return -1.0
        return multiplier * beta / ((current / start) ** alpha - 1)

    return time_at


def _inverse_time(
    times: Sequence[float],
    currents: Sequence[float],
    time_at: Callable[[float], float],
    start: float,
    definite: tuple[float, float] | None,
    least_time: float = 0.0,
) -> float | None:
    """Where the current meets the curve ``time_at`` (``GetInvTime``).

    The search begins above the current ``start``. ``definite`` has I0 and t of the
    definite time with the smallest current.
    """

    def interval(index: int, level: float) -> float:
        """The time in the interval before ``index`` at which the current is ``level``."""
        step = currents[index - 1] - currents[index]
        if step == 0:
            return 0.5 * (times[index - 1] + times[index])
        share = (currents[index - 1] - level) / step
        return times[index - 1] + share * (times[index] - times[index - 1])

    count = len(times)
    time, current, first = times[0], currents[0], 1
    if definite is not None:
        level, delay = definite
        if currents[0] > level:
            # begin where the current is no longer above the definite time's
            for first in range(1, count):
                if currents[first] <= level:
                    time, current = interval(first, level), level
                    break
                time, current = times[first], currents[first]
        # the current may cross the vertical line between the two characteristics
        on_curve = time_at(level)
        if on_curve > 0:
            for i in range(1, count):
                before, after = currents[i - 1], currents[i]
                if min(before, after) <= level <= max(before, after):
                    vertical = interval(i, level)
                    if min(on_curve, delay) <= vertical <= max(on_curve, delay) and vertical > 0:
                        return vertical
    if current <= start:
        above = [i for i in range(first, count) if currents[i] > start]
        if not above:
            return None
        first = above[0]
        current = currents[first]
    needed = time_at(current)
    for i in range(first, count):
        next_needed = time_at(currents[i])
        gap, next_gap = time - needed, times[i] - next_needed
        if gap * next_gap <= 0:
            if next_needed <= 0:
                return None
            change = needed - next_needed + times[i] - time
            if change == 0:
                return None
            met = times[i] * (needed - next_needed) - next_needed * (time - times[i])
            return max(met / change, least_time) if met / change > 0 else None
        time, needed = times[i], next_needed
    return None


def _check_definite_times(
    label: str, settings: Sequence[tuple[float, float]], last: float
) -> None:
    for level, delay in settings:
        if level > 0 and delay >= last:
            raise SldError(f"{label}: t = {delay:g} s is not within the {last:g} s of the fault")


def _usable(settings: Sequence[tuple[float, float]]) -> tuple[float, float] | None:
    """The last (I0, t) with which something can act."""
    return next((entry for entry in reversed(settings) if min(entry) > 0), None)


def _simple_activation(
    transformer: SldComponent,
    relays: Sequence[SldComponent],
    times: Sequence[float],
    currents: Sequence[float],
) -> SldRelayActivation:
    inverse = [relay for relay in relays if relay.kind in _INVERSE_TIMES]
    if len(inverse) > 1:
        raise SldError(f"{transformer.label} has more than one inverse time relay")
    # equal currents stay in the order of the file (``SortActCurrents``)
    definite = sorted(
        (relay for relay in relays if relay.kind == _DEFINITE_TIME),
        key=lambda relay: -_setting(relay, "I0"),
    )
    settings = [(_setting(relay, "I0"), _setting(relay, "t")) for relay in definite]
    for relay, entry in zip(definite, settings, strict=True):
        _check_definite_times(relay.label, [entry], times[-1])
    time, index = _definite_time(times, currents, settings)
    acting = definite[index] if time is not None else None
    if time is None and inverse:
        relay = inverse[0]
        start, multiplier = _setting(relay, "Is"), _setting(relay, "k")
        if start > 0 and multiplier > 0:
            curve = _simple_curve(*_INVERSE_TIMES[relay.kind], start, multiplier)
            time = _inverse_time(times, currents, curve, start, _usable(settings))
            acting = relay if time is not None else None
    return SldRelayActivation(
        transformer.label,
        tuple(relay.label for relay in relays),
        time,
        acting.label if acting is not None else None,
    )


def _combined_activation(
    transformer: SldComponent,
    relay: SldComponent,
    times: Sequence[float],
    currents: dict[str, list[float]],
    module: int,
) -> SldRelayActivation:
    """One module of a combined relay, counted from 0."""
    recloser = relay.kind == _RECLOSER
    modules = 6 if recloser else 3

    def value(row: int) -> float:
        """A setting by its place among those that every module has (``imagodef.pas``)."""
        return _setting(relay, f"p{modules * row + module + 1}")

    # the electromechanical and "PGQ" relays also have a group of curves
    shift = 0 if recloser else 1
    start, factor = value(1 + shift), value(2 + shift)
    multiplier, adder, least_time = (value(row + shift) for row in (4, 5, 6))
    settings = [(value(row + shift), value(row + shift + 1)) for row in (8, 10, 12, 14)]
    _check_definite_times(relay.label, settings, times[-1])
    quantity = _QUANTITIES[module // 2 if recloser else module]
    definite = sorted((entry for entry in settings if entry[0] > 0), key=lambda entry: -entry[0])
    crossing = quantity
    if recloser and module > 0:
        # ``GetTime`` takes the module for the quantity: 2 is G and the others are Q,
        # but P behind a delta from the fourth on
        crossing = "G" if module == 1 else "Q"
        if module > 2 and _has_delta(transformer):
            crossing = "P"
    time, _ = _definite_time(times, currents[quantity], definite, currents[crossing])
    if time is None and start > 0 and multiplier > 0:
        numbers = (start, max(factor, 1.0), multiplier, adder)
        if recloser:
            curve = RecloserCurve(*numbers, round(value(0)))
        else:
            kind = PgqCurve if relay.kind == _PGQ else ElectromechanicalCurve
            if kind is PgqCurve and round(value(0)) >= USER_EQUATIONS:
                raise SldError(f"{relay.label} has a user defined equation")
            curve = kind(*numbers, round(value(0)), round(value(1)))
        time = _inverse_time(
            times, currents[quantity], curve.time, curve.pickup, _usable(definite), least_time
        )
        if time is not None and factor >= 1 and 0 < curve.current(time) < curve.least:
            time = None
    if time is not None and value(18 + shift) != 0:
        raise SldError(f"{relay.label} is directional")
    return SldRelayActivation(
        transformer.label,
        (relay.label,),
        time,
        relay.label if time is not None else None,
        quantity,
        module % 2 + 1 if recloser else 1,
    )


def _has_delta(transformer: SldComponent) -> bool:
    return all(0 < _setting(transformer, name) <= 2 for name in ("p3", "p5"))


def sld_relay_activations(fault: SldDynamicFault) -> tuple[SldRelayActivation, ...]:
    """When the overcurrent relays of the fault's diagram act, by current transformer.

    The currents are those of ``fault.times``; Elplek's own instants are the default of
    `solve_sld_dynamic_fault`.
    """
    diagram, times = fault.data.diagram, fault.times
    if len(times) < 2:
        raise ValueError("the relays need more than one instant")
    triple = diagram.three_times_negative is not False
    activations = []
    for place, relays in _relay_groups(diagram):
        transformer = diagram.components[place]
        currents = {
            quantity: values.tolist()
            for quantity, values in _relay_currents(
                transformer, fault._measured(place), triple
            ).items()
        }
        if relays[0].kind in _SIMPLE:
            activations.append(_simple_activation(transformer, relays, times, currents["P"]))
        else:
            activations += [
                _combined_activation(transformer, relays[0], times, currents, module)
                for module in range(6 if relays[0].kind == _RECLOSER else 3)
            ]
    return tuple(activations)
