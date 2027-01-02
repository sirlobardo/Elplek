"""The curves of equipment, fuses, equations and zones, against Elplek's own source.

Elplek draws these curves and shows none of their numbers, so a reading of its screen would be
good to a pixel only. Here the numbers and the steps come from its source in
``elpleksource.zip`` instead, and the comparison has all digits:

* The points of the transformers' curves are read from ``parametr.pas``, and those of the 128
  fuses, in the order of their lists, from ``userdef.pas`` and ``Fusedata.pas``.
* ``drawn_*`` below repeat ``TrafoDamageCurve``, ``DrawTrafoStdCurve``, ``DrawTrafoUserCurve``,
  ``CableDamageCurve`` and ``MotorStartCurve`` (``relcurr.pas``) line by line, with the names
  they have there and without the port's code. They stop at the values that go to
  ``unlimXfromI`` and ``unlimYfromT``, which make pixels of them.
* ``csv_points`` repeats ``ReadCurveData`` (``morefuses.pas``).
* ``calculated_current`` repeats ``CalculateCurrent`` (``PQEquation.pas``) without an initial
  guess, which Elplek gives only while it draws a curve.
* ``drawn_load_zones`` and ``drawn_out_of_step`` repeat ``DrawLoadZones`` and
  ``DrawOutOfStepChar`` (``distance.pas``) up to the impedances. The rows of the relays'
  parameters are read from ``distance.pas`` and ``polygon.pas``.

This compares with the source, not with the running program.
"""

from __future__ import annotations

import random
import re
import zipfile
from dataclasses import replace
from functools import lru_cache
from math import exp, log, pi, sqrt, tan
from pathlib import Path

import pytest

from elplek.fuse_curves import fuse_curves, read_curve_table
from elplek.relay_equations import ERROR, EquationCurve, RelayEquation
from elplek.sld import SldComponent, SldDiagram, read_sld
from elplek.sld_distance_relays import sld_distance_characteristics
from elplek.sld_equipment_curves import sld_equipment_curves
from elplek.sld_symbols import SLD_PARAMETERS
from elplek.sld_voltage_levels import sld_voltage_levels

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "elpleksource.zip"
DIAGRAM = ROOT / "python-port" / "reference-cases" / "sld" / "distance_open_breakers.sld"
TRANSFORMERS = (
    "Transformator", "Transformator Y D", "Transformator D Y", "Transformator D D",
)  # fmt: skip
pytestmark = pytest.mark.skipif(not SOURCE.exists(), reason="only in the repository")


@lru_cache
def source(name: str) -> str:
    """A unit of Elplek without its comments."""
    with zipfile.ZipFile(SOURCE) as archive:
        member = next(n for n in archive.namelist() if n.lower().endswith(name.lower()))
        text = archive.read(member).decode("latin-1")
    return re.sub(r"\{.*?\}|\(\*.*?\*\)|//[^\n]*", "", text, flags=re.DOTALL)


def table(unit: str, name: str) -> list[float]:
    """An array of numbers, or of numbers as texts.

    One array of texts has decimal commas, and two end with an empty text.
    """
    found = re.search(rf"\b{name}\s*:\s*array\s*\[[^]]*\]\s*of\s*\w+\s*=\s*\((.*?)\)",
                      source(unit), re.DOTALL | re.IGNORECASE)  # fmt: skip
    assert found, name
    if "'" not in found.group(1):
        return [float(word) for word in found.group(1).split(",")]
    texts = re.findall(r"'([^']*)'", found.group(1))
    return [float(text.replace(",", ".")) for text in texts if text]


# --- the drawing procedures -----------------------------------------------------------------


def drawn_transformer(trafo: SldComponent, jcurve: int, VoltLev_e: float):
    """The points of the curve and those of the part for frequent faults."""
    V1, VA = trafo["V1"], trafo["VAn"]
    FLA = VA / (sqrt(3) * V1)
    volt = V1
    cm = trafo[f"curr_factor_{jcurve}"]
    cm = 1 if cm <= 0 else cm
    tm = trafo[f"time_factor_{jcurve}"]
    tm = 1 if tm <= 0 else tm
    if trafo[f"std_user_{jcurve}"] != 0:  # DrawTrafoUserCurve
        points, words = [], trafo.sections[jcurve - 1].split()
        for curr, temps in zip(words[::2], words[1::2]):
            curr, temps = cm * float(curr), tm * float(temps)
            if curr <= 0 or temps <= 0:
                break
            points.append((FLA * curr * volt / VoltLev_e, temps))
        return points, []
    OorA = trafo[f"oil_air_{jcurve}"]
    if OorA == 0:
        Curr, Temps = table("parametr.pas", "COil"), table("parametr.pas", "TOil")
        if VA <= 75e3:
            np, cat = 8, 1
        elif VA <= 300e3:
            np, cat = 7, 1
        elif VA <= 500e3:
            np, cat = 6, 1
        elif VA <= 5000e3:
            np, cat = 6, 2
        elif VA <= 30e6:
            np, cat = 6, 3
        else:
            np, cat = 6, 4
    else:
        Curr, Temps = table("parametr.pas", "CAir"), table("parametr.pas", "Tair")
        np = 3
        cat = 1 if VA <= 500e3 else 2 if VA <= 5e6 else 3
    # DrawTrafoStdCurve
    baseZ = volt / (sqrt(3) * FLA)
    Zz = sqrt(trafo["X"] * trafo["X"] + trafo["R"] * trafo["R"]) / baseZ
    points = [(FLA * Curr[ii] * cm * volt / VoltLev_e, Temps[ii] * tm) for ii in range(np)]
    cmx = points[-1][0]
    frequent = []
    if cat > 1 and Zz > 0:
        if cat == 2:
            c1, t1 = FLA * 0.7 / Zz * volt / VoltLev_e, 2551 * Zz * Zz
            c2, t2 = FLA * 0.7 / Zz * volt / VoltLev_e, 4.08
            c3, t3 = FLA / Zz * volt / VoltLev_e, 2.0
        elif OorA == 0:
            c1, t1 = FLA * 0.5 / Zz * volt / VoltLev_e, 5000 * Zz * Zz
            c2, t2 = FLA * 0.5 / Zz * volt / VoltLev_e, 8
            c3, t3 = FLA / Zz * volt / VoltLev_e, 2
        else:
            c1, t1, c2, t2, c3, t3 = 1, 1, 2, 2, 1e9, 3
        if c3 * cm < cmx:
            frequent = [(c1 * cm, t1 * tm), (c2 * cm, t2 * tm), (c3 * cm, t3 * tm)]
    return points, frequent


def drawn_line(line: SldComponent, volt: float, VoltLev_e: float):
    """The ends of the curve before the graph cuts it."""
    curr, temps, dtmin, dtmax = (line[n] for n in ("curr", "time", "min_time", "max_time"))
    if not (curr > 0 and temps > 0 and dtmin > 0 and dtmax > 0 and dtmax > dtmin):
        return []
    apu = curr * volt / VoltLev_e
    ktI2 = temps * apu * apu
    return [(sqrt(ktI2 / dtmax), dtmax), (sqrt(ktI2 / dtmin), dtmin)]


def drawn_motor(motor: SldComponent, VoltLev_e: float):
    """The four corners, which Elplek draws from the bottom."""
    eff, IsIn, Pnom, pf, Tstrt, Vnom = (
        motor[name] for name in ("eff", "IsIn", "Pn", "pf", "Tstrt", "Vn")
    )
    Inom = Pnom / (Vnom * eff * pf * sqrt(3))
    Istrt = Inom * IsIn
    corners = [(Istrt, 0.01), (Istrt, Tstrt), (Inom, Tstrt), (Inom, 100)]
    return [(curr * Vnom / VoltLev_e, temps) for curr, temps in corners]


# --- the port beside them -------------------------------------------------------------------


@pytest.fixture(scope="module")
def diagram() -> SldDiagram:
    return read_sld(DIAGRAM)


def _curves(diagram, kind, sections=(), **values):
    """T3 of the diagram as another component, and its curves in the port."""
    names, defaults = SLD_PARAMETERS[kind]
    parameters = tuple((dict(zip(names, defaults)) | values).values())
    components = [
        replace(c, kind=kind, parameters=parameters, sections=sections) if c.label == "T3"
        else replace(c, in_use=c.kind not in TRANSFORMERS)
        for c in diagram.components
    ]  # fmt: skip
    changed = replace(diagram, components=tuple(components))
    component = next(c for c in components if c.label == "T3")
    return component, [c for c in sld_equipment_curves(changed) if c.component == "T3"]


def _same(mine, theirs) -> bool:
    assert len(mine) == len(theirs)
    flat = [[value for point in part for value in point] for part in (mine, theirs)]
    return flat[0] == pytest.approx(flat[1], rel=1e-12)


# both sides of every limit of the power
POWERS = (45e3, 75e3, 76e3, 300e3, 301e3, 500e3, 501e3, 5e6, 5.01e6, 30e6, 31e6, 100e6)


@pytest.mark.parametrize("kind", TRANSFORMERS)
def test_transformers(diagram, kind) -> None:
    chance = random.Random(1)
    with_frequent = without = 0
    for power in POWERS:
        for impedance in (0.0, 0.02, 0.039, 0.041, 0.06, 0.12, 0.3):
            v1 = chance.choice((110e3, 115e3, 104.5e3))  # also off the level of the network
            base = v1 * v1 / power
            share = chance.uniform(0.1, 0.99)
            values = dict(V1=v1, V2=20e3, VAn=power, X=impedance * base * share,
                          R=impedance * base * sqrt(1 - share**2))  # fmt: skip
            for n in (1, 2, 3):
                values |= {
                    f"in_use_{n}": 1.0, f"oil_air_{n}": float(n == 2), f"std_user_{n}": 0.0,
                    f"curr_factor_{n}": chance.choice((1.0, 0.58, 1.3, 0.0, -1.0)),
                    f"time_factor_{n}": chance.choice((1.0, 0.5, 2.0, 0.0)),
                }  # fmt: skip
            sections = ()
            if kind == "Transformator":  # the only one with the user's points in the file
                values["std_user_3"] = 1.0
                sections = ("0", "0", "2 90 5 20 30 0.5 0 0 9 9")
            component, curves = _curves(diagram, kind, sections, **values)
            assert [curve.number for curve in curves] == [1, 2, 3]
            level = chance.choice((110e3, 20e3, 400.0))
            for curve in curves:
                points, frequent = drawn_transformer(component, curve.number, level)
                assert _same(curve.referred_to(level).points, points)
                assert _same(curve.referred_to(level).frequent, frequent)
                with_frequent += bool(frequent)
                without += not frequent
    assert with_frequent > 30 and without > 50


def test_lines(diagram) -> None:
    chance = random.Random(2)
    for _ in range(100):
        first = 10 ** chance.uniform(-3, 0)
        values = dict(curr=10 ** chance.uniform(2, 5), time=10 ** chance.uniform(-1, 1),
                      min_time=first, max_time=first * chance.uniform(1.1, 1e3))  # fmt: skip
        component, (curve,) = _curves(diagram, "Transmission line/km", **values)
        level = chance.choice((110e3, 20e3, 400.0))
        assert _same(curve.referred_to(level).points, drawn_line(component, curve.voltage, level))


def test_motors(diagram) -> None:
    chance = random.Random(3)
    for _ in range(100):
        values = dict(Vn=chance.choice((110e3, 105e3)), Pn=10 ** chance.uniform(3, 8),
                      pf=chance.uniform(0.5, 0.99), eff=chance.uniform(0.6, 1),
                      IsIn=chance.uniform(1.1, 9), Tstrt=chance.uniform(0.02, 90))  # fmt: skip
        component, (curve,) = _curves(diagram, "Asynchronous Motor or Generator", **values)
        level = chance.choice((110e3, 20e3, 400.0))
        assert _same(curve.referred_to(level).points, drawn_motor(component, level)[::-1])


# --- fuses ----------------------------------------------------------------------------------


def _list_of_arrays(unit: str, name: str) -> list[str]:
    found = re.search(rf"\b{name}\s*:\s*array\s*\[[^]]*\]\s*of\s*pString\s*=\s*\((.*?)\)",
                      source(unit), re.DOTALL | re.IGNORECASE)  # fmt: skip
    return re.findall(r"@(\w+)", found.group(1))


@pytest.mark.parametrize(
    ("group", "unit", "currents", "times", "captions", "count"),
    [
        (1, "userdef.pas", "pCurr", "pTime", "fcapt", 18),
        (2, "Fusedata.pas", "pCurr", "pTime", "SFcapt", 44),
        (3, "Fusedata.pas", "pKcour", "pKtemps", "Kcapt", 30),
        (4, "Fusedata.pas", "pScour", "pStemps", "Scapt", 36),
    ],
)
def test_fuses(group, unit, currents, times, captions, count) -> None:
    arrays = list(zip(_list_of_arrays(unit, currents), _list_of_arrays(unit, times), strict=True))
    curves = [curve for curve in fuse_curves() if curve.number // 1000 == group]
    assert len(arrays) == len(curves) == count
    text = re.search(rf"\b{captions}\s*:.*?=\s*\((.*?)\)", source("userdef.pas"), re.DOTALL)
    names = re.findall(r"'([^']*)'", text.group(1))
    for place, ((current, time), curve) in enumerate(zip(arrays, curves)):
        assert curve.number == 1000 * group + place + 1
        found = re.fullmatch(r"\s*([\d,]+)(?:A(min|max))?", names[place])
        assert float(found.group(1).replace(",", ".")) == curve.rating
        assert found.group(2) == curve.limit
        theirs = table(unit, current), table(unit, time)
        assert len(theirs[0]) == len(theirs[1])
        assert [i for i, _ in curve.points] == sorted(theirs[0])
        assert [t for _, t in curve.points] == sorted(theirs[1], reverse=True)


def csv_points(lines: list[str], iCurve: int, CurrTimeNo: int, isc: int, spr: str):
    """``ReadCurveData``: CurrTimeNo lines come before the data."""
    found = []
    for line in lines[CurrTimeNo:]:
        if len(line) <= 2:
            continue
        curr = temps = ""
        nsc = nc = nt = 0
        for char in line:
            if char == spr:
                nsc += 1
                if nsc >= 2 * iCurve + isc:
                    break
            elif nsc == 2 * (iCurve - 1) + isc:
                nc += char != " "
                if nc <= 6:
                    curr += char
            elif nsc == 2 * (iCurve - 1) + 1 + isc:
                nt += char != " "
                if nt <= 6 or (nt <= 7 and temps[0] == "0"):
                    temps += char
        if curr in ("", " ") or temps in ("", " "):
            break
        found.append((float(curr.replace(",", ".")), float(temps.replace(",", "."))))
    return found


@pytest.mark.parametrize(("spr", "mark"), [(";", ","), (",", ".")])
@pytest.mark.parametrize("isc", [0, 1])
def test_a_csv_file(spr, mark, isc) -> None:
    """The same points, but for the digits after the sixth character, which Elplek cuts."""
    lead = spr * isc
    rows = [["80.5", "0.1", "90", "0.02134"], ["10", "5", "1234.56", "0.01"], ["8", "300"]]
    lines = [lead + "Fuses", lead + spr.join(["A5", "", "A7", ""]),
             lead + spr.join(["Current", "Time"] * 2)]  # fmt: skip
    lines += [lead + spr.join(row).replace(".", mark if spr == ";" else ".") for row in rows]
    curves = read_curve_table("\n".join(lines))
    assert [name for name, _ in curves] == ["A5", "A7"]
    for number, (_, points) in enumerate(curves, 1):
        theirs = sorted(csv_points(lines, number, 3, isc, spr))
        assert [t for _, t in points] == [t for _, t in theirs]
        assert [i for i, _ in points] == pytest.approx([i for i, _ in theirs], rel=1e-4)
    assert curves[1][1][-1][0] == 1234.56 and theirs[-1][0] == 1234.5


# --- the current for a time of a user defined equation --------------------------------------


def calculated_current(calculate, Iss: float, ktm: float, temps: float) -> float:
    """``CalculateCurrent`` with igcur = false; ``calculate`` gives the time at I/Is."""
    cmax, minc, niter0 = 2.5e5, 1.001, 25
    if not (Iss > 0 and ktm > 0 and temps > 0):
        return 1
    xm, xp, fm, fp = -1.0, -1.0, 1.0, -1.0
    for ibrc in (1, 2):
        xx = minc if ibrc == 1 else cmax / Iss
        fx = temps - calculate(xx)
        if fx >= 0:
            xp, fp = xx, fx
        else:
            xm, fm = xx, fx
    if fm <= 0 and fp >= 0:
        for _ in range(niter0):
            xx = 0.5 * (xp + xm)
            fx = temps - calculate(xx)
            if fx > 0:
                fp, xp = fx, xx
            else:
                fm, xm = fx, xx
        return Iss * 0.5 * (xm + xp)
    return Iss if xm < 0 else cmax


@pytest.mark.parametrize(
    ("text", "formula"),
    [
        ("Td*0.14/(M^0.02-1)+B", lambda m, td, b: td * 0.14 / (m**0.02 - 1) + b),
        ("Td*80/(M^2-1)+B", lambda m, td, b: td * 80 / (m**2 - 1) + b),
        ("Td*(M-1)+B", lambda m, td, b: td * (m - 1) + b),  # the time rises
        # Elplek's parser takes exponents up to 11356 only
        ("Td*exp(-M)+B", lambda m, td, b: ERROR if m > 11356 else td * exp(-m) + b),
        ("Td*2+B", lambda m, td, b: td * 2 + b),  # one time for every current
        ("Td*ln(5-M)", lambda m, td, b: ERROR if m >= 5 else None),  # no value from 5 on
    ],
)
def test_the_current_for_a_time(text, formula) -> None:
    chance = random.Random(4)
    equation = RelayEquation(
        "", text, (("M", 1.0), ("Td", 1.0), ("B", 0.0)), current=0, multiplier=1, adder=2
    )
    inside = 0
    for _ in range(200):
        start, multiplier = 10 ** chance.uniform(0, 4), chance.uniform(-0.1, 2)
        adder, time = chance.uniform(0, 0.5), 10 ** chance.uniform(-2, 3)
        curve = EquationCurve(start, 1.0, multiplier, adder, equation)

        def calculate(ratio):
            value = formula(ratio, multiplier, adder)
            if value is None:
                value = multiplier * log(5 - ratio)
            return value

        theirs = calculated_current(calculate, start, multiplier, time)
        assert curve.current(time) == pytest.approx(theirs, rel=1e-9)
        inside += theirs not in (1, start, 2.5e5)
    if "2+B" not in text:
        assert inside > 5


# --- load zones and out-of-step zones of distance relays ------------------------------------


MHO, POLYGON = "Mho distance relay", "Polygonal distance relay"


def drawn_load_zones(par, Volt: float):
    """The radius and the two angles, in degrees, of the forward and the reverse zone."""
    fMVA, aL1, apu = par("fwMVARow"), par("fwPosAngleRow"), par("fwNegAngleRow")
    aL2 = apu if apu < 0 else apu - 360 if apu > 180 else apu
    rMVA, aL3, apu = par("rvMVARow"), par("rvPosAngleRow"), par("rvNegAngleRow")
    aL4 = 360 + apu if apu < 0 else apu
    OKfor = -90 <= aL1 <= 90 and -90 <= aL2 <= 90 and fMVA > 0
    OKrev = 90 <= aL3 <= 270 and 90 <= aL4 <= 270 and rMVA > 0
    found = []
    if OKfor:
        found.append((Volt * Volt / (fMVA * 1e6), min(aL1, aL2), max(aL1, aL2)))
    if OKrev:
        found.append((Volt * Volt / (rMVA * 1e6), min(aL3, aL4), max(aL3, aL4)))
    return found


def drawn_out_of_step(par):
    """The four corners of zone 6 and of zone 5."""
    found = []
    for zone in ("z6", "z5"):
        Xtop, Xbot = par(f"{zone}TopRow"), par(f"{zone}BotRow")
        Rright, Rleft = par(f"{zone}RightRow"), par(f"{zone}LeftRow")
        angle = pi * par("FilineRow") / 180
        zero = 0 in (Xtop, Xbot, Rleft, Rright)
        nodraw = False
        if any(abs(angle - middle) <= 0.001 for middle in (pi / 2, -pi / 2, 3 * pi / 2)):
            corners = [(Rright, Xtop), (Rleft, Xtop), (Rleft, Xbot), (Rright, Xbot)]
        elif abs(angle) <= 0.1 or abs(angle - pi) <= 0.1:
            corners, nodraw = [], True
        else:
            cot = 1 / tan(angle)
            det = 1 / (1 + cot * cot)
            corners = [
                (det * (Rright + cot * Xtop), det * (-cot * Rright + Xtop)),
                (det * (Rleft + cot * Xtop), det * (-cot * Rleft + Xtop)),
                (det * (Rleft + cot * Xbot), det * (-cot * Rleft + Xbot)),
                (det * (Rright + cot * Xbot), det * (-cot * Rright + Xbot)),
            ]
        if not nodraw and not zero:
            found.append(corners)
    return found


@pytest.mark.parametrize(("kind", "unit"), [(MHO, "distance.pas"), (POLYGON, "polygon.pas")])
def test_the_zones_that_are_only_drawn(diagram, kind, unit) -> None:
    rows = {
        name.lower(): int(value)
        for name, value in re.findall(r"^\s*(\w+Row)\s*=\s*(\d+)", source(unit), re.M | re.I)
    }
    place = next(i for i, c in enumerate(diagram.components) if c.kind == kind)
    voltage = sld_voltage_levels(diagram)[place]
    chance = random.Random(5)
    loads = steps = 0
    for _ in range(300):
        parameters = list(diagram.components[place].parameters)

        def put(name, value):
            parameters[rows[name.lower()]] = value  # GetPar(row+1) counts from 1

        for side, low, high in (("fw", -100, 100), ("rv", 80, 280)):
            put(side + "MVARow", chance.choice((0.0, -1.0, 10 ** chance.uniform(-1, 3))))
            put(side + "PosAngleRow", chance.uniform(low, high))
            angle = chance.uniform(low, high)
            put(side + "NegAngleRow", angle + chance.choice((0, 360 if side == "fw" else -360)))
        for zone in ("z6", "z5"):
            for name in ("Top", "Bot", "Right", "Left"):
                put(f"{zone}{name}Row", chance.choice((0.0, *(chance.uniform(-9, 9),) * 20)))
        put("FilineRow", chance.choice((90.0, -90.0, 270.0, 3.0, 178.0, chance.uniform(-170, 300))))
        relay = replace(diagram.components[place], parameters=tuple(parameters), sections=())
        components = (*diagram.components[:place], relay, *diagram.components[place + 1 :])
        mine = next(
            c for c in sld_distance_characteristics(replace(diagram, components=components))
            if c.place == place
        )  # fmt: skip

        def par(name):
            return parameters[rows[name.lower()]]

        theirs = drawn_load_zones(par, voltage)
        assert len(mine.load_zones) == len(theirs)
        for zone, values in zip(mine.load_zones, theirs):
            assert (zone.radius, *zone.angles) == pytest.approx(values, rel=1e-12)
        corners = drawn_out_of_step(par)
        assert len(mine.out_of_step_zones) == len(corners)
        for zone, values in zip(mine.out_of_step_zones, corners):
            assert zone.corners == pytest.approx([complex(*c) for c in values], rel=1e-9)
        loads += len(theirs)
        steps += len(corners)
    assert loads > 50 and steps > 100
