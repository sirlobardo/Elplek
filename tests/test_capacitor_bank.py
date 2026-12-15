from __future__ import annotations

import dataclasses
from math import pi
from pathlib import Path

import pytest

from elplek.capacitor_bank import capacitor_bank, capacitor_bank_parameters
from elplek.sld import read_sld

GAI = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases" / "sld"

# Elplek 0.995, "Shunt Capacitor Calculator", its default values (7620 V, 200e3 VA, 2 in
# parallel, 4 in series, 44000 V) and these changes, as the window shows the results, in
# its order: C, I and V of one capacitor, V in %, I, C and Z of one branch, I and VA of one
# step and of the bank, the neutral current and the overvoltage in %.
ELPLEK = {
    "wye": (
        {},
        (10.964e-6, 26.247, 6.3509e3, 83.345, 43.75, 5.482e-6, 580.64, 43.75, 3.3342e6,
         43.75, 3.3342e6, None, None),
    ),
    "delta, 60 Hz, 3 steps": (
        {"connection": "delta", "frequency": 60, "steps": 3},
        (9.1367e-6, 26.247, 11e3, 144.36, 75.778, 4.5683e-6, 580.64, 131.25, 10.003e6,
         393.75, 30.008e6, None, None),
    ),
    "two wyes, one faulted": (
        {"connection": "two_wyes", "steps": 3, "faulted": 1},
        (10.964e-6, 26.247, 6.3509e3, 83.345, 43.75, 5.482e-6, 580.64, 87.501, 6.6685e6,
         262.5, 20.005e6, 4.5259, 137.95),
    ),
    "two wyes, all faulted": (
        {"connection": "two_wyes", "steps": 3, "faulted": 2},
        (10.964e-6, 26.247, 6.3509e3, 83.345, 43.75, 5.482e-6, 580.64, 87.501, 6.6685e6,
         262.5, 20.005e6, 26.25, 400.05),
    ),
    "two earthed wyes": (
        {"connection": "two_earthed_wyes", "steps": 3},
        (10.964e-6, 26.247, 6.3509e3, 83.345, 43.75, 5.482e-6, 580.64, 87.501, 6.6685e6,
         262.5, 20.005e6, None, None),
    ),
}  # fmt: skip


@pytest.mark.parametrize("case", ELPLEK)
def test_reproduces_elplek(case: str) -> None:
    """Elplek shows five significant digits, without the zeros at the end."""
    changes, shown = ELPLEK[case]
    result = dataclasses.astuple(capacitor_bank(**changes))
    for value, expected in zip(result, shown, strict=True):
        if expected is None:
            assert value is None
        else:
            assert float(f"{value:.5g}") == pytest.approx(expected, rel=1e-12)


def test_wrong_values() -> None:
    with pytest.raises(ValueError, match="connection"):
        capacitor_bank(connection="star")
    with pytest.raises(ValueError, match="50 or 60"):
        capacitor_bank(frequency=16.7)
    with pytest.raises(ValueError, match="above 0"):
        capacitor_bank(steps=0)
    with pytest.raises(ValueError, match="two connected wyes"):
        capacitor_bank(faulted=1)
    with pytest.raises(ValueError, match="in parallel"):  # Elplek shows "?"
        capacitor_bank(connection="two_wyes", faulted=3)


def test_parameters_of_a_capacitor_in_a_diagram() -> None:
    diagram = read_sld(GAI / "gai_2021_fig6.sld")
    component = diagram.components[0]
    capacitor = dataclasses.replace(
        component, symbol="Capacitor", kind="Capacitor", label="C9",
        parameters=(2e-6, 3.0, 2.0, 1000.0, 1.0, 0.0, 0.0, 0.0, 0.0),
    )  # fmt: skip
    diagram = dataclasses.replace(diagram, components=(capacitor, *diagram.components[1:]))
    found = capacitor_bank_parameters(diagram, "C9")
    assert found == pytest.approx({
        "voltage": 1000.0, "reactive_power": 2 * pi * diagram.frequency * 2.0,
        "parallel": 3.0, "series": 2.0, "frequency": diagram.frequency,
    })  # fmt: skip
    capacitor_bank(**found)
    other = next(c.label for c in diagram.components if c.label not in ("", "C9"))
    with pytest.raises(ValueError, match="not a capacitor"):
        capacitor_bank_parameters(diagram, other)
