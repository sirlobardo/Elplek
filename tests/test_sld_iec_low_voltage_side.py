"""IEC 60909 faults on the low-voltage side of D-Y transformers, with Elplek.

iec_low_voltage_side.sld was written by the port. A 13.8 kV bus B1 feeds two D-Y
transformers: T1 of 1 MVA to the 400 V bus B2, its wye solidly earthed, and T2 of 300 kVA
to B3, with "+30?" = 1, a system voltage of 380 V and 0.01 + j0.02 ohm in the neutral. A
cable of 120 m goes from B2 to B4, and each low-voltage bus has a motor. Elplek 0.9945
opened it and calculated, with the button "IEC 60909", the four fault types on B2 and
a three-phase and a line-to-earth fault on B4, B3 and B1; the short circuit was dragged on
the screen and the file was not saved.

`exports/iec_low_voltage_side_reports.txt` has Elplek's reports, copied from its report
window. The port's values were written down before they were read. They agree within half a
unit of the last digit shown and 3.4e-5 of the largest current in the row, Ip and Ib as well.

What is left comes from the single precision of ``Trafoimp``, which holds the inductances of
a transformer in it and takes the leakage reactance as a small difference of them. With the
inductances rounded as there, 3 of the 380 values are beyond half a unit instead of 26, by
1.1e-5 at most. The port keeps double precision.

The motors' output P was written as 1 or 2 W by mistake. IEC 60909 faults do not use it, but
the file is not fit for a load flow or a dynamic fault; it is kept as Elplek read it.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import replace
from math import pi, sqrt
from pathlib import Path

import numpy as np
import pytest

from elplek import elplek_iec60909
from elplek.elplek_iec60909 import IecTransformer
from elplek.sld import read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "iec_low_voltage_side.sld"
REPORTS = CASES / "exports" / "iec_low_voltage_side_reports.txt"
FAULT_TYPES = {
    "three_phase": "three_phase",
    "line_to_line": "line_to_line_ab",
    "single_line_to_ground": "single_line_to_ground",
    "double_line_to_ground": "double_line_to_ground_ab",
}
CURRENT_TRANSFORMERS = ("CT1", "CT2", "CT3", "CT4", "CT5")
NUMBER = re.compile(r"-?(\d+)(?:\.(\d+))?(?:E([-+]?\d+))?$")
RELATIVE = 4e-5


def _reports() -> dict[tuple[str, str], str]:
    # Git may check the file out with CRLF
    text = REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== fault on (\w+): (\w+)\n", text, flags=re.MULTILINE)
    return {(bus, name): body for bus, name, body in zip(parts[1::3], parts[2::3], parts[3::3])}


REPORTED = _reports()


def _half_unit(shown: str) -> float:
    match = NUMBER.match(shown)
    assert match, shown
    return 10.0 ** (int(match.group(3) or 0) - len(match.group(2) or "")) / 2


def _shown(report: str) -> dict[str, list[str]]:
    """The fault current, that of each current transformer, Ip and Ib."""
    lines = report.splitlines()
    first = next(n for n, line in enumerate(lines) if "of the short circuit(s)" in line)
    rows = {"fault": lines[first + 2].split()}
    for line in lines:
        words = line.split()
        if len(words) == 7 and words[0] in CURRENT_TRANSFORMERS:
            rows[words[0]] = words[1:]
    for label in ("Ip", "Ib"):
        rows[label] = [re.search(rf"{label} =\s*(\S+)", report).group(1)]
    return rows


def _beyond_half_a_unit(diagram, key) -> list[float]:
    """How far each value is beyond half a unit, relative to the largest current in its row."""
    bus, name = key
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fault = solve_sld_iec_fault(diagram, FAULT_TYPES[name], fault_at=bus)
    currents = {"fault": fault.solution.fault.phase_currents}
    currents.update({label: fault[label][0] for label in CURRENT_TRANSFORMERS})
    mine = {k: [p for i in row for p in (i.real, i.imag)] for k, row in currents.items()}
    largest = {label: max(map(abs, row)) for label, row in currents.items()}
    for label, value in (
        ("Ip", fault.solution.peak_current),
        ("Ib", fault.solution.breaking_current),
    ):
        mine[label], largest[label] = [value], value
    shown = _shown(REPORTED[key])
    assert sorted(shown) == sorted(mine)
    return [
        max(0.0, abs(value - float(digits)) - _half_unit(digits) - 1e-9) / largest[label]
        for label, row in shown.items()
        for value, digits in zip(mine[label], row, strict=True)
    ]


@pytest.fixture(scope="module")
def diagram():
    return read_sld(DIAGRAM)


def test_the_reports_are_those_expected():
    others = [(bus, name) for bus in ("B1", "B3", "B4") for name in list(FAULT_TYPES)[::2]]
    assert sorted(REPORTED) == sorted(others + [("B2", name) for name in FAULT_TYPES])


@pytest.mark.parametrize("key", sorted(REPORTED), ids=lambda key: " ".join(key))
def test_currents_reproduce_elplek(diagram, key):
    assert max(_beyond_half_a_unit(diagram, key)) <= RELATIVE


def test_the_output_of_the_motors_is_not_used(diagram):
    components = [
        replace(c, parameters=(*c.parameters[:6], c.parameters[1], *c.parameters[7:]))
        if c.kind.startswith("Asynchronous")
        else c
        for c in diagram.components
    ]
    changed = replace(diagram, components=tuple(components))
    for key in REPORTED:
        assert _beyond_half_a_unit(changed, key) == _beyond_half_a_unit(diagram, key)


def test_c_is_that_of_low_voltage(diagram, monkeypatch):
    """With c = 1.1 at 400 V no fault agrees, nor on B1, where only KT uses it."""
    monkeypatch.setattr(elplek_iec60909, "iec_voltage_factor", lambda voltage: 1.1)
    for key in REPORTED:
        assert max(_beyond_half_a_unit(diagram, key)) > 10 * RELATIVE, key


def _single_precision(self, sequence, factor, peak, shifted):
    """``IecTransformer.admittance`` of a D-Y transformer with the inductances of ``Trafoimp``."""

    def single(value):
        return float(np.float32(value))

    omega = 2 * pi * 50
    v1, v2 = self.from_voltage, self.to_voltage
    resistance = single(factor * self.impedance.real)
    no_load = single(0.57735 * v1 / single(self.magnetizing_current))
    first = single(sqrt(no_load**2 - resistance**2) / omega)
    l22 = single(v2**2 * first / v1**2)
    l11 = single(3 * first)
    half = single(single(factor * self.impedance.imag) * sqrt(3) / (2 * omega))
    l12 = single((l11 - single(half * sqrt(3))) * sqrt(l22 / l11))
    omega *= 0.4 if peak else 1.0
    x11, x22, x12 = omega * l11 / 3, omega * l22, omega * l12 / sqrt(3)
    leakage = x11 * x22 - x12**2
    ratio = v2 / v1
    if sequence == "zero":
        combined = factor * self.zero.real * ratio**2
        combined += 1j * self.zero.imag / self.impedance.imag * leakage / x11
        return np.diag([1e-6, 1 / (combined + 3 * self.to_neutral)])
    currents = [[1j * x12, 1j * x22], [0, resistance * ratio**2 * x11 + 1j * leakage]]
    result = np.linalg.solve(np.array(currents), np.array([[0, 1], [-x12, x11]], dtype=complex))
    if shifted:
        turn = np.exp(1j * self.clock * pi / 6 * (1 if sequence == "positive" else -1))
        result = result * np.array([[1, turn], [1 / turn, 1]])
    return result


def test_the_rest_is_the_single_precision_of_the_inductances(diagram, monkeypatch):
    def beyond():
        return [value for key in REPORTED for value in _beyond_half_a_unit(diagram, key) if value]

    assert len(beyond()) > 20
    monkeypatch.setattr(IecTransformer, "admittance", _single_precision)
    rest = beyond()
    assert len(rest) <= 3
    assert max(rest) < 1.2e-5
