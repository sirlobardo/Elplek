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
"""

from __future__ import annotations

import cmath
import warnings
from decimal import Decimal
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_load_flow import solve_sld_load_flow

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
_PHASE_VOLTAGE = cmath.rect(1, -cmath.pi / 6)


@pytest.fixture(scope="module")
def result():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return solve_sld_load_flow(read_sld(SLD))


@pytest.mark.parametrize("key", list(SHOWN), ids=lambda key: " ".join(map(str, key)))
def test_the_load_flow_reproduces_elplek(result, key) -> None:
    label, quantity, side = key
    state = result[label]
    if quantity == "current":
        value = state.currents[side]
    elif quantity == "voltage":
        value = state.voltages[side] * _PHASE_VOLTAGE
    else:
        value = state.internal_voltage * _PHASE_VOLTAGE
    for part, shown in zip((value.real, value.imag), SHOWN[key], strict=True):
        step = float(Decimal(1).scaleb(Decimal(shown).as_tuple().exponent))
        assert abs(part - float(shown)) <= step / 2 + 1e-5 * abs(value), (part, shown)


@pytest.mark.parametrize(
    ("label", "shown"), [("F1", 3.0234e6 + 3.4615e6j), ("G1", 2e6 - 7.1316e5j)]
)
def test_the_powers_agree_with_elplek(result, label: str, shown: complex) -> None:
    power = result[label].powers[0]
    for part, value in ((power.real, shown.real), (power.imag, shown.imag)):
        assert abs(part - value) <= 5e-5 * abs(shown), (part, value)
