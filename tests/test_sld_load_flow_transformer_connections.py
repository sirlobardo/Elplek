"""Load flow with D-Y and D-D transformers, fixed taps and parallel units.

lf_transformer_connections.sld has a 20 kV feeder F1 on a bus with three branches:

- T1, a D-Y transformer of 20/6 kV with a fixed tap of +2.5 % and "+30?" = 1, feeding Ld1;
- T2, two D-D units of 20/6 kV with a fixed tap given in volts (19500 V), feeding Ld2 and a
  bank C1 of three capacitors in parallel to earth;
- TL1, a line of 10 km with Ld3 at its middle (s1 = 0.3) and a generator G1 of two units at
  its end.

The file was written by the port and read by Elplek 0.9945 with the load scenario "none".
The values are those of the boxes that a double click on each component opens after the
load flow: phase a in rectangular form, with the size of the line voltage and the angle of
the phase voltage, so that the port's voltages are turned by -30 degrees here. They were
copied with the digits shown. The port is within half a unit of the last digit, or within
1e-5 of the size of the value: the imaginary part of T2's secondary voltage is -34.26 V for
-34.29 V shown, and the real part of C1's current 0.3729 A for 0.3731 A. The powers are
within the tolerance of `compare_sld_load_flow.py`, 5e-5 of their size.

Then T1's "+30?" was set to 5 and TL1 given three parallel units on Elplek's screen, without
saving, and the load flow was read again (`CHANGED`). With two units Elplek said "load flow
did not converge", and the port does not converge in its 25 iterations either: the
correction of G1's internal voltage changes its sign every iteration and grows.

Last, with one unit of TL1 again, T1's "+30?" was set on the screen to 3, 7, 9 and 11, leads
of 90, 210, 270 and 330 degrees (`LEADS`); only T1's secondary turns. With 2, a lead of 60
degrees that no wye-delta transformer has, Elplek showed "Warnings in T1" and still calculated
the secondary turned by 60 degrees (3097.5 + j5269.4 V); the port refuses it.
"""

from __future__ import annotations

import cmath
import warnings
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_symbols import SLD_PARAMETERS

SLD = (
    Path(__file__).resolve().parents[1]
    / "python-port"
    / "reference-cases"
    / "sld"
    / "lf_transformer_connections.sld"
)

# (label, quantity, side): Elplek's real and imaginary parts as shown
SHOWN = {
    ("T1", "voltage", 1): ("5317.2", "3014.7"),
    ("T1", "current", 0): ("49.13", "-31.98"),
    ("T1", "current", 1): ("188.8", "-7.373"),
    ("T2", "voltage", 1): ("6133.1", "-34.29"),
    ("T2", "current", 0): ("69.33", "-33.98"),
    ("T2", "current", 1): ("225.3", "-104.0"),
    ("C1", "current", 0): ("0.3731", "66.75"),
    ("TL1", "voltage", 1): ("19995.4", "430.6"),
    ("TL1", "current", 0): ("-31.19", "-33.96"),
    ("TL1", "current", 1): ("-57.28", "-21.83"),
    ("G1", "internal", 0): ("19264.1", "2424.2"),
    ("G1", "current", 0): ("57.28", "21.83"),
    ("F1", "internal", 0): ("20075.3", "53.54"),
    ("F1", "current", 0): ("87.28", "-99.92"),
}
# with "+30?" = 5 at T1 and three parallel units of TL1
CHANGED = {
    ("T1", "voltage", 1): ("-5269.4", "3097.5"),
    ("T1", "current", 0): ("49.13", "-31.98"),
    ("T1", "current", 1): ("-88.00", "167.2"),
    ("TL1", "voltage", 1): ("19999.5", "143.9"),
    ("TL1", "current", 0): ("-31.56", "-33.37"),
    ("G1", "internal", 0): ("19267.1", "2148.0"),
    ("G1", "current", 0): ("57.58", "21.86"),
    ("F1", "internal", 0): ("20074.8", "53.33"),
    ("F1", "current", 0): ("86.90", "-99.34"),
}
# T1's secondary with other values of "+30?" and one unit of TL1
LEADS = {
    3: {("T1", "voltage", 1): ("47.83", "6112.2"), ("T1", "current", 1): ("100.8", "159.8")},
    7: {("T1", "voltage", 1): ("-5317.2", "-3014.7"), ("T1", "current", 1): ("-188.8", "7.373")},
    9: {("T1", "voltage", 1): ("-47.83", "-6112.2"), ("T1", "current", 1): ("-100.8", "-159.8")},
    11: {("T1", "voltage", 1): ("5269.4", "-3097.5"), ("T1", "current", 1): ("88.00", "-167.2")},
}
_PHASE_VOLTAGE = cmath.rect(1, -cmath.pi / 6)


def _changed(lead: float, units: float):
    diagram = read_sld(SLD)
    changes = {"T1": ("+30?", lead), "TL1": ("parall", units)}
    components = []
    for component in diagram.components:
        if component.label in changes:
            name, value = changes[component.label]
            values = list(component.parameters)
            values[SLD_PARAMETERS[component.kind][0].index(name)] = float(value)
            component = replace(component, parameters=tuple(values))
        components.append(component)
    return replace(diagram, components=tuple(components))


def _solve(diagram):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return solve_sld_load_flow(diagram)


@pytest.fixture(scope="module")
def result():
    return _solve(read_sld(SLD))


def _check(result, key, shown) -> None:
    label, quantity, side = key
    state = result[label]
    if quantity == "current":
        value = state.currents[side]
    elif quantity == "voltage":
        value = state.voltages[side] * _PHASE_VOLTAGE
    else:
        value = state.internal_voltage * _PHASE_VOLTAGE
    for part, digits in zip((value.real, value.imag), shown, strict=True):
        step = float(Decimal(1).scaleb(Decimal(digits).as_tuple().exponent))
        assert abs(part - float(digits)) <= step / 2 + 1e-5 * abs(value), (part, digits)


@pytest.mark.parametrize("key", list(SHOWN), ids=lambda key: " ".join(map(str, key)))
def test_the_load_flow_reproduces_elplek(result, key) -> None:
    _check(result, key, SHOWN[key])


@pytest.mark.parametrize("key", list(CHANGED), ids=lambda key: " ".join(map(str, key)))
def test_a_lead_of_150_degrees_and_parallel_lines_reproduce_elplek(key) -> None:
    _check(_solve(_changed(5, 3)), key, CHANGED[key])


@pytest.mark.parametrize("lead", sorted(LEADS))
def test_other_leads_of_t1_reproduce_elplek(lead) -> None:
    result = _solve(_changed(lead, 1))
    for key, shown in LEADS[lead].items():
        _check(result, key, shown)
    _check(result, ("T1", "current", 0), SHOWN[("T1", "current", 0)])


def test_a_lead_that_no_wye_delta_transformer_has_is_refused() -> None:
    """Elplek warns and calculates; the port does not."""
    with pytest.raises(ValueError, match="2.0 is not a phase shift of a wye-delta transformer"):
        _solve(_changed(2, 1))


def test_the_changed_powers_agree_with_elplek() -> None:
    result = _solve(_changed(5, 3))
    for label, shown in (("F1", 3.0104e6 + 3.4412e6j), ("G1", 2e6 - 7.4296e5j)):
        power = result[label].powers[0]
        for part, value in ((power.real, shown.real), (power.imag, shown.imag)):
            assert abs(part - value) <= 5e-5 * abs(shown), (label, part, value)


def test_two_parallel_lines_do_not_converge_in_elplek_either() -> None:
    with pytest.raises(ValueError, match="did not converge"):
        solve_sld_load_flow(_changed(5, 2), elplek_only=True)


@pytest.mark.parametrize(
    ("label", "shown"), [("F1", 3.0234e6 + 3.4615e6j), ("G1", 2e6 - 7.1316e5j)]
)
def test_the_powers_agree_with_elplek(result, label: str, shown: complex) -> None:
    power = result[label].powers[0]
    for part, value in ((power.real, shown.real), (power.imag, shown.imag)):
        assert abs(part - value) <= 5e-5 * abs(shown), (part, value)
