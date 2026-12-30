"""Loads with a negative VA or pf, read from Elplek 0.9945 on 29 December 2026.

`negative_loads.sld` has a load of 6 MVA and pf 0.8 (CP), of -4 MVA and 0.6 (CN), of -5 MVA and
-0.7 (CC) and of 3 MVA and -0.9 (CG), each behind a current transformer, on a 20 kV bus. The
short circuit is at the end of a line behind it. Elplek calculated the fault although it said
"The generating PQ bus LC cannot be used in this calculation".
"""

from __future__ import annotations

from cmath import rect
from dataclasses import replace
from math import floor, log10, pi
from pathlib import Path

import pytest

from elplek import cli
from elplek.sld import read_sld
from elplek.sld_all_buses import solve_sld_superposition_all_buses
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_initial_state import solve_sld_initial_state
from elplek.sld_load_flow import NegativeLoadWarning, solve_sld_load_flow
from elplek.sld_load_flow_currents import sld_load_flow_current
from elplek.sld_open_line import solve_sld_open_line_fault
from elplek.sld_sequence_impedances import solve_sld_sequence_impedances

FILE = (
    Path(__file__).resolve().parents[1]
    / "python-port" / "reference-cases" / "sld" / "negative_loads.sld"
)  # fmt: skip

# real and imaginary parts of Ia, Ib and Ic, of the short circuit (None) and the transformers
NOMINAL = {
    None: ("575.1", "-1365", "-1470", "184.4", "894.5", "1181"),
    "CP": ("23.72", "-33.4", "-40.79", "-3.839", "17.07", "37.24"),
    "CN": ("-8.944", "25.8", "26.82", "-5.156", "-17.88", "-20.65"),
    "CC": ("10.41", "32.51", "22.95", "-25.27", "-33.36", "-7.242"),
    "CG": ("-6.246", "-19.51", "-13.77", "15.16", "20.02", "4.345"),
}
LOAD_FLOW = {
    "CP": ("136.9", "-107.3", "-161.3", "-64.94", "24.44", "172.2"),
    "CN": ("-67.59", "94.2", "115.4", "11.44", "-47.78", "-105.6"),
    "CC": ("103.6", "101.3", "35.95", "-140.4", "-139.6", "39.06"),
    "CG": ("-79.04", "-36.25", "8.127", "86.57", "70.91", "-50.32"),
}
OLD_INITIAL_STATE = {
    None: ("609", "-1326", "-1452", "135.4", "843.5", "1190"),
    "CP": ("24.6", "-32.4", "-40.36", "-5.1", "15.76", "37.5"),
    "CN": ("-9.693", "25.33", "26.78", "-4.27", "-17.09", "-21.06"),
    "CC": ("29.46", "16.77", "-0.2098", "-33.9", "-29.25", "17.13"),
    "CG": ("-20.04", "-3.502", "6.986", "19.1", "13.05", "-15.6"),
}


def beyond(currents, shown) -> float:
    """The largest difference beyond half a unit of the fourth digit, relative to the current."""
    parts = [part for value in currents for part in (value.real, value.imag)]
    worst = 0.0
    for value, text in zip(parts, shown, strict=True):
        read = float(text)
        half = 0.5 * 10 ** (floor(log10(abs(read))) - 3)
        worst = max(worst, (abs(value - read) - half) / abs(currents[0]))
    return worst


@pytest.fixture
def example():
    return read_sld(FILE)


def check_fault(fault, readings) -> None:
    for label, shown in readings.items():
        currents = fault.fault_currents[0] if label is None else fault.currents(label)[0]
        assert beyond(currents, shown) < 2e-5, label


def test_fault_from_the_nominal_state(example) -> None:
    with pytest.warns(NegativeLoadWarning, match="^LN, LC: a load with a negative VA"):
        fault = solve_sld_dynamic_fault(example)
    check_fault(fault, NOMINAL)


def test_load_flow(example, recwarn) -> None:
    result = solve_sld_load_flow(example)
    for label, shown in LOAD_FLOW.items():
        current = sld_load_flow_current(result, label)
        currents = [current * rect(1, -2 * pi / 3 * phase) for phase in range(3)]
        assert beyond(currents, shown) < 2e-5, label
    assert not [one for one in recwarn if one.category is NegativeLoadWarning]


def test_fault_from_the_load_flow(example) -> None:
    flow = solve_sld_load_flow(example)
    with pytest.warns(NegativeLoadWarning):
        fault = solve_sld_dynamic_fault(example, load_flow=flow)
    check_fault(fault, OLD_INITIAL_STATE)


@pytest.mark.parametrize(
    "solve",
    [
        solve_sld_initial_state,
        solve_sld_sequence_impedances,
        solve_sld_superposition_all_buses,
        lambda diagram: solve_sld_superposition_all_buses(
            diagram, load_flow=solve_sld_load_flow(diagram)
        ),
    ],
)
def test_other_calculations_tell_of_them(example, solve) -> None:
    with pytest.warns(NegativeLoadWarning):
        solve(example)


def test_open_line_tells_of_them() -> None:
    diagram = read_sld(FILE.with_name("open_line_load_flow.sld"))
    changed = tuple(
        replace(c, parameters=(-abs(c["VA"]), *c.parameters[1:])) if c.kind == "Load" else c
        for c in diagram.components
    )
    with pytest.warns(NegativeLoadWarning):
        solve_sld_open_line_fault(replace(diagram, components=changed), 1)


def test_command_line_tells_of_them_once(capsys) -> None:
    assert cli.main(["fault", str(FILE)]) == 0
    assert capsys.readouterr().err.count("LN, LC: a load with a negative VA") == 1
