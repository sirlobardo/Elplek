"""Typing the parameters in per unit and in percent."""

from __future__ import annotations

import os
from dataclasses import replace
from math import hypot, pi, sqrt
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek.gui import bases, draw, language  # noqa: E402
from elplek.gui.bases import PER_UNIT, PERCENT, PHYSICAL  # noqa: E402
from elplek.gui.edit import save_diagram  # noqa: E402
from elplek.gui.several import change_parameters, shared_value  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import SldDiagram, read_sld  # noqa: E402
from elplek.sld_symbols import SLD_PARAMETERS, SLD_SYMBOLS  # noqa: E402

FILES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"


def _symbol(kind: str) -> str:
    return next(name for name, shape in SLD_SYMBOLS.items() if shape.kind == kind)


def _one(kind: str, count: int = 1, **values: float) -> SldDiagram:
    diagram = draw.new_diagram()
    for number in range(count):
        diagram = draw.add(diagram, _symbol(kind), 160 + 160 * number, 160)
        for name, value in values.items():
            diagram = change_parameters(diagram, (number,), name, repr(value))
    return diagram


def _units(diagram: SldDiagram, units: str, places=(0,)) -> dict[str, str]:
    return {row.name: row.unit for row in bases.table_in(diagram, places, units).rows}


@pytest.fixture
def transformer() -> SldDiagram:
    return _one("Transformator", V1=138e3, V2=13.8e3, VAn=25e6)


def test_the_percent_of_a_nameplate(transformer) -> None:
    changed = bases.change_in(transformer, (0,), "X", "8", PERCENT)
    assert changed.components[0]["X"] == pytest.approx(0.08 * 138**2 / 25, rel=1e-5)
    assert bases.value_in(changed, (0,), "X", PERCENT) == "8"
    changed = bases.change_in(changed, (0,), "Io1", "0,5", PERCENT)
    assert changed.components[0]["Io1"] == pytest.approx(0.005 * 25e6 / (sqrt(3) * 138e3), rel=1e-5)


def test_the_impedance_and_the_ratio(transformer) -> None:
    changed = bases.change_in(transformer, (0,), "size 1", "10", PERCENT)
    changed = bases.change_in(changed, (0,), "ratio 1", "20", PERCENT)
    r, x = (float(bases.value_in(changed, (0,), name, PERCENT)) for name in "RX")
    assert hypot(r, x) == pytest.approx(10, rel=1e-4) and x / r == pytest.approx(20, rel=1e-4)
    changed = bases.change_in(changed, (0,), "size 1", "5", PERCENT)
    assert bases.value_in(changed, (0,), "ratio 1", PERCENT) == "20"
    assert bases.value_in(changed, (0,), "size 1", PERCENT) == "5"
    assert changed.components[0]["X0"] == transformer.components[0]["X0"]
    zero = bases.change_in(changed, (0,), "size 0", "4", PERCENT)
    assert bases.value_in(zero, (0,), "size 0", PERCENT) == "4"
    assert zero.components[0]["X"] == changed.components[0]["X"]


def test_what_is_refused(transformer) -> None:
    empty = change_parameters(transformer, (0,), "X", "0")
    empty = change_parameters(empty, (0,), "R", "0")
    for key, text in (("ratio 1", "20"), ("size 1", "-1"), ("size 1", "x"), ("X", "x")):
        with pytest.raises(ValueError):
            bases.change_in(empty, (0,), key, text, PERCENT)
    some = bases.change_in(empty, (0,), "size 1", "8", PERCENT)
    with pytest.raises(ValueError):
        bases.change_in(some, (0,), "ratio 1", "0", PERCENT)
    for given in ({"kv": "0"}, {"mva": "-1"}, {"kv": "x"}):
        with pytest.raises(ValueError):
            bases.change_base(empty, (0,), **given)


def test_without_nominal_values_it_stays_in_ohm(transformer) -> None:
    assert _units(transformer, PERCENT)["X"] == "%" and "Z" in _units(transformer, PERCENT)
    empty = change_parameters(transformer, (0,), "VAn", "0")
    assert _units(empty, PERCENT)["X"] == "Ω" and "Z" not in _units(empty, PERCENT)
    changed = bases.change_in(empty, (0,), "X", "8", PERCENT)
    assert changed.components[0]["X"] == 8
    assert "VAn first" in bases.note(empty, (0,), PERCENT)


def test_the_power_with_fans_as_the_base(transformer) -> None:
    values = list(transformer.components[0].parameters)
    names = SLD_PARAMETERS["Transformator"][0]
    values[names.index("VAnf")], values[names.index("bPflag")] = 30e6, 1.0
    fans = replace(transformer.components[0], parameters=tuple(values))
    assert bases.nominal_base(fans).power == 30e6
    assert bases.nominal_base(transformer.components[0]).power == 25e6


def test_per_unit_of_the_base_in_the_file(transformer, tmp_path) -> None:
    based = bases.change_base(transformer, (0,), kv="138", mva="100")
    assert based.components[0].parameters == transformer.components[0].parameters
    assert bases.value_in(based, (0,), "V1", PER_UNIT) == "1"
    assert bases.value_in(based, (0,), "VAn", PER_UNIT) == "0.25"
    changed = bases.change_in(based, (0,), "X", "0.32", PER_UNIT)
    assert changed.components[0]["X"] == pytest.approx(0.32 * 138**2 / 100, rel=1e-5)
    assert bases.value_in(changed, (0,), "X", PERCENT) == "8"  # 0.32 * 25 / 100
    changed = bases.change_in(changed, (0,), "A1", "1", PER_UNIT)
    assert changed.components[0]["A1"] == pytest.approx(100e6 / (sqrt(3) * 138e3), rel=1e-5)
    save_diagram(changed, tmp_path / "based.sld")
    again = read_sld(tmp_path / "based.sld")
    assert bases.base_texts(again, (0,)) == ("138", "100")
    assert bases.value_in(again, (0,), "X", PER_UNIT) == "0.32"


def test_a_line_is_in_per_unit_as_a_whole() -> None:
    line = _one("Transmission line/km", len=50, X=0.4, S=3e-6)
    line = bases.change_base(line, (0,), kv="138", mva="100")
    z = 138**2 / 100
    assert float(bases.value_in(line, (0,), "X", PER_UNIT)) == pytest.approx(20 / z, rel=1e-4)
    assert float(bases.value_in(line, (0,), "S", PER_UNIT)) == pytest.approx(150e-6 * z, rel=1e-4)
    changed = bases.change_in(line, (0,), "X", "0.2", PER_UNIT)
    assert changed.components[0]["X"] == pytest.approx(0.2 * z / 50, rel=1e-5)
    assert _units(line, PER_UNIT)["len"] == "km" and _units(line, PER_UNIT)["curr"] == "A"
    assert _units(change_parameters(line, (0,), "len", "0"), PER_UNIT)["X"] == "Ω/km"
    assert bases.units_for(line, (0,)) == (PHYSICAL, PER_UNIT)


def test_machines() -> None:
    machine = _one("Generator", Vn=13.8e3, VAn=50e6)
    changed = bases.change_in(machine, (0,), 'X"', "15", PERCENT)
    assert changed.components[0]['X"'] == pytest.approx(0.15 * 13.8**2 / 50, rel=1e-5)
    units = _units(machine, PERCENT)
    assert units["Rs"] == units["X0"] == "%" and units["Vn"] == "V" and units["T'"] == "s"


def test_a_capacitor_has_its_reactance() -> None:
    capacitor = bases.change_base(_one("Capacitor", C=1e-5), (0,), kv="13.8", mva="10")
    reactance = 1 / (2 * pi * capacitor.frequency * 1e-5)
    shown = float(bases.value_in(capacitor, (0,), "C", PER_UNIT))
    assert shown == pytest.approx(reactance / (13.8**2 / 10), rel=1e-4)
    changed = bases.change_in(capacitor, (0,), "C", str(shown / 2), PER_UNIT)
    assert changed.components[0]["C"] == pytest.approx(2e-5, rel=1e-4)


@pytest.mark.parametrize("choice, expected", [
    (0, (1.0, 1.0, 0.25)), (1, (1.0, 1.0, 0.25)), (2, (0.5, 0.5, 0.125)),
    (3, (2.0, 4.0, 1.0)), (4, (1.0, 2.0, 0.5)), (5, (1.0, 1.0, 1.0)), (6, (0.5, 0.5, 0.5)),
    (7, (0.25, 0.25, 0.25)), (8, (4.0, 4.0, 2.0)),
])  # fmt: skip
def test_the_bases_of_three_windings(choice, expected) -> None:
    """Of windings of 100, 50 and 25 V, in the order of Elplek's buttons."""
    found = _one("Three-winding transformer", V1=100, V2=50, V3=25, VA=1e4, VAs=5e3, VAt=2.5e3)
    names = SLD_PARAMETERS["Three-winding transformer"][0]
    values = list(found.components[0].parameters)
    for name, value in {"VAfp": 2e4, "VAfs": 1e4, "VAft": 5e3, "VApUD": 2.5e3, "VAsUD": 1.25e3,
                        "bpf": float(choice)}.items():  # fmt: skip
        values[names.index(name)] = value
    component = replace(found.components[0], parameters=tuple(values))
    got = [bases.nominal_base(component, name).impedance for name in ("X1", "X3", "X2")]
    assert got == pytest.approx(expected)


def test_x2_in_per_unit_is_on_side_2() -> None:
    found = _one("Three-winding transformer", V1=138e3, V2=34.5e3, V3=13.8e3, VA=1e8)
    found = bases.change_base(found, (0,), kv="138", mva="100")
    changed = bases.change_in(found, (0,), "X2", "0.1", PER_UNIT)
    assert changed.components[0]["X2"] == pytest.approx(0.1 * 34.5**2 / 100, rel=1e-5)


def test_several_have_each_their_own_base() -> None:
    both = change_parameters(_one("Transformator", 2, V1=138e3, VAn=25e6), (1,), "VAn", "50e6")
    changed = bases.change_in(both, (0, 1), "size 1", "8", PERCENT)
    assert bases.value_in(changed, (0, 1), "size 1", PERCENT) == "8"
    assert shared_value(changed, (0, 1), "X") == bases.VARIES
    assert bases.base_texts(bases.change_base(both, (1,), kv="69"), (0, 1)) == ("varies", "1")


def test_a_load_beside_a_scenario_stays_in_va() -> None:
    load = _one("Load", VA=1e6, Vn=13.8e3)
    rows = bases.table_in(load, (0,), PER_UNIT, "A").rows
    assert {row.name: row.unit for row in rows}["VA"] == "VA"
    assert bases.value_in(load, (0,), "VA", PER_UNIT, "A") == "1e+06"
    assert bases.value_in(load, (0,), "VA", PER_UNIT) == "1"
    changed = bases.change_in(load, (0,), "VA", "2e6", PER_UNIT, "A")
    assert changed.components[0]["VA"] == 2e6


@pytest.mark.parametrize("kind", bases.WITH_PER_UNIT)
@pytest.mark.parametrize("units", [PER_UNIT, PERCENT])
def test_what_is_shown_can_be_typed_again(kind, units) -> None:
    if kind == "Load (current drain)":  # not in the palette
        diagram = draw.new_diagram()
        component = replace(draw.at_point(_symbol(kind), 160, 160), identifier="1", label="D")
        diagram = replace(diagram, components=(component,))
    else:
        diagram = _one(kind)
    for name in ("V1", "V2", "V3", "Vn", "VA", "VAn", "len"):
        if name in SLD_PARAMETERS[kind][0]:
            diagram = change_parameters(diagram, (0,), name, "7000")
    diagram = bases.change_base(diagram, (0,), kv="13.8", mva="3")
    for row in bases.table_in(diagram, (0,), units).rows:
        if row.unit not in ("pu", "%") or len(row.keys) != 1:
            continue
        changed = bases.change_in(diagram, (0,), row.keys[0], "0.123", units)
        assert bases.value_in(changed, (0,), row.keys[0], units) == "0.123", row.name


# -- in the window


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application, transformer, tmp_path):
    save_diagram(transformer, tmp_path / "one.sld")
    language.use("en")
    window = MainWindow()
    assert window.open_file(tmp_path / "one.sld")
    window.view.scene().items_by_index[0].setSelected(True)
    yield window
    window.changes.setClean()
    window.close()


def _cell(window, name: str, column: int = 1):
    rows = [window.properties.item(i, 0).text() for i in range(window.properties.rowCount())]
    return window.properties.item(rows.index(name), column)


def _choose(window, units: str) -> None:
    window.units.setCurrentIndex(window.units.findData(units))
    window._choose_units()


def test_typing_percent_in_the_window(window) -> None:
    assert not window.units_row.isHidden()
    before = window.properties.rowCount()
    _choose(window, PERCENT)
    assert window.properties.rowCount() == before + 4
    assert _cell(window, "X", 2).text() == "%"
    assert "138 kV, 25 MVA" in window.base_note.text()
    _cell(window, "Z").setText("8")
    _cell(window, "X/R").setText("15")
    assert _cell(window, "Z").text() == "8" and _cell(window, "X/R").text() == "15"
    found = window.diagram.components[0]
    assert hypot(found["R"], found["X"]) == pytest.approx(0.08 * 138**2 / 25, rel=1e-4)
    _cell(window, "VAn").setText("0")  # the lines of the table change while one is edited
    assert _cell(window, "X", 2).text() == "Ω"
    window.changes.undo()
    assert _cell(window, "Z").text() == "8"
    _choose(window, PHYSICAL)
    assert window.properties.rowCount() == before and window.base_note.text() == ""


def test_the_base_in_the_window(window) -> None:
    _choose(window, PER_UNIT)
    parameters = window.diagram.components[0].parameters
    window.base_kv.setText("138")
    window.base_kv.editingFinished.emit()
    window.base_mva.setText("100")
    window.base_mva.editingFinished.emit()
    assert bases.base_texts(window.diagram, (0,)) == ("138", "100")
    assert window.diagram.components[0].parameters == parameters
    assert _cell(window, "V1").text() == "1" and _cell(window, "VAn").text() == "0.25"
    window.base_mva.setText("0")
    window.base_mva.editingFinished.emit()
    assert window.base_mva.text() == "100" and window.problem.text()
    window.changes.undo()
    window.changes.undo()
    assert bases.base_texts(window.diagram, (0,)) == ("1", "1")
