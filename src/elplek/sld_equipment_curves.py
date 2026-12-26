"""How long the equipment of a diagram withstands a current, and how motors start.

These curves are drawn beside those of the relays, which have to act before the equipment is
damaged and not while a motor starts. They are those of Elplek (``TrafoDamageCurve``,
``CableDamageCurve`` and ``MotorStartCurve``, ``relcurr.pas``):

* For a transformer with two windings, points in multiples of the nominal current, for oil or
  air cooled ones. Above 500 kVA there is a second curve for frequent faults, which depends on
  the impedance. A transformer can have three curves with factors of their own, or with the
  user's points.
* For a line or cable I²t is constant. It has one point, and two times as ends.
* A motor has its starting current up to the starting time, and then its nominal current.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import hypot, sqrt

from .sld import SldComponent, SldDiagram
from .sld_relay_characteristics import Points, TimeCurrentCurve
from .sld_voltage_levels import sld_voltage_levels

CURVES = 3  # of a transformer
_TRANSFORMERS = (
    "Transformator", "Transformator Y D", "Transformator D Y", "Transformator D D",
)  # fmt: skip
_LINE = "Transmission line/km"
_MOTOR = "Asynchronous Motor or Generator"
# multiples of the nominal current, and times in s
_OIL = (
    (2.0, 1800.0), (3.0, 300.0), (4.75, 60.0), (6.3, 30.0), (11.3, 10.0), (25.0, 2.0),
    (35.0, 1.02), (40.0, 0.78),
)  # fmt: skip
_AIR = ((3.5, 100.0), (11.2, 10.0), (25.0, 2.0))
_FIRST_TIME, _LAST_TIME = 0.01, 100.0  # s, of the curve of a motor
_NEW_LINES = ((100.0, 1.0), (1.0, 1.0))  # A and s that Elplek gives to every line


@dataclass(frozen=True)
class SldEquipmentCurve(TimeCurrentCurve):
    """The curve of a transformer, line or motor.

    ``kind`` is "withstand" or "start" and ``place`` that of the component in
    ``diagram.components``. ``number`` tells the three curves of a transformer apart. ``points``
    are (current in A, time in s) as in `elplek.sld_relay_characteristics`, at the nominal
    ``voltage`` of the component's first end. ``frequent`` is the part below the curve for
    frequent faults. ``chosen`` is whether Elplek has the curve on its graph.
    """

    component: str
    place: int
    kind: str
    points: Points
    voltage: float | None = None
    number: int = 1
    frequent: Points = ()
    chosen: bool = False

    def referred_to(self, voltage: float | None) -> SldEquipmentCurve:
        share = self.share_at(voltage)
        if share == 1:
            return self
        points, frequent = (
            tuple((current * share, time) for current, time in part)
            for part in (self.points, self.frequent)
        )
        return replace(self, points=points, frequent=frequent, voltage=voltage)


def _scaled(points: Points, current: float, time: float) -> Points:
    return tuple((i * current, t * time) for i, t in points)


def _own_points(transformer: SldComponent, number: int) -> Points:
    """The user's points up to the first that is not positive, in multiples of the current."""
    if number > len(transformer.sections):
        return ()
    found: list[float] = []
    for word in transformer.sections[number - 1].replace(";", " ").split():
        try:
            value = float(word.replace(",", "."))
        except ValueError:
            break
        if value <= 0:
            break
        found.append(value)
    points = tuple(zip(found[::2], found[1::2]))
    return points if len(points) > 1 else ()


def _standard(transformer: SldComponent, air: bool) -> tuple[Points, Points]:
    """The curve and that for frequent faults, in multiples of the nominal current."""
    power, voltage = float(transformer["VAn"]), float(transformer["V1"])
    if air:
        points, frequent = _AIR, 500e3 < power <= 5e6
    else:
        points = _OIL[: 8 if power <= 75e3 else 7 if power <= 300e3 else 6]
        frequent = power > 500e3
    impedance = hypot(float(transformer["X"]), float(transformer["R"])) * power / voltage**2
    # where the impedance leaves less current than the curve has; ``DrawTrafoStdCurve``
    if not frequent or impedance <= 0 or 1 / impedance >= points[-1][0]:
        return points, ()
    share, constant, time = (0.7, 2551.0, 4.08) if power <= 5e6 else (0.5, 5000.0, 8.0)
    most = 1 / impedance
    return points, (
        (share * most, constant * impedance**2), (share * most, time), (most, 2.0)
    )  # fmt: skip


def _of_transformer(
    transformer: SldComponent, place: int, level: float | None
) -> list[SldEquipmentCurve]:
    power, voltage = float(transformer["VAn"]), float(transformer["V1"])
    if power <= 1 or voltage <= 1:  # the values of a new one
        return []
    level = level or voltage
    nominal = power / (sqrt(3) * level)
    found = []
    for number in range(1, CURVES + 1):
        chosen = float(transformer[f"in_use_{number}"]) > 0
        if number > 1 and not chosen:
            continue
        current, time = (
            factor if (factor := float(transformer[f"{name}_factor_{number}"])) > 0 else 1.0
            for name in ("curr", "time")
        )
        if transformer[f"std_user_{number}"]:
            points, frequent = _own_points(transformer, number), ()
        else:
            points, frequent = _standard(transformer, bool(transformer[f"oil_air_{number}"]))
        if points:
            found.append(SldEquipmentCurve(
                transformer.label, place, "withstand", _scaled(points, current * nominal, time),
                level, number, _scaled(frequent, current * nominal, time), chosen,
            ))  # fmt: skip
    return found


def _of_line(line: SldComponent, place: int, level: float | None) -> list[SldEquipmentCurve]:
    current, time, first, last = (
        float(line[name]) for name in ("curr", "time", "min_time", "max_time")
    )
    chosen = bool(line["in_use"])
    if min(current, time) <= 0 or ((current, time) in _NEW_LINES and not chosen):
        return []
    if not 0 < first < last:
        first, last = 0.01, 10.0  # those of a new line
    points = tuple((current * sqrt(time / end), end) for end in (last, first))
    return [SldEquipmentCurve(line.label, place, "withstand", points, level, chosen=chosen)]


def _of_motor(motor: SldComponent, place: int, level: float | None) -> list[SldEquipmentCurve]:
    voltage, power, factor, efficiency, starting, time = (
        float(motor[name]) for name in ("Vn", "Pn", "pf", "eff", "IsIn", "Tstrt")
    )
    usable = voltage > 1 and power > 1 and 0 < factor < 1 and 0 < efficiency <= 1
    if not usable or starting <= 1 or not _FIRST_TIME < time < _LAST_TIME:
        return []
    level = level or voltage
    nominal = power / (sqrt(3) * level * factor * efficiency)
    points = (
        (nominal, _LAST_TIME), (nominal, time), (starting * nominal, time),
        (starting * nominal, _FIRST_TIME),
    )  # fmt: skip
    chosen = bool(motor["Cdisp"])
    return [SldEquipmentCurve(motor.label, place, "start", points, level, chosen=chosen)]


def sld_equipment_curves(diagram: SldDiagram) -> tuple[SldEquipmentCurve, ...]:
    """The curves of the transformers, lines and motors in use that have the values for it.

    A transformer has its first curve in any case, and the others if Elplek has them on its
    graph. A line that still has the values of a new one, 100 A or 1 A for 1 s, has none.
    """
    of_kind = {**dict.fromkeys(_TRANSFORMERS, _of_transformer), _LINE: _of_line,
               _MOTOR: _of_motor}  # fmt: skip
    levels = sld_voltage_levels(diagram)
    return tuple(
        curve
        for place, component in enumerate(diagram.components)
        if component.in_use and component.kind in of_kind
        for curve in of_kind[component.kind](component, place, levels[place])
    )
