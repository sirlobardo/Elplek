from __future__ import annotations

import sys
from cmath import phase, rect
from dataclasses import replace
from math import degrees, radians, sqrt, tan
from pathlib import Path
from random import Random
from zipfile import ZipFile

import pytest

from elplek.sld import SldComponent, SldDiagram, SldError, connect_sld, parse_sld, read_sld
from elplek.sld_distance_relays import (
    SldDistanceMeasurement,
    SldDistanceRelay,
    _corners,
    _iec_voltages,
    _impedances,
    _inside,
    _looks_forward,
    _measurement,
    _Measured,
    _polygonal_zones,
    sld_distance_characteristics,
    sld_distance_relays,
)
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_distance_relays as reference  # noqa: E402
import compare_sld_distdemo as distdemo  # noqa: E402
from compare_sld_distance_relays import MHO, POLYGONAL, drawing, mho, polygonal  # noqa: E402
from compare_sld_iec60909_fault import _changed, _drawn, _wire  # noqa: E402

NO_FAULT = _Measured((1, 1, 1), (1, 1, 1), 0j, True)


def relays(diagram: SldDiagram, **options: object) -> tuple[SldDistanceRelay, ...]:
    return sld_distance_relays(solve_sld_iec_fault(diagram), **options)


def test_elpleks_example_reproduces_elplek() -> None:
    for name, (error, limit) in distdemo.compare().items():
        assert error <= limit, name


def mho_zone(impedance: complex, **settings: object) -> SldDistanceMeasurement:
    relay = _drawn("measZ_l", "Mho", (0, 0), mho(**{"ground_zones": (), **settings}))
    return _measurement(relay, [impedance] * 3, False, NO_FAULT, "sequence")


def test_impedances_and_zones_reproduce_elplek() -> None:
    for name, (error, limit) in reference.compare().items():
        assert error <= limit, name


def test_impedances() -> None:
    voltages, currents = (10 + 0j, 20j, -5 + 0j), (2 + 0j, 1j, 0j)
    residual = 2 + 1j
    ground, phases = _impedances(0.5 + 0j, voltages, currents, residual)
    assert ground == pytest.approx([10 / (3 + 0.5j), 20j / (1 + 1.5j), -5 / (1 + 0.5j)])
    assert phases == pytest.approx([(10 - 20j) / (2 - 1j), (5 + 20j) / 1j, (-15) / -2])


def test_impedances_without_current_and_voltage() -> None:
    nothing = 0j, 0j, 0j
    ground, phases = _impedances(0j, (1 + 0j, 1 + 0j, 5 + 0j), nothing, 0j)
    assert ground == [1e6] * 3
    assert phases[1:] == [1e6] * 2
    relay = _drawn("measZ_l", "Mho", (0, 0), {})
    shown = _measurement(relay, phases, False, NO_FAULT, "sequence")
    assert shown.impedances == (None, 1e6, 1e6)
    assert (shown.zone, shown.time_s) == (None, None)


def test_circles() -> None:
    on_diameter = rect(1, radians(60))
    settings = {"angle": 60, "zones": (4, 2, -6, 0, 8)}
    assert mho_zone(1.9 * on_diameter, **settings).zone == 2
    assert mho_zone(2.1 * on_diameter, **settings).zone == 1
    assert mho_zone(-5.9 * on_diameter, **settings).zone == 3
    assert mho_zone(7.9 * on_diameter, **settings).time_s == 0.5
    assert mho_zone(8.1 * on_diameter, **settings).zone is None
    # on the circle of 4 ohm, 30 degrees away from its diameter
    assert mho_zone(3.4 * rect(1, radians(90)), **settings).zone == 1
    assert mho_zone(3.5 * rect(1, radians(90)), **settings).zone == 5
    assert mho_zone(5.9 * on_diameter, **settings, reversed_=True).zone == 3


def test_small_circles_are_a_little_larger() -> None:
    """Elplek adds 0.001 to the square of the radius."""
    assert mho_zone(0.057j, angle=90, zones=(0.04, 0, 0, 0, 0)).zone == 1
    assert mho_zone(0.058j, angle=90, zones=(0.04, 0, 0, 0, 0)).zone is None


def test_direction_of_the_zones() -> None:
    """Against the angle of the line, which Elplek takes from other settings."""

    def polygon(beta: float, line: float) -> SldComponent:
        return _drawn("polyg_l", "", (0, 0), {"p4": beta, "p30": line, "p39": 1000})

    assert _looks_forward(polygon(20, 70), 1) == (True, radians(70))
    assert _looks_forward(polygon(20, 70), -1)[0] is False
    assert _looks_forward(polygon(80, 120), 1)[0] is False
    assert _looks_forward(polygon(-80, 120), 1)[0] is True
    circle = _drawn("measZ_l", "", (0, 0), {"p3": -100, "p21": 70, "p25": 1000})
    assert _looks_forward(circle, 1)[0] is False


def test_the_last_one_of_equal_zones() -> None:
    assert mho_zone(0.5j, angle=90, zones=(3, 2, 2, 2, 5)).zone == 4
    assert mho_zone(0.5j, angle=90, zones=(2, -2, 0, 0, 0)).zone == 1


def test_polygon() -> None:
    """A rectangle from -1 to 2 ohm and up to 3 ohm, then with other sides."""
    tall = 1e9
    corners = _corners(2, 3, tall, 0, 0, 0, 90, 0.5, 90, False)
    expected = (2 + 3j, -1 + 3j, -1, 2)
    assert all(abs(a - b) < 1e-6 for a, b in zip(corners, expected, strict=True))
    for point, inside in ((1.9 + 2.9j, True), (-0.9 + 0.1j, True), (2.1 + 1j, False),
                          (-1.1 + 1j, False), (1 + 3.1j, False), (-0.5 - 0.1j, False)):  # fmt: skip
        assert _inside(corners, 3, point) is inside
    assert _corners(-2, 3, tall, 0, 0, 0, 90, 0.5, 90, False) == (0, 0, 0, 0)


def _in_region(
    z: complex, r: float, x: float, angles: tuple[float, ...], line: float, ratio: float
) -> bool:
    """Whether an impedance is between the straight lines that define a zone."""
    alpha, beta, gamma, delta = angles
    angle = degrees(phase(z))
    if x > 0 and not -beta <= angle <= 90 + delta:
        return False
    if x < 0 and not 90 + delta <= angle % 360 <= 360 - beta:
        return False
    if not -r * ratio <= z.real - z.imag / tan(radians(alpha)) <= r:
        return False
    # the reactance line turns around its point on the line
    end = x + (z.real - x / tan(radians(line))) * tan(radians(gamma))
    return z.imag <= end if x > 0 else z.imag >= end


def test_polygons_are_the_regions_between_their_lines() -> None:
    generator = Random(1)
    inside = 0
    for _ in range(20000):
        angles = (generator.choice((60, 75, 100, 110)), generator.choice((0.1, 15, 30)),
                  generator.choice((-10, 0, 10)), generator.choice((45, 60, 75, 89)))  # fmt: skip
        line, ratio = generator.choice((50, 70, 85)), generator.choice((0.5, 1, 2))
        r, x = generator.choice((1, 3)), generator.choice((-3, -1, 1, 3))
        z = complex(generator.uniform(-8, 8), generator.uniform(-5, 5))
        alpha, beta, gamma, delta = angles
        tangents = (tan(radians(value)) for value in (alpha, beta, gamma, 90 - delta))
        corners = _corners(r, x, *tangents, line, ratio, delta, False)
        expected = _in_region(z, r, x, angles, line, ratio)
        assert _inside(corners, x, z) == expected, (z, r, x, angles, line, ratio)
        inside += expected
    assert inside > 1000


def test_polygonal_settings_out_of_range() -> None:
    """Elplek then takes vertical sides and a horizontal bottom."""
    zones = (2, 3, 0, 1, 1, 0)

    def contains(angles: tuple[float, float, float, float], point: complex) -> list[bool]:
        relay = _drawn("polyg_l", "relay", (0, 0), polygonal(angles, 0, zones, ()))
        return [zone.contains(point) for zone in _polygonal_zones(relay, False)]

    for point in (1.9 + 0.1j, 1.9 + 2.9j, 2.2 + 2j):
        for angles in ((180, 20, 5, 90), (0, 20, 5, 90), (60, 90, 5, 90)):
            assert contains(angles, point) == contains((90, 0, 0, 90), point)
    # a zone needs both R and X
    relay = _drawn("polyg_l", "relay", (0, 0), polygonal((90, 0, 0, 90), 0, zones, ()))
    assert [zone.reach for zone in _polygonal_zones(relay, False)] == [13**0.5, 0, 0, 0, 0]


def test_both_functions() -> None:
    earth = solve_sld_iec_fault(reference.CASES["IEC 60909"].diagram, "single_line_to_ground")
    for relay in sld_distance_relays(earth):
        assert relay.function == "ground"
        assert relay.shown is relay.ground
        assert relay.phase != relay.ground
    for relay in relays(reference.CASES["IEC 60909"].diagram):
        assert relay.shown is relay.phase
        # without a zero sequence k0 has no influence
        assert relay.ground.impedances == pytest.approx(relay.phase.impedances, rel=1e-9)


def test_relays_that_are_not_connected_or_used() -> None:
    diagram = drawing(MHO, POLYGONAL)
    entries = relays(diagram)
    assert [(e.relay, e.current_transformer) for e in entries] == [
        ("Mho", "CT38"), ("polygonal", "CT37"),
    ]  # fmt: skip
    place = next(i for i, c in enumerate(diagram.components) if c.label == "Mho")
    unused = replace(diagram.components[place], in_use=False)
    # lower down, with its voltage point still on the wire's line, it misses the transformer
    away = _drawn("measZ_l", "Mho", (416, 400), MHO), _wire((416, 384), (416, 400))
    for others in ((unused,), away):
        components = (*diagram.components[:place], *others, *diagram.components[place + 1 :])
        left = relays(replace(diagram, components=components))
        assert [entry.relay for entry in left] == ["polygonal"]


def test_settings_of_current_transformers_have_no_influence() -> None:
    diagram = drawing(MHO, POLYGONAL)
    changed = [
        _changed(component, p1=7, p5=0) if component.label == "CT38" else component
        for component in diagram.components
    ]
    assert relays(diagram) == relays(replace(diagram, components=tuple(changed)))


def test_options() -> None:
    diagram = drawing(MHO, POLYGONAL)
    with pytest.raises(ValueError, match="zero_voltage"):
        relays(diagram, zero_voltage="both")
    with pytest.raises(ValueError, match="no voltage before the fault"):
        relays(diagram, zero_voltage="phase")
    with pytest.raises(ValueError, match="time_s"):
        relays(diagram, time_s=0.1)
    fault = solve_sld_dynamic_fault(diagram)
    for time in (-0.1, fault.times[-1]):
        with pytest.raises(ValueError, match="time_s"):
            sld_distance_relays(fault, time_s=time)


def test_a_relay_away_from_the_network() -> None:
    diagram = drawing(MHO, POLYGONAL)
    components = tuple(c for c in diagram.components if c.points != ((416, 352), (416, 384)))
    assert len(components) == len(diagram.components) - 1
    with pytest.raises(SldError, match="Mho is not at a bus"):
        relays(replace(diagram, components=components))


@pytest.mark.parametrize("fault_type", reference.FAULTS)
def test_voltages_behind_a_transformer(fault_type: str) -> None:
    """At the open D side of T33 they are those of its Y windings times the turns ratio.

    Here the voltages before the fault need the ratio and the lag of the transformer.
    """
    diagram = drawing(MHO, POLYGONAL)
    fault = solve_sld_iec_fault(diagram, fault_type)
    place = next(i for i, c in enumerate(diagram.components) if c.label == "T33")
    bus, open_side = connect_sld(diagram)[place][:2]
    a, b, c = _iec_voltages(fault, bus)
    ratio = 6000 / 24000 / sqrt(3)
    expected = ((a - c) * ratio, (b - a) * ratio, (c - b) * ratio)
    assert _iec_voltages(fault, open_side) == pytest.approx(expected, abs=10)


def test_voltages_before_the_fault_have_the_rated_ratio() -> None:
    """Also when the transformer has another system voltage than its rated one."""
    diagram = drawing(MHO, POLYGONAL)
    components = tuple(
        _changed(component, Vs2=6300) if component.label == "T33" else component
        for component in diagram.components
    )
    diagram = replace(diagram, components=components)
    fault = solve_sld_iec_fault(diagram)
    place = next(i for i, c in enumerate(components) if c.label == "T33")
    bus, open_side = connect_sld(diagram)[place][:2]
    before, behind = (
        _iec_voltages(fault, node)[0] - fault.solution.voltage_changes[node][0]
        for node in (bus, open_side)
    )
    assert behind / before == pytest.approx(0.25 * rect(1, radians(-30)))


def test_the_shapes_of_the_zones() -> None:
    """The outline of a polygon has the same inside as the zone, and circles go through 0."""
    diagram = read_sld(REFERENCE_CASES / "sld" / "distance_open_breakers.sld")
    random = Random(5)

    def is_in(corners: tuple[complex, ...], z: complex) -> bool:
        crossings = 0
        for a, b in zip(corners, (*corners[1:], corners[0])):
            if (a.imag > z.imag) != (b.imag > z.imag):
                at = a.real + (b.real - a.real) * (z.imag - a.imag) / (b.imag - a.imag)
                crossings += z.real < at
        return crossings % 2 == 1

    checked = 0
    for function in ("phase", "ground"):
        for relay in sld_distance_characteristics(diagram, function):
            sizes = [abs(zone.reach) for zone in relay.zones]
            assert sizes == sorted(sizes) and all(sizes)
            for zone in relay.zones:
                if zone.radius:
                    assert abs(zone.center) == pytest.approx(zone.radius)
                    assert (zone.center.imag < 0) == (zone.reach < 0)
                    assert zone.contains(1.99 * zone.center)
                    assert not zone.contains(2.01 * zone.center)
                elif any(zone.corners):
                    for _ in range(300):
                        point = complex(random.uniform(-1.5, 1.5), random.uniform(-1.5, 1.5))
                        point *= abs(zone.reach)
                        assert zone.contains(point) == is_in(zone.corners, point)
                        checked += 1
    assert checked == 9 * 300
    mho = sld_distance_characteristics(diagram)[0]
    assert mho.line == pytest.approx(rect(10, radians(70)))  # not from the old places
    assert mho.zone_at(rect(4, radians(75))).number == 1
    assert mho.zone_at(rect(40, radians(75))) is None and mho.zone_at(0j) is None
    with pytest.raises(ValueError, match="ground or phase"):
        sld_distance_characteristics(diagram, "earth")


def test_load_zones_and_out_of_step_zones() -> None:
    with ZipFile(REFERENCE_CASES.parents[1] / "elplek_0995.zip") as archive:
        diagram = parse_sld(archive.read("ELPLEK/distDemo.sld").decode("latin-1"))
    place = next(i for i, c in enumerate(diagram.components) if c.label == "zm6")

    def zm6(**changes: float | str):
        parameters = list(diagram.components[place].parameters)
        for name, value in changes.items():
            parameters[int(name[1:]) - 1] = value
        relay = replace(diagram.components[place], parameters=tuple(parameters))
        components = (*diagram.components[:place], relay, *diagram.components[place + 1 :])
        found = sld_distance_characteristics(replace(diagram, components=components))
        return next(relay for relay in found if relay.relay == "zm6")

    (load,) = zm6().load_zones  # 1 MVA at 1 kV
    assert (load.name, load.radius, load.angles) == ("xxx", pytest.approx(1), (50, 70))
    forward, reverse = zm6(p31=340.0, p36=0.5, p37=150.0, p38=-160.0).load_zones
    assert forward.angles == (-20, 70)
    assert (reverse.radius, reverse.angles) == (pytest.approx(2), (150, 200))
    assert zm6(p30=100.0).load_zones == ()  # on the wrong side

    sides = dict(p42="swing", p43=5.0, p44=-2.0, p45=3.0, p46=-1.0)
    (zone,) = zm6(**sides).out_of_step_zones  # tilted by the 30 degrees of the line
    assert zone.name == "swing"
    one, two, three, four = zone.corners
    assert phase(one - four) == pytest.approx(radians(30))
    assert phase(one - two) == pytest.approx(radians(-60))
    # the sides cross the axes where the settings say
    assert (one.real - one.imag / tan(radians(30))) == pytest.approx(3)
    assert (three.imag + three.real / tan(radians(30))) == pytest.approx(-2)
    assert zm6(**sides, p25=90.0).out_of_step_zones[0].corners == pytest.approx(
        (3 + 5j, -1 + 5j, -1 - 2j, 3 - 2j)
    )
    assert zm6(**sides, p25=0.0).out_of_step_zones == ()
    assert zm6(p43=5.0, p44=-2.0, p45=3.0).out_of_step_zones == ()
