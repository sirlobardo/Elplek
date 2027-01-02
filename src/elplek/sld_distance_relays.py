"""Distance relays of a diagram: the impedance they measure, their zone and its time.

`sld_distance_relays` gives for the "Mho" and the polygonal distance relays what Elplek
shows beside them after a fault (``CalculateGrImped`` and ``BothImpedanceZones``,
``elplex.pas``).

* A relay measures the voltage of the node it is drawn at and the current of its current
  transformer, in primary values whatever the current transformer's settings are.
* Its ground impedances are ``Va / (Ia + k0 (Ia + Ib + Ic))`` and so on, its phase
  impedances ``(Va - Vb) / (Ia - Ib)`` and so on. Elplek shows the ground ones after a
  line-to-earth fault and the phase ones after the others, also after a
  line-to-line-to-earth fault.
* The zones are examined from the smallest one upwards, by the diameter of the circle or
  by the length of R + jX. The first one that has any of the three impedances inside
  gives the time. A zone without an impedance is not in use.
* After an IEC 60909 fault the calculated voltages are changes from the state before the
  fault. Elplek adds c*Un/sqrt(3) of the fault's bus to them, with the nominal ratio and
  the phase shift of the transformers between that bus and the relay.
* A "Sum Current Transformer" gives the phase currents like any other, but none after the
  first instant of a three-phase fault, where Elplek keeps only their sum.

A voltage of nearly zero has no direction. If one of the three impedances is not above
0.01 ohm, no circle or polygon is examined, and every zone in use is active that looks in
the direction of the fault. Elplek has two ways to tell this, a button of its window:

* "+-" (``SeqZone``): the positive sequence power at the angle of the line after a
  three-phase fault, with the voltage before the fault if the present one is below 0.1 V,
  or else the negative sequence impedance against half of the line's.
* "\N{LATIN CAPITAL LETTER O WITH STROKE}" (``PhaseZone``): the angle between the current
  and the voltage before the fault.

Elplek reads the impedance and the angle of the line for this at places that belonged to
them before the relays had a fifth zone. They are now the second and third ground times
of a "Mho" relay and the fourth ground R and X of a polygonal one. The result is the same
here.

A polygonal relay with a delta of 0 and a negative beta depends on Elplek's window of
these relays: ``BluntDelta`` reads beta from it and not from the relay. This module gives
what Elplek does while that window has not shown a negative beta.

Only the main group of a relay's settings is used. A relay that is not connected to a
current transformer is left out.

`sld_distance_characteristics` gives what Elplek draws in the impedance plane of a relay,
without a fault: its zones, the impedance of its line, and the load zones and out-of-step
zones, which have no effect on the relay (``DrawLoadZones``, ``DrawOutOfStepChar``).
"""

from __future__ import annotations

from cmath import exp, phase, rect
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from math import pi, radians, sqrt, tan
from typing import Literal

import numpy as np

from .elplek_iec60909 import iec_voltage_factor
from .sld import SldComponent, SldDiagram, SldError, connect_sld
from .sld_dynamic_fault import SldDynamicFault, _clocks, _phase_lags
from .sld_iec60909 import (
    _CONNECTIONS,
    _LINE,
    _TERMINALS,
    _THREE_WINDING,
    SldIecFault,
    _level,
    _with_open_breakers,
)
from .sld_load_flow import _terminal_nodes
from .sld_relay_groups import _DISTANCE_ROWS, sld_relay_parameter_groups
from .sld_relays import (
    _SUM_TRANSFORMER,
    _TURN,
    _current_point,
    _current_sources,
    _is_in_direction,
    _Measured,
    _setting,
)
from .sld_voltage_levels import sld_voltage_levels
from .symmetrical_components import PhaseCurrents, sequence_to_phase_currents

_MHO = "Mho distance relay"
_POLYGONAL = "Polygonal distance relay"
_SHIFTING = (*_CONNECTIONS, _THREE_WINDING)  # ``IsTrafo``
_ZONES = 5
_NO_CURRENT = 1e6 + 0j  # ohm, instead of a division by zero
_UNDEFINED = complex(1.015625, 1.015625 / 2)  # ``Improbg``: neither voltage nor current
_SMALL_IMPEDANCE = 0.01  # ohm
_ROTATION = 31  # degrees, of the limits of ``PhaseZone``


@dataclass(frozen=True)
class SldDistanceMeasurement:
    """Three impedances in ohm and the zone that Elplek finds for them.

    The impedances are those of phases a, b and c or of ab, bc and ca. 1e6 ohm stands for
    a current of nearly zero and ``None`` for voltage and current of nearly zero.
    ``zone`` and ``time_s`` are ``None`` when the impedances are in no zone.
    """

    impedances: tuple[complex | None, complex | None, complex | None]
    zone: int | None
    time_s: float | None


@dataclass(frozen=True)
class SldDistanceRelay:
    """A distance relay as a ground and as a phase relay.

    ``function`` is the one that Elplek shows with its button "auto". ``place`` is that of the
    relay in the diagram, where labels may repeat.
    """

    relay: str
    current_transformer: str
    ground: SldDistanceMeasurement
    phase: SldDistanceMeasurement
    function: Literal["ground", "phase"]
    place: int | None = field(default=None, compare=False)

    @property
    def shown(self) -> SldDistanceMeasurement:
        return self.ground if self.function == "ground" else self.phase


@dataclass(frozen=True)
class SldDistanceZone:
    """A zone in the impedance plane, in ohm: a circle or a polygon.

    A circle has a ``center`` and a ``radius``, and a polygon has ``corners``. ``reach`` is the
    diameter of the circle or |R + jX|, and negative for a zone that looks backwards.
    """

    number: int
    reach: float
    time_s: float
    contains: Callable[[complex], bool] = field(repr=False, compare=False)
    center: complex = 0j
    radius: float = 0.0
    corners: tuple[complex, ...] = ()


@dataclass(frozen=True)
class SldLoadZone:
    """Where the impedance of the load is: beyond ``radius``, in ohm, between two angles."""

    name: str
    radius: float
    angles: tuple[float, float]  # degrees, the smaller one first


@dataclass(frozen=True)
class SldOutOfStepZone:
    """A rectangle that is tilted like the impedance of the line."""

    name: str
    corners: tuple[complex, complex, complex, complex]


@dataclass(frozen=True)
class SldDistanceCharacteristic:
    """What a distance relay has in the impedance plane, for one of its two functions.

    ``zones`` are those in use, in the order in which the relay examines them. ``place`` is
    that of the relay in the diagram.
    """

    relay: str
    place: int
    function: Literal["ground", "phase"]
    zones: tuple[SldDistanceZone, ...]
    line: complex
    load_zones: tuple[SldLoadZone, ...] = ()
    out_of_step_zones: tuple[SldOutOfStepZone, ...] = ()

    def zone_at(self, impedance: complex) -> SldDistanceZone | None:
        """The zone that an impedance is in, which decides the time of the relay.

        An impedance of nearly zero has no direction, so that it needs the fault to tell.
        """
        if abs(impedance) <= _SMALL_IMPEDANCE:
            return None
        return next((zone for zone in self.zones if zone.contains(impedance)), None)


def _single(value: float) -> float:
    """Elplek's angles are single precision, so that the tangent of 90 degrees is negative."""
    return float(np.float32(value))


def _impedances(
    k0: complex, voltages: PhaseCurrents, currents: PhaseCurrents, residual: complex
) -> tuple[list[complex], list[complex]]:
    """The ground and the phase impedances (``GroundAndPhaseImped``)."""
    ground, phases = [], []
    for own in range(3):
        current = currents[own] + k0 * residual
        ground.append(voltages[own] / current if abs(current) >= 0.001 else _NO_CURRENT)
        following = (own + 1) % 3
        voltage = voltages[own] - voltages[following]
        current = currents[own] - currents[following]
        if abs(current) >= 0.01:
            phases.append(voltage / current)
        else:
            phases.append(_UNDEFINED if abs(voltage) <= 0.01 else _NO_CURRENT)
    return ground, phases


def _corners(
    r: float,
    x: float,
    tan_side: float,
    tan_bottom: float,
    tan_top: float,
    tan_left: float,
    line_angle: float,
    left_ratio: float,
    delta: float,
    blunt: bool,
) -> tuple[complex, complex, complex, complex]:
    """The corners of a polygonal zone (``corners``, ``polygon.pas``).

    They are the right and left ones of the line of the reactance and the left and right
    ones of the bottom line through the origin. The tangents are those of the angles of
    the sides, the bottom line to the right, the reactance line, all against the R axis,
    and of the bottom line to the left.
    """
    if r <= 0:
        return 0j, 0j, 0j, 0j
    line = _single(line_angle * pi / 180)
    tan_line = tan(line) if line > 0 else tan_side
    left = r * (left_ratio if left_ratio > 0 else 1.0)
    right_x, left_x = x / tan_side + r, x / tan_side - left
    move_x = move_y = share = 0.0
    if tan_line > 0:
        # the reactance line turns around the point that it shares with the line
        crossing = x / tan_line if line_angle != 90 else 0.0
        move_x = 1e5
        if tan_side != tan_top:
            move_x = (right_x - crossing) * tan_top / (tan_side - tan_top)
        move_y = move_x * tan_side
        if right_x != crossing:
            share = (crossing - left_x) / (right_x - crossing)
    x1, y1 = right_x + move_x, x + move_y
    x2, y2 = left_x - move_x * share, x - move_y * share

    def on_bottom(tangent: float, px: float, py: float, far: float) -> tuple[float, float]:
        """Where the reactance line through a point meets a bottom line."""
        total = tangent + tan_top
        at = (px * tan_top - py) / total if total != 0 else far
        return at, -at * tangent

    def right_side_on_left_bottom(far: float) -> tuple[float, float]:
        total = tan_side + tan_left
        at = r * tan_side / total if total != 0 else far
        return at, -at * tan_left

    first = (x1, y1)
    merged_right = merged_top = merged_left = False
    if x1 > 0:
        slope = y1 / x1
        if delta >= 0:
            if (slope >= -tan_bottom and x < 0) or (slope <= -tan_bottom and x > 0):
                first, merged_right = on_bottom(tan_bottom, x2, y2, 1000.0), True
        else:
            if slope < -tan_bottom and tan_bottom < 0:
                first, merged_right = on_bottom(tan_bottom, x2, y2, 1000.0), True
            if slope >= -tan_left and x > 0:
                first, merged_top = right_side_on_left_bottom(1000.0), True
    elif x1 < 0 and x < 0 and blunt and y1 < 0 and y1 / x1 < -tan_left:
        first, merged_top = right_side_on_left_bottom(-1000.0), True

    second = (x2, y2)
    if merged_top:
        second, merged_left = first, True
    elif x2 < 0:
        slope = y2 / x2
        if not blunt:
            beyond = (
                (slope >= -tan_left and x > 0)
                or (tan_left < 0 and x > 0)
                or (slope <= -tan_left and x < 0 and delta >= 0)
            )
        else:
            beyond = x < 0 and slope < -tan_left
        if beyond:
            second, merged_left = on_bottom(tan_left, x1, y1, -1000.0), True

    total = tan_side + tan_left

    def left_side(at: float) -> tuple[float, float]:
        return at, (at + left) * tan_side

    if merged_left:
        third = second
    elif x < 0 and delta < 0:
        away = second[0] + 10 if tan_side > 0 else second[0] - 10
        if (
            (tan_side >= 0 and tan_side >= -tan_left)
            or (tan_side < 0 and tan_side <= -tan_left)
            or abs(total) <= 0.01
        ):
            third = left_side(away)
        else:
            at = -left * tan_side / total
            third = at, -at * tan_left
    elif x > 0:
        if total != 0:
            at = -left * tan_side / total
            third = at, -at * tan_left
        else:
            third = left_side(second[0] - 10)
    elif (tan_side < 0 and tan_side > -tan_left) or abs(total) <= 0.01:
        third = left_side(second[0] - 10)
    else:
        third = left_side(-left * tan_side / total)

    total = tan_side + tan_bottom
    if merged_right:
        fourth = first
    elif (tan_side < 0 and -tan_side <= tan_bottom) or abs(total) <= 0.01:
        fourth = first[0] + 10, (first[0] + 10 - r) * tan_side
    else:
        at = r * tan_side / total
        fourth = at, -at * tan_bottom
    return complex(*first), complex(*second), complex(*third), complex(*fourth)


def _inside(corners: Sequence[complex], x: float, impedance: complex) -> bool:
    """Whether an impedance is in the right or the left half of a polygon."""
    one, two, three, four = corners
    middle = (one + two) / 2
    for half in ((one, middle, 0j, four), (middle, two, three, 0j)):
        ends = [corner - impedance for corner in half]
        if all(
            (start.real * end.imag - start.imag * end.real) * x >= 0
            for start, end in zip(ends, (*ends[1:], ends[0]), strict=True)
        ):
            return True
    return False


def _mho_zones(relay: SldComponent, ground: bool) -> list[SldDistanceZone]:
    direction = rect(1.0, radians(_setting(relay, "p3")))
    backwards = round(_setting(relay, "p57")) & 1
    first = 14 if ground else 4

    def circle(diameter: float) -> Callable[[complex], bool]:
        center = diameter / 2 * direction
        limit = diameter**2 / 4 + 0.001
        return lambda impedance: abs(impedance - center) ** 2 <= limit

    zones = []
    for number in range(_ZONES):
        diameter = _setting(relay, f"p{first + number}") * (-1 if backwards else 1)
        time = _setting(relay, f"p{first + _ZONES + number}")
        center, radius = diameter / 2 * direction, abs(diameter) / 2
        zones.append(
            SldDistanceZone(number + 1, diameter, time, circle(diameter), center, radius)
        )
    return zones


def _polygonal_zones(relay: SldComponent, ground: bool) -> list[SldDistanceZone]:
    alpha, beta, gamma, delta, ratio = (_setting(relay, f"p{n}") for n in range(3, 8))
    blunt = delta > 90  # with a delta of 0 Elplek asks its window of the relay
    if 0 < alpha < 180 and -90 < beta < 90:
        angles = [_single(value * pi / 180) for value in (alpha, beta, gamma)]
    else:
        angles = [_single(pi / 2), 0.0, 0.0]
    if delta < -45:
        angles.append(angles[1])
    else:
        angles.append(_single((90 - delta) * pi / 180) if delta <= 180 else 0.0)
    tangents = [tan(angle) for angle in angles]
    line_angle = _setting(relay, "p39")
    backwards = round(_setting(relay, "p71")) & 1
    first = 23 if ground else 8

    def polygon(corners: Sequence[complex], x: float) -> Callable[[complex], bool]:
        return lambda impedance: _inside(corners, x, impedance)

    zones = []
    for number in range(_ZONES):
        r = _setting(relay, f"p{first + 2 * number}")
        x = _setting(relay, f"p{first + 2 * number + 1}") * (-1 if backwards else 1)
        time = _setting(relay, f"p{first + 2 * _ZONES + number}")
        if r == 0 or x == 0:
            zones.append(SldDistanceZone(number + 1, 0.0, time, lambda _: False))
            continue
        size = abs(complex(r, x)) * (-1 if x < 0 else 1)
        one, two, three, four = _corners(r, x, *tangents, line_angle, ratio, delta, blunt)
        inside = polygon((one, two, three, four), x)
        outline = one, two, three, 0j, four
        zones.append(SldDistanceZone(number + 1, size, time, inside, corners=outline))
    return zones


def _zones_in_use(relay: SldComponent, ground: bool) -> list[SldDistanceZone]:
    """In the order in which they are examined."""
    zones = (_mho_zones if relay.kind == _MHO else _polygonal_zones)(relay, ground)
    # of zones of the same size Elplek examines the last one first
    return sorted(
        (zone for zone in zones if zone.reach != 0),
        key=lambda zone: (abs(zone.reach), -zone.number),
    )


def _looks_forward(relay: SldComponent, size: float) -> tuple[bool, float]:
    """Whether a zone looks into the line, and the angle of the line (``forwardir``)."""
    mho = relay.kind == _MHO
    line = _setting(relay, "p21" if mho else "p30")
    zone = _setting(relay, "p3") if mho else 90 - _setting(relay, "p4")
    difference = (zone if zone >= 0 else 360 + zone) - (line if line >= 0 else 360 + line)
    forward = -90 <= difference <= 90 or 270 <= difference <= 450
    return (size >= 0) == forward, radians(line)


def _by_sequences(relay: SldComponent, size: float, measured: _Measured) -> bool:
    """``SeqZone``: the direction of a fault with nearly zero voltage."""
    forward, line = _looks_forward(relay, size)
    impedance = _setting(relay, "p20" if relay.kind == _MHO else "p29")
    return _is_in_direction(measured, forward, impedance, line)


def _by_phases(
    relay: SldComponent, size: float, measured: _Measured, own: int, ground: bool
) -> bool:
    """``PhaseZone``: the same from the voltage before the fault."""
    forward, _ = _looks_forward(relay, size)
    voltages = [measured.prefault * turn for turn in (1, _TURN**2, _TURN)]
    voltage, current = voltages[own], measured.currents[own]
    if not ground:
        voltage -= voltages[(own + 1) % 3]
        current -= measured.currents[(own + 1) % 3]
    difference = 0.0
    if voltage and current:
        difference = phase(current / voltage) * 180 / pi
    # the limits of the two directions are the same and leave no gap but themselves
    is_forward = (
        -90 - _ROTATION < difference < 90 - _ROTATION or difference > 270 - _ROTATION
    )
    is_backward = (
        90 - _ROTATION < difference < 270 - _ROTATION or difference < -90 - _ROTATION
    )
    return is_forward if forward else is_backward


def _measurement(
    relay: SldComponent,
    impedances: Sequence[complex],
    ground: bool,
    measured: _Measured,
    zero_voltage: str,
) -> SldDistanceMeasurement:
    """``BothImpedanceZones``, for one of the two functions."""
    zones = _zones_in_use(relay, ground)
    small = [own for own in range(3) if abs(impedances[own]) <= _SMALL_IMPEDANCE]

    def is_active(zone: SldDistanceZone) -> bool:
        if not small:
            return any(zone.contains(impedance) for impedance in impedances)
        if zero_voltage == "sequence":
            return _by_sequences(relay, zone.reach, measured)
        return any(_by_phases(relay, zone.reach, measured, own, ground) for own in small)

    active = next((zone for zone in zones if is_active(zone)), None)
    a, b, c = (None if value == _UNDEFINED else complex(value) for value in impedances)
    if a is b is c is None:
        active = None  # Elplek hides its label (``ImpedanceBox``)
    return SldDistanceMeasurement(
        (a, b, c), active.number if active else None, active.time_s if active else None
    )


def _name(relay: SldComponent, index: int) -> str:
    """One of the names between the parameters; a group of settings has none."""
    value = relay.parameters[index] if index < len(relay.parameters) else ""
    return value.strip() if isinstance(value, str) else ""


def _line(relay: SldComponent) -> tuple[float, float]:
    """The impedance of the line and its angle in radians, from where they are now."""
    size, angle = ("p24", "p25") if relay.kind == _MHO else ("p38", "p39")
    return _setting(relay, size), radians(_setting(relay, angle))


def _load_zones(relay: SldComponent, voltage: float | None) -> tuple[SldLoadZone, ...]:
    """Those with a power and with angles on their side of the reactance axis."""
    zones = []
    for index, middle in zip(_DISTANCE_ROWS[relay.kind][1][:2], (0, 180)):
        power, *angles = (_setting(relay, f"p{index + n}") for n in (2, 3, 4))
        if middle == 0 and angles[1] > 180:
            angles[1] -= 360
        elif middle == 180 and angles[1] < 0:
            angles[1] += 360
        if voltage and power > 0 and all(abs(angle - middle) <= 90 for angle in angles):
            first, last = sorted(angles)
            radius = voltage**2 / (power * 1e6)
            zones.append(SldLoadZone(_name(relay, index), radius, (first, last)))
    return tuple(zones)


def _out_of_step_zones(relay: SldComponent) -> tuple[SldOutOfStepZone, ...]:
    """Those with four sides, given by where they cross the axes."""
    angle = _line(relay)[1]
    if -0.1 <= angle <= 0.1 or pi - 0.1 <= angle <= pi + 0.1:
        return ()
    slope = 1 / tan(angle)
    zones = []
    for index in _DISTANCE_ROWS[relay.kind][1][2:]:
        top, bottom, right, left = (_setting(relay, f"p{index + n}") for n in (2, 3, 4, 5))
        if 0 in (top, bottom, right, left):
            continue
        sides = (right, top), (left, top), (left, bottom), (right, bottom)
        one, two, three, four = (
            complex(r + slope * x, x - slope * r) / (1 + slope**2) for r, x in sides
        )
        zones.append(SldOutOfStepZone(_name(relay, index), (one, two, three, four)))
    return tuple(zones)


def sld_distance_characteristics(
    diagram: SldDiagram, function: Literal["ground", "phase"] = "phase"
) -> tuple[SldDistanceCharacteristic, ...]:
    """The zones of the distance relays in use in the impedance plane, in the order of the file.

    ``function`` chooses the settings for faults to ground or between phases.
    """
    if function not in ("ground", "phase"):
        raise ValueError("function must be ground or phase")
    grouped = sld_relay_parameter_groups(diagram).components
    voltages: Sequence[float | None] | None = None
    found = []
    for place, relay in enumerate(grouped):
        if relay.kind not in (_MHO, _POLYGONAL) or not relay.in_use:
            continue
        if voltages is None:
            voltages = sld_voltage_levels(diagram)
        found.append(
            SldDistanceCharacteristic(
                relay.label,
                place,
                function,
                tuple(_zones_in_use(relay, function == "ground")),
                rect(*_line(relay)),
                _load_zones(relay, voltages[place]),
                _out_of_step_zones(relay),
            )
        )
    return tuple(found)


def _iec_voltages(fault: SldIecFault, node: int) -> PhaseCurrents:
    """The voltages that Elplek gives a relay after an IEC 60909 fault.

    Behind an open breaker a relay without supply has the voltage before the fault too. One
    that nothing connects to the fault or gives a level has it like the faulted bus; Elplek's
    phase is another there, but without a current the relay shows 1e6 ohm in any phase.
    """
    diagram, data = fault.data.diagram, fault.data
    nodes = connect_sld(diagram)
    buses, lags = {}, {}
    for place, component in enumerate(diagram.components):
        if component.in_use and component.kind in _TERMINALS:
            own = (
                nodes[place]
                if component.kind == _LINE
                else _terminal_nodes(component, nodes[place])
            )
            buses[place] = tuple(int(entry or 0) for entry in own)
            if component.kind in _SHIFTING:
                lags[place] = _phase_lags(component, buses[place])
    buses = _with_open_breakers(diagram.components, nodes, buses)
    clocks = _clocks(buses, lags)
    clock = clocks.get(node, 0) - clocks.get(data.fault_bus_id, 0)
    level = _level(node, diagram.components, buses, nominal=True, unknown=data.system_voltage)
    # by the factor of the faulted bus, whose own voltage may be 0 V
    before = iec_voltage_factor(data.system_voltage) * level / sqrt(3)
    before *= exp(-1j * pi / 6 * clock)
    a, b, c = fault.solution.voltage_changes[node]
    return a + before, b + before * _TURN**2, c + before * _TURN


def _interpolated(times: Sequence[float], values: np.ndarray, time: float) -> complex:
    """A current at a time, from its magnitude and its angle as Elplek does it."""
    after = int(np.searchsorted(times, time, side="right"))
    share = (time - times[after - 1]) / (times[after] - times[after - 1])
    sizes, angles = np.abs(values), np.angle(values)
    return rect(
        sizes[after - 1] + share * (sizes[after] - sizes[after - 1]),
        angles[after - 1] + share * (angles[after] - angles[after - 1]),
    )


def _phase_values(sequences: np.ndarray) -> np.ndarray:
    """Phase values from positive, negative and zero ones, for every instant."""
    return np.array([sequence_to_phase_currents(zero, one, two) for one, two, zero in sequences])


def sld_distance_relays(
    fault: SldDynamicFault | SldIecFault,
    *,
    time_s: float = 0.0,
    zero_voltage: Literal["sequence", "phase"] = "sequence",
) -> tuple[SldDistanceRelay, ...]:
    """What the distance relays of the fault's diagram measure, in the order of the file.

    ``time_s`` is an instant of a dynamic fault, Elplek's "show at time". Between the
    calculated instants, voltages are on straight lines, and so are the magnitudes and
    the angles of the currents. The direction at zero voltage is always the one at the
    beginning of the fault. ``zero_voltage`` is described at the top of this module.
    """
    if zero_voltage not in ("sequence", "phase"):
        raise ValueError("zero_voltage must be sequence or phase")
    diagram: SldDiagram = fault.data.diagram
    dynamic = isinstance(fault, SldDynamicFault)
    if time_s != 0 and not (dynamic and 0 < time_s < fault.times[-1]):
        raise ValueError("time_s must be zero or within the instants of a dynamic fault")
    if not dynamic and zero_voltage == "phase":
        raise ValueError("an IEC 60909 fault has no voltage before the fault")
    nodes = connect_sld(diagram)
    sources = _current_sources(diagram)
    # the settings of the parameter group that the breakers choose
    grouped = sld_relay_parameter_groups(diagram).components
    results = []
    for index, relay in enumerate(grouped):
        if relay.kind not in (_MHO, _POLYGONAL) or not relay.in_use:
            continue
        place = sources.get(_current_point(relay))
        if place is None:
            continue
        node = nodes[index][0]
        k0 = rect(_setting(relay, "p1"), radians(_setting(relay, "p2")))
        symmetrical = fault.fault_type == "three_phase"
        if dynamic:
            if node not in fault._rows:
                raise SldError(f"{relay.label} is not at a bus of the network")
            row = fault._rows[node]
            all_voltages = _phase_values(fault._voltages[:, :, row])
            all_currents = _phase_values(fault._measured(place))
            measured = _Measured(
                tuple(all_voltages[0]),
                tuple(all_currents[0]),
                complex(fault._prefault[row]),
                symmetrical,
            )
        else:
            if node not in fault.solution.voltage_changes:
                raise SldError(f"{relay.label} is not at a bus of the network")
            measured = _Measured(
                fault.solution.voltage_changes[node], fault._measured(place), 0j, symmetrical
            )
        voltages, currents = measured.voltages, measured.currents
        residual = sum(currents)
        if not dynamic:
            voltages = _iec_voltages(fault, node)
        elif time_s > 0:
            if symmetrical and diagram.components[place].kind == _SUM_TRANSFORMER:
                all_currents = np.zeros_like(all_currents)
            at = [
                complex(
                    np.interp(time_s, fault.times, values.real),
                    np.interp(time_s, fault.times, values.imag),
                )
                for values in all_voltages.T
            ]
            voltages = at[0], at[1], at[2]
            *phases, residual = (
                _interpolated(fault.times, values, time_s)
                for values in (*all_currents.T, all_currents.sum(axis=1))
            )
            currents = phases[0], phases[1], phases[2]
        ground, between = _impedances(k0, voltages, currents, residual)
        results.append(
            SldDistanceRelay(
                relay.label,
                diagram.components[place].label,
                _measurement(relay, ground, True, measured, zero_voltage),
                _measurement(relay, between, False, measured, zero_voltage),
                "ground" if fault.fault_type == "single_line_to_ground" else "phase",
                index,
            )
        )
    return tuple(results)
