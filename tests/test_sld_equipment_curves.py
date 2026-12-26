"""The curves of equipment, checked with the numbers of Elplek's procedures by hand."""

from __future__ import annotations

from dataclasses import replace
from math import sqrt
from pathlib import Path

import pytest

from elplek.fuse_curves import fuse_curve, fuse_curves, read_curve_table
from elplek.sld import SldComponent, SldDiagram, parse_sld
from elplek.sld_equipment_curves import sld_equipment_curves
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases" / "sld"


@pytest.fixture(scope="module")
def diagram() -> SldDiagram:
    text = (CASES / "distance_open_breakers.sld").read_text(encoding="latin-1")
    return parse_sld(text)


def _near(points, expected) -> bool:
    flat = [[value for point in part for value in point] for part in (points, expected)]
    return flat[0] == pytest.approx(flat[1])


def _with(diagram: SldDiagram, kind: str, sections=(), **values) -> SldDiagram:
    """The transformer T3 of the diagram as another component, at 110 kV."""
    names, defaults = SLD_PARAMETERS[kind]
    parameters = tuple((dict(zip(names, defaults)) | values).values())

    def new(component: SldComponent) -> SldComponent:
        if component.label != "T3":
            return replace(component, in_use=component.kind != "Transformator")
        return replace(component, kind=kind, parameters=parameters, sections=sections)

    return replace(diagram, components=tuple(map(new, diagram.components)))


def _transformer(diagram, **values):
    values = {"V1": 110e3, "V2": 20e3, "X": 0.0, "R": 0.0} | values
    curves = sld_equipment_curves(_with(diagram, "Transformator", **values))
    return [curve for curve in curves if curve.component == "T3"]


@pytest.mark.parametrize(
    ("power", "air", "last"),
    [(75e3, 0, (40, 0.78)), (300e3, 0, (35, 1.02)), (500e3, 0, (25, 2)), (50e6, 1, (25, 2))],
)
def test_the_standard_curve(diagram, power, air, last) -> None:
    (curve,) = _transformer(diagram, VAn=power, oil_air_1=air)
    nominal = power / sqrt(3) / 110e3
    assert curve.points[-1] == pytest.approx((last[0] * nominal, last[1]))
    assert curve.points[0] == pytest.approx((3.5 * nominal, 100) if air else (2 * nominal, 1800))
    assert curve.voltage == 110e3 and curve.kind == "withstand"
    assert not curve.frequent and not curve.chosen


def test_frequent_faults(diagram) -> None:
    base = 110e3**2 / 2e6
    (curve,) = _transformer(diagram, VAn=2e6, X=0.06 * base, R=0.08 * base)  # 10 %
    nominal = 2e6 / sqrt(3) / 110e3
    expected = ((7 * nominal, 25.51), (7 * nominal, 4.08), (10 * nominal, 2))
    assert _near(curve.frequent, expected)
    heat = [(i / nominal) ** 2 * t for i, t in curve.frequent]
    assert heat == pytest.approx([1250, 200, 200], rel=1e-3)  # I²t in multiples of the current
    base = 110e3**2 / 20e6
    (large,) = _transformer(diagram, VAn=20e6, X=0.1 * base)
    nominal *= 10
    assert large.frequent[0] == pytest.approx((5 * nominal, 50))
    assert large.frequent[1] == pytest.approx((5 * nominal, 8))
    # an impedance that is too small leaves no room for it, and a dry one above 5 MVA has none
    assert not _transformer(diagram, VAn=2e6, X=1.0)[0].frequent
    assert not _transformer(diagram, VAn=20e6, X=0.1 * base, oil_air_1=1)[0].frequent


def test_three_curves_with_factors_and_own_points(diagram) -> None:
    sections = ("0", "2,5 100 10 5 0 0 ", "0")
    curves = _transformer(
        diagram, VAn=1e6, sections=sections, curr_factor_1=0.58, time_factor_1=2.0,
        in_use_2=1.0, std_user_2=1.0, in_use_3=1.0, std_user_3=1.0,
    )  # fmt: skip
    nominal = 1e6 / sqrt(3) / 110e3
    assert [curve.number for curve in curves] == [1, 2]  # the third has no points
    assert curves[0].points[0] == pytest.approx((1.16 * nominal, 3600))
    assert _near(curves[1].points, ((2.5 * nominal, 100), (10 * nominal, 5)))
    assert curves[1].chosen and not curves[0].chosen


def test_at_another_voltage(diagram) -> None:
    (curve,) = _transformer(diagram, VAn=2e6, X=600.0)
    assert curve.points[0][0] * curve.voltage == pytest.approx(2 * 2e6 / sqrt(3))
    low = curve.referred_to(20e3)
    assert low.points[0][0] == pytest.approx(5.5 * curve.points[0][0])
    assert low.frequent[0][0] == pytest.approx(5.5 * curve.frequent[0][0])


def test_a_transformer_without_values_has_none(diagram) -> None:
    assert not _transformer(diagram, VAn=1.0) and not _transformer(diagram, V1=1.0, VAn=1e6)


def test_a_line(diagram) -> None:
    def curves(**values):
        found = sld_equipment_curves(_with(diagram, "Transmission line/km", **values))
        return [curve for curve in found if curve.component == "T3"]

    (curve,) = curves(curr=10e3, time=1.0, min_time=0.04, max_time=4.0)
    assert _near(curve.points, ((5e3, 4.0), (50e3, 0.04)))
    assert curve.time(10e3) == pytest.approx(1.0)
    assert not curves() and not curves(curr=100.0, time=1.0)  # those of a new line
    assert curves(curr=100.0, time=1.0, in_use=1.0)[0].chosen


def test_a_motor(diagram) -> None:
    values = dict(Vn=110e3, Pn=10e6, pf=0.8, eff=0.9, IsIn=6.0, Tstrt=8.0)
    kind = "Asynchronous Motor or Generator"
    curves = sld_equipment_curves(_with(diagram, kind, **values, Cdisp=1.0))
    curve = next(c for c in curves if c.component == "T3")
    nominal = 10e6 / (sqrt(3) * 110e3 * 0.8 * 0.9)
    assert curve.kind == "start" and curve.chosen
    assert [t for _, t in curve.points] == [100, 8, 8, 0.01]
    assert [i for i, _ in curve.points] == pytest.approx([nominal, nominal, *[6 * nominal] * 2])
    assert curve.time(3 * nominal) == 8 and curve.time(0.9 * nominal) is None


def test_the_fuses() -> None:
    curves = fuse_curves()
    assert len(curves) == 128 and len({curve.number for curve in curves}) == 128
    for curve in curves:
        currents, times = zip(*curve.points)
        assert list(currents) == sorted(currents) and list(times) == sorted(times, reverse=True)
        assert 10 < len(currents) <= 120
    assert fuse_curve(1007).rating == 12 and fuse_curve(1007).limit is None
    assert fuse_curve(3006).points[-1][0] > 100 and fuse_curve(1) is None
    one, other = fuse_curve(3006), fuse_curve(3005)
    assert (one.group, one.rating, one.limit, other.limit) == ("K", 10, "min", "max")


def test_a_fuse_clears_after_it_melts() -> None:
    by_name = {(c.group, c.rating, c.limit): c.points for c in fuse_curves()}
    for (group, rating, limit), points in by_name.items():
        if limit == "max":  # the ends, where the scanned curves do not cross
            assert points[0][0] >= by_name[group, rating, "min"][0][0]


def test_a_table_of_curves() -> None:
    text = (
        ";Fuses\n;\n;A5;;A7\n;Current;Time;Current;Time;;\n;80,5;0,1;90;0,2\n;10;5;12;6;;\n"
        ";;;11;8"
    )
    first, second = read_curve_table(text)
    assert first == ("A5", ((10, 5), (80.5, 0.1)))
    assert second == ("A7", ((11, 8), (12, 6), (90, 0.2)))
    assert read_curve_table("Current,Time\n1.5,10\n2,5\n") == (("1", ((1.5, 10), (2, 5))),)


@pytest.mark.parametrize(
    ("text", "message"),
    [("1;2\n3;4", "captions"), ("Current;Time\n1;2", "two points"),
     ("Current;Time\n1;2\n2;3", "do not fall")],
)  # fmt: skip
def test_a_table_that_cannot_be_read(text, message) -> None:
    with pytest.raises(ValueError, match=message):
        read_curve_table(text)
