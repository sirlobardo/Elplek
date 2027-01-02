"""The time-current characteristics of the overcurrent relays of a diagram.

Elplek draws one curve for the relays of a current transformer or for each module of a
combined relay (``DrawCombinedChar`` and ``DrawInvTimeChar``, ``relcurr.pas``): the inverse
time up to the smallest current of a definite time, and steps between the definite times.
Above the current of several definite times it is the one with the largest current that acts.

The currents are those of the primary side of the current transformer, whatever the relay is
set in, so the ratio of the transformer is part of the characteristic (``GetRatioRel``).
To compare relays at different voltages, `SldRelayCharacteristic.referred_to` changes the
currents with the ratio of the voltage levels, as Elplek does (``TransformCurr``).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from math import exp, log

from .relay_curves import MAX_TIME
from .relay_equations import (
    ELPLEK_EQUATIONS,
    EquationCurve,
    RelayEquation,
    RelayEquationStop,
    relay_equations,
)
from .sld import SldComponent, SldDiagram, SldError
from .sld_dynamic_fault import SldDynamicFault
from .sld_iec60909 import SldIecFault
from .sld_relay_groups import sld_relay_parameter_groups
from .sld_relays import (
    _DEFINITE_TIME,
    _INVERSE_TIMES,
    _QUANTITIES,
    _SIMPLE,
    _TWO_UNITS,
    _definite_settings,
    _initial_relay_currents,
    _module_curve,
    _module_setting,
    _relay_currents,
    _relay_groups,
    _setting,
    _simple_curve,
    _usable,
)
from .sld_summing import current_transformer_settings
from .sld_voltage_levels import sld_voltage_levels

LARGEST_CURRENT = 1e5  # A, the end of Elplek's scale
_POINTS = 200  # of an inverse time; Elplek has 60
_LARGEST_CURRENT_ROW = 17  # gPQ_Imax, gRC_Imax
Points = tuple[tuple[float, float], ...]


class TimeCurrentCurve:
    """What the curves of relays and equipment have in common."""

    points: Points
    voltage: float | None

    def share_at(self, voltage: float | None) -> float:
        """What a current of the curve is multiplied by at another voltage; 1 if one of the
        voltages is not known, as in Elplek."""
        return self.voltage / voltage if self.voltage and voltage else 1.0

    def referred_to(self, voltage: float | None) -> TimeCurrentCurve:
        """The curve with the currents at another voltage.

        This is the ratio of the voltages alone. An unsymmetrical fault has other currents at
        the other side of a delta-star transformer.
        """
        share = self.share_at(voltage)
        if share == 1:
            return self
        points = tuple((current * share, time) for current, time in self.points)
        return replace(self, points=points, voltage=voltage)

    def time(self, current: float) -> float | None:
        """The time at a primary current, ``None`` where nothing acts."""
        for (i1, t1), (i2, t2) in reversed(tuple(zip(self.points, self.points[1:]))):
            if i1 <= current <= i2:
                if current == i2 or i1 == i2 or t1 == t2:
                    found = t2
                else:
                    share = log(current / i1) / log(i2 / i1)
                    found = exp(log(t1) + share * log(t2 / t1))
                return found if found < MAX_TIME else None
        return None


@dataclass(frozen=True)
class SldRelayCharacteristic(TimeCurrentCurve):
    """What the relays at one current transformer do at a constant current.

    ``points`` are (primary current in A, time in s) with rising currents, to be joined by
    straight lines on logarithmic axes. A vertical line has two points with one current, and
    one from `elplek.relay_curves.MAX_TIME` stands for a current below which nothing acts.
    There are none if the relays have no usable setting.

    ``quantity`` and ``unit`` are those of `elplek.sld_relays.SldRelayActivation`. ``voltage``
    is the nominal voltage in V that the currents are at, or ``None`` if it is not known.
    ``place`` and ``relay_places`` are the places of the components in the diagram, where
    labels may repeat.
    """

    current_transformer: str
    relays: tuple[str, ...]
    points: Points
    quantity: str | None = None
    unit: int = 1
    voltage: float | None = None
    place: int | None = field(default=None, compare=False)
    relay_places: tuple[int, ...] = field(default=(), compare=False)


def _primary_ratio(transformer: SldComponent) -> float:
    """The primary current for one unit of the relay's current (``GetRatioRel``)."""
    secondary, _, ratio, mode = current_transformer_settings(transformer)
    return 1.0 if mode == 0 else ratio if mode == 1 else ratio * secondary


def _inverse_points(
    time_at: Callable[[float], float], start: float, end: float, breaks: Sequence[float]
) -> list[tuple[float, float]]:
    """The curve between two currents. It is steep just above the first one."""
    currents = {start * (1 + 10 ** (-4 + n / 10)) for n in range(25)}
    currents |= {start * exp(log(end / start) * n / _POINTS) for n in range(_POINTS + 1)}
    currents = {i for i in {*currents, *breaks} if start <= i < end} | {end}
    points = [(current, time_at(current)) for current in sorted(currents)]
    return [(current, time) for current, time in points if 0 < time < MAX_TIME]


def _characteristic(
    inverse: Callable[[float, float], list[tuple[float, float]]] | None,
    start: float,
    definite: Sequence[tuple[float, float]],
    end: float,
) -> list[tuple[float, float]]:
    """The curve up to the first definite time and the steps after it, in relay currents."""
    steps = [entry for entry in definite if min(entry) > 0][::-1]
    if steps:
        end = max(end, steps[-1][0])
    first = steps[0][0] if steps else end
    points = inverse(start, first) if inverse is not None and 0 < start < first else []
    if steps and not points:
        points = [(first, MAX_TIME)]
    for number, (level, delay) in enumerate(steps):
        after = steps[number + 1][0] if number + 1 < len(steps) else end
        points += [(level, delay), (after, delay)]
    return points


def _simple(relays: Sequence[SldComponent], end: float) -> list[tuple[float, float]]:
    definite = sorted(
        ((_setting(r, "I0"), _setting(r, "t")) for r in relays if r.kind == _DEFINITE_TIME),
        key=lambda entry: -entry[0],
    )
    inverse, start = None, 0.0
    for relay in relays:
        if relay.kind in _INVERSE_TIMES:
            start, multiplier = _setting(relay, "Is"), _setting(relay, "k")
            if start > 0 and multiplier > 0:
                curve = _simple_curve(*_INVERSE_TIMES[relay.kind], start, multiplier)

                def inverse(first, last, curve=curve):
                    return _inverse_points(curve, first, last, ())

            break
    return _characteristic(inverse, start, definite, end)


def _combined(
    relay: SldComponent,
    module: int,
    ratio: float,
    end: float,
    equations: Sequence[RelayEquation],
    folder: Sequence[RelayEquation],
) -> list[tuple[float, float]]:
    curve = _module_curve(relay, module, equations, folder)
    definite = _definite_settings(relay, module)[1]
    largest = _module_setting(relay, module, _LARGEST_CURRENT_ROW)  # a primary current
    if largest > 0:
        end = min(end, largest / ratio)
    if curve is None:
        return _characteristic(None, 0.0, definite, end)
    least = _module_setting(relay, module, 6)

    def time_at(current: float) -> float:
        try:
            time = curve.time(current)
        except RelayEquationStop:  # a division by zero just at this current
            return -1.0
        return max(time, least) if time > 0 else time

    breaks = [curve.current(least)] if least > 0 else []
    breaks += [ratio * curve.start for ratio, _ in getattr(curve, "points", ())]
    start = curve.least
    if isinstance(curve, EquationCurve):
        start *= 1 + 1e-6  # up to the set current Elplek takes the time at 1.002 times it
    return _characteristic(
        lambda first, last: _inverse_points(time_at, first, last, breaks),
        start,
        definite,
        end,
    )


def sld_relay_characteristics(
    diagram: SldDiagram, folder_equations: Sequence[RelayEquation] = ELPLEK_EQUATIONS
) -> tuple[SldRelayCharacteristic, ...]:
    """The characteristics of the overcurrent relays, by current transformer.

    They are in the order of `elplek.sld_relays.sld_relay_activations`. They end at the
    module's largest current, if it has one, and at `LARGEST_CURRENT`, but not before the
    last definite time. The settings are those of the group in use, or of the one that the
    breakers choose.
    """
    equations = relay_equations(diagram.other_lines, folder_equations)
    grouped = dict(
        zip(map(id, diagram.components), sld_relay_parameter_groups(diagram).components)
    )
    voltages = sld_voltage_levels(diagram)
    places = {id(component): place for place, component in enumerate(diagram.components)}
    found = []
    for place, relays in _relay_groups(diagram):
        transformer = diagram.components[place]
        ratio = _primary_ratio(transformer)
        end = LARGEST_CURRENT / ratio
        labels = tuple(relay.label for relay in relays)
        at = tuple(places[id(relay)] for relay in relays)

        def add(points, quantity=None, unit=1, place=place, at=at):
            primary = tuple((current * ratio, time) for current, time in points)
            found.append(
                SldRelayCharacteristic(
                    transformer.label, labels, primary, quantity, unit, voltages[place], place, at
                )
            )

        if relays[0].kind in _SIMPLE:
            if sum(relay.kind in _INVERSE_TIMES for relay in relays) > 1:
                raise SldError(f"{transformer.label} has more than one inverse time relay")
            add(_simple(relays, end))
            continue
        relay = grouped[id(relays[0])]
        units = 2 if relay.kind in _TWO_UNITS else 1
        for module in range(3 * units):
            points = _combined(relay, module, ratio, end, equations, folder_equations)
            add(points, _QUANTITIES[module // units], module % units + 1)
    return tuple(found)


def sld_relay_fault_currents(
    fault: SldDynamicFault | SldIecFault,
) -> tuple[Points, ...]:
    """The current of each characteristic during a fault, as (primary current in A, time in s).

    They are in the order of `sld_relay_characteristics`. An IEC 60909 fault has one current,
    at 0 s.
    """
    diagram = fault.data.diagram
    triple = diagram.three_times_negative is not False
    found = []
    for place, relays in _relay_groups(diagram):
        transformer = diagram.components[place]
        if isinstance(fault, SldDynamicFault):
            times = [float(time) for time in fault.times]
            currents = _relay_currents(transformer, fault._measured(place), triple)
        else:
            times = [0.0]
            currents = _initial_relay_currents(transformer, fault._measured(place))
        ratio = _primary_ratio(transformer)
        units = 2 if relays[0].kind in _TWO_UNITS else 1
        quantities = ("P",) if relays[0].kind in _SIMPLE else _QUANTITIES
        for quantity in quantities:
            points = tuple((float(i) * ratio, t) for i, t in zip(currents[quantity], times))
            found += [points] * units
    return tuple(found)
