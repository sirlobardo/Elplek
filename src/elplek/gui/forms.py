"""Other quantities by which the impedances of a component can be typed.

A nameplate has the size of an impedance and X/R, and a utility gives the short-circuit currents
or powers of a feeder. Elplek has sheets for these in its windows of parameters: "Ohms" in polar
form, "Power" and "Ratios" of ``FeederParam.pas``, the polar tables of ``LineParam.pas`` and the
tables in percent of ``parametr.pas``. A quantity is calculated from the parameters, and typing it
changes them; the diagram keeps only the parameters.

All values are in V, A, VA, ohm and degrees here. `bases` gives them other units. This does not
use Qt.
"""

from __future__ import annotations

import cmath
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from math import degrees, hypot, radians, sqrt

LINE, FEEDER = "Transmission line/km", "Feeder"
THREE_WINDINGS = "Three-winding transformer"
TWO_WINDINGS = (
    "Transformator", "Transformator Y D", "Transformator D Y", "Transformator D D"
)  # fmt: skip

RECTANGULAR, POLAR, FAULT, RATIOS = "rectangular", "polar", "fault", "ratios"
WITH_RATIO, WITH_RESISTANCE, WITH_ANGLE = "ratio", "resistance", "angle"

Values = Mapping[str, float]
_J = 1j
_REFUSED = "The zero sequence impedance would be negative"


@dataclass(frozen=True)
class Quantity:
    """``get`` has none if the parameters do not define it, and ``put`` gives the new ones."""

    name: str
    unit: str
    meaning: str
    get: Callable[[Values], float | None]
    put: Callable[[Values, float], dict[str, float]]
    at: str = ""  # the parameter whose base it has


# -- impedances as such


@dataclass(frozen=True)
class _Pair:
    """An impedance: the names of its size, X/R, R and angle, and its parameters."""

    names: tuple[str, str, str, str]
    what: str
    resistance: str
    reactance: str
    unit: str = "Ω"
    windings: int = 0  # 12, 13 or 23

    def read(self, values: Values) -> complex:
        r = values[self.resistance] if not self.windings else _pairs(values)[self.windings]
        return complex(r, values[self.reactance])

    def write(self, values: Values, new: complex) -> dict[str, float]:
        found = {self.reactance: new.imag}
        if not self.windings:
            return found | {self.resistance: new.real}
        if new.real == self.read(values).real:  # not to round the resistances again
            return found
        return found | _windings(values, _pairs(values) | {self.windings: new.real})


def _pairs(values: Values) -> dict[int, float]:
    """The resistances of the pairs of windings, each seen from its first one
    (``Combined3wResistances``)."""
    r1, r2, r3 = (values[name] for name in ("R1", "R2", "R3"))
    v1, v2, v3 = (values[name] for name in ("V1", "V2", "V3"))
    return {12: r1 + (v1 / v2) ** 2 * r2, 13: r1 + (v1 / v3) ** 2 * r3,
            23: r2 + (v2 / v3) ** 2 * r3}  # fmt: skip


def _windings(values: Values, pairs: Mapping[int, float]) -> dict[str, float]:
    """The resistances of the windings (``Winding3wResistances``); some may be negative."""
    v1, v2, v3 = (values[name] for name in ("V1", "V2", "V3"))
    third = pairs[23] * (v1 / v2) ** 2  # at V1
    return {
        "R1": (pairs[12] + pairs[13] - third) / 2,
        "R2": (pairs[12] + third - pairs[13]) / 2 * (v2 / v1) ** 2,
        "R3": (pairs[13] + third - pairs[12]) / 2 * (v3 / v1) ** 2,
    }


def _above_or_zero(new: float) -> None:
    if new < 0:
        raise ValueError("The value must not be negative")


def _direction(z: complex) -> complex:
    """Of length 1. An impedance of 0 becomes a reactance."""
    return z / abs(z) if z else _J


def _put_size(pair: _Pair, values: Values, new: float) -> dict[str, float]:
    _above_or_zero(new)
    return pair.write(values, new * _direction(pair.read(values)))


def _put_size_beside_resistance(pair: _Pair, values: Values, new: float) -> dict[str, float]:
    r = pair.read(values).real
    if new < abs(r):
        raise ValueError("The impedance must not be smaller than its resistance")
    return pair.write(values, complex(r, sqrt(new**2 - r**2)))


def _size_first(z: complex) -> float:
    if not z:
        raise ValueError("Enter the size of the impedance first")
    return abs(z)


def _put_ratio(pair: _Pair, values: Values, new: float) -> dict[str, float]:
    if new <= 0:
        raise ValueError("The ratio of X to R must be above 0")
    size = _size_first(pair.read(values))
    return pair.write(values, size * complex(1, new) / hypot(1, new))


def _put_resistance(pair: _Pair, values: Values, new: float) -> dict[str, float]:
    _above_or_zero(new)
    size = _size_first(pair.read(values))
    if new > size:
        raise ValueError("The resistance must not be larger than its impedance")
    return pair.write(values, complex(new, sqrt(size**2 - new**2)))


def _put_angle(pair: _Pair, values: Values, new: float) -> dict[str, float]:
    if not -90 <= new <= 90:
        raise ValueError("The angle must be from -90 to 90 degrees")
    return pair.write(values, cmath.rect(_size_first(pair.read(values)), radians(new)))


def _ratio(z: complex) -> float | None:
    return z.imag / z.real if z.real else None


def _angle(z: complex) -> float | None:
    return degrees(cmath.phase(z)) if z else None


def _of_pair(pair: _Pair, form: str) -> list[Quantity]:
    size, ratio, resistance, angle = pair.names
    kept = {WITH_RATIO: "X/R stays", WITH_RESISTANCE: "R stays"}.get(form, "the angle stays")
    put = _put_size_beside_resistance if form == WITH_RESISTANCE else _put_size
    found = [Quantity(size, pair.unit, f"{pair.what}; {kept} when it changes",
                      lambda v: abs(pair.read(v)), partial(put, pair), pair.reactance)]  # fmt: skip
    if form == WITH_RATIO:
        found.append(Quantity(ratio, "", f"reactance to resistance; {size} stays",
                              lambda v: _ratio(pair.read(v)), partial(_put_ratio, pair)))
    elif form == WITH_RESISTANCE:
        found.append(Quantity(resistance, pair.unit, f"resistance; {size} stays",
                              lambda v: pair.read(v).real, partial(_put_resistance, pair),
                              pair.reactance))  # fmt: skip
    else:
        found.append(Quantity(angle, "°", f"angle of the impedance; {size} stays",
                              lambda v: _angle(pair.read(v)), partial(_put_angle, pair)))
    return found


_POSITIVE = _Pair(("Z", "X/R", "R", "φ"), "impedance", "R", "X")
_ZERO = _Pair(("Z0", "X0/R0", "R0", "φ0"), "zero sequence impedance", "R0", "X0")
_KM_POSITIVE = _Pair(("Z", "X/R", "R", "φ"), "impedance", "R", "X", "Ω/km")
_KM_ZERO = _Pair(("Z0", "X0/R0", "R0", "φ0"), "zero sequence impedance", "R0", "X0", "Ω/km")
_FEEDER = (
    _Pair(("Z1", "X1/R1", "R1", "φ1"), "positive sequence impedance", "R1", "X1"),
    _Pair(("Z0", "X0/R0", "R0", "φ0"), "zero sequence impedance", "R0", "X0"),
    _Pair(("Z2", "X2/R2", "R2", "φ2"), "negative sequence impedance", "R2", "X2"),
    _Pair(("Zg", "Xg/Rg", "Rg", "φg"), "earthing impedance", "Rg", "Xg"),
)
_THREE = tuple(
    _Pair((f"Z{ij}", f"X{ij}/R{ij}", f"R{ij}", f"φ{ij}"),
          f"impedance between windings {ij // 10} and {ij % 10}, on side {ij // 10}",
          "", reactance, windings=ij)
    for ij, reactance in ((12, "X1"), (13, "X3"), (23, "X2"))
)  # fmt: skip


def _zero_of_pair(pair: _Pair) -> Quantity:
    """The diagram has Z0/Z1, which stays when the impedance changes."""
    i, j = divmod(pair.windings, 10)
    name = f"Z0_{pair.windings}"

    def put(values: Values, new: float) -> dict[str, float]:
        _above_or_zero(new)
        return {name: new / _size_first(pair.read(values))}

    return Quantity(f"Z0({i}-{j})", "Ω", f"zero sequence impedance between windings {i} and {j}, "
                    f"on side {i}", lambda v: v[name] * abs(pair.read(v)), put,
                    pair.reactance)  # fmt: skip


# -- a feeder by its short circuit


def _z(values: Values, sequence: str) -> complex:
    return complex(values[f"R{sequence}"], values[f"X{sequence}"])


def _named(**impedances: complex) -> dict[str, float]:
    found = {}
    for name, z in impedances.items():
        found |= {f"R{name[1]}": z.real, f"X{name[1]}": z.imag}
    return found


def _three_phase(values: Values) -> complex | None:
    z = _z(values, "1")
    return values["Vpp"] / sqrt(3) / z if z else None


def _one_phase(values: Values) -> complex | None:
    z = _around(values) + _z(values, "0")
    return sqrt(3) * values["Vpp"] / z if z else None


def _around(values: Values) -> complex:
    """What is in series with the zero sequence impedance."""
    return _z(values, "1") + _z(values, "2") + 3 * _z(values, "g")


def _zero_for(values: Values, current: float, direction: complex) -> complex | None:
    """The zero sequence impedance in this direction for this current (``Z0InPowerGrid``)."""
    around, size = _around(values), sqrt(3) * values["Vpp"] / current
    along = (around * direction.conjugate()).real
    square = along**2 - abs(around) ** 2 + size**2
    length = sqrt(square) - along if square >= 0 else -1.0
    if length < -1e-9 * size:
        return None
    return max(length, 0.0) * direction


def _keeping_one_phase(values: Values, new: dict[str, float]) -> dict[str, float]:
    """With these changes the size of the one-phase current stays, and X0/R0.

    If no zero sequence impedance has that, it changes as much as the positive sequence one.
    """
    changed = {**values, **new}
    old, current, zero = _z(values, "1"), _one_phase(values), _z(values, "0")
    direction = _direction(zero or _z(changed, "1"))
    found = _zero_for(changed, abs(current), direction) if current else None
    if found is None:
        found = zero * abs(_z(changed, "1")) / abs(old) if old and zero else _z(changed, "1")
    return new | _named(z0=found)


def _above_zero(new: float) -> None:
    if new <= 0:
        raise ValueError("The value must be above 0")


def _voltage_first(values: Values) -> float:
    if values["Vpp"] <= 0:
        raise ValueError("Enter the voltage Vpp first")
    return values["Vpp"]


def _in_fault(values: Values, z: complex, **others: float) -> dict[str, float]:
    return _keeping_one_phase(values, {**others, **_named(z1=z, z2=z)})


def _in_ratios(values: Values, z: complex, **others: float) -> dict[str, float]:
    """The other sequences follow (``Z120``): Z2/Z1, X0/X1 and R0/X0 stay."""
    old, zero = _z(values, "1"), _z(values, "0")
    negative = abs(_z(values, "2")) / abs(old) if old else 1.0
    x0 = z.imag * (zero.imag / old.imag if old.imag else 1.0)
    r0 = x0 * zero.real / zero.imag if zero.imag else zero.real
    return {**others, **_named(z1=z, z2=negative * z, z0=complex(r0, x0))}


_Change = Callable[..., dict[str, float]]


def _put_voltage(change: _Change, values: Values, new: float) -> dict[str, float]:
    _above_zero(new)  # and the three-phase current stays
    z = _z(values, "1") * (new / values["Vpp"] if values["Vpp"] > 0 else 1.0)
    return change(values, z, Vpp=new)


def _put_three_phase_current(change: _Change, values: Values, new: float) -> dict[str, float]:
    _above_zero(new)
    size = _voltage_first(values) / sqrt(3) / new
    return change(values, size * _direction(_z(values, "1")))


def _put_three_phase_power(change: _Change, values: Values, new: float) -> dict[str, float]:
    _above_zero(new)
    size = _voltage_first(values) ** 2 / new
    return change(values, size * _direction(_z(values, "1")))


def _put_three_phase_ratio(change: _Change, values: Values, new: float) -> dict[str, float]:
    if new <= 0:
        raise ValueError("The ratio of X to R must be above 0")
    size = _size_first(_z(values, "1"))
    return change(values, size * complex(1, new) / hypot(1, new))


def _put_three_phase_angle(values: Values, new: float) -> dict[str, float]:
    if not -90 <= new <= 0:
        raise ValueError("The angle of the current must be from -90 to 0 degrees")
    return _in_fault(values, cmath.rect(_size_first(_z(values, "1")), radians(-new)))


def _put_one_phase_current(values: Values, new: float) -> dict[str, float]:
    _above_zero(new)
    voltage = _voltage_first(values)
    found = _zero_for(values, new, _direction(_z(values, "0") or _z(values, "1")))
    if found is None:
        most = sqrt(3) * voltage / abs(_around(values))
        raise ValueError(
            f"{_REFUSED}: with these three-phase values and this earthing the one-phase current "
            f"is at most {most:.5g} A, {sqrt(3) * voltage * most:.5g} VA"
        )
    return _named(z0=found)


def _put_one_phase_power(values: Values, new: float) -> dict[str, float]:
    return _put_one_phase_current(values, new / (sqrt(3) * _voltage_first(values)))


def _put_one_phase_angle(values: Values, new: float) -> dict[str, float]:
    current = _one_phase(values)
    if not current:
        raise ValueError("Enter the one-phase current first")
    zero = sqrt(3) * values["Vpp"] / cmath.rect(abs(current), radians(new)) - _around(values)
    least = -1e-6 * abs(_around(values) + zero)
    if zero.real < least or zero.imag < least:
        raise ValueError(_REFUSED)
    return _named(z0=complex(max(zero.real, 0.0), max(zero.imag, 0.0)))


def _put_zero_ratio(values: Values, new: float) -> dict[str, float]:
    if new <= 0:
        raise ValueError("The ratio of X to R must be above 0")
    current = _one_phase(values)
    found = _zero_for(values, abs(current), complex(1, new) / hypot(1, new)) if current else None
    if found is None:
        raise ValueError(_REFUSED)
    return _named(z0=found)


def _put_earthing(name: str, keep: bool, values: Values, new: float) -> dict[str, float]:
    _above_or_zero(new)
    if not keep:
        return {name: new}
    current = _one_phase(values)
    changed = {**values, name: new}
    zero = _zero_for(changed, abs(current), _direction(_z(values, "0"))) if current else None
    return {name: new} | (_named(z0=zero) if zero is not None else {})


def _put_ratio_to(sequence: str, values: Values, new: float) -> dict[str, float]:
    """Z2/Z1, or X0/X1 with the R0/X0 that there is."""
    _above_or_zero(new)
    one, zero = _z(values, "1"), _z(values, "0")
    _size_first(one)
    if sequence == "2":
        return _named(z2=new * one)
    x0 = new * one.imag
    return _named(z0=complex(x0 * zero.real / zero.imag if zero.imag else zero.real, x0))


def _put_zero_resistance(values: Values, new: float) -> dict[str, float]:
    _above_or_zero(new)
    return {"R0": new * values["X0"]}


def _size_of(current: complex | None) -> float | None:
    return None if current is None else abs(current)


def _power_of(find: Callable[[Values], complex | None], values: Values) -> float | None:
    current = find(values)
    return None if current is None else sqrt(3) * values["Vpp"] * abs(current)


def _feeder_quantities(form: str) -> list[Quantity]:
    change = _in_fault if form == FAULT else _in_ratios
    three = "three-phase short-circuit"
    found = [
        Quantity("Vpp", "V", "voltage, phase to phase; the short-circuit current stays",
                 lambda v: v["Vpp"], partial(_put_voltage, change)),
        Quantity("I3ph", "A", f"{three} current, Vpp/(√3 Z1)",
                 lambda v: _size_of(_three_phase(v)), partial(_put_three_phase_current, change)),
        Quantity("S3ph", "VA", f"{three} power, √3 Vpp I3ph",
                 partial(_power_of, _three_phase), partial(_put_three_phase_power, change)),
        Quantity("X1/R1", "", "positive sequence reactance to resistance",
                 lambda v: _ratio(_z(v, "1")), partial(_put_three_phase_ratio, change)),
    ]  # fmt: skip
    if form == FAULT:
        found += [
            Quantity("φ3ph", "°", f"angle of the {three} current",
                     lambda v: _angle(_three_phase(v) or 0j), _put_three_phase_angle),
            Quantity("I1ph", "A", "one-phase short-circuit current, √3 Vpp/(Z1 + Z2 + Z0 + 3 Zg)",
                     lambda v: _size_of(_one_phase(v)), _put_one_phase_current),
            Quantity("S1ph", "VA", "one-phase short-circuit power, √3 Vpp I1ph",
                     partial(_power_of, _one_phase), _put_one_phase_power),
            Quantity("X0/R0", "", "zero sequence reactance to resistance; I1ph stays",
                     lambda v: _ratio(_z(v, "0")), _put_zero_ratio),
            Quantity("φ1ph", "°", "angle of the one-phase short-circuit current",
                     lambda v: _angle(_one_phase(v) or 0j), _put_one_phase_angle),
        ]  # fmt: skip
    else:
        found += [
            Quantity("Z2/Z1", "", "negative to positive sequence impedance",
                     lambda v: abs(_z(v, "2") / _z(v, "1")) if _z(v, "1") else None,
                     partial(_put_ratio_to, "2")),
            Quantity("X0/X1", "", "zero to positive sequence reactance",
                     lambda v: v["X0"] / v["X1"] if v["X1"] else None,
                     partial(_put_ratio_to, "0")),
            Quantity("R0/X0", "", "zero sequence resistance to reactance",
                     lambda v: v["R0"] / v["X0"] if v["X0"] else None, _put_zero_resistance),
        ]  # fmt: skip
    for name, what in (("Rg", "earthing resistance"), ("Xg", "earthing reactance")):
        found.append(Quantity(name, "Ω", what, lambda v, name=name: v[name],
                              partial(_put_earthing, name, form == FAULT)))
    return found


# -- which there are


def forms_for(kind: str, percent: bool) -> tuple[str, ...]:
    """In which forms the impedances of a component of this kind can be typed."""
    if percent:
        three = (WITH_RATIO, WITH_RESISTANCE, WITH_ANGLE)
        return three if kind in (*TWO_WINDINGS, THREE_WINDINGS) else ()
    if kind == FEEDER:
        return RECTANGULAR, POLAR, FAULT, RATIOS
    return (RECTANGULAR, POLAR) if kind == LINE else ()


def quantities(kind: str, form: str) -> list[Quantity]:
    """Those of a form, in the order of the table."""
    if form == RECTANGULAR or not form:
        return []
    if kind == FEEDER and form != POLAR:
        return _feeder_quantities(form)
    if kind == FEEDER:
        return [one for pair in _FEEDER for one in _of_pair(pair, form)]
    if kind == LINE:
        return [one for pair in (_KM_POSITIVE, _KM_ZERO) for one in _of_pair(pair, form)]
    if kind == THREE_WINDINGS:
        return [one for pair in _THREE
                for one in (*_of_pair(pair, form), _zero_of_pair(pair))]  # fmt: skip
    pairs = (_POSITIVE,) if kind == "Transformator D D" else (_POSITIVE, _ZERO)
    return [one for pair in pairs for one in _of_pair(pair, form)]


def replaced(kind: str, form: str) -> tuple[str, ...]:
    """The parameters that a form has in place of the table's own."""
    if form == RECTANGULAR or not form:
        return ()
    if kind == FEEDER:
        found = "R1", "X1", "R0", "X0", "R2", "X2", "Rg", "Xg"
        return found if form == POLAR else ("Vpp", *found)
    if kind == LINE:
        return "R", "X", "R0", "X0"
    if kind == THREE_WINDINGS:
        return ()
    return ("R", "R0") if form == WITH_RESISTANCE else ()


def possible(kind: str, values: Values) -> bool:
    """Whether the quantities can be calculated at all."""
    return kind != THREE_WINDINGS or all(values[name] > 0 for name in ("V1", "V2", "V3"))
