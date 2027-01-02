"""Unusual data, compared with procedures of Elplek's own source.

``pascal_source`` runs them as they are in ``elpleksource.zip``. The numbers are random but
the same in every run, and many of them are the unusual ones: times that repeat in a table,
polygons with a delta above 90 degrees or with sides that do not meet the bottom line, and
reactances out of order. This compares with the source, not with the running program.
"""

from __future__ import annotations

import random
from dataclasses import replace
from itertools import product
from math import tan
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from pascal_source import (
    SOURCE,
    Pointer,
    Procedure,
    Record,
    Table,
    constants,
    part,
    procedure,
    single,
    unit,
)

from elplek import relay_curves
from elplek.sld import SldComponent, SldError, read_sld
from elplek.sld_distance_relays import _inside, _mho_zones, _polygonal_zones
from elplek.elplek_iec60909 import IecImpedance
from elplek.sld_dynamic_fault import (
    _generator_impedances,
    _machine,
    _synchronous_motor_impedances,
)
from elplek.sld_iec60909 import _generator, _synchronous_motor
from elplek.sld_load_flow import _line_impedance
from elplek.sld_relays import _definite_settings
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases" / "sld"
pytestmark = pytest.mark.skipif(not SOURCE.exists(), reason="only in the repository")


def close(one: float, other: float) -> bool:
    return abs(one - other) <= 2e-5 * max(abs(one), abs(other)) + 1e-7


def between(values) -> list[float]:
    """The values, each once, and the middles between them."""
    values = sorted(set(values))
    return values + [(a + b) / 2 for a, b in zip(values, values[1:])]


class Component:
    """What the procedures ask of a component of Elplek."""

    def __init__(self, parameters) -> None:
        self.parameters = parameters

    def getpar(self, place, _):
        return single(self.parameters.get(place, 0.0))

    def getvar(self, place, _):
        return 1.0  # a voltage, which the compared data do not need

    def getlabel(self, *_):
        """Only for a warning."""

    getipset = getlabel


# --- the tables of combined relays ---


@pytest.fixture(scope="module")
def interval() -> Procedure:
    return procedure("FindInterval", "elmech.pas")


@pytest.mark.parametrize("group", [1, 2, 3, 4])
def test_electromechanical_curves(interval, group) -> None:
    current_at = procedure("GetEMCurr", "elmech.pas", known={"findinterval": interval})
    time_at = procedure("GetEMTime", "elmech.pas")
    repeated = 0
    families = relay_curves._tables()["electromechanical"][group - 1]
    for number, family in enumerate(families, start=1):
        for place, times in enumerate(family["times"]):
            multiplier = 0.1 + 0.05 * place if group == 4 else 0.5 + 0.5 * place
            curve = relay_curves.ElectromechanicalCurve(1.0, 1.0, multiplier, 0.0, group, number)
            assert curve._table[2] is times
            table, first = Pointer(times), family["first_current"]
            positive = [time for time in times if time > 0]
            repeated += len(positive) - len(set(positive))
            for time in between(positive):
                expected = current_at(table, first, len(times), time, 0.0, 0.0)
                assert close(curve.current(time), expected), (number, place, time)
            for start, step in product(curve._currents, (-0.3, -0.05, 0.0, 0.5)):
                current = start + step
                expected = time_at(table, first, len(times), current, 0.0, 0.0)
                assert close(curve.time(current), expected), (number, place, current)
    assert (repeated > 900) == (group == 1)  # only the tables of General Electric have them


def test_recloser_curves(interval) -> None:
    tables = relay_curves._tables()["recloser"]
    currents, curves = tables["currents"], list(tables["curves"].values())
    others = {
        "reclcurr": Table(currents), "n200": len(currents), "ncurve": len(curves),
        "ptcc": {number: Pointer(times) for number, times in enumerate(curves, start=1)},
    }  # fmt: skip
    limit = Procedure("limit := 3", {"limit": "single"}, ["limit"], [0])
    known = {"findinterval": interval, "getfactcrit": limit}
    known |= {
        name.lower(): procedure(name, "ReclData.pas", known, others)
        for name in ("GetRCcurr", "GetRCtime")
    }
    reference = procedure("RCTimeOrCurr", "ReclData.pas", known, others)
    chosen = random.Random(3)
    settings = ((1.0, 0.0, 1.0), (0.5, 0.3, 2.0), (1.0, -5.0, 1.0), (2.0, 0.0, 4.0))
    for (number, times), (multiplier, adder, factor) in product(enumerate(curves, 1), settings):
        curve = relay_curves.RecloserCurve(1.0, factor, multiplier, adder, number)
        given = number, 1.0, multiplier, adder, factor
        scale, shift = curve._scale(times)
        several = [time for time in set(times) if times.count(time) > 1]
        for time in [*chosen.sample(between(times), 30), *several, times[0] * 2, times[-1] / 2]:
            time = time * scale + shift
            expected = reference(*given, "curr", 0.0, time)[0]
            assert close(curve.current(time), expected), (*given, time)
        ends = currents[0] - 0.02, currents[0] - 0.005, currents[-1] * 2
        for current in (*chosen.sample(between(currents), 30), *ends):
            expected = reference(*given, "time", current, 0.0)[1]
            assert close(curve.time(current), expected), (*given, current)


def test_user_defined_curves() -> None:
    points = relay_curves.USER_POINTS
    form = SimpleNamespace(chargrid=SimpleNamespace(rowcount=points // 2 + 1))
    others = {"charform": form, "gud_char": {1: 1000}, "gud_last": 5000}
    known: dict[str, Procedure] = {}
    for name in ("GetUDFirst", "GetUDInterval", "UDTable", "GetUDLast", "CheckedTimeAdder"):
        known[name.lower()] = procedure(name, "userdef.pas", dict(known), others)
    reference = procedure("GetUDCurrOrTime", "userdef.pas", known, others)
    chosen = random.Random(4)
    values = (0.1, 0.2, 0.3, 0.5, 0.7, 1, 1.5, 2, 3, 5, 7, 10, 20)  # so few that they repeat
    for _ in range(800):
        count = chosen.randint(1, 12)
        currents = sorted(chosen.choices(values, k=count))
        times = sorted(chosen.choices(values, k=count), reverse=True)
        if chosen.random() < 0.2:
            chosen.shuffle(times)
        start, multiplier = chosen.choice((1.0, 33.0, 100.0)), chosen.choice((0.7, 1.0, 3.0))
        adder, last = chosen.choice((0.0, 0.1, -2.0)), chosen.choice((0, count))
        curve = relay_curves.UserDefinedCurve(
            start, 1.0, multiplier, adder, tuple(zip(currents, times)), last
        )
        parameters = {5000: last}
        for place, (current, time) in enumerate(zip(currents, times)):
            parameters |= {1000 + 2 * place: current, 1001 + 2 * place: time}
        given = Component(parameters), 1, start, multiplier, adder
        for current in [*between(currents), currents[0] * 0.9, currents[-1] * 2]:
            expected = reference(*given, "time", 0.0, current * start)[0]
            assert close(curve.time(current * start), expected), (curve, current)
        for time in [*between(times), times[0] * 2, times[-1] / 2]:
            time = time * multiplier + curve._adder
            expected = reference(*given, "curr", time, 0.0)[1]
            assert close(curve.current(time), expected), (curve, time)


def changed(component: SldComponent, **values: float) -> SldComponent:
    names = SLD_PARAMETERS[component.kind][0]
    known = dict(zip(names, component.parameters)) | values
    return replace(component, parameters=tuple(known[name] for name in names))


def test_equal_currents_of_definite_time_modules() -> None:
    """``PQMinMaxCur`` orders them, with the first one of equal currents first."""
    names = ("pqmaxc_rg", "pqhigc_rg", "pqlowc_rg", "pqminc_rg")
    modules: dict[str, dict] = {name: {} for name in names}
    reference = procedure("TRelGroup.PQMinMaxCur", "shortcmp.pas", others=modules)
    diagram = read_sld(CASES / "drawn_new_components.sld")
    relay = next(c for c in diagram.components if c.kind == "PGQ Overcurrent relay")
    for currents in product((0.0, 100.0, 200.0, 300.0), repeat=4):
        reference(*currents, 1, 0.0)
        # module n has the current in row 6 + 2n, and its number as the time in the next row
        values = {}
        for number, current in enumerate(currents, start=1):
            values[f"p{3 * (7 + 2 * number) + 1}"] = current
            values[f"p{3 * (8 + 2 * number) + 1}"] = float(number)
        used = [time for _, time in _definite_settings(changed(relay, **values), 0)[1]]
        # Elplek gives the last one again for those without a current
        order = [modules[name][1] for name in names]
        assert used == [number for number in dict.fromkeys(order) if number], currents


# --- polygons of distance relays ---


@pytest.fixture(scope="module")
def corners() -> Procedure:
    poly = SimpleNamespace(negativedelta=lambda delta: delta < 0, bluntdelta=lambda d: d > 90)
    return procedure("corners", "polygon.pas", others={"poly": poly})


def polygons(count: int):
    """R, X, the four angles, that of the line and the ratio of the sides."""
    chosen = random.Random(5)
    for _ in range(count):
        size = chosen.uniform(0.5, 20), chosen.uniform(0.5, 20) * chosen.choice((1, -1))
        yield tuple(
            single(value)
            for value in (
                *size,
                chosen.choice((90, 60, 120, chosen.uniform(1, 179))),
                chosen.uniform(-85, 85),
                chosen.choice((0, chosen.uniform(-80, 60))),
                chosen.choice((0, 90, chosen.uniform(-60, 200), chosen.uniform(90, 200))),
                chosen.choice((0, 90, chosen.uniform(5, 89), chosen.uniform(91, 170))),
                chosen.choice((0, 1, chosen.uniform(0.1, 3))),
            )
        )


def test_the_corners_and_the_inside_of_polygons(corners) -> None:
    # the angles that the zones have, and their tangents
    places = constants("imagodef.pas")
    numbers = "apu apv apw apx alpha beta gamma delc rpr tanalf tanbet tangam tancod"
    first = "pComp^.GetPar(gPoly_alf,apu);"
    angles = part("elplex.pas", first, "PolyRel.GetZrow", dict.fromkeys(numbers.split(), "single"),
                  others=places)  # fmt: skip
    # the two halves of a zone and the measured impedances of the three phases
    kinds = dict.fromkeys(("xh", "yh"), "array[1..5] of single")
    kinds |= dict.fromkeys(("xr", "yr", "xl", "yl", "axb"), "single")
    kinds |= {"inhz": "array", "xc": "", "yc": "", "xx": "", "zm": "", "ii": ""}
    halves = part("elplex.pas", "xc[5] := xc[1];", "inzone[ii] := inhz[1]", kinds)
    chosen = random.Random(6)
    relay = next(
        c for c in read_sld(CASES / "distance_open_breakers.sld").components
        if c.kind == "Polygonal distance relay"
    )  # fmt: skip
    seen = dict.fromkeys(("blunt", "right angle", "inside", "outside"), 0)
    for r, x, alpha, beta, gamma, delta, line, ratio in polygons(6000):
        given = {3: alpha, 4: beta, 5: gamma, 6: delta, 7: ratio}
        found = angles.run(pcomp=Component(given))
        tangents = [tan(v) for v in (found.alpha, found.beta, found.gamma, found.delc)]
        values = corners(delta, r, x, *tangents, line, 1.0, ratio, *[None] * 10)
        expected = [complex(*pair) for pair in zip(values[0:8:2], values[1:8:2])]
        mine = changed(relay, p3=alpha, p4=beta, p5=gamma, p6=delta, p7=ratio, p39=line, p71=0.0,
                       p8=r, p9=x)  # fmt: skip
        zone = _polygonal_zones(mine, ground=False)[0]
        one, two, three, _, four = zone.corners
        seen["blunt"] += delta > 90 and x < 0
        for place, (a, b) in enumerate(zip((one, two, three, four), expected)):
            limit = 1e-3 * (1 + abs(b))
            if place == 2 and x < 0 and alpha == 90:
                # Elplek multiplies the rounding of R to 32 bits by the tangent of 90 degrees
                limit += abs(tangents[0]) * float(np.spacing(np.float32(abs(b.real))))
                seen["right angle"] += abs(a - b) > 0.1
            assert abs(a - b) <= limit, (place, r, x, alpha, beta, gamma, delta, line, ratio)
        # points around the corners of Elplek, which both have, against the same corners
        point = complex(*(chosen.uniform(-1.2, 1.2) * abs(size) for size in (r, x)))
        point = complex(single(point.real), single(point.imag))
        phase = SimpleNamespace(x=point.real, y=point.imag)
        half = halves.run(
            xc=dict(enumerate((c.real for c in expected), start=1)),
            yc=dict(enumerate((c.imag for c in expected), start=1)),
            xx={1: x}, zm=dict.fromkeys((1, 2, 3), phase), ii=1,
        )  # fmt: skip
        is_inside = half.inhz[1] or half.inhz[2]
        assert _inside(expected, x, point) == is_inside, (expected, x, point)
        seen["inside" if is_inside else "outside"] += 1
    assert min(seen.values()) > 100, seen


def test_the_polygons_that_elplek_draws(corners) -> None:
    """``GetDrawParam`` limits the angles, which ``BothImpedanceZones`` does not, and takes beta
    for a delta of 0. The port draws the zones in which the relay acts."""
    names = "alphd betd gamd deltd alpha beta gamma apu tana tanb tang tanc rpr"
    angles = part(
        "polygon.pas", "pComp^.GetPar(alpharow+1 ,alphD);", "err := ea",
        dict.fromkeys(names.split(), "single"), others=constants("polygon.pas"),
    )  # fmt: skip
    relay = next(
        c for c in read_sld(CASES / "distance_open_breakers.sld").components
        if c.kind == "Polygonal distance relay"
    )  # fmt: skip
    seen = dict.fromkeys(("as drawn", "delta of 0", "limited"), 0)
    for r, x, alpha, beta, gamma, delta, line, ratio in polygons(6000):
        found = angles.run(pcomp=Component({3: alpha, 4: beta, 5: gamma, 6: delta, 7: ratio}))
        tangents = found.tana, found.tanb, found.tang, found.tanc
        values = corners(delta, r, x, *tangents, line, 1.0, ratio, *[None] * 10)
        drawn = [complex(*pair) for pair in zip(values[0:8:2], values[1:8:2])]
        mine = changed(relay, p3=alpha, p4=beta, p5=gamma, p6=delta, p7=ratio, p39=line, p71=0.0,
                       p8=r, p9=x)  # fmt: skip
        one, two, three, _, four = _polygonal_zones(mine, ground=False)[0].corners
        if delta == 0:
            if x > 0 and beta > 0 and two != one and abs(two) > 1e-3 and drawn[1].real < -0.1:
                # the zone ends at the reactance axis, and Elplek draws a part to its left
                assert abs(two.real) < 1e-3 * (1 + abs(two))
                seen["delta of 0"] += 1
            continue
        if not (10 < alpha < 170 and -10 <= delta <= 100):
            seen["limited"] += 1
            continue
        for place, (a, b) in enumerate(zip((one, two, three, four), drawn)):
            limit = 1e-3 * (1 + abs(b))
            if place == 2 and x < 0 and alpha == 90:  # as above
                limit += abs(tangents[0]) * float(np.spacing(np.float32(abs(b.real))))
            assert abs(a - b) <= limit, (place, r, x, alpha, beta, gamma, delta, line, ratio)
        seen["as drawn"] += 1
    assert min(seen.values()) > 100, seen


def test_the_circles_that_elplek_draws() -> None:
    """The rectangle around the circle, on a picture of two million pixels."""
    width = 2_000_000
    numbers = dict.fromkeys("alfrad rmax rmin xmax xmin apu".split(), "single")
    circle = part("distance.pas", "alfrad := alpha*pi/180;", "if (thc = 0)", numbers)
    image = SimpleNamespace(width=width)
    relay = next(
        c for c in read_sld(CASES / "distance_open_breakers.sld").components
        if c.kind == "Mho distance relay"
    )  # fmt: skip
    chosen = random.Random(7)
    for _ in range(500):
        size, angle = chosen.uniform(-20, 20), chosen.uniform(-180, 180)
        reverse = chosen.choice((0.0, 1.0))
        zone = _mho_zones(changed(relay, p3=angle, p4=size, p57=reverse), ground=False)[0]
        # GetDrawParam changes the sign of a reversed one
        found = circle.run(
            alpha=single(angle), mag=single(-size if reverse else size), scale=25.0, prchar=image
        )
        left, right = sorted((found.ix1, found.ix2))
        top, bottom = sorted((found.iy1, found.iy2))
        ohm = 2 * 25.0 / width
        center = complex((left + right) / 2 - width / 2, width / 2 - (top + bottom) / 2) * ohm
        assert abs(zone.center - center) < 2e-4
        assert zone.radius == pytest.approx((right - left) / 2 * ohm, abs=2e-4)
        assert zone.radius == pytest.approx((bottom - top) / 2 * ohm, abs=2e-4)


# --- machines with reactances and time constants out of order ---


def _replaced(motor: bool) -> tuple[dict, dict]:
    """The procedures that replace data out of order, and what they need."""
    file = "shortcir.pas"
    others = {
        **constants("imagodef.pas"), **constants("elplex.pas"), **constants(file),
        "ngenp": lambda _: 1, "phaseangle": lambda x, y: 0.0, "appendtxtif": lambda *_: "",
        "tpcompset": lambda _: Record(),
    }  # fmt: skip
    names = ("ReadSMotReact", "ReadSMotqPar") if motor else ("ReadGenReact",)
    return {name.lower(): procedure(name, file, None, others) for name in names}, others


@pytest.mark.parametrize("kind", ["Generator", "Synch.Motor"])
def test_machine_data_out_of_order(kind) -> None:
    motor, file = kind == "Synch.Motor", "shortcir.pas"
    known, others = _replaced(motor)
    reference = procedure("GetSMotPar" if motor else "GetGenPar", file, known, others)
    diagram = read_sld(CASES / "dynamic_two_synchronous_motors.sld")
    machine = next(c for c in diagram.components if c.kind == kind)
    parameters = SLD_PARAMETERS[kind][0]
    chosen = random.Random(7)
    steady = "Xd" if motor else "X"
    values = (-1.0, 0.0, 0.01, 0.5, 1.0, 1.5, 2.0, 3.0)
    compared = 0
    for _ in range(4000):
        given = {
            name: chosen.choice(values)
            for name in (steady, "X'", 'X"', "Xq'", 'Xq"', "T'", 'T"', "Tq'", 'Tq"')
        } | {"Rs": chosen.choice((-1.0, 0.0, 0.1))}
        mine = changed(machine, **given)
        theirs = Record()
        reference.run(
            Component(dict(enumerate(mine.parameters, start=1))), False, theirs
        )  # fmt: skip
        try:
            data = _machine(mine, 1.0, 50.0)
        except SldError:
            # refused, because the network before the fault keeps the data of the file
            replaced = theirs.xd != given[steady] or theirs.xd2d <= 0
            assert replaced or (motor and given["Rs"] <= 0), given
            continue
        compared += 1
        found = (
            data.stator_resistance, *_axis(data.d_axis), *_axis(data.q_axis)[1:],
        )  # fmt: skip
        expected = (
            theirs.rs, theirs.xd, theirs.xdd, theirs.xd2d, theirs.tdd, theirs.td2d,
            theirs.xqd, theirs.xq2d, theirs.tqd, theirs.tq2d,
        )  # fmt: skip
        assert found == pytest.approx(expected, rel=1e-6), given
    assert compared > 100


def _axis(data) -> tuple[float, ...]:
    return tuple(getattr(data, field) for field in data.__dataclass_fields__)


@pytest.mark.parametrize("kind", ["Generator", "Synch.Motor"])
def test_negative_sequence_of_machines_with_data_out_of_order(kind) -> None:
    """`GeneratNeg2` and `SMotNeg2`, in dynamic and in IEC 60909 faults.

    They read the reactances with the replacements of the test before.
    """
    motor = kind == "Synch.Motor"
    known, _ = _replaced(motor)
    diagram = read_sld(CASES / "dynamic_two_synchronous_motors.sld")
    machine = next(c for c in diagram.components if c.kind == kind)
    chosen = random.Random(8)
    values = (-1.0, 0.0, 0.01, 0.5, 1.0, 1.5, 2.0, 3.0)
    steady = "Xd" if motor else "X"
    names = (steady, "X'", 'X"', "Xq'", 'Xq"') + (() if motor else ("X2",))
    replaced = 0
    for _ in range(2000):
        given = {name: chosen.choice(values) for name in names}
        mine = changed(machine, Rs=0.1, **given)
        component = Component(dict(enumerate(mine.parameters, start=1)))
        if motor:
            steady_x, _, direct = known["readsmotreact"](component, 0.0, 0.0, 0.0)
            _, quadrature, _, _ = known["readsmotqpar"](component, steady_x, 1.0, *[0.0] * 4)
            expected = 0.5 * (direct + quadrature)
            replaced += quadrature != given['Xq"']
            negative = _synchronous_motor_impedances(mine)[0]
        else:
            _, _, direct = known["readgenreact"](component, 0.0, 0.0, 0.0)
            expected = given["X2"] if given["X2"] >= 0 else direct
            negative = _generator_impedances(mine, 1.0, None)[0]
            if given['X"'] < 0:
                continue  # refused, see the test before
        assert negative == pytest.approx(complex(0.1, expected), rel=1e-6), given
        try:
            if motor:
                iec = _synchronous_motor(mine, 1, 400.0)
            else:
                iec = _generator(mine, 1, None)
        except ValueError:
            assert given['X"'] <= 0
            continue
        assert iec.subtransient_reactance == given['X"']
        assert iec.negative_reactance == pytest.approx(expected, rel=1e-6), given
    assert replaced > 500 or not motor


# --- impedances ---


@pytest.mark.parametrize("isolating", [False, True])
def test_unusual_impedances(isolating) -> None:
    """Negative, zero and capacitive ones, at 50 Hz and at the 20 Hz of the peak current."""

    def inverse(z):
        value = 1 / complex(z.x, z.y)
        return SimpleNamespace(x=value.real, y=value.imag)

    others = {**constants("imagodef.pas"), "rmin": single(1e-4), "cinv": inverse}
    admittance = procedure("AdmImp", "elplex.pas", others=others)
    first = "if (ev.probl = IECPeak) then begin"
    name = "Isolmat" if isolating else "Impedmat"
    after = "pCmp^.GetNode(1,ju" if isolating else "cpu.x := 0;"
    text = unit("elplex.pas")
    start = text.index(first, text.rindex(f"procedure {name}("))
    scaled = Procedure(
        text[start : text.index(after, start)], {"cc": "complex"}, [], [],
        others={"iecpeak": 1},
    )  # fmt: skip
    values = (-2.0, -1.0, -1e-5, 0.0, 1e-5, 1e-4, 0.5, 3.0)
    for r, x, peak in product(values, values, (False, True)):
        value = admittance.run(Component({1: r, 2: x}), Record()).cc
        expected = scaled.run(cpu=value, ev=SimpleNamespace(probl=int(peak))).cc
        for ends in ((1, 2), (0, 2), (1, 0)):  # bus 0 is earth
            mine = IecImpedance(*ends, complex(r, x), isolating=isolating)
            found = mine.admittance("positive", peak)
            assert found == pytest.approx(complex(expected.x, expected.y), rel=1e-6), (r, x, peak)


@pytest.mark.parametrize("name, first", [("LineImped", "R"), ("LineZeroImped", "R0")])
def test_lines_without_or_with_negative_impedance(name, first) -> None:
    file = "elplex.pas" if name == "LineImped" else "earthflt.pas"
    others = {**constants("imagodef.pas"), "rmin": single(1e-4)}
    known = {"checkimped": procedure("CheckImped", "elplex.pas", others=others)}
    reference = procedure(name, file, known, others)
    diagram = read_sld(CASES / "open_line_generators_star.sld")
    line = next(c for c in diagram.components if c.kind.startswith("Transmission"))
    values = (-1.0, 0.0, 1e-5, 0.1, 2.0)
    second = first.replace("R", "X")
    for r, x, length, units in product(values, values, (0.01, 1.0, 20.0), (0.0, 1.0, 2.0)):
        mine = changed(line, **{first: r, second: x, "len": length, "parall": units})
        theirs = Record()
        component = Component(dict(enumerate(mine.parameters, start=1)))
        given = (length, 1.0) if name == "LineImped" else (length,)
        reference.run(component, *given, theirs)
        expected = complex(theirs.x, theirs.y)
        assert _line_impedance(mine, first, second) == pytest.approx(expected, rel=1e-6), (r, x)
