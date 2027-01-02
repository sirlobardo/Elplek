"""The page "Relays" says what the program does: its tables, equations and examples."""

from __future__ import annotations

import os
import re
import warnings
from math import sqrt
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek import (  # noqa: E402
    read_sld,
    sld_relay_activations,
    solve_sld_dynamic_fault,
    solve_sld_iec_fault,
)
from elplek.gui import draw, settings  # noqa: E402
from elplek.gui.edit import change_parameter  # noqa: E402
from elplek.relay_curves import (  # noqa: E402
    _CURVES,
    ElectromechanicalCurve,
    PgqCurve,
    RecloserCurve,
    UserDefinedCurve,
    _tables,
)
from elplek.sld_distance_relays import sld_distance_characteristics  # noqa: E402
from elplek.sld_relays import (  # noqa: E402
    _INVERSE_TIMES,
    _constant_definite_time,
    _definite_settings,
    _module_curve,
    _relay_currents,
    _relay_groups,
)
from elplek.sld_symbols import SLD_SYMBOLS  # noqa: E402

ROOT = Path(__file__).parents[1]
FILES = ROOT / "python-port" / "reference-cases" / "sld"
PAGE = (ROOT / "docs" / "relays.md").read_text(encoding="utf-8")
# the tables without the marks of LaTeX
_PLAIN = PAGE.replace("$", "")
for _name, _sign in {r"\le": "≤", r"\alpha": "α", r"\beta": "β"}.items():
    _PLAIN = _PLAIN.replace(_name, _sign)
_PGQ = "PGQ Overcurrent relay"


def _rows(head: str) -> list[list[str]]:
    """The cells of the table with this first line."""
    lines = _PLAIN.split(f"\n{head}\n")[1].splitlines()[1:]
    end = next((i for i, line in enumerate(lines) if not line.startswith("|")), len(lines))
    return [[c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]] for line in lines[:end]]


def _named(text: str) -> str:
    """In a table the name with bars cannot be marked as code."""
    return text.replace("\\|Z line\\|", "`|Z line|`")


def _numbers(cells: list[str]) -> list[float]:
    return [float(cell.replace("−", "-")) for cell in cells]


def _new(kind: str):
    symbol = next(name for name, one in SLD_SYMBOLS.items() if one.kind == kind)
    return draw.add(draw.new_diagram(), symbol, 160, 160)


def _with(diagram, place: int, values: dict[str, float], column: int = 0):
    for name, number in values.items():
        row = next(row for row in settings.table(diagram, place).rows if row.name == name)
        diagram = change_parameter(diagram, place, row.keys[column], str(number))
    return diagram


def _curves_of_the_page() -> dict[tuple[int, int], object]:
    """The equations as the page has them, by group and curve, for M and B without C."""
    found = {}
    for group, curve, _, *cells in _rows("| Group | Curve | Name | a | b | c | p |"):
        a, b, c, p = _numbers(cells)
        found[int(group), int(curve)] = lambda m, k, a=a, b=b, c=c, p=p, g=group: (
            (14 * k - 5) / 9 if g == "3" else k) * (a / (m**p - c) + b)  # fmt: skip
        if group == "3":
            found[9, int(curve)] = lambda m, k, a=a, b=b, c=c, p=p: k * (a / (m**p - c) + b)
    for group, curve, _, *cells in _rows("| Group | Curve | Name | a | b | c | d | e |"):
        a, b, c, d, e = _numbers(cells)
        found[int(group), int(curve)] = lambda m, k, a=a, b=b, c=c, d=d, e=e: k * (
            a + b / (m - c) + d / (m - c) ** 2 + e / (m - c) ** 3)  # fmt: skip
    for group, curve, _, *cells in _rows(
        "| Group | Curve | Name | a, M ≤ 4 | b | p | a, M > 4 | b | p |"
    ):
        low, high = _numbers(cells)[:3], _numbers(cells)[3:]
        found[int(group), int(curve)] = lambda m, k, low=low, high=high: k * (
            (low if m <= 4 else high)[0] / (m ** (low if m <= 4 else high)[2] - 1)
            + (low if m <= 4 else high)[1])  # fmt: skip
    for group, curve, _, *cells in _rows("| Group | Curve | Name | a | b | p |"):
        a, b, p = _numbers(cells)
        found[int(group), int(curve)] = lambda m, k, a=a, b=b, p=p: (
            k * (a / (m**p - 1) + b) + 0.028)  # fmt: skip
    motor = r"\\frac\{([\d.]+)\}\{([\d.]+)\\,\(M - 1\)\^2 \+ ([\d.]+)\\,\(M - 1\)\}"
    a, b, c = map(float, re.search(motor, PAGE).groups())
    found[11, 1] = lambda m, k: k * a / (b * (m - 1) ** 2 + c * (m - 1))
    return found


def test_the_equations_are_those_of_the_program() -> None:
    curves = _curves_of_the_page()
    assert sorted(curves) == [(g, c) for g in sorted(_CURVES) for c in range(1, _CURVES[g] + 1)]
    for (group, curve), time in curves.items():
        for multiple in (1.5, 3.9, 4.0, 4.1, 7.5):
            for multiplier in (0.6, 2.0):
                expected = PgqCurve(2.0, 1, multiplier, 0, group, curve).time(2 * multiple)
                assert time(multiple, multiplier) == pytest.approx(expected, rel=1e-6)


def test_the_limits_of_the_multiplier() -> None:
    smallest = {1: 0.01, 4: 0.01, 5: 0.01, 7: 0.01, 9: 0.01, 10: 0.01, 6: 0.05, 2: 0.5}
    for group, least in smallest.items():
        times = [PgqCurve(1, 1, k, 0, group, 1).time(5) for k in (least / 2, least, least * 2)]
        assert times[0] == times[1] < times[2]
    below, least = (PgqCurve(1, 1, k, 0, 3, 1).time(5) for k in (0.4, 0.5))
    assert below == pytest.approx(least * 0.5 / (2 / 9))
    motor = [PgqCurve(1, 1, 1, c, 11, 1).time(m) for c, m in ((0, 8), (0, 20), (3, 8))]
    assert motor[0] == motor[1] == motor[2]


def test_the_simple_relays() -> None:
    table = {name: tuple(_numbers(cells)) for name, *cells in _rows("| Relay | α | β |")}
    assert table == _INVERSE_TIMES


def test_the_names_and_steps_of_the_tables() -> None:
    families = _tables()["electromechanical"]
    rows = _rows("| Curve group | Relays | Curve 1, 2, 3 ... | Multiplier B |")
    assert [row[2].split(", ") for row in rows] == [[c["name"] for c in f] for f in families]
    for row, family in zip(rows, families, strict=True):
        first, last, step = map(float, re.findall(r"[\d.]+", row[3]))
        assert all(len(c["times"]) == round((last - first) / step) + 1 for c in family)
    for group, family in enumerate(families, 1):
        for number, one in enumerate(family, 1):
            begins = 1.1 if one["name"] == "SFC153" else 2 if group == 4 else 1.5
            assert one["first_current"] == pytest.approx(begins)
            curve = ElectromechanicalCurve(1, 1, 1, 0, group, number)
            assert curve.pickup >= one["first_current"]
    names = {}
    for numbers, text in _rows("| Curve | Name |"):
        first, last = (numbers.split(" to ") * 2)[:2]
        start = int(text[3:6])
        for i in range(int(last) - int(first) + 1):
            names[int(first) + i] = f"TCC{start + i:03d}"
        assert text.endswith(names[int(last)])
    recloser = _tables()["recloser"]
    assert [names[i] for i in sorted(names)] == list(recloser["curves"])
    assert (recloser["currents"][0], recloser["currents"][-1]) == (1, 200)


@pytest.mark.parametrize("kind", settings.COMBINED)
def test_every_setting_of_a_combined_relay_is_there(kind) -> None:
    text = _named(PAGE.split("### The settings")[1].split("### Which time")[0])
    units = {}
    for line in text.splitlines():
        if found := re.match(r"\| (`.+?`(?: to `.+?`)?) \| ([^|]*) \|", line):
            units[found[1].split("`")[1]] = found[2].strip()
    for row in settings.table(_new(kind), 0).rows:
        name = re.sub(r"(Pickup|Delay) \d", r"\1 1", row.name)
        if name == "Points":
            assert "`Points`" in text
        else:
            assert units[name].replace("as the relays are set in", "") == row.unit, name


@pytest.mark.parametrize("kind", settings.DISTANCE)
def test_every_setting_of_a_distance_relay_is_there(kind) -> None:
    text = _named(PAGE.split("## Distance relays")[1])
    rows = settings.table(_new(kind), 0).rows
    first_zone = next(i for i, row in enumerate(rows) if row.name == "Forward load zone")
    for row in rows[:first_zone]:
        name = re.sub(r"[234](N?)$", r"1\1", row.name)  # the page has the first and the last
        assert f"`{name}`" in text, row.name


def test_what_a_current_transformer_gives() -> None:
    kind = "Current Transformer"
    diagram = _with(_new(kind), 0, {"Primary": 400, "Secondary": 5})
    three_phase = np.array([[450, 0, 0]], complex)
    table = _rows("| Relays set in | A setting of 450 A primary at 400/5 A is typed as |")
    for mode, (_, setting) in enumerate(table):
        for connection, factor in ((0, 1), (1, sqrt(3)), (2, sqrt(3))):
            values = {"Connection": connection, "Relays set in": mode}
            transformer = _with(diagram, 0, values).components[0]
            given = _relay_currents(transformer, three_phase, True)["P"][0]
            expected = float(setting) * (factor if mode else 1)
            assert given == pytest.approx(expected, rel=1e-5)
    assert "9.74 in place of 5.625" in PAGE and 5.625 * sqrt(3) == pytest.approx(9.74, abs=0.005)
    earth = np.array([[100, 100, 100]], complex)  # I1, I2 and I0
    primary = _relay_currents(diagram.components[0], earth, True)
    assert (primary["G"][0], primary["Q"][0]) == pytest.approx((300, 300))
    assert _relay_currents(diagram.components[0], earth, None)["Q"][0] == pytest.approx(100)


def test_the_example_of_a_pgq_relay() -> None:
    text = PAGE.split("### Filling in a PGQ relay")[1].split("### ")[0]
    values = {}
    for line in text.splitlines():
        if found := re.match(r"\| (.+?) \| ([\d., ]+) \|", line):
            values |= zip(found[1].split(", "), map(float, found[2].split(", ")), strict=True)
    assert len(values) == 7
    relay = _with(_new(_PGQ), 0, {k: f"{v:g}" for k, v in values.items()}).components[0]
    curve, definite = _module_curve(relay, 0, (), ()), _definite_settings(relay, 0)[1]
    assert curve.pickup * 80 == 360
    assert _constant_definite_time(3600 / 80, definite)[0] is None
    assert curve.time(3600 / 80) == pytest.approx(0.594, abs=0.0005)
    assert _constant_definite_time(9000 / 80, definite)[0] == 0.05


def test_the_factor() -> None:
    assert PgqCurve(10, 0.5, 1, 0, 1, 1).pickup == 10
    assert PgqCurve(10, 3, 1, 0, 1, 1).least == 30
    above = PgqCurve(10, 4, 1, 0, 1, 1)
    assert (above.least, above.pickup, above.time(11)) == (10, 40, 4)
    assert RecloserCurve(10, 4, 100, 0, 1).time(11) == 4
    assert ElectromechanicalCurve(10, 1, 1, 0, 1, 1).pickup == 15
    assert ElectromechanicalCurve(10, 5, 1, 0, 1, 1).pickup == 50
    own = UserDefinedCurve(10, 2, 1, 0, ((1.5, 20.0), (3.0, 4.0), (10.0, 0.5)), 3)
    assert (own.pickup, own.least) == (15, 30)


def test_a_factor_above_3_in_both_kinds_of_faults() -> None:
    """An inverse time at twice the set current, with a factor of 4 or 1."""
    diagram = read_sld(FILES / "coordination_lists.sld")
    transformer, (relay,) = next(
        (place, relays) for place, relays in _relay_groups(diagram) if relays[0].kind == _PGQ
    )
    place = next(i for i, c in enumerate(diagram.components) if c is relay)

    solvers = {"dynamic": solve_sld_dynamic_fault, "iec": solve_sld_iec_fault}

    def acts(method: str, factor: float) -> float | None:
        solve = solvers[method]

        def run(values):
            changed = _with(diagram, place, {"Pickup 1": 0, "Multiplier B": 0.05, **values})
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                return solve(changed, "three_phase")

        fault = run({})
        currents = fault._measured(transformer)
        current = abs(currents[0][0] if method == "dynamic" else currents[0])
        fault = run({"Set current": f"{current / 2:.6g}", "Factor": factor})
        return next(
            one.time_s for one in sld_relay_activations(fault)
            if one.quantity == "P" and place in one.relay_places
        )  # fmt: skip

    assert acts("dynamic", 1) and acts("iec", 1)
    assert acts("dynamic", 4) is None
    assert acts("iec", 4) == pytest.approx(acts("iec", 1))


def test_the_example_of_the_distance_relays() -> None:
    line, zero = 20 * complex(0.1, 0.4), 20 * complex(0.3, 1.2)
    k0 = (zero - line) / (3 * line)
    assert (abs(k0), k0.imag) == pytest.approx((0.667, 0), abs=0.001)
    assert abs(line) == pytest.approx(8.25, abs=0.005)
    cells = _rows("| Mho | Value | Polygonal | Value |")
    for kind, column in zip(settings.DISTANCE, (0, 2), strict=True):
        values = {}
        for row in cells:
            if not row[column]:
                continue
            names = row[column].replace("\\|", "|").split(", ")
            numbers = row[column + 1].split(", ")
            numbers *= len(names) if len(numbers) == 1 else 1
            values |= zip(names, numbers, strict=True)
        diagram = _with(_new(kind), 0, values)
        for function in ("phase", "ground"):
            relay, = sld_distance_characteristics(diagram, function)  # fmt: skip
            zones = [relay.zone_at(z * line) for z in (0.5, 0.9, 1.1, 1.3)]
            assert [zone and zone.number for zone in zones] == [1, 2, 2, None]
            assert [zone.time_s for zone in zones[:2]] == [0.05, 0.4]
            assert relay.zone_at(-0.2 * line) is None
            resistive = relay.zone_at(0.5 * line + 4)
            assert resistive.number == (2 if column == 0 else 1)


def test_the_angles_of_a_polygon() -> None:
    kind = "Polygonal distance relay"
    base = {"α": 90, "R1": 5, "X1": 6, "t1": 1}

    def corners(**changes):
        diagram = _with(_new(kind), 0, base | changes)
        relay, = sld_distance_characteristics(diagram, "phase")  # fmt: skip
        return relay.zones[0].corners

    right, left, *_ = corners(**{"δ": 90})
    assert (right, left) == pytest.approx((5 + 6j, -5 + 6j), abs=1e-3)
    right, left, *_ = corners(**{"δ": 90, "γ": 10, "φ line": 80})
    assert right.imag > 6 > left.imag
    for angle in (0, 90):  # α is 90 here
        right, left, *_ = corners(**{"δ": 90, "γ": 10, "φ line": angle})
        assert right.imag == left.imag == 6
    assert corners(**{"δ": 90, "β": 15})[4].imag < -1
    assert corners(**{"δ": 90, "R-/R+": 0.5})[1].real == pytest.approx(-2.5, abs=1e-3)
    assert min(one.real for one in corners()) > -1e-3  # nothing on the left with a δ of 0


@pytest.mark.parametrize("page", sorted((ROOT / "docs").glob("*.md")), ids=lambda page: page.name)
def test_the_equations_stand_apart(page) -> None:
    """Without empty lines around it, an equation or the list after it is shown as plain text."""
    lines = ["", *page.read_text(encoding="utf-8").splitlines(), ""]
    marks = [i for i, line in enumerate(lines) if line.strip() == "$$"]
    assert len(marks) % 2 == 0
    for first, last in zip(marks[::2], marks[1::2], strict=True):
        assert lines[first - 1] == lines[last + 1] == ""
        assert "" not in lines[first:last]
    for before, line in zip(lines, lines[1:]):
        assert not (before.startswith("    ") and line.startswith("- ")), line


def test_every_sign_of_the_equations_can_be_written_without_katex() -> None:
    script = (ROOT / "docs" / "javascripts" / "equations.js").read_text(encoding="utf-8")
    signs = script.split("const SIGNS = {")[1].split("};")[0]
    known = {"frac", "dfrac", "sqrt", "text", *re.findall(r"(\w+): \"", signs)}
    used = set()
    for page in (ROOT / "docs").glob("*.md"):
        text = re.sub(r"```.*?```|`[^`\n]*`", "", page.read_text(encoding="utf-8"), flags=re.S)
        for equation in re.findall(r"\$\$.*?\$\$|\$[^$\n]+\$", text, flags=re.S):
            used.update(re.findall(r"\\([A-Za-z]+)", equation))
    assert used and used <= known
