"""Parallel tap changers at their limits, and isolated parts, against Elplek.

lf_parallel_tap_limits.sld was written by the port. Four pairs of parallel transformers are
on the 20 kV bus of a feeder, each pair with a load of its own. With tap changers these taps
end at a limit: that of TA2, which follows TA1; that of TB1, which TB2 follows; and those of
TC1 and TC2. That of TD2 is at its lower limit after the first step and leaves it again, as it
follows TD1. The file also has a generator G1
with nothing connected, a generator G2 with an unloaded transformer TG, a load L1 without
supply and a load L2 behind an open breaker.

Elplek 0.9945 opened it and ran its four calculations, and those with tap changers again after
"tapmax" of TD2 was changed on the screen from 1.04 to 1.03; the file was not saved.
`exports/lf_parallel_tap_limits_reports.txt` has the reports. The port's values were written
down first. The taps and the results without tap changers agreed. With tap changers the
currents of TB1 and TB2 were up to 0.02 A too far, until the port put the 0.001j ohm of
`TapDeriv` behind the sources; 0.009 A in 128 A are left. Elplek calculates in single
precision, and with that network solved so in a trial 0.003 A were left.
"""

from __future__ import annotations

import re
from cmath import rect
from dataclasses import replace
from math import pi
from pathlib import Path

import pytest

from elplek import elplek_tap_changer
from elplek.sld import read_sld
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
CALCULATIONS = {
    "load flow": {},
    "load flow with tap changers": {"tap_changers": True},
    "output voltages": {"calculation": "output_voltages"},
    "output voltages with tap changers": {
        "calculation": "output_voltages",
        "tap_changers": True,
    },
}
LOWER = ", TD2 tapmax 1.03"
CALCULATIONS |= {name + LOWER: how for name, how in CALCULATIONS.items() if "tap" in name}
WITH_TAPS = [name for name in CALCULATIONS if "tap" in name]
# the component and the terminal at each voltmeter and current transformer
VOLTAGES = {
    "VA": ("LA", 0), "VB": ("LB", 0), "VC": ("LC", 0), "VD": ("LD", 0),
    "VG1": ("G1", 0), "VT": ("TG", 1), "VL1": ("L1", 0), "VL2": ("L2", 0),
}  # fmt: skip
CURRENTS = {
    **{f"C{pair}{unit}": (f"T{pair}{unit}", 1) for pair in "ABCD" for unit in (1, 2)},
    "CG1": ("G1", 0), "CG2": ("G2", 0), "CL1": ("L1", 0), "CL2": ("L2", 0),
}  # fmt: skip
SHOWN_AS_ZERO = 0.1  # A, ``smalcur`` of ``OutputCurrents``


def _reports() -> dict[str, str]:
    # Git may check the file out with CRLF
    path = CASES / "exports" / "lf_parallel_tap_limits_reports.txt"
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (.+)\n", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


REPORTED = _reports()


def _half_unit(shown: str) -> float:
    digits, _, exponent = shown.partition("E")
    return 0.5 * 10.0 ** (int(exponent or 0) - len(digits.partition(".")[2]))


def _rows(report: str, labels) -> dict[str, list[str]]:
    rows = [line.split() for line in report.splitlines()]
    found = {row[0]: row[1:] for row in rows if row and row[0] in labels}
    assert list(found) == list(labels)
    return found


def _solve(name: str):
    diagram = read_sld(CASES / "sld" / "lf_parallel_tap_limits.sld")
    if name.endswith(LOWER):
        transformer = diagram.find("TD2")
        values = list(transformer.parameters)
        values[SLD_PARAMETERS[transformer.kind][0].index("tmax")] = 1.03
        changed = replace(transformer, parameters=tuple(values))
        components = [changed if c is transformer else c for c in diagram.components]
        diagram = replace(diagram, components=tuple(components))
    return solve_sld_load_flow(diagram, **CALCULATIONS[name])


@pytest.fixture(scope="module")
def results():
    return {name: _solve(name) for name in CALCULATIONS}


def _check(phase_a: complex, shown: list[str], relative: float, zero: float) -> None:
    phases = [phase_a * rect(1, -2 * pi / 3 * phase) for phase in range(3)]
    parts = [part for value in phases for part in (value.real, value.imag)]
    for part, digits in zip(parts, shown, strict=True):
        if digits == "0":
            assert abs(part) < zero
        else:
            assert abs(part - float(digits)) <= _half_unit(digits) + relative * abs(phase_a)


@pytest.mark.parametrize("name", CALCULATIONS)
def test_the_voltages_are_those_of_elplek(results, name):
    for label, shown in _rows(REPORTED[name], VOLTAGES).items():
        component, terminal = VOLTAGES[label]
        # the report has sqrt(3) times the voltage to earth, at its angle
        voltage = results[name][component].voltages[terminal] * rect(1, -pi / 6)
        _check(voltage, shown, 2e-6, 1e-3)


@pytest.mark.parametrize("name", CALCULATIONS)
def test_the_currents_are_those_of_elplek(results, name):
    relative = 1e-4 if name in WITH_TAPS else 2e-6
    for label, shown in _rows(REPORTED[name], CURRENTS).items():
        component, terminal = CURRENTS[label]
        _check(results[name][component].currents[terminal], shown, relative, SHOWN_AS_ZERO)


@pytest.mark.parametrize("name", WITH_TAPS)
def test_the_taps_are_those_of_elplek(results, name):
    result = results[name]
    transformers = [result.data.diagram.components[i] for i in result.data.transformer_indices]
    taps = {c.label: tap for c, tap in zip(transformers, result.taps, strict=True)}
    for label, (ratio, percent) in _rows(REPORTED[name], taps).items():
        assert abs(1 / (1 + taps[label]) - float(ratio)) <= 0.0005 + 1e-9
        assert abs(100 * taps[label] - float(percent.rstrip("%"))) <= 0.005 + 1e-9


def _at_limit(result) -> dict[str, int]:
    """The taps at the smallest (-1) or largest (1) value; TG has no range."""
    found = {}
    for changer, tap in zip(result.data.tap_changers, result.taps, strict=True):
        smallest, largest = changer.limits
        if smallest < largest and tap in (smallest, largest):
            found[changer.name] = 1 if tap == largest else -1
    return found


@pytest.mark.parametrize("name", WITH_TAPS)
def test_the_taps_at_a_limit(results, name, monkeypatch):
    upper = {"TA2": 1, "TB1": 1, "TC1": 1, "TC2": 1}
    assert _at_limit(results[name]) == upper
    assert results[name].tap_load_flow.converged
    assert results[name].tap_load_flow.parallel_to == (None, 0, None, 2, None, 4, None, 6, None)
    # TD2 has left its lower limit, where the first step put it
    monkeypatch.setattr(elplek_tap_changer, "MAX_TAP_ITERATIONS", 1)
    assert _at_limit(_solve(name)) == {**upper, "TD2": -1}
