"""The impedances by short-circuit data, in polar form and by pairs of windings."""

from __future__ import annotations

import os
from dataclasses import replace
from math import atan2, degrees, hypot, sqrt
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek import impedance_forms as forms  # noqa: E402
from elplek.gui import bases, draw, language  # noqa: E402
from elplek.gui.bases import PER_UNIT, PERCENT, PHYSICAL  # noqa: E402
from elplek.gui.edit import save_diagram  # noqa: E402
from elplek.gui.several import change_parameters  # noqa: E402
from elplek.gui.study import Study, run_study  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import SldDiagram, read_sld  # noqa: E402
from elplek.sld_symbols import SLD_PARAMETERS, SLD_SYMBOLS  # noqa: E402

FILES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
FAULT, RATIOS, POLAR = forms.FAULT, forms.RATIOS, forms.POLAR


def _one(kind: str, **values: float) -> SldDiagram:
    symbol = next(name for name, shape in SLD_SYMBOLS.items() if shape.kind == kind)
    diagram = draw.add(draw.new_diagram(), symbol, 160, 160)
    for name, value in values.items():
        diagram = change_parameters(diagram, (0,), name, repr(value))
    return diagram


def _type(diagram, form, units=PHYSICAL, **values) -> SldDiagram:
    for name, value in values.items():
        diagram = bases.change_in(diagram, (0,), _key(name), str(value), units, None, form)
    return diagram


def _key(name: str) -> str:
    return "typed " + name.replace("_to_", "/").replace("phi", "φ")


def _shown(diagram, name, form, units=PHYSICAL) -> float:
    return float(bases.value_in(diagram, (0,), _key(name), units, None, form))


# -- the feeder


def test_the_data_of_a_utility() -> None:
    """13.8 kV, 500 MVA and X/R 10 for three phases, 400 MVA and X0/R0 5 for one."""
    given = {"Vpp": 13800, "S3ph": 500e6, "X1_to_R1": 10, "S1ph": 400e6, "X0_to_R0": 5}
    feeder = _type(_one("Feeder"), FAULT, **given)
    for name, value in given.items():
        assert _shown(feeder, name, FAULT) == pytest.approx(value, rel=1e-4)
    found = feeder.components[0]
    assert hypot(found["R1"], found["X1"]) == pytest.approx(13800**2 / 500e6, rel=1e-5)
    assert (found["R2"], found["X2"]) == (found["R1"], found["X1"])
    total = complex(2 * found["R1"] + found["R0"], 2 * found["X1"] + found["X0"])
    assert abs(total) == pytest.approx(3 * 13800**2 / 400e6, rel=1e-5)
    assert _shown(feeder, "I3ph", FAULT) == pytest.approx(500e6 / sqrt(3) / 13800, rel=1e-4)
    assert _shown(feeder, "φ3ph", FAULT) == pytest.approx(-degrees(atan2(10, 1)), rel=1e-4)


@pytest.mark.parametrize(("fault", "name"), [("3ph", "I3ph"), ("le", "I1ph")])
def test_the_currents_are_those_of_the_calculation(fault, name) -> None:
    diagram = read_sld(FILES / "belyaeva_example6.sld")
    place = next(i for i, c in enumerate(diagram.components) if c.kind == "Feeder")
    symbol = next(n for n, s in SLD_SYMBOLS.items() if "hort" in s.kind)
    x, y = diagram.components[place].points[0]
    alone = replace(draw.new_diagram(), components=(diagram.components[place],),
                    frequency=diagram.frequency)  # fmt: skip
    alone = draw.add(alone, symbol, x, y)
    typed = bases.change_in(alone, (0,), _key("Rg"), "0.7", PHYSICAL, None, RATIOS)
    dx, dy = (a - b for a, b in zip((x, y), typed.components[1].points[0]))
    moved = replace(typed.components[1], left=typed.components[1].left + dx,
                    top=typed.components[1].top + dy)  # fmt: skip
    typed = replace(typed, components=(typed.components[0], moved))
    result = run_study(typed, Study("dynamic", fault))
    shown = result.phasors.at(None)
    calculated = max(abs(z) for one in shown if one.unit == "A" for z in one.phases)
    assert calculated == pytest.approx(_shown(typed, name, FAULT), rel=2e-3)


@pytest.fixture
def feeder() -> SldDiagram:
    return _one("Feeder", Vpp=20e3, R1=0.1, X1=1.0, R2=0.1, X2=1.0, R0=0.3, X0=2.0)


def test_the_one_phase_current_stays(feeder) -> None:
    before = _shown(feeder, "I1ph", FAULT)
    for name, value in {"S3ph": 450e6, "X1_to_R1": 8, "Rg": 0.05, "Xg": 0.1, "Vpp": 21e3}.items():
        feeder = _type(feeder, FAULT, **{name: value})
        assert _shown(feeder, "I1ph", FAULT) == pytest.approx(before, rel=1e-4), name
        assert _shown(feeder, "X0/R0", FAULT) == pytest.approx(2 / 0.3, rel=1e-4), name


def test_the_zero_sequence_follows_if_the_current_cannot_stay(feeder) -> None:
    weak = _type(feeder, FAULT, I3ph=1000).components[0]
    factor = 20e3 / sqrt(3) / 1000 / hypot(0.1, 1)
    assert (weak["R0"], weak["X0"]) == pytest.approx((0.3 * factor, 2 * factor), rel=1e-5)
    earthed = _type(feeder, FAULT, Rg=40).components[0]
    assert (earthed["Rg"], earthed["R0"], earthed["X0"]) == (40, 0.3, 2)


def test_the_angle_of_the_one_phase_current(feeder) -> None:
    current = _shown(feeder, "I1ph", FAULT)
    turned = _type(feeder, FAULT, phi1ph=-80)
    assert _shown(turned, "φ1ph", FAULT) == pytest.approx(-80, rel=1e-4)
    assert _shown(turned, "I1ph", FAULT) == pytest.approx(current, rel=1e-4)
    assert turned.components[0]["X1"] == 1


def test_impossible_data_is_refused(feeder) -> None:
    with pytest.raises(ValueError, match="at most"):
        _type(feeder, FAULT, I1ph=1e6)
    most = sqrt(3) * 20e3 / hypot(0.2, 2)
    assert _type(feeder, FAULT, I1ph=most).components[0]["X0"] == pytest.approx(0, abs=1e-5)
    for name, value in (("S3ph", 0), ("I3ph", -1), ("X1/R1", 0), ("X0/R0", -2), ("phi1ph", 0),
                        ("phi1ph", -90), ("phi3ph", 10), ("Vpp", 0), ("Rg", -1)):  # fmt: skip
        with pytest.raises(ValueError):
            _type(feeder, FAULT, **{name: value})
    with pytest.raises(ValueError, match="Vpp first"):
        _type(change_parameters(feeder, (0,), "Vpp", "0"), FAULT, S3ph=1e8)


def test_the_ratios_stay(feeder) -> None:
    ratios = {"Z2_to_Z1": 0.9, "X0_to_X1": 3, "R0_to_X0": 0.2}
    feeder = _type(feeder, RATIOS, **ratios)
    for name, value in {"I3ph": 12e3, "X1_to_R1": 15, "S3ph": 3e8, "Vpp": 22e3, "Rg": 5}.items():
        feeder = _type(feeder, RATIOS, **{name: value})
        assert _shown(feeder, _key(name)[6:], RATIOS) == pytest.approx(value, rel=1e-4)
        for ratio, there in ratios.items():
            assert _shown(feeder, ratio, RATIOS) == pytest.approx(there, rel=1e-4), (name, ratio)


def test_the_feeder_in_per_unit(feeder) -> None:
    feeder = bases.change_base(feeder, (0,), kv="20", mva="100")
    typed = _type(feeder, FAULT, PER_UNIT, S3ph=4)
    assert _shown(typed, "S3ph", FAULT) == pytest.approx(400e6, rel=1e-4)
    assert _shown(typed, "I3ph", FAULT, PER_UNIT) == pytest.approx(4, rel=1e-4)
    assert _shown(typed, "Z1", POLAR, PER_UNIT) == pytest.approx(0.25, rel=1e-4)
    assert _shown(typed, "Vpp", FAULT, PER_UNIT) == 1
    names = {row.name: row.unit for row in
             bases.table_in(typed, (0,), PER_UNIT, None, FAULT).rows}  # fmt: skip
    assert names["I1ph"] == names["Rg"] == "pu" and names["φ1ph"] == "°" and "R1" not in names


# -- polar form


def test_a_line_in_polar_form() -> None:
    line = _type(_one("Transmission line/km", len=10), POLAR, Z=0.5, phi=60, Z0=1.5, phi0=75)
    found = line.components[0]
    assert (found["R"], found["X"]) == pytest.approx((0.25, 0.5 * sqrt(3) / 2), rel=1e-5)
    assert _shown(line, "φ0", POLAR) == pytest.approx(75, rel=1e-4)
    line = bases.change_base(line, (0,), kv="100", mva="100")
    assert _shown(line, "Z", POLAR, PER_UNIT) == pytest.approx(5 / 100, rel=1e-4)
    with pytest.raises(ValueError, match="size"):
        _type(_one("Transmission line/km"), POLAR, phi=60)
    with pytest.raises(ValueError):
        _type(line, POLAR, phi=100)


# -- percent


def test_z_and_r_of_a_nameplate() -> None:
    plate = _one("Transformator", V1=13.8e3, V2=380, VAn=1e6, R=0.0, X=0.0)
    plate = _type(plate, forms.WITH_RESISTANCE, PERCENT, Z=5, R=1.1)
    assert plate.components[0]["R"] == pytest.approx(0.011 * 13.8**2, rel=1e-5)
    assert plate.components[0]["X"] == pytest.approx(sqrt(5**2 - 1.1**2) / 100 * 13.8**2, rel=1e-5)
    more = _type(plate, forms.WITH_RESISTANCE, PERCENT, Z=6)
    assert more.components[0]["R"] == plate.components[0]["R"]
    for wrong in ({"Z": 1}, {"R": 7}):
        with pytest.raises(ValueError):
            _type(plate, forms.WITH_RESISTANCE, PERCENT, **wrong)
    turned = _type(plate, forms.WITH_ANGLE, PERCENT, phi=80)
    assert _shown(turned, "Z", forms.WITH_ANGLE, PERCENT) == 5
    names = [row.name for row in
             bases.table_in(plate, (0,), PERCENT, None, forms.WITH_RESISTANCE).rows]  # fmt: skip
    assert names.count("R") == names.count("R0") == 1


@pytest.fixture
def windings() -> SldDiagram:
    return _one("Three-winding transformer", V1=138e3, V2=34.5e3, V3=13.8e3, VA=50e6, VAs=30e6,
                VAt=20e6, bpf=3)  # fmt: skip


def test_a_nameplate_of_three_windings(windings) -> None:
    """Each pair in percent of the smaller power, as a nameplate often has it."""
    form = forms.WITH_RESISTANCE
    given = {"Z12": 10, "R12": 0.6, "Z13": 16, "R13": 0.7, "Z23": 6, "R23": 0.5,
             "Z0(1-2)": 9, "Z0(1-3)": 15, "Z0(2-3)": 5}  # fmt: skip
    typed = _type(windings, form, PERCENT, **given)
    for name, value in given.items():
        assert _shown(typed, name, form, PERCENT) == pytest.approx(value, rel=1e-3), name
    found = typed.components[0]
    r12 = found["R1"] + found["R2"] * (138 / 34.5) ** 2
    assert r12 == pytest.approx(0.006 * 138**2 / 30, rel=1e-4)
    assert found["X1"] == pytest.approx(sqrt(0.1**2 - 0.006**2) * 138**2 / 30, rel=1e-5)
    assert found["X2"] == pytest.approx(sqrt(0.06**2 - 0.005**2) * 34.5**2 / 20, rel=1e-5)
    assert found["Z0_12"] == pytest.approx(0.9, rel=1e-3)


def test_the_choice_of_the_power(windings) -> None:
    typed = _type(windings, forms.WITH_RATIO, PERCENT, Z12=10)
    primary = bases.choose_base(typed, (0,), 1)
    assert primary.components[0]["X1"] == typed.components[0]["X1"]
    assert _shown(primary, "Z12", forms.WITH_RATIO, PERCENT) == pytest.approx(10 * 50 / 30, 1e-4)
    fans = _one("Transformator", V1=138e3, VAn=20e6, VAnf=25e6, R=0.0, X=95.22)
    assert _shown(fans, "Z", forms.WITH_RATIO, PERCENT) == 10
    fans = bases.choose_base(fans, (0,), 1)
    assert _shown(fans, "Z", forms.WITH_RATIO, PERCENT) == 12.5
    assert "VAnf" in bases.note(fans, (0,), PERCENT)


def test_without_voltages_the_windings_stay_in_ohm(windings) -> None:
    empty = change_parameters(windings, (0,), "V3", "0")
    assert not [row for row in bases.table_in(empty, (0,), PERCENT).rows if row.name == "Z12"]


# -- a new base, and scenarios


def test_a_new_base_that_keeps_the_per_unit_values() -> None:
    old = _one("Three-winding transformer", V1=138e3, V2=34.5e3, V3=13.8e3, X1=50, X2=3, VA=5e7)
    old = bases.change_base(old, (0,), kv="138", mva="100")
    new = bases.change_base(old, (0,), kv="69", keep_per_unit=True)
    new = bases.change_base(new, (0,), mva="50", keep_per_unit=True)
    for row in bases.table_in(old, (0,), PER_UNIT).rows:
        if row.unit == "pu":
            texts = [bases.value_in(one, (0,), row.keys[0], PER_UNIT) for one in (old, new)]
            assert texts[0] == texts[1], row.name
    assert new.components[0]["V2"] == 17250 and new.components[0]["X1"] == 25


def test_scenarios_in_per_unit() -> None:
    load = _one("Load", VA=1e6, Vn=13.8e3)
    load = bases.change_base(load, (0,), kv="13.8", mva="10")
    load = bases.change_in(load, (0,), "scenario B0", "0.3", PER_UNIT, "B")
    load = bases.change_in(load, (0,), "scenario B1", "1", PER_UNIT, "B")
    assert [float(word) for word in load.components[0].sections[1].split()[:2]] == [3e6, 13800]
    assert load.components[0]["VA"] == 1e6
    units = {row.name: row.unit for row in bases.table_in(load, (0,), PER_UNIT, "B").rows}
    assert units["VA"] == units["Vn"] == "pu" and units["pf"] == ""
    assert bases.value_in(load, (0,), "VA", PER_UNIT, "B") == "0.1"
    assert bases.value_in(load, (0,), "scenario B0", PER_UNIT, "B") == "0.3"
    kept = bases.change_base(load, (0,), mva="20", keep_per_unit=True)
    assert kept.components[0]["VA"] == 2e6
    assert float(kept.components[0].sections[1].split()[0]) == 6e6
    assert kept.components[0].sections[0] == load.components[0].sections[0]  # still a new one


@pytest.mark.parametrize("kind", [forms.FEEDER, forms.LINE, *forms.TWO_WINDINGS,
                                  forms.THREE_WINDINGS])  # fmt: skip
def test_what_is_shown_changes_nothing_when_typed_again(kind) -> None:
    values = {"V1": 138e3, "V2": 69e3, "V3": 13.8e3, "VAn": 3e7, "VA": 3e7, "Vpp": 138e3,
              "len": 20, "R": 1, "X": 12, "R0": 2, "X0": 11, "R1": 1, "X1": 12, "R2": 0.5,
              "X2": 9, "R3": 0.02, "X3": 20, "Z0_12": 0.9, "Z0_13": 0.8, "Z0_23": 0.7, "Rg": 1,
              "Xg": 2}  # fmt: skip
    own = {name: v for name, v in values.items() if name in SLD_PARAMETERS[kind][0]}
    if kind == forms.FEEDER:  # as the sheet "Power" takes it
        own |= {"R2": 1, "X2": 12}
    diagram = _one(kind, **own)
    for units in (PHYSICAL, PER_UNIT, PERCENT):
        for form in forms.forms_for(kind, units == PERCENT):
            for key, quantity in bases._quantities(diagram, (0,), units, form)[1].items():
                text = bases.value_in(diagram, (0,), key, units, None, form)
                again = bases.change_in(diagram, (0,), key, text, units, None, form)
                for name in own:
                    assert again.components[0][name] == pytest.approx(
                        diagram.components[0][name], rel=5e-3, abs=2e-3
                    ), (units, form, quantity.name, name)


def test_everything_is_in_portuguese() -> None:
    for kind in (forms.FEEDER, forms.LINE, *forms.TWO_WINDINGS, forms.THREE_WINDINGS):
        for percent in (False, True):
            for form in forms.forms_for(kind, percent):
                for quantity in forms.quantities(kind, form):
                    assert language.is_known(quantity.meaning), quantity.meaning
        for name in bases.base_choices(kind).values():
            assert name.startswith("VA") and " " not in name or language.is_known(name)
    language.use("pt")
    try:
        assert "é no máximo 100 A, 5 VA" in language.tr(
            f"{forms._REFUSED}: with these three-phase values and this earthing the one-phase "
            "current is at most 100 A, 5 VA"
        )
    finally:
        language.use("en")


# -- in the window


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application, tmp_path, feeder):
    language.use("en")
    window = MainWindow()

    def show(diagram: SldDiagram) -> MainWindow:
        save_diagram(diagram, tmp_path / "one.sld")
        assert window.open_file(tmp_path / "one.sld")
        window.view.scene().items_by_index[0].setSelected(True)
        return window

    yield show
    window.changes.setClean()
    window.close()


def _choose(box, choose, data) -> None:
    box.setCurrentIndex(box.findData(data))
    choose()


def _cell(window, name: str, column: int = 1):
    rows = [window.properties.item(i, 0).text() for i in range(window.properties.rowCount())]
    return window.properties.item(rows.index(name), column)


def test_the_feeder_in_the_window(window, feeder) -> None:
    window = window(feeder)
    _choose(window.forms, window._choose_form, FAULT)
    _cell(window, "S3ph").setText("450e6")
    assert _cell(window, "I3ph").text() == f"{450e6 / sqrt(3) / 20e3:.5g}"
    _cell(window, "I1ph").setText("1e9")
    assert "at most" in window.problem.text()
    _choose(window.units, window._choose_units, PER_UNIT)
    assert _cell(window, "S3ph").text() == "450" and _cell(window, "S3ph", 2).text() == "pu"
    window.keep_per_unit.setChecked(True)
    window.base_mva.setText("2")
    window.base_mva.editingFinished.emit()
    assert _cell(window, "S3ph").text() == "450"
    assert _shown(window.diagram, "S3ph", FAULT) == pytest.approx(9e8, rel=1e-4)
    window.calculator_button.click()
    assert [field.text() for field in window.calculators.bases] == ["1", "2"]


def test_the_base_power_in_the_window(window, windings) -> None:
    window = window(windings)
    assert window.forms.count() == 0
    _choose(window.units, window._choose_units, PERCENT)
    assert window.base_power.currentData() == 3
    _cell(window, "Z12").setText("10")
    _choose(window.base_power, window._choose_base_power, 1)
    assert window.diagram.components[0]["bpf"] == 1
    assert float(_cell(window, "Z12").text()) == pytest.approx(16.667, rel=1e-4)
