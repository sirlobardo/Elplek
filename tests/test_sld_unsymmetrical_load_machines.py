"""An unsymmetrical load beside an induction motor and a synchronous generator, with Elplek.

unsymmetrical_load_machines.sld was written by the port and opened in Elplek 0.9945, which
calculated it with the button "Yv=i". The values are those of its result boxes, read phase
by phase with the toolbar button "a/b/c" ("display data of phase a or b or c"); the port's
values were written down before Elplek's were read. Elplek shows the magnitude of the line
voltage at the angle of the phase voltage, the phase currents, and the voltage between earth
and the common point of the load as a phase value. A box rounds to four or five digits; the
limit is half a unit of its last digit.

The unbalance gives both machines a negative-sequence voltage: the generator takes the
current of X2 and the motor that of its own negative-sequence impedance, and the currents of
the three phases differ.
"""

from __future__ import annotations

from math import sqrt
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_initial_state import solve_sld_initial_state

DIAGRAM = (
    Path(__file__).resolve().parents[1]
    / "python-port"
    / "reference-cases"
    / "sld"
    / "unsymmetrical_load_machines.sld"
)
# Elplek's bus voltage, the same in every box (V2 of F1 and G1, V of U1 and Asm1)
BUS = (19966.6 - 19.96j, -9993.8 - 17304.8j, -9976.9 + 17280.8j)
CURRENTS = {
    "F1": (17.42 - 44.96j, -39.18 + 6.516j, 37.63 + 38.56j),
    "G1": (49.97 + 4.532j, -21.03 - 45.91j, -28.94 + 41.37j),
    "U1": (22.25 - 11.56j, -12.61 - 14.82j, 6.233 + 26.49j),
    "Asm1": (45.02 - 28.87j, -47.54 - 24.47j, 2.513 + 53.35j),
}
NEUTRAL = 316.3 + 161.0j  # U1's "Vnr" and "Vni"


def _step(value: float) -> float:
    """The unit of the last digit Elplek shows: one decimal from 1000 on, else four digits."""
    if abs(value) >= 1000:
        return 0.1
    whole = len(str(int(abs(value)))) if abs(value) >= 1 else 1
    return 10.0 ** (whole - 4)


def _close(mine: complex, theirs: complex) -> None:
    for a, b in ((mine.real, theirs.real), (mine.imag, theirs.imag)):
        assert abs(a - b) <= _step(b) / 2 + 1e-9, (mine, theirs)


@pytest.fixture(scope="module")
def state():
    return solve_sld_initial_state(read_sld(DIAGRAM))


@pytest.mark.parametrize("label", ["F1", "G1", "U1", "Asm1"])
def test_bus_voltage(state, label):
    for mine, theirs in zip(state.voltages(label), BUS, strict=True):
        _close(mine * sqrt(3), theirs)


@pytest.mark.parametrize("label", sorted(CURRENTS))
def test_currents(state, label):
    for mine, theirs in zip(state.currents(label), CURRENTS[label], strict=True):
        _close(mine, theirs)


def test_neutral_voltage(state):
    _close(state.neutral_voltage("U1"), NEUTRAL)


def test_machines_take_unequal_currents(state):
    """The negative sequence shows: the three currents of each machine differ."""
    for label in ("G1", "Asm1"):
        sizes = [abs(current) for current in state.currents(label)]
        assert max(sizes) - min(sizes) > 0.05
