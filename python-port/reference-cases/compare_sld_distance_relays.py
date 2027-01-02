"""Compare the impedances and zones of distance relays with Elplek.

Run from the repository root after installing the Python package:
    python python-port/reference-cases/compare_sld_distance_relays.py

The network is the one of `compare_sld_relays.py`, with a Y-D transformer at the left of
CT37 that nothing else is connected to. A polygonal relay measures at the middle bus with
CT37, a sum current transformer, and a "Mho" relay at the motor with CT38. The short circuit is
in the middle of line 2, at the middle bus or at the motor; at the last two the voltage of
one relay is zero. Elplek calculated the faults on its screen, as dynamic ones and in its
mode "IEC 60909"; the drawing was not saved.

Elplek writes three digits of an impedance, one decimal of its angle, and the zone with
its time. The limits are half a unit of the last one. It shows one phase at a time.
"""
from __future__ import annotations

import sys
from cmath import phase
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from math import degrees, floor, log10
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_sld_iec60909_fault import YD, _drawn, _wire  # noqa: E402
from compare_sld_mutual_fault import EARTH, LINES, LINES_EARTH, THREE_PHASE  # noqa: E402
from compare_sld_relays import DELTAS  # noqa: E402
from compare_sld_relays import drawing as relay_network  # noqa: E402
from elplek.sld import SldDiagram  # noqa: E402
from elplek.sld_distance_relays import SldDistanceMeasurement, sld_distance_relays  # noqa: E402
from elplek.sld_dynamic_fault import SldDynamicFault, solve_sld_dynamic_fault  # noqa: E402
from elplek.sld_iec60909 import SldIecFault, solve_sld_iec_fault  # noqa: E402

FAULTS = (THREE_PHASE, LINES, EARTH, LINES_EARTH)
MIDDLE_BUS, MOTOR = (352, 352), (416, 352)
Parameters = dict[str, float]
TIMES, GROUND_TIMES = (0.1, 0.2, 0.3, 0.4, 0.5), (1.1, 1.2, 1.3, 1.4, 1.5)


def _numbered(*groups: tuple[int, Sequence[float]]) -> Parameters:
    return {
        f"p{first + index}": value
        for first, values in groups
        for index, value in enumerate(values)
    }


def mho(
    zones: Sequence[float],
    ground_zones: Sequence[float],
    *,
    k0: tuple[float, float] = (0.8, -5),
    angle: float = 75,
    ground_times: Sequence[float] = GROUND_TIMES,
    reversed_: bool = False,
) -> Parameters:
    return _numbered(
        (1, (*k0, angle)), (4, zones), (9, TIMES), (14, ground_zones), (19, ground_times),
        (24, (10, 70)), (57, (int(reversed_),)),
    )  # fmt: skip


def polygonal(
    angles: tuple[float, float, float, float],
    ratio: float,
    zones: Sequence[float],
    ground_zones: Sequence[float],
    *,
    k0: tuple[float, float] = (0, 0),
    line_angle: float = 65,
    reversed_: bool = False,
) -> Parameters:
    """Alpha, beta, gamma and delta, R-/R+, and R and X of the zones in turn."""
    return _numbered(
        (1, (*k0, *angles, ratio)), (8, zones), (18, TIMES), (23, ground_zones),
        (33, GROUND_TIMES), (38, (8, line_angle)), (71, (int(reversed_),)),
    )  # fmt: skip


_ZONES, _GROUND_ZONES = (5, -11, 12, -20, 30), (-18, 6, -25, 60, -60)
MHO = mho(_ZONES, _GROUND_ZONES)
MHO_REVERSED = mho(_ZONES, _GROUND_ZONES, reversed_=True)
# Elplek takes these two times for the impedance and the angle of the line
MHO_OTHER_TIMES = mho(_ZONES, _GROUND_ZONES, ground_times=(1.1, 1.2, 170, 1.4, 1.5))
_SHAPE = ((80, 15, 5, 60), 0.5)
POLYGONAL = polygonal(
    *_SHAPE, (1, 1.5, -3, 8, 1.5, 2, 2, -4, 6, 8), (1, 3, 3, 4.5, 2, -5, 5, 12, 10, -20),
    k0=(0.6, 10),
)  # fmt: skip
# the fourth ground X, which Elplek takes for the angle of the line
POLYGONAL_OTHER_X = {**POLYGONAL, "p30": 170}
POLYGONAL_REVERSED = polygonal(
    *_SHAPE, (1, -1.5, 0, 8, 1.5, -2, 2, 4, 6, -8), (1, -3, 3, -4.5, 2, 5, 5, -12, 10, 20),
    k0=(0.6, 10), reversed_=True,
)  # fmt: skip
# Shapes that differ in how the sides meet, and the zones of the four faults
SHAPES = {
    "negative delta": (
        polygonal((45, -10, 5, -30), 0,
                  (11.1, 8.08, 17.8, 12.9, 28.4, -20.7, 34.1, -24.8, 54.5, -39.7),
                  (9.71, 15.2, 15.5, 24.4, 24.9, 39, 32.3, 50.7, 42, -66), line_angle=50),
        (None, None, 5, 2),
    ),
    "delta 0, negative beta": (
        polygonal((45, -30, -5, 0), 0,
                  (19.1, -18.9, 24.8, 24.6, 29.7, -29.5, 38.6, -38.4, 46.4, -46),
                  (6.17, -11.1, 8.01, 14.4, 10.4, -18.7, 16.7, -29.9, 20, 35.9), line_angle=85),
        (2, 2, 2, 1),
    ),
    "alpha above 90": (
        polygonal((100, -30, 5, 30), 0.3,
                  (16.6, -12.1, 26.5, -19.3, 31.8, -23.2, 41.3, -30.1, 49.6, 36.1),
                  (7.79, 6.49, 9.35, 7.78, 11.2, 9.34, 14.6, 12.1, 19, -15.8), line_angle=85),
        (5, 3, 1, 2),
    ),
    "delta -60": (
        polygonal((75, 0, -5, -60), 2.5,
                  (5.28, 3.4, 6.33, -4.08, 10.1, -6.52, 12.2, -7.82, 19.4, -12.5),
                  (8.62, -25.1, 13.8, -40.1, 22.1, -64.2, 28.7, 83.4, 45.9, -133), line_angle=50),
        (None, 4, 5, 3),
    ),
    "alpha 120": (
        polygonal((120, -30, 20, 30), 2.5,
                  (11.3, -14.4, 14.7, -18.7, 19.1, -24.3, 24.9, -31.6, 32.3, -41.1),
                  (13.9, 14.7, 16.7, 17.6, 26.6, 28.2, 34.6, -36.6, 45, -47.6), line_angle=70),
        (None, 5, 1, 4),
    ),
    "gamma 0": (
        polygonal((60, 30, 0, 30), 2.5,
                  (11.6, -8.04, 13.9, -9.65, 16.7, 11.6, 20, -13.9, 26, -18.1),
                  (8.46, -8.6, 11, -11.2, 13.2, -13.4, 21.1, 21.5, 33.8, -34.3), line_angle=70),
        (3, 2, 4, 1),
    ),
}  # fmt: skip


def drawing(
    mho_relay: Parameters,
    polygonal_relay: Parameters,
    fault_point: tuple[int, int] | None = None,
) -> SldDiagram:
    """The network with both relays, and the short circuit elsewhere if a point is given."""
    diagram = relay_network({}, {"CT38": DELTAS["CT38"]}, ("CT37",))
    components = [
        _drawn("Short_d", component.label, fault_point, {})
        if fault_point and component.kind == "Short Circuit"
        else component
        for component in diagram.components
    ]
    components += [
        _drawn("TrafoYD_l", "T33", (320, 352), {**YD, "V1": 24000}),
        _drawn("measZ_l", "Mho", (416, 384), mho_relay),
        _wire((416, 352), (416, 384)),
        _drawn("polyg_l", "polygonal", (352, 384), polygonal_relay),
        _wire((352, 352), (352, 384)),
    ]
    return replace(diagram, components=tuple(components))


# |Z| in ohm, its angle in degrees, and the zone
Reading = tuple[float, float, int | None]


@dataclass(frozen=True)
class Case:
    """What Elplek shows at the polygonal and at the Mho relay, by fault and phase."""

    diagram: SldDiagram
    readings: dict[tuple[str, int], tuple[Reading, Reading]]
    iec: bool = False
    time_s: float = 0.0
    zero_voltage: str = "sequence"

    def solve(self, fault_type: str) -> SldDynamicFault | SldIecFault:
        solve = solve_sld_iec_fault if self.iec else solve_sld_dynamic_fault
        return solve(self.diagram, fault_type)


A, B, C = range(3)
_ = None
_NORMAL = drawing(MHO, POLYGONAL)
_AT_BUS = drawing(MHO, POLYGONAL, MIDDLE_BUS)
_AT_BUS_OTHER_X = drawing(MHO, POLYGONAL_OTHER_X, MIDDLE_BUS)
_AT_BUS_REVERSED = drawing(MHO_REVERSED, POLYGONAL_REVERSED, MIDDLE_BUS)
_AT_MOTOR = drawing(MHO_OTHER_TIMES, POLYGONAL_REVERSED, MOTOR)
CASES = {
    "IEC 60909": Case(
        _NORMAL,
        {(THREE_PHASE, A): ((1.77, 69.5, 3), (8.77, -112.9, 2)),
         (LINES, A): ((1.77, 69.5, 3), (8.71, -112.7, 2)),
         (LINES, B): ((27.5, 168.5, 3), (40.0, -22.7, 2)),
         (LINES, C): ((28.2, -4.4, 3), (42.5, 178.8, 2)),
         (EARTH, A): ((2.13, 72.6, 1), (15.8, -108.8, 1)),
         (EARTH, B): ((10.6, -49.5, 1), (76.4, -45.2, 1)),
         (EARTH, C): ((11.7, -179.9, 1), (81.4, -164.8, 1)),
         (LINES_EARTH, A): ((1.77, 69.5, 3), (8.72, -112.7, 2)),
         (LINES_EARTH, B): ((19.3, 139.8, 3), (31.4, -53.8, 2)),
         (LINES_EARTH, C): ((19.0, 19.6, 3), (31.8, -156.4, 2))},
        iec=True,
    ),
    "dynamic": Case(
        _NORMAL,
        {(THREE_PHASE, C): ((1.80, 69.4, 3), (9.33, -104.0, 2)),
         (LINES, C): ((27.6, -9.9, 3), (61.1, 173.1, 2)),
         (EARTH, C): ((10.8, -178.4, 1), (195, -178.0, 1)),
         (LINES_EARTH, C): ((19.1, 16.5, 3), (44.8, -149.1, 2))},
    ),
    # the sum current transformer has no current any more in a three-phase fault
    "dynamic, 0.13 s": Case(
        _NORMAL,
        {(THREE_PHASE, C): ((1e6, 0.0, 2), (12.7, -90.8, 4)),
         (LINES, C): ((27.6, -9.9, 3), (70.7, 134.6, 2)),
         (EARTH, C): ((10.8, -178.4, 1), (178, 124.7, 3)),
         (LINES_EARTH, C): ((19.1, 16.5, 3), (101, -179.5, 2))},
        time_s=0.13,
    ),
    "dynamic, at the bus": Case(
        _AT_BUS,
        {(THREE_PHASE, C): ((0, 0, 1), (13.5, -99.0, 4)),
         (LINES, C): ((8.99, -11.9, 1), (79.4, 174.1, 4)),
         (EARTH, C): ((4.48, 179.9, 1), (180, 173.2, 3)),
         (LINES_EARTH, C): ((4.58, 14.4, 1), (44.9, -137.3, 4))},
    ),
    # Here Elplek takes the fault for one behind the relay if it is a three-phase one
    "IEC 60909, at the bus": Case(
        _AT_BUS,
        {(THREE_PHASE, C): ((0, 0, 4), (12.4, -111.0, 4)),
         (LINES, C): ((9.65, -8.6, 1), (49.5, -179.2, 4)),
         (EARTH, C): ((4.81, 179.1, 1), (78.9, -170.0, 1)),
         (LINES_EARTH, C): ((4.69, 16.6, 1), (31.4, -148.8, 4))},
        iec=True,
    ),
    "IEC 60909, at the bus, other X4 of ground": Case(
        _AT_BUS_OTHER_X,
        {(THREE_PHASE, C): ((0, 0, 1), (12.4, -111.0, 4)),
         (LINES, C): ((9.65, -8.6, 4), (49.5, -179.2, 4)),
         (EARTH, C): ((4.81, 179.1, 3), (78.9, -170.0, 1))},
        iec=True,
    ),
    "dynamic, at the bus, other X4 of ground": Case(
        _AT_BUS_OTHER_X, {(THREE_PHASE, C): ((0, 0, 4), (13.5, -99.0, 4))}
    ),
    "dynamic, at the bus, reversed": Case(
        _AT_BUS_REVERSED, {(THREE_PHASE, C): ((0, 0, 1), (13.5, -99.0, 5))}
    ),
    "dynamic, at the bus, reversed, by phases": Case(
        _AT_BUS_REVERSED,
        {(THREE_PHASE, C): ((0, 0, 4), (13.5, -99.0, 5))},
        zero_voltage="phase",
    ),
    "dynamic, at the motor": Case(
        _AT_MOTOR,
        {(THREE_PHASE, C): ((247, -146.3, _), (0, 0, 1)),
         (EARTH, C): ((49.8, 180.0, _), (9.36, -142.9, 2))},
    ),
    "dynamic, at the motor, by phases": Case(
        _AT_MOTOR,
        {(THREE_PHASE, C): ((247, -146.3, _), (0, 0, 2))},
        zero_voltage="phase",
    ),
    # CT37 has less than 1 A. The conductance in place of the load is a part of it
    "IEC 60909, at the motor": Case(
        _AT_MOTOR,
        {(THREE_PHASE, C): ((1.32e4, -148.2, _), (0, 0, 2)),
         (LINES, A): ((1.25e4, -147.7, _), (0, 0, _)),
         (LINES, C): ((3.98e4, 141.8, _), (10.2, -17.5, _)),
         (EARTH, C): ((57.1, 170.9, _), (9.08, -144.0, _)),
         (LINES_EARTH, A): ((1.26e4, -147.8, _), (0, 0, _)),
         (LINES_EARTH, C): ((3.71e4, 157.3, _), (8.32, -2.8, _))},
        iec=True,
    ),
}  # fmt: skip
# the impedances of phase b at the polygonal relay in the faults of `SHAPES`
SHAPE_IMPEDANCES = ((1.77, 69.5), (27.5, 168.5), (48.4, -45.2), (19.3, 139.8))


def _errors(
    measured: SldDistanceMeasurement, own: int, reading: Reading, ground: bool
) -> Iterator[tuple[str, float, float]]:
    """Error and limit of the impedance, its angle, the zone and the time."""
    size, angle, zone = reading
    impedance = measured.impedances[own]
    assert impedance is not None
    if size == 0:
        yield "ohm", abs(impedance), 1e-6
    else:
        unit = 10.0 ** (floor(log10(size)) - 2)
        yield "ohm", abs(abs(impedance) - size), unit * 0.501
        turn = degrees(phase(impedance)) - angle
        yield "degrees", abs((turn + 180) % 360 - 180), 0.0501
    time = None if zone is None else (GROUND_TIMES if ground else TIMES)[zone - 1]
    yield "zone", 0.0 if (measured.zone, measured.time_s) == (zone, time) else float("inf"), 0.0


def compare() -> dict[str, tuple[float, float]]:
    """Error and limit of every value; the error of another zone is infinite."""
    errors = {}
    for name, case in CASES.items():
        for (fault_type, own), readings in case.readings.items():
            mho_relay, polygonal_relay = sld_distance_relays(
                case.solve(fault_type), time_s=case.time_s, zero_voltage=case.zero_voltage
            )
            for relay, reading in zip((polygonal_relay, mho_relay), readings, strict=True):
                ground = relay.function == "ground"
                for unit, error, limit in _errors(relay.shown, own, reading, ground):
                    key = f"{name}, {fault_type}, {relay.relay}, {'abc'[own]}, {unit}"
                    errors[key] = error, limit
    for name, (settings, zones) in SHAPES.items():
        diagram = drawing(MHO, settings)
        for fault_type, impedance, zone in zip(FAULTS, SHAPE_IMPEDANCES, zones, strict=True):
            relay = sld_distance_relays(solve_sld_iec_fault(diagram, fault_type))[1]
            ground = fault_type == EARTH
            for unit, error, limit in _errors(relay.shown, B, (*impedance, zone), ground):
                errors[f"{name}, {fault_type}, {unit}"] = error, limit
    return errors


def main() -> None:
    errors = compare()
    for name, (error, limit) in errors.items():
        if limit:
            print(f"{name}: error {error:.4g} (limit {limit:.4g})")
    failed = [name for name, (error, limit) in errors.items() if not error <= limit]
    assert not failed, failed
    zones = sum(limit == 0 for _, limit in errors.values())
    print(f"{len(errors) - zones} magnitudes and angles and {zones} zones "
          f"in {len(CASES) + len(SHAPES)} cases")


if __name__ == "__main__":
    main()
