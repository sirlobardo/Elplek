"""Activation times of the overcurrent relays of a diagram.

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

A "Summing Current Transformer" gives the weighted sum of `sld_summing` in place of its
own current, with its own ratio, connection and mode.

The combined relays, "PGQ", electromechanical, recloser and user defined, follow the same
rules, but each of their modules acts alone, with up to four definite times and a curve of
`relay_curves`.
The modules get the largest phase current (P), the sum of the phases (G) or the negative
sequence current (Q), which counts three times unless the file says otherwise; a recloser
or user defined relay has two modules of each. Their time is not below the smallest response time.

A module of a combined relay may be directional. It looks only forward, and for a fault behind
it Elplek writes "R" instead of the time. The direction is the one at the beginning of a
dynamic fault, from the voltage where the relay is drawn (``SeqZone``, ``elplex.pas``):

* After a three-phase fault it is forward when the positive sequence power at the angle of the
  line is above 1 % of the voltage before the fault times 1 A. That voltage also takes the
  place of one below 0.1 V.
* After the other faults it is forward when the negative sequence impedance is below half of
  the line's.
* The current is the one that the relay gets, with the ratio and the delta of its current
  transformer, but the voltage is the primary one. Nothing corrects the turn of a delta, and
  an impedance from a secondary current is larger by the ratio. A "Sum Current Transformer"
  gives no negative sequence current, so that unsymmetrical faults are reverse there.
* A relay without a bus at its connection point measures zero voltage, and a
  `RelayWithoutVoltageWarning` is given. Its three-phase faults are then all reverse.

After an IEC 60909 fault the only current is the initial one, taken as constant:

* The definite times are again examined from the largest current downwards, and the first
  one whose I0 is not above the current gives the result. The inverse time is that of the
  curve at this current. It may lie above the smallest I0 and is not limited.
* "Q" is the negative sequence current itself, whatever the file says. A "Sum Current
  Transformer" gives the sum of the phases as all three phase currents
  (``SumCurrents``, ``elplex.pas``), so that "P" is the sum, "G" three times the sum and
  "Q" zero.
* The direction is not examined, and a directional relay acts. Elplek warns of this
  ("directionality not in use") for each relay with a directional module, whether it
  acts or not; the port gives a `DirectionalityNotInUseWarning` with the same text.

This is Elplek's rule, also where it differs from a real relay. The fault is never cleared
by the relays.

A "PGQ" module may have a user defined equation, which the number of its curve picks from
those of Elplek's folder and then of the file (see `_relay_equation`);
`elplek.relay_equations` has the parser. A remainder of a division by zero stops Elplek's
calculation with "Division by zero", and refuses the fault.

Refused are two inverse times at one current transformer, of which Elplek uses the first
after a warning; a delta behind a sum current transformer; a user
defined curve with a point that is not positive before the last one; and, in a dynamic
fault, a definite time that is not within the calculated instants, for which Elplek uses
the current of the first one. A combined relay uses the settings of its group in use, or
of the group that the breakers choose (`elplek.sld_relay_groups`).
`sld_distance_relays` is for the distance relays.
"""

from __future__ import annotations

import warnings
from cmath import exp, phase
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from math import cos, pi, radians, sqrt

import numpy as np

from .relay_curves import (
    MAX_TIME,
    USER_EQUATIONS,
    USER_POINTS,
    ElectromechanicalCurve,
    PgqCurve,
    RecloserCurve,
    UserDefinedCurve,
)
from .relay_equations import (
    ELPLEK_EQUATIONS,
    EquationCurve,
    RelayEquation,
    RelayEquationStop,
    relay_equations,
)
from .sld import (
    DirectionalityNotInUseWarning,
    RelayWithoutVoltageWarning,
    SldComponent,
    SldDiagram,
    SldError,
    connect_sld,
)
from .sld_dynamic_fault import SldDynamicFault
from .sld_iec60909 import SldIecFault
from .sld_relay_groups import sld_relay_parameter_groups
from .sld_summing import SUMMING_TRANSFORMER, _setting, current_transformer_settings
from .sld_symbols import SLD_SYMBOLS
from .symmetrical_components import PhaseCurrents, sequence_to_phase_currents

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
_USER_DEFINED = "User defined relay"
_TWO_UNITS = (_RECLOSER, _USER_DEFINED)  # two modules for each quantity
_COMBINED = (_PGQ, _ELECTROMECHANICAL, *_TWO_UNITS)
_QUANTITIES = ("P", "G", "Q")  # phase, ground and negative sequence
_SUM_TRANSFORMER = "Sum Current Transformer"
_CURRENT_TRANSFORMERS = ("Current Transformer", _SUM_TRANSFORMER, SUMMING_TRANSFORMER)
_PARAMETER_SETS = 6
_EQUATION_LINES = 6  # of a "PGQ" relay's information for one group of settings
_LAST_TIME = 100.0  # s, the end of the search after the last definite time
_TURN = exp(2j * pi / 3)


@dataclass(frozen=True)
class SldRelayActivation:
    """The relays at one current transformer and when they act.

    ``time_s`` and ``relay``, the label of the relay that acts, are ``None`` when none
    does. ``relays`` has the labels in the order of the drawing's components.

    A combined relay has one entry for each of its modules: ``quantity`` is "P", "G" or
    "Q", and ``unit`` 2 for the second one of a recloser or user defined relay. ``reverse``
    tells that a directional one would act, but for a fault in the other direction.

    Labels may repeat in a diagram: ``place``, ``relay_places`` and ``acting_place`` are the
    places of the same components in ``diagram.components``.
    """

    current_transformer: str
    relays: tuple[str, ...]
    time_s: float | None
    relay: str | None
    quantity: str | None = None
    unit: int = 1
    reverse: bool = False
    place: int | None = field(default=None, compare=False)
    relay_places: tuple[int, ...] = field(default=(), compare=False)
    acting_place: int | None = field(default=None, compare=False)


@dataclass(frozen=True)
class _Measured:
    """The phase values at a relay when the fault begins, for its direction."""

    voltages: PhaseCurrents
    currents: PhaseCurrents
    prefault: complex  # voltage of phase a, zero if not known
    symmetrical: bool


def _sequences(phases: PhaseCurrents) -> tuple[complex, complex]:
    """The positive and the negative sequence."""
    a, b, c = phases
    return (a + _TURN * b + _TURN**2 * c) / 3, (a + _TURN**2 * b + _TURN * c) / 3


def _angle(value: complex) -> float:
    return phase(value) if value else 0.0


def _is_in_direction(
    measured: _Measured, forward: bool, line_impedance: float, line_angle: float
) -> bool:
    """Whether the fault is ahead or, if not ``forward``, behind (``SeqZone``).

    ``line_impedance`` is in ohm and ``line_angle`` in radians.
    """
    voltage, negative_voltage = _sequences(measured.voltages)
    current, negative_current = _sequences(measured.currents)
    if measured.symmetrical:
        if abs(voltage) < 0.1:
            voltage = measured.prefault
        power = (
            abs(voltage) * abs(current) * cos(_angle(voltage) - _angle(current) - line_angle)
        )
        least = 0.01 * abs(measured.prefault) if abs(measured.prefault) > 10 else 0.1
        return power > least if forward else power < -least
    size = abs(negative_current)
    impedance = 1e6
    if size > 0.001:
        turned = negative_current * exp(1j * line_angle)
        impedance = (negative_voltage * turned.conjugate()).real / size**2
    limit = 0.5 * line_impedance
    return impedance < limit if forward else impedance > limit + 0.1


def _simple_relays(diagram: SldDiagram) -> dict[int, list[int]]:
    """The places of the current transformers and those of the simple relays at each."""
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
    return groups


def _current_sources(diagram: SldDiagram) -> dict[tuple[int, int], int]:
    """Where combined and distance relays find the current of which current transformer.

    They are the third points of the transformers and the right ends of simple relays.
    """
    components, groups = diagram.components, _simple_relays(diagram)
    points: dict[tuple[int, int], int] = {}
    for place in groups:
        points.setdefault(components[place].points[2], place)
    chained = sorted((i, place) for place, group in groups.items() for i in group)
    for index, place in chained:
        points.setdefault(components[index].points[1], place)
    return points


def _relay_groups(diagram: SldDiagram) -> list[tuple[int, list[SldComponent]]]:
    """The places of the current transformers with relays, and these in file order.

    The simple relays of a current transformer are one group, a combined relay is another.
    """
    components, groups = diagram.components, _simple_relays(diagram)
    result = [
        (place, [components[i] for i in sorted(group)]) for place, group in groups.items() if group
    ]
    points = _current_sources(diagram)
    for component in components:
        if component.kind in _COMBINED and component.in_use:
            place = points.get(_current_point(component))
            if place is not None:
                result.append((place, [component]))
    return sorted(result, key=lambda entry: entry[0])


def relays_at_transformers(diagram: SldDiagram) -> tuple[tuple[int, tuple[int, ...]], ...]:
    """The current transformers and the relays in use at each, by their places.

    The simple relays of a transformer are together, and each combined relay is alone.
    """
    places = {id(component): place for place, component in enumerate(diagram.components)}
    return tuple(
        (transformer, tuple(places[id(relay)] for relay in relays))
        for transformer, relays in _relay_groups(diagram)
    )


def _current_point(relay: SldComponent) -> tuple[int, int]:
    """Where a combined or a distance relay gets its current (``FindCTcurr``, ``elplex.pas``).

    It is the same point of the picture in every direction. The connection point of the
    symbol is for the voltage.
    """
    (x, y), (inner_x, inner_y) = relay.points[0], SLD_SYMBOLS[relay.symbol].points[0]
    return x - inner_x, y - inner_y + 16


def _relay_phases(transformer: SldComponent, phases: np.ndarray) -> np.ndarray:
    """The phase currents that relays get, by instant and phase (``ProcessCTcurr``)."""
    secondary, connection, ratio, mode = current_transformer_settings(transformer)
    scale = 1.0 if mode == 0 else 1 / ratio if mode == 1 else 1 / (ratio * secondary)
    if _has_delta(transformer):
        # a - b or a - c, and so on
        phases = (phases - np.roll(phases, -1 if connection == 1 else 1, axis=1)) / sqrt(3)
    return scale * phases


def _relay_currents(
    transformer: SldComponent, sequences: np.ndarray, triple_negative: bool | None
) -> dict[str, np.ndarray]:
    """The currents that relays get at every instant, by quantity (``GetCurrMagn``).

    ``sequences`` has the positive, negative and zero current of each instant. "Q" is
    three times the negative sequence current if ``triple_negative``, and always behind a
    delta, which leaves nothing for "G". With ``None`` it is never three times.
    """
    secondary, connection, ratio, mode = current_transformer_settings(transformer)
    scale = 1.0 if mode == 0 else 1 / ratio if mode == 1 else 1 / (ratio * secondary)
    phases = np.array(
        [sequence_to_phase_currents(zero, one, two) for one, two, zero in sequences]
    )
    delta = _has_delta(transformer)
    ground = np.abs(phases.sum(axis=1))
    largest = np.abs(phases).max(axis=1)
    triple = triple_negative or (delta and triple_negative is not None)
    negative = np.abs(sequences[:, 1]) * (3 if triple else 1)
    if transformer.kind == _SUM_TRANSFORMER:
        if delta:
            raise SldError(f"{transformer.label}: a delta behind a sum current transformer")
        if triple_negative is not None:
            largest = ground
    if delta:
        ground = np.zeros(len(phases))
        return {
            "P": np.abs(_relay_phases(transformer, phases)).max(axis=1),
            "G": ground,
            "Q": scale * negative,
        }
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


def _constant_definite_time(
    current: float, settings: Sequence[tuple[float, float]]
) -> tuple[float | None, int]:
    """`_definite_time` of a current that does not change.

    ``GetTime`` finds no crossing, because an IEC calculation clears the instants.
    """
    for i, (level, delay) in enumerate(settings):
        if min(level, delay) > 0 and current >= level:
            return delay, i
    return None, -1


def _simple_activation(
    transformer: SldComponent,
    relays: Sequence[SldComponent],
    places: Sequence[int],
    times: Sequence[float] | None,
    currents: Sequence[float],
) -> SldRelayActivation:
    """``times`` is ``None`` for the one constant current of an IEC 60909 fault."""
    inverse = [relay for relay in relays if relay.kind in _INVERSE_TIMES]
    if len(inverse) > 1:
        raise SldError(f"{transformer.label} has more than one inverse time relay")
    # equal currents stay in the order of the file (``SortActCurrents``)
    definite = sorted(
        (relay for relay in relays if relay.kind == _DEFINITE_TIME),
        key=lambda relay: -_setting(relay, "I0"),
    )
    settings = [(_setting(relay, "I0"), _setting(relay, "t")) for relay in definite]
    if times is None:
        time, index = _constant_definite_time(currents[0], settings)
    else:
        for relay, entry in zip(definite, settings, strict=True):
            _check_definite_times(relay.label, [entry], times[-1])
        time, index = _definite_time(times, currents, settings)
    acting = definite[index] if time is not None else None
    if time is None and inverse:
        relay = inverse[0]
        start, multiplier = _setting(relay, "Is"), _setting(relay, "k")
        if start > 0 and multiplier > 0:
            curve = _simple_curve(*_INVERSE_TIMES[relay.kind], start, multiplier)
            if times is None:
                time = curve(currents[0])
                time = time if time > 0 else None
            else:
                time = _inverse_time(times, currents, curve, start, _usable(settings))
            acting = relay if time is not None else None
    return SldRelayActivation(
        transformer.label,
        tuple(relay.label for relay in relays),
        time,
        acting.label if acting is not None else None,
        acting_place=next((i for i, r in zip(places, relays) if r is acting), None),
    )


def _module_setting(relay: SldComponent, module: int, row: int) -> float:
    """A setting of a module of a combined relay (``imagodef.pas``).

    The rows are counted from the curve, which is 0. The electromechanical and "PGQ" relays
    also have the group of the curve before it, as row -1.
    """
    if relay.kind in _TWO_UNITS:
        return _setting(relay, f"p{6 * row + module + 1}")
    return _setting(relay, f"p{3 * (row + 1) + module + 1}")


def _definite_settings(
    relay: SldComponent, module: int
) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """All the (I0, t) of a module, and those with a current, the largest one first."""
    settings = [
        (_module_setting(relay, module, row), _module_setting(relay, module, row + 1))
        for row in (8, 10, 12, 14)
    ]
    used = sorted((entry for entry in settings if entry[0] > 0), key=lambda entry: -entry[0])
    return settings, used


InverseCurve = (
    PgqCurve | EquationCurve | ElectromechanicalCurve | RecloserCurve | UserDefinedCurve
)


def _module_curve(
    relay: SldComponent,
    module: int,
    equations: Sequence[RelayEquation],
    folder: Sequence[RelayEquation],
) -> InverseCurve | None:
    """The inverse time of a module of a combined relay, ``None`` if it has none."""

    def value(row: int) -> float:
        return _module_setting(relay, module, row)

    start, multiplier, adder = value(1), value(4), value(5)
    if start <= 0 or multiplier <= 0:
        return None
    numbers = (start, max(value(2), 1.0), multiplier, adder)
    if relay.kind == _USER_DEFINED:
        return UserDefinedCurve(*numbers, *_user_points(relay, module))
    number = round(value(0))
    if relay.kind == _RECLOSER:
        return RecloserCurve(*numbers, number)
    group = round(value(-1))
    if relay.kind == _ELECTROMECHANICAL:
        return ElectromechanicalCurve(*numbers, group, number)
    if group > USER_EQUATIONS:
        raise SldError(f"{relay.label} has an unknown group of curves")
    if group < USER_EQUATIONS:
        return PgqCurve(*numbers, group, number)
    equation = _relay_equation(relay, module, number, equations, folder)
    # without any equation Elplek gives no time (``PQTimeOrCurr``)
    return None if equation is None else EquationCurve(*numbers, equation)


def _combined_activation(
    transformer: SldComponent,
    relay: SldComponent,
    acting_place: int,
    times: Sequence[float] | None,
    currents: dict[str, list[float]],
    module: int,
    measured: Callable[[], _Measured] | None = None,
    equations: Sequence[RelayEquation] = (),
    folder: Sequence[RelayEquation] = (),
) -> SldRelayActivation:
    """One module of a combined relay, counted from 0.

    ``times`` is ``None`` for the one constant current of an IEC 60909 fault. Without
    ``measured`` the direction is not examined.
    """
    two_units = relay.kind in _TWO_UNITS

    def value(row: int) -> float:
        return _module_setting(relay, module, row)

    factor, least_time = value(2), value(6)
    settings, definite = _definite_settings(relay, module)
    quantity = _QUANTITIES[module // 2 if two_units else module]
    crossing = quantity
    if two_units and module > 0:
        # ``GetTime`` takes the module for the quantity: 2 is G and the others are Q,
        # but P behind a delta from the fourth on
        crossing = "G" if module == 1 else "Q"
        if module > 2 and _has_delta(transformer):
            crossing = "P"
    if times is None:
        time, _ = _constant_definite_time(currents[quantity][0], definite)
    else:
        _check_definite_times(relay.label, settings, times[-1])
        time, _ = _definite_time(times, currents[quantity], definite, currents[crossing])
    curve = _module_curve(relay, module, equations, folder) if time is None else None
    if curve is not None:
        if times is None:
            time = curve.time(currents[quantity][0])
            time = max(time, least_time) if time > 0 else None
            if time == MAX_TIME and factor >= 1:
                time = None
        else:
            time = _inverse_time(
                times, currents[quantity], curve.time, curve.pickup, _usable(definite), least_time
            )
        if time is not None and factor >= 1 and 0 < curve.current(time) < curve.least:
            time = None
    reverse = False
    if measured is not None and time is not None and value(18) != 0:
        line_impedance, line_angle = value(19), radians(value(20))
        if not _is_in_direction(measured(), True, line_impedance, line_angle):
            time, reverse = None, True
    return SldRelayActivation(
        transformer.label,
        (relay.label,),
        time,
        relay.label if time is not None else None,
        quantity,
        module % 2 + 1 if two_units else 1,
        reverse,
        acting_place=acting_place if time is not None else None,
    )


def _relay_equation(
    relay: SldComponent,
    module: int,
    curve: int,
    equations: Sequence[RelayEquation],
    folder: Sequence[RelayEquation],
) -> RelayEquation | None:
    """The equation of a module of a "PGQ" relay, ``None`` if Elplek has none.

    The number of the curve tells which one of ``equations`` (``PQTimeOrCurr``,
    ``relcurr.pas``), within them. While Elplek reads the file it has only the equations of
    its ``folder``, and it takes the one with the name and text of the module's equation
    instead (``FindEquations``, ``skemadef.pas``). They are in the additional information of
    the relay, after its groups of settings and their descriptions, for each group.
    """
    group = round(_setting(relay, "p88"))
    if 1 <= group <= _PARAMETER_SETS:
        information = relay.sections[2 * _PARAMETER_SETS :]
        place = _EQUATION_LINES * (group - 1) + 2 * module
        named = tuple(information[place : place + 2])
        for number, equation in enumerate(folder, 1):
            if (equation.name, equation.text) == named:
                curve = number
                break
    if not equations:
        return None
    return equations[min(max(curve, 1), len(equations)) - 1]


def _user_points(
    relay: SldComponent, module: int
) -> tuple[tuple[tuple[float, float], ...], int]:
    """The currents and times of a user defined curve, and the number of its last point."""
    first = 175 + 2 * USER_POINTS * module
    points = [
        (_setting(relay, f"p{number}"), _setting(relay, f"p{number + 1}"))
        for number in range(first, first + 2 * USER_POINTS, 2)
    ]
    count = next((i for i, point in enumerate(points) if min(point) <= 0), USER_POINTS)
    if any(any(point) for point in points[count:]):
        raise SldError(f"{relay.label} has a curve with a point that is not positive")
    # Elplek saves this number when the points change
    return tuple(points[:count]), round(_setting(relay, f"p{175 + 12 * USER_POINTS + module}"))


def _has_delta(transformer: SldComponent) -> bool:
    _, connection, _, mode = current_transformer_settings(transformer)
    return connection > 0 and mode > 0


def _initial_relay_currents(
    transformer: SldComponent, phases: PhaseCurrents
) -> dict[str, list[float]]:
    """The currents that relays get after an IEC 60909 fault (``GetIEC_CTcurrent``)."""
    if transformer.kind == _SUM_TRANSFORMER:
        phases = (sum(phases),) * 3
    turn = exp(2j * pi / 3)
    a, b, c = phases
    sequences = [a + turn * b + turn**2 * c, a + turn**2 * b + turn * c, a + b + c]
    currents = _relay_currents(transformer, np.array([sequences]) / 3, None)
    return {quantity: values.tolist() for quantity, values in currents.items()}


def _measured_by(
    fault: SldDynamicFault, place: int, relay: SldComponent
) -> Callable[[], _Measured]:
    """What a combined relay at a current transformer gets when the fault begins."""

    def measured() -> _Measured:
        diagram = fault.data.diagram
        index = next(i for i, other in enumerate(diagram.components) if other is relay)
        row = fault._rows.get(connect_sld(diagram)[index][0])
        voltages, prefault = (0j, 0j, 0j), 0j
        if row is None:
            warnings.warn(
                f"{relay.label} is directional and not at a bus of the network: it measures "
                "zero voltage, as in Elplek",
                RelayWithoutVoltageWarning,
                stacklevel=4,
            )
        else:
            one, two, zero = fault._voltages[0, :, row]
            voltages = sequence_to_phase_currents(zero, one, two)
            prefault = complex(fault._prefault[row])
        transformer = diagram.components[place]
        first, second, earth = fault._measured(place)[0]
        phases = np.array([sequence_to_phase_currents(earth, first, second)])
        if transformer.kind == _SUM_TRANSFORMER:
            phases = np.repeat(phases.sum(axis=1, keepdims=True), 3, axis=1)
        return _Measured(
            voltages,
            tuple(_relay_phases(transformer, phases)[0]),
            prefault,
            fault.fault_type == "three_phase",
        )

    return measured


def sld_relay_activations(
    fault: SldDynamicFault | SldIecFault,
    folder_equations: Sequence[RelayEquation] = ELPLEK_EQUATIONS,
) -> tuple[SldRelayActivation, ...]:
    """When the overcurrent relays of the fault's diagram act, by current transformer.

    The currents of a dynamic fault are those of ``fault.times``; Elplek's own instants are
    the default of `solve_sld_dynamic_fault`. That of an IEC 60909 fault is the initial one.
    ``folder_equations`` are those that Elplek reads from the ``.equ`` files of its folder
    when it starts (see `elplek.relay_equations.read_relay_equation`), by default those of
    Elplek 0.995.
    """
    diagram = fault.data.diagram
    times = fault.times if isinstance(fault, SldDynamicFault) else None
    if times is not None and len(times) < 2:
        raise ValueError("the relays need more than one instant")
    triple = diagram.three_times_negative is not False
    equations = relay_equations(diagram.other_lines, folder_equations)
    # the settings of the parameter group that the breakers choose
    grouped = dict(
        zip(map(id, diagram.components), sld_relay_parameter_groups(diagram).components)
    )
    activations: list[SldRelayActivation] = []
    directional: list[str] = []
    places = {id(component): place for place, component in enumerate(diagram.components)}
    for place, relays in _relay_groups(diagram):
        before = len(activations)
        transformer = diagram.components[place]
        if isinstance(fault, SldDynamicFault):
            currents = {
                quantity: values.tolist()
                for quantity, values in _relay_currents(
                    transformer, fault._measured(place), triple
                ).items()
            }
        else:
            currents = _initial_relay_currents(transformer, fault._measured(place))
        at = tuple(places[id(relay)] for relay in relays)
        if relays[0].kind in _SIMPLE:
            activations.append(
                _simple_activation(transformer, relays, at, times, currents["P"])
            )
        else:
            measured = (
                _measured_by(fault, place, relays[0])
                if isinstance(fault, SldDynamicFault)
                else None
            )
            try:
                activations += [
                    _combined_activation(
                        transformer,
                        grouped[id(relays[0])],
                        at[0],
                        times,
                        currents,
                        module,
                        measured,
                        equations,
                        folder_equations,
                    )
                    for module in range(6 if relays[0].kind in _TWO_UNITS else 3)
                ]
            except RelayEquationStop as error:
                # Elplek shows "Division by zero" and draws no time of this and later relays
                raise SldError(f"{relays[0].label}: Elplek stops at {error}") from error
            if times is None and _is_directional(grouped[id(relays[0])]):
                if relays[0].label not in directional:
                    directional.append(relays[0].label)
        activations[before:] = [
            replace(one, place=place, relay_places=at) for one in activations[before:]
        ]
    if directional:
        # ``dir_warn`` of ``RelayTime`` (``shortcmp.pas``), shown by ``ShowWarnings``
        warnings.warn(
            ",".join(directional) + " : directionality not in use",
            DirectionalityNotInUseWarning,
            stacklevel=2,
        )
    return tuple(activations)


def _is_directional(relay: SldComponent) -> bool:
    """Whether a module of a combined relay is set directional (``gPQ_dir``, ``gRC_dir``)."""
    modules = 6 if relay.kind in _TWO_UNITS else 3
    first = 109 if relay.kind in _TWO_UNITS else 58
    return any(_setting(relay, f"p{first + module}") > 0 for module in range(modules))
