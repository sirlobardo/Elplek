"""Activation times of the overcurrent relays of a diagram, in a dynamic fault.

`sld_relay_activations` gives for every current transformer with relays the time that
Elplek shows beside them (``TRelGroup.ActivationTime``, ``shortcmp.pas``). The relays are
its five simple ones: definite time ("relay", I0 and t) and normal, very, extremely and
long time inverse (Is and k), with ``t = k*beta/((I/Is)^alpha - 1)``.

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

This is Elplek's rule, also where it differs from a real relay. The fault is never cleared
by the relays.

Refused are two inverse times at one current transformer, of which Elplek uses the first
after a warning; a definite time that is not within the calculated instants, for which
Elplek uses the current of the first one; and a delta behind a sum current transformer.
The distance, "PGQ", electromechanical, recloser and user defined relays are left out.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import sqrt

import numpy as np

from .sld import SldComponent, SldDiagram, SldError
from .sld_dynamic_fault import SldDynamicFault
from .symmetrical_components import sequence_to_phase_currents

_DEFINITE_TIME = "relay"
# alpha and beta (``InvTimePar``)
_INVERSE_TIMES = {
    "relay (normal inverse)": (0.02, 0.14),
    "relay (very inverse)": (1.0, 13.5),
    "relay (extremely inverse)": (2.0, 80.0),
    "relay (long time inverse)": (1.0, 120.0),
}
_RELAYS = (_DEFINITE_TIME, *_INVERSE_TIMES)
_SUM_TRANSFORMER = "Sum Current Transformer"
_CURRENT_TRANSFORMERS = ("Current Transformer", _SUM_TRANSFORMER)
_LAST_TIME = 100.0  # s, the end of the search after the last definite time


@dataclass(frozen=True)
class SldRelayActivation:
    """The relays at one current transformer and when they act.

    ``time_s`` and ``relay``, the label of the relay that acts, are ``None`` when none
    does. ``relays`` has the labels in the order of the drawing's components.
    """

    current_transformer: str
    relays: tuple[str, ...]
    time_s: float | None
    relay: str | None


def _relay_groups(diagram: SldDiagram) -> list[tuple[int, list[SldComponent]]]:
    """The places of the current transformers with relays, and these in file order."""
    components = diagram.components
    ends = {
        place: (component.points[2], None)
        for place, component in enumerate(components)
        if component.kind in _CURRENT_TRANSFORMERS and component.in_use
    }
    free = [i for i, c in enumerate(components) if c.kind in _RELAYS and c.in_use]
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
    return [
        (place, [components[i] for i in sorted(group)]) for place, group in groups.items() if group
    ]


def _setting(component: SldComponent, name: str) -> float:
    value = component[name]
    if not isinstance(value, (int, float)):
        raise SldError(f"{component.label}: {name} is not a number")
    return float(value)


def _relay_currents(transformer: SldComponent, sequences: np.ndarray) -> np.ndarray:
    """The current that relays get at every instant (``GetCurrMagn``).

    ``sequences`` has the positive, negative and zero current of each instant.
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
    delta = connection != 0 and mode != 0
    if transformer.kind == _SUM_TRANSFORMER:
        if delta:
            raise SldError(f"{transformer.label}: a delta behind a sum current transformer")
        return scale * np.abs(phases.sum(axis=1))
    if delta:
        # a - b or a - c, and so on
        phases = (phases - np.roll(phases, -1 if connection == 1 else 1, axis=1)) / sqrt(3)
    return scale * np.abs(phases).max(axis=1)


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
    times: Sequence[float], currents: Sequence[float], settings: Sequence[tuple[float, float]]
) -> tuple[float | None, int]:
    """The time of the first (I0, t) that acts, and its index."""
    for i, (level, delay) in enumerate(settings):
        if level <= 0 or delay <= 0:
            continue
        if np.interp(delay, times, currents) >= level:
            return delay, i
        end = _LAST_TIME
        if i + 1 < len(settings) and min(settings[i + 1]) > 0:
            end = settings[i + 1][1]
        time = _crossing(times, currents, level, delay, end)
        if time is not None:
            return time, i
    return None, -1


def _inverse_time(
    times: Sequence[float],
    currents: Sequence[float],
    curve: tuple[float, float, float, float],
    definite: tuple[float, float] | None,
) -> float | None:
    """Where the current meets the curve (``GetInvTime``), of (alpha, beta, Is, k).

    ``definite`` has I0 and t of the definite time with the smallest current.
    """
    alpha, beta, start, multiplier = curve
    if start <= 0 or multiplier <= 0:
        return None

    def time_at(current: float) -> float:
        """The curve, -1 up to Is (``TimeAtInvCurr``)."""
        return multiplier * beta / ((current / start) ** alpha - 1) if current > start else -1.0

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
            return met / change if met / change > 0 else None
        time, needed = times[i], next_needed
    return None


def sld_relay_activations(fault: SldDynamicFault) -> tuple[SldRelayActivation, ...]:
    """When the overcurrent relays of the fault's diagram act, by current transformer.

    The currents are those of ``fault.times``; Elplek's own instants are the default of
    `solve_sld_dynamic_fault`.
    """
    diagram, times = fault.data.diagram, fault.times
    if len(times) < 2:
        raise ValueError("the relays need more than one instant")
    activations = []
    for place, relays in _relay_groups(diagram):
        transformer = diagram.components[place]
        inverse = [relay for relay in relays if relay.kind in _INVERSE_TIMES]
        if len(inverse) > 1:
            raise SldError(f"{transformer.label} has more than one inverse time relay")
        # equal currents stay in the order of the file (``SortActCurrents``)
        definite = sorted(
            (relay for relay in relays if relay.kind == _DEFINITE_TIME),
            key=lambda relay: -_setting(relay, "I0"),
        )
        settings = [(_setting(relay, "I0"), _setting(relay, "t")) for relay in definite]
        for relay, (level, delay) in zip(definite, settings, strict=True):
            if level > 0 and delay >= times[-1]:
                raise SldError(
                    f"{relay.label}: t = {delay:g} s is not within the {times[-1]:g} s of the fault"
                )
        currents = _relay_currents(transformer, fault._measured(place)).tolist()
        time, index = _definite_time(times, currents, settings)
        acting = definite[index] if time is not None else None
        if time is None and inverse:
            relay = inverse[0]
            curve = (*_INVERSE_TIMES[relay.kind], _setting(relay, "Is"), _setting(relay, "k"))
            usable = [entry for entry in settings if min(entry) > 0]
            time = _inverse_time(times, currents, curve, usable[-1] if usable else None)
            acting = relay if time is not None else None
        activations.append(
            SldRelayActivation(
                transformer.label,
                tuple(relay.label for relay in relays),
                time,
                acting.label if acting is not None else None,
            )
        )
    return tuple(activations)
