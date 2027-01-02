"""The parameters of a component in per unit of a base, or in percent of its nominal values.

Elplek's windows of parameters have these too (``AVOfromPU``, ``PUfromAVO``, ``ShowInOhms`` and
``Calculate3wBaseImpedances`` of ``parametr.pas``, ``LineParam.pas``, ``FeederParam.pas``). As
there, the diagram keeps only volts, amperes and ohms, so that the calculations do not know of
them, and each component has its own base voltage and power in the file.

Two things are not as in Elplek. A current that is typed there in per unit is taken with a base
of sqrt(3) S/V, but shown with S/(sqrt(3) V); here it is always the latter. And a new
base changes the values that are shown and not those of the diagram, unless `change_base` is told
to keep the shown ones; Elplek asks.

This does not use Qt.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import isfinite, pi, sqrt

from .. import impedance_forms as forms
from ..impedance_forms import FEEDER, LINE, THREE_WINDINGS, TWO_WINDINGS, Quantity
from ..sld import SldComponent, SldDiagram
from ..sld_symbols import SLD_PARAMETERS
from .edit import _changed
from .language import tr
from .settings import SCENARIOS, Row, Table, loads_without, number, value, value_or_zero
from .several import VARIES, change_parameters, shared_table, shared_value

PHYSICAL, PER_UNIT, PERCENT = "physical", "per unit", "percent"

_MACHINES = ("Generator", "Synch.Motor")
WITH_PER_UNIT = (
    *TWO_WINDINGS, THREE_WINDINGS, *_MACHINES, LINE, "Autotrafo", "Capacitor", FEEDER,
    "Asynchronous Motor or Generator", "Load", "Load (current drain)", "Unsymmetrical load",
    "Impedance", "Isolating impedance", "Grounding Impedance", "Sequence Impedance",
)  # fmt: skip
WITH_PERCENT = (*TWO_WINDINGS, THREE_WINDINGS, *_MACHINES)
_AS_THEY_ARE = ("curr",)  # the point of a withstand curve
_TYPED = "typed "  # before the name of a quantity of `forms`, for its key

# the powers that the percentages can belong to: the parameter with the choice, and its values
_CHOICES = {
    **dict.fromkeys(TWO_WINDINGS, ("bPflag", {0: "VAn", 1: "VAnf"})),
    THREE_WINDINGS: ("bpf", {
        1: "VA", 2: "VAfp", 3: "Smaller VA of pair", 4: "Smaller VAf of pair",
        5: "VA, all at V1", 6: "VAs, all at V2",
        7: "VAt, all at V3", 8: "VApUD and VAsUD",
    }),
}  # fmt: skip


@dataclass(frozen=True)
class Base:
    """A voltage between phases in V and a power of the three phases in VA."""

    voltage: float
    power: float

    @property
    def current(self) -> float:
        return self.power / (sqrt(3) * self.voltage)

    @property
    def impedance(self) -> float:
        return self.voltage**2 / self.power


@dataclass(frozen=True)
class _Scale:
    """The physical value is the shown one times ``size``, or ``size`` divided by it."""

    size: float
    unit: str
    inverse: bool = False

    def convert(self, value: float) -> float:
        """To the physical value, or back if the scale is an inverse one."""
        if self.inverse:
            return self.size / value if value else 0.0
        return value * self.size

    def shown(self, value: float) -> float:
        return self.convert(value) if self.inverse else value / self.size


def _base(voltage: float, power: float) -> Base | None:
    if voltage > 0 and power > 0 and isfinite(voltage) and isfinite(power):
        return Base(voltage, power)
    return None


def per_unit_base(component: SldComponent) -> Base | None:
    """The base that the file keeps for a component, in kV and MVA there."""
    return _base(component.reference_voltage * 1e3, component.reference_power * 1e6)


def base_choices(kind: str) -> dict[int, str]:
    """The powers of a transformer that its percentages can belong to, by their number."""
    return _CHOICES[kind][1] if kind in _CHOICES else {}


def base_choice(component: SldComponent) -> int:
    parameter, choices = _CHOICES[component.kind]
    found = round(value_or_zero(component, parameter))
    return found if found in choices else min(choices)


def choose_base(diagram: SldDiagram, places: Sequence[int], choice: int) -> SldDiagram:
    """Let the percentages belong to another power. The ohms stay."""
    parameter, _ = _CHOICES[diagram.components[places[0]].kind]
    return change_parameters(diagram, places, parameter, str(choice))


def nominal_base(component: SldComponent, name: str = "") -> Base | None:
    """The nominal voltage and power that a percentage of the parameter ``name`` belongs to."""

    def of(voltage: str, power: str) -> Base | None:
        return _base(value_or_zero(component, voltage), value_or_zero(component, power))

    if component.kind in TWO_WINDINGS:
        return of("V1", "VAnf" if base_choice(component) == 1 else "VAn")
    if component.kind in _MACHINES:
        return of("Vn", "VAn")
    if component.kind != THREE_WINDINGS:
        return None
    first, second = {"X1": (0, 1), "X3": (0, 2), "X2": (1, 2)}.get(name, (0, 1))
    voltages, powers, fans = ("V1", "V2", "V3"), ("VA", "VAs", "VAt"), ("VAfp", "VAfs", "VAft")
    choice = base_choice(component)
    if choice in (3, 4):  # the smaller power of the two windings
        names = powers if choice == 3 else fans
        smallest = min((names[first], names[second]), key=lambda n: value_or_zero(component, n))
        return of(voltages[first], smallest)
    if choice in (5, 6, 7):  # all in the base of one winding
        return of(voltages[choice - 5], powers[choice - 5])
    if choice == 8:
        return of(voltages[first], ("VApUD", "VAsUD")[first])
    return of(voltages[first], fans[0] if choice == 2 else powers[0])


def _per_unit_scale(diagram: SldDiagram, component: SldComponent, row: Row) -> _Scale | None:
    base = per_unit_base(component)
    if base is None:
        return None
    if component.kind == THREE_WINDINGS and row.name == "X2":  # on side 2, of V2 (``X23fromPU``)
        base = _base(value_or_zero(component, "V2"), base.power)
        if base is None:
            return None
    if component.kind == LINE and row.unit in ("Ω/km", "S/km"):  # of the whole line
        length = value_or_zero(component, "len")
        if length <= 0:
            return None
        size = base.impedance if row.unit == "Ω/km" else 1 / base.impedance
        return _Scale(size / length, "pu")
    if row.unit == "F":  # its reactance (``puCap``)
        return _Scale(1 / (2 * pi * diagram.frequency * base.impedance), "pu", inverse=True)
    sizes = {"V": base.voltage, "A": base.current, "Ω": base.impedance,
             "VA": base.power, "W": base.power}  # fmt: skip
    return _Scale(sizes[row.unit], "pu") if row.unit in sizes else None


def _percent_scale(component: SldComponent, row: Row) -> _Scale | None:
    kind, name = component.kind, row.name
    if kind in TWO_WINDINGS:
        converted = name in ("R", "X", "R0", "X0", "Io1")
    elif kind == THREE_WINDINGS:
        converted = name in ("X1", "X2", "X3")
    else:
        converted = kind in _MACHINES and row.unit == "Ω"
    base = nominal_base(component, name) if converted else None
    if base is None:
        return None
    return _Scale((base.current if name == "Io1" else base.impedance) / 100, "%")


def _scale(diagram: SldDiagram, place: int, row: Row, units: str) -> _Scale | None:
    """How a line of the table is shown, or none if it stays as it is."""
    component = diagram.components[place]
    # a load beside a scenario has two values in a line
    if not row.keys or row.keys[0] != row.name or row.name in _AS_THEY_ARE:
        return None
    if units == PER_UNIT and component.kind in WITH_PER_UNIT:
        return _per_unit_scale(diagram, component, row)
    if units == PERCENT and component.kind in WITH_PERCENT:
        return _percent_scale(component, row)
    return None


def _scales(diagram: SldDiagram, places: Sequence[int], row: Row, units: str) -> dict[int, _Scale]:
    """Those of all the components, or none if one of them has no base."""
    found = {place: _scale(diagram, place, row, units) for place in places}
    return {} if None in found.values() else found  # type: ignore[return-value]


def _values(component: SldComponent) -> dict[str, float]:
    return {name: value_or_zero(component, name) for name in SLD_PARAMETERS[component.kind][0]}


def _quantities(
    diagram: SldDiagram, places: Sequence[int], units: str, form: str | None
) -> tuple[str, dict[str, Quantity]]:
    """The form, and what it has in place of parameters or beside them, by their keys."""
    kind = diagram.components[places[0]].kind
    possible = forms.forms_for(kind, units == PERCENT)
    form = form if form in possible else next(iter(possible), "")
    components = [diagram.components[place] for place in places]
    if not all(forms.possible(kind, _values(one)) for one in components if form):
        return "", {}
    found = forms.quantities(kind, form)
    if units == PERCENT and not all(nominal_base(c, q.at) for c in components for q in found):
        return "", {}
    return form, {_TYPED + quantity.name: quantity for quantity in found}


def _quantity_scale(
    diagram: SldDiagram, place: int, quantity: Quantity, units: str
) -> _Scale | None:
    component = diagram.components[place]
    if units == PER_UNIT:
        return _per_unit_scale(diagram, component, Row(quantity.at, (), quantity.unit))
    if units == PERCENT and quantity.unit == "Ω":
        base = nominal_base(component, quantity.at)
        return _Scale(base.impedance / 100, "%") if base else None
    return None


def _quantity_scales(
    diagram: SldDiagram, places: Sequence[int], quantity: Quantity, units: str
) -> dict[int, _Scale | None]:
    found = {place: _quantity_scale(diagram, place, quantity, units) for place in places}
    return dict.fromkeys(places) if None in found.values() else found


def table_in(
    diagram: SldDiagram, places: Sequence[int], units: str, scenario: str | None = None,
    form: str | None = None,
) -> Table:
    """`shared_table` with the units and the form in which the values are shown.

    What has no base, such as an angle or anything of a component whose nominal power is 0,
    keeps its physical unit.
    """
    cells = shared_table(diagram, places, scenario)
    if not cells.rows:
        return cells
    kind = diagram.components[places[0]].kind
    form, quantities = _quantities(diagram, places, units, form)
    replaced = forms.replaced(kind, form)
    typed = []
    for key, quantity in quantities.items():
        scale = _quantity_scales(diagram, places, quantity, units)[places[0]]
        typed.append(Row(quantity.name, (key,), scale.unit if scale else quantity.unit,
                         tr(quantity.meaning)))  # fmt: skip
    first = replaced or tuple(quantity.at for quantity in quantities.values() if quantity.at)
    rows: list[Row] = []
    for row in cells.rows:
        if typed and row.name in first:
            rows += typed
            typed = []
        if row.name in replaced:
            continue
        scales = _scales(diagram, places, row, units)
        rows.append(replace(row, unit=scales[places[0]].unit) if scales else row)
    return Table(cells.columns, tuple(rows))


def _row(
    diagram: SldDiagram, places: Sequence[int], key: str, scenario: str | None
) -> Row | None:
    rows = shared_table(diagram, places, scenario).rows
    return next((row for row in rows if key in row.keys), None)


def _text(shown: float | None) -> str:
    # the file keeps six digits of the physical value
    return "" if shown is None else f"{shown + 0.0:.5g}"


def _one_text(texts: set[str]) -> str:
    return texts.pop() if len(texts) == 1 else tr(VARIES)


def _physical(diagram: SldDiagram, place: int, key: str) -> float:
    try:  # a scenario of an old file may have anything
        return float(value(diagram, place, key))
    except ValueError:
        return 0.0


def value_in(
    diagram: SldDiagram, places: Sequence[int], key: str, units: str, scenario: str | None = None,
    form: str | None = None,
) -> str:
    """The text of a cell of `table_in`."""
    if key.startswith(_TYPED):
        quantity = _quantities(diagram, places, units, form)[1][key]
        texts = set()
        for place, scale in _quantity_scales(diagram, places, quantity, units).items():
            found = quantity.get(_values(diagram.components[place]))
            texts.add(_text(scale.shown(found) if scale and found is not None else found))
        return _one_text(texts)
    row = _row(diagram, places, key, scenario) if units != PHYSICAL else None
    scales = _scales(diagram, places, row, units) if row else {}
    if not scales:
        return shared_value(diagram, places, key)
    return _one_text({_text(scale.shown(_physical(diagram, place, key)))
                      for place, scale in scales.items()})  # fmt: skip


def change_in(
    diagram: SldDiagram, places: Sequence[int], key: str, text: str, units: str,
    scenario: str | None = None, form: str | None = None,
) -> SldDiagram:
    """`change_parameters` with a value in the units and the form of `table_in`."""
    if key.startswith(_TYPED):
        quantity, typed = _quantities(diagram, places, units, form)[1][key], number(text)
        for place, scale in _quantity_scales(diagram, places, quantity, units).items():
            old = _values(diagram.components[place])
            for name, new in quantity.put(old, scale.convert(typed) if scale else typed).items():
                if new != old[name]:
                    diagram = change_parameters(diagram, (place,), name, repr(float(new)))
        return diagram
    row = _row(diagram, places, key, scenario) if units != PHYSICAL else None
    scales = _scales(diagram, places, row, units) if row else {}
    if not scales:
        return change_parameters(diagram, places, key, text)
    typed = number(text)
    for place, scale in scales.items():
        diagram = change_parameters(diagram, (place,), key, repr(scale.convert(typed)))
    return diagram


def _kept_per_unit(before: SldDiagram, after: SldDiagram, place: int) -> SldDiagram:
    """``after``, which has another base, with the per unit values of ``before``."""
    scenarios = [name for name in SCENARIOS if before.components[place].kind == "Load"
                 and before.components[place].sections
                 and place not in loads_without(before, name)]  # fmt: skip
    rows = list(shared_table(before, (place,)).rows)
    for name in scenarios:
        rows += [replace(row, keys=(row.keys[0], row.keys[1]))
                 for row in shared_table(before, (place,), name).rows]  # fmt: skip
    rows.sort(key=lambda row: row.unit != "V")  # the base of X2 of three windings is V2
    for row in rows:
        old = _scale(before, place, row, PER_UNIT)
        new = _scale(after, place, row, PER_UNIT)
        if old and new:
            key = row.keys[-1]
            kept = new.convert(old.shown(_physical(before, place, key)))
            after = change_parameters(after, (place,), key, repr(kept))
    return after


def change_base(
    diagram: SldDiagram, places: Sequence[int], *, kv: str | None = None, mva: str | None = None,
    keep_per_unit: bool = False,
) -> SldDiagram:
    """Give these components another base voltage or power for per unit values.

    Their parameters stay as they are in volts, amperes and ohms, or else in per unit.
    """
    new = {name: number(text) for name, text in
           (("reference_voltage", kv), ("reference_power", mva)) if text is not None}  # fmt: skip
    if any(base <= 0 for base in new.values()):
        raise ValueError("the bases must be above 0")
    for place in places:
        changed = _changed(diagram, place, replace(diagram.components[place], **new))
        diagram = _kept_per_unit(diagram, changed, place) if keep_per_unit else changed
    return diagram


def base_texts(diagram: SldDiagram, places: Sequence[int]) -> tuple[str, str]:
    """The base voltage in kV and the base power in MVA of these components."""
    bases = [(diagram.components[p].reference_voltage, diagram.components[p].reference_power)
             for p in places]  # fmt: skip
    kv, mva = ({f"{base[i]:g}" for base in bases} for i in (0, 1))
    return tuple(texts.pop() if len(texts) == 1 else tr(VARIES) for texts in (kv, mva))


def units_for(diagram: SldDiagram, places: Sequence[int]) -> tuple[str, ...]:
    """The units in which the parameters of these components, all of one kind, can be shown."""
    kind = diagram.components[places[0]].kind if places else ""
    return (
        PHYSICAL,
        *((PER_UNIT,) if kind in WITH_PER_UNIT else ()),
        *((PERCENT,) if kind in WITH_PERCENT else ()),
    )


def note(
    diagram: SldDiagram, places: Sequence[int], units: str, form: str | None = None
) -> str:
    """What the values belong to, for below the choice of the units."""
    kind = diagram.components[places[0]].kind
    if form == forms.FAULT:
        return tr("Without the factor c of IEC 60909. Enter the voltage first, then the three-phase "
                  "values, which make Z2 equal to Z1, and then those of one phase.")  # fmt: skip
    if form == forms.RATIOS:
        return tr("The other sequences follow the positive one.")
    if units == PER_UNIT and kind == LINE:
        return tr("R, X and S are those of the whole line.")
    if units == PER_UNIT and kind == THREE_WINDINGS:
        return tr("X2 is on side 2: its base voltage is V2.")
    if units != PERCENT:
        return ""
    voltage = "Vn" if kind in _MACHINES else "V1"
    if kind == THREE_WINDINGS:
        return tr("Percent of the nominal voltages and powers. Enter those first.")
    component = diagram.components[places[0]]
    power = "VAnf" if kind in TWO_WINDINGS and base_choice(component) == 1 else "VAn"
    if len(places) > 1:
        return tr("Percent of the nominal voltage and power of each one. Enter those first.")
    base = nominal_base(component)
    if base is None:
        return tr(f"Enter {voltage} and {power} first: the percentages belong to them.")
    size = f"{base.voltage / 1e3:g} kV, {base.power / 1e6:g} MVA"
    return tr("Base:") + f" {size}. " + tr(f"Enter {voltage} and {power} before the percentages.")
