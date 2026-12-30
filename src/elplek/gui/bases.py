"""The parameters of a component in per unit of a base, or in percent of its nominal values.

Elplek's windows of parameters have these too (``AVOfromPU``, ``PUfromAVO``, ``ShowInOhms`` and
``Calculate3wBaseImpedances`` of ``parametr.pas``, ``LineParam.pas``, ``FeederParam.pas``). As
there, the diagram keeps only volts, amperes and ohms, so that the calculations do not know of
them, and each component has its own base voltage and power in the file.

Two things are not as in Elplek. A current that is typed there in per unit is taken with a base
of sqrt(3) S/V, but shown with S/(sqrt(3) V); here it is always the latter. And a new
base changes the values that are shown, never those of the diagram; Elplek asks.

This does not use Qt.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import hypot, isfinite, pi, sqrt

from ..sld import SldComponent, SldDiagram
from .edit import _changed
from .language import tr
from .settings import Row, Table, number, value_or_zero
from .several import VARIES, change_parameters, shared_table, shared_value

PHYSICAL, PER_UNIT, PERCENT = "physical", "per unit", "percent"

_LINE = "Transmission line/km"
_THREE_WINDINGS = "Three-winding transformer"
_TWO_WINDINGS = (
    "Transformator", "Transformator Y D", "Transformator D Y", "Transformator D D"
)  # fmt: skip
_MACHINES = ("Generator", "Synch.Motor")
WITH_PER_UNIT = (
    *_TWO_WINDINGS, _THREE_WINDINGS, *_MACHINES, _LINE, "Autotrafo", "Capacitor", "Feeder",
    "Asynchronous Motor or Generator", "Load", "Load (current drain)", "Unsymmetrical load",
    "Impedance", "Isolating impedance", "Grounding Impedance", "Sequence Impedance",
)  # fmt: skip
WITH_PERCENT = (*_TWO_WINDINGS, _THREE_WINDINGS, *_MACHINES)
_AS_THEY_ARE = ("curr",)  # the point of a withstand curve

# what a nameplate has instead of R and X: the name, the resistance and the reactance
_SIZE, _RATIO = "size", "ratio"
_DERIVED = {
    f"{_SIZE} 1": ("Z", "R", "X", "%", "impedance; R and X change with it, and X/R stays"),
    f"{_RATIO} 1": ("X/R", "R", "X", "", "reactance to resistance; Z stays"),
    f"{_SIZE} 0": (
        "Z0", "R0", "X0", "%", "zero sequence impedance; R0 and X0 change with it, and X0/R0 stays"
    ),
    f"{_RATIO} 0": ("X0/R0", "R0", "X0", "", "zero sequence reactance to resistance; Z0 stays"),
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


def nominal_base(component: SldComponent, name: str = "") -> Base | None:
    """The nominal voltage and power that a percentage of the parameter ``name`` belongs to."""

    def of(voltage: str, power: str) -> Base | None:
        return _base(value_or_zero(component, voltage), value_or_zero(component, power))

    if component.kind in _TWO_WINDINGS:
        return of("V1", "VAnf" if value_or_zero(component, "bPflag") == 1 else "VAn")
    if component.kind in _MACHINES:
        return of("Vn", "VAn")
    if component.kind != _THREE_WINDINGS:
        return None
    first, second = {"X1": (0, 1), "X3": (0, 2), "X2": (1, 2)}.get(name, (0, 1))
    voltages, powers, fans = ("V1", "V2", "V3"), ("VA", "VAs", "VAt"), ("VAfp", "VAfs", "VAft")
    choice = round(value_or_zero(component, "bpf"))  # the seven buttons of Elplek, and one more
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
    if component.kind == _THREE_WINDINGS and row.name == "X2":  # on side 2, of V2 (``X23fromPU``)
        base = _base(value_or_zero(component, "V2"), base.power)
        if base is None:
            return None
    if component.kind == _LINE and row.unit in ("Ω/km", "S/km"):  # of the whole line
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
    if kind in _TWO_WINDINGS:
        converted = name in ("R", "X", "R0", "X0", "Io1")
    elif kind == _THREE_WINDINGS:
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
    if len(row.keys) != 1 or row.keys != (row.name,) or row.name in _AS_THEY_ARE:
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


def table_in(
    diagram: SldDiagram, places: Sequence[int], units: str, scenario: str | None = None
) -> Table:
    """`shared_table` with the units in which the values are shown.

    What has no base, such as an angle or anything of a component whose nominal power is 0,
    keeps its physical unit. So do the loads beside the values of a scenario.
    """
    cells = shared_table(diagram, places, scenario)
    if units == PHYSICAL or not places:
        return cells
    rows, percent = [], {}
    for row in cells.rows:
        scales = _scales(diagram, places, row, units)
        if scales:
            row = replace(row, unit=scales[places[0]].unit)
            percent[row.name] = row.unit
        rows.append(row)
    if units == PERCENT and diagram.components[places[0]].kind in _TWO_WINDINGS:
        for key, (name, resistance, reactance, unit, meaning) in reversed(_DERIVED.items()):
            if percent.get(resistance) == percent.get(reactance) == "%":
                rows.insert(0, Row(name, (key,), unit, tr(meaning)))
    return Table(cells.columns, tuple(rows))


def _row(
    diagram: SldDiagram, places: Sequence[int], key: str, scenario: str | None
) -> Row | None:
    rows = shared_table(diagram, places, scenario).rows
    return next((row for row in rows if row.keys == (key,)), None)


def _text(value: float) -> str:
    return f"{value:.5g}"  # the file keeps six digits of the physical value


def _derived(component: SldComponent, key: str) -> str:
    _, resistance, reactance, *_ = _DERIVED[key]
    r, x = value_or_zero(component, resistance), value_or_zero(component, reactance)
    if key.startswith(_RATIO):
        return _text(x / r) if r else ""
    base = nominal_base(component)
    return _text(100 * hypot(r, x) / base.impedance) if base else ""


def value_in(
    diagram: SldDiagram, places: Sequence[int], key: str, units: str, scenario: str | None = None
) -> str:
    """The text of a cell of `table_in`."""
    if key in _DERIVED:
        texts = {_derived(diagram.components[place], key) for place in places}
        return texts.pop() if len(texts) == 1 else tr(VARIES)
    row = _row(diagram, places, key, scenario) if units != PHYSICAL else None
    scales = _scales(diagram, places, row, units) if row else {}
    if not scales:
        return shared_value(diagram, places, key)
    texts = {_text(scale.shown(value_or_zero(diagram.components[place], key)))
             for place, scale in scales.items()}  # fmt: skip
    return texts.pop() if len(texts) == 1 else tr(VARIES)


def _change_derived(diagram: SldDiagram, place: int, key: str, text: str) -> SldDiagram:
    _, resistance, reactance, *_ = _DERIVED[key]
    component, new = diagram.components[place], number(text)
    r, x = value_or_zero(component, resistance), value_or_zero(component, reactance)
    size = hypot(r, x)
    if key.startswith(_RATIO):
        if new <= 0:
            raise ValueError("The ratio of X to R must be above 0")
        if not size:
            raise ValueError("Enter the impedance in percent before the ratio of X to R")
        r = size / hypot(1, new)
        x = new * r
    else:
        base = nominal_base(component)
        if base is None:
            raise ValueError("The nominal voltage and power must be above 0")
        if new < 0:
            raise ValueError("The impedance must not be negative")
        new *= base.impedance / 100
        r, x = (r * new / size, x * new / size) if size else (0.0, new)
    for name, found in ((resistance, r), (reactance, x)):
        diagram = change_parameters(diagram, (place,), name, repr(found))
    return diagram


def change_in(
    diagram: SldDiagram, places: Sequence[int], key: str, text: str, units: str,
    scenario: str | None = None,
) -> SldDiagram:
    """`change_parameters` with a value in the units of `table_in`."""
    if key in _DERIVED:
        for place in places:
            diagram = _change_derived(diagram, place, key, text)
        return diagram
    row = _row(diagram, places, key, scenario) if units != PHYSICAL else None
    scales = _scales(diagram, places, row, units) if row else {}
    if not scales:
        return change_parameters(diagram, places, key, text)
    typed = number(text)
    for place, scale in scales.items():
        diagram = change_parameters(diagram, (place,), key, repr(scale.convert(typed)))
    return diagram


def change_base(
    diagram: SldDiagram, places: Sequence[int], *, kv: str | None = None, mva: str | None = None
) -> SldDiagram:
    """Give these components another base voltage or power for per unit values.

    Their parameters stay as they are in volts, amperes and ohms.
    """
    new = {name: number(text) for name, text in
           (("reference_voltage", kv), ("reference_power", mva)) if text is not None}  # fmt: skip
    if any(value <= 0 for value in new.values()):
        raise ValueError("the bases must be above 0")
    for place in places:
        diagram = _changed(diagram, place, replace(diagram.components[place], **new))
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


def note(diagram: SldDiagram, places: Sequence[int], units: str) -> str:
    """What the values belong to, for below the choice of the units."""
    kind = diagram.components[places[0]].kind
    if units == PER_UNIT and kind == _LINE:
        return tr("R, X and S are those of the whole line.")
    if units == PER_UNIT and kind == _THREE_WINDINGS:
        return tr("X2 is on side 2: its base voltage is V2.")
    if units != PERCENT:
        return ""
    voltage = "Vn" if kind in _MACHINES else "V1"
    if kind == _THREE_WINDINGS:
        return tr("Percent of the nominal voltages and powers. Enter those first.")
    if len(places) > 1:
        return tr(f"Percent of {voltage} and VAn of each one. Enter those first.")
    base = nominal_base(diagram.components[places[0]])
    if base is None:
        return tr(f"Enter {voltage} and VAn first: the percentages belong to them.")
    size = f"{base.voltage / 1e3:g} kV, {base.power / 1e6:g} MVA"
    return tr("Base:") + f" {size}. " + tr(f"Enter {voltage} and VAn before the percentages.")
