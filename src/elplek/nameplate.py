"""The parameters of a feeder or a transformer from the data that a utility or a nameplate gives.

These are the conversions of the window's parameters (`impedance_forms`) for the command line,
without a diagram.
"""

from __future__ import annotations

from collections.abc import Sequence

from . import impedance_forms as forms


def _put(kind: str, form: str, values: dict[str, float], name: str, new: float) -> None:
    quantity = next(one for one in forms.quantities(kind, form) if one.name == name)
    values |= quantity.put(values, new)


def feeder_impedances(
    voltage: float, x_r: float, *, current: float | None = None, power: float | None = None,
    one_phase_current: float | None = None, one_phase_power: float | None = None,
    x0_r0: float | None = None, rg: float = 0.0, xg: float = 0.0,
) -> dict[str, float]:
    """R1, X1, R2 and X2 in ohm, and R0 and X0 if there is a one-phase short circuit.

    The voltage is in V between phases, the currents in A and the powers in VA. Z2 is equal to Z1,
    and there is no factor c of IEC 60909. ``rg`` and ``xg`` earth the neutral, and are not in Z0.
    """
    if (current is None) == (power is None):
        raise ValueError("give the three-phase short-circuit current or power, one of the two")
    if one_phase_current is not None and one_phase_power is not None:
        raise ValueError("give the one-phase short-circuit current or power, not both")
    one_phase = one_phase_current is not None or one_phase_power is not None
    if one_phase != (x0_r0 is not None):
        raise ValueError("the one-phase short circuit and X0/R0 belong together")
    if not one_phase and (rg or xg):
        raise ValueError("the earthing needs the one-phase short circuit")
    if min(rg, xg) < 0:
        raise ValueError("the earthing impedance must not be negative")
    if voltage <= 0:
        raise ValueError("the voltage must be above 0")
    if x_r <= 0 or (x0_r0 is not None and x0_r0 <= 0):
        raise ValueError("the ratio of X to R must be above 0")
    # only the directions of these first impedances matter
    values = {"Vpp": voltage, "R1": 1.0, "X1": x_r, "R2": 1.0, "X2": x_r, "R0": 0.0, "X0": 0.0,
              "Rg": rg, "Xg": xg}  # fmt: skip
    name, given = ("I3ph", current) if power is None else ("S3ph", power)
    _put(forms.FEEDER, forms.FAULT, values, name, given)
    if not one_phase:
        return {key: values[key] for key in ("R1", "X1", "R2", "X2")}
    values |= {"R0": 1.0, "X0": x0_r0}
    if one_phase_power is None:
        _put(forms.FEEDER, forms.FAULT, values, "I1ph", one_phase_current)
    else:
        _put(forms.FEEDER, forms.FAULT, values, "S1ph", one_phase_power)
    return {key: values[key] for key in ("R1", "X1", "R2", "X2", "R0", "X0")}


def _check(name: str, given: Sequence[float] | None, count: int, least: float = 0.0) -> None:
    if given is None:
        return
    if len(given) != count:
        raise ValueError(f"{name}: {count} value{'s' * (count > 1)} needed, not {len(given)}")
    if min(given) < least:
        raise ValueError(f"{name}: a value must not be negative")


def transformer_impedances(
    voltages: Sequence[float], powers: Sequence[float], z: Sequence[float], *,
    x_r: Sequence[float] | None = None, r: Sequence[float] | None = None,
    z0: Sequence[float] | None = None, x0_r0: float | None = None,
) -> dict[str, float]:
    """The parameters of a transformer from its impedances in percent.

    With one voltage, V1, there are two windings, and R, X, R0 and X0 are in ohm of side 1. With
    three voltages the other sequences have a value for each of the pairs 1-2, 1-3 and 2-3, also
    ``powers``, to which the percentages of the pair belong. X1 is the reactance of 1-2 and X3 that
    of 1-3, both at V1, and X2 that of 2-3 at V2, as in the diagram.
    """
    if len(voltages) not in (1, 3):
        raise ValueError("give one voltage, V1, for two windings or three voltages for three")
    count = len(voltages)
    for name, given in (("power", powers), ("Z", z), ("X/R", x_r), ("R", r), ("Z0", z0)):
        _check(name, given, count)
    if (x_r is None) == (r is None):
        raise ValueError("give X/R or R, one of the two")
    if min(*voltages, *powers, *z) <= 0:
        raise ValueError("the voltages, the powers and Z must be above 0")
    if count == 3 and x0_r0 is not None:
        raise ValueError("three windings have only Z0 for each pair, without X0/R0")
    if count == 1 and (z0 is None) != (x0_r0 is None):
        raise ValueError("Z0 and X0/R0 belong together")
    form = forms.WITH_RATIO if r is None else forms.WITH_RESISTANCE
    if count == 1:
        kind, base = "Transformator", voltages[0] ** 2 / powers[0] / 100
        values = dict.fromkeys(("R", "X", "R0", "X0"), 0.0)
        _put(kind, form, values, "Z", z[0] * base)
        _put(kind, form, values, *(("R", r[0] * base) if x_r is None else ("X/R", x_r[0])))
        if z0 is None:
            return {name: values[name] for name in ("R", "X")}
        _put(kind, forms.WITH_RATIO, values, "Z0", z0[0] * base)
        if z0[0]:
            _put(kind, forms.WITH_RATIO, values, "X0/R0", x0_r0)
        return values
    kind = forms.THREE_WINDINGS
    results = ("R1", "R2", "R3", "X1", "X3", "X2")
    ratios = () if z0 is None else ("Z0_12", "Z0_13", "Z0_23")
    values = dict.fromkeys((*results, *ratios), 0.0)
    values |= zip(("V1", "V2", "V3"), voltages)
    for place, pair in enumerate(("12", "13", "23")):
        base = voltages[pair == "23"] ** 2 / powers[place] / 100
        _put(kind, form, values, f"Z{pair}", z[place] * base)
        if x_r is None:
            _put(kind, form, values, f"R{pair}", r[place] * base)
        else:
            _put(kind, form, values, f"X{pair}/R{pair}", x_r[place])
        if z0 is not None:
            _put(kind, form, values, f"Z0({pair[0]}-{pair[1]})", z0[place] * base)
    return {name: values[name] for name in (*results, *ratios)}
