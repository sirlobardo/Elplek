"""A transformer with a negative no-load current, compared with Elplek.

In iec_negative_no_load_current.sld two equal D-Y transformers without a nominal power are in
parallel: T1 with Io1 = -0.1 A, which Elplek takes as 0.1 A, and T2 with 0.1 A, which it raises
to 1 A. Elplek 0.9945 calculated a three-phase and a line-to-earth fault at 400 V, both as
IEC 60909 and as dynamic faults (`exports/iec_negative_no_load_current_reports.txt`). The port's
values were written down first.

The IEC 60909 currents agree within half a unit of the last digit. The dynamic ones do so within
1e-4 at 400 V and 4e-3 on the primary side, where Elplek's D-Y equations leave the resistance out
of one of the two and the port has the exact circuit.
"""

from __future__ import annotations

import re
from math import sqrt
from pathlib import Path

import numpy as np
import pytest

from elplek import solve_sld_dynamic_fault
from elplek.sld import read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
REPORTS = CASES / "exports" / "iec_negative_no_load_current_reports.txt"
FAULTS = ("three_phase", "single_line_to_ground")


def _reports() -> dict[tuple[str, str], dict[str, list[str]]]:
    text = REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (\w+): (\w+)\n", text, flags=re.MULTILINE)
    return {
        key: {label: row.split() for label, row in re.findall(r"(?m)^(CT\d) +(.+)$", body)}
        for *key, body in zip(parts[1::3], parts[2::3], parts[3::3], strict=True)
        for key in [tuple(key)]
    }


REPORTED = _reports()


@pytest.fixture(scope="module")
def diagram():
    return read_sld(CASES / "sld" / "iec_negative_no_load_current.sld")


def _beyond(values, shown: list[str]) -> float:
    """How far a row is beyond half a unit of the last digit, relative to its largest current."""
    own = [part for value in values for part in (value.real, value.imag)]
    return max(
        abs(value - float(text)) - 0.5 * 10.0 ** -len(text.partition(".")[2])
        for value, text in zip(own, shown, strict=True)
    ) / max(map(abs, values))


def test_the_reports_are_complete() -> None:
    assert set(REPORTED) == {(name, kind) for name in ("iec", "dynamic") for kind in FAULTS}
    assert all(sorted(rows) == ["CT1", "CT2", "CT3", "CT4"] for rows in REPORTED.values())


@pytest.mark.parametrize("fault_type", FAULTS)
def test_iec_faults(diagram, fault_type: str) -> None:
    result = solve_sld_iec_fault(diagram, fault_type)
    for label, shown in REPORTED["iec", fault_type].items():
        assert _beyond(result[label][0], shown) <= 0, label


@pytest.mark.parametrize("fault_type", FAULTS)
def test_dynamic_faults(diagram, fault_type: str) -> None:
    result = solve_sld_dynamic_fault(diagram, fault_type, times=[0.0])
    for label, shown in REPORTED["dynamic", fault_type].items():
        limit = 4e-3 if label in ("CT1", "CT3") else 1e-4
        assert _beyond(result.currents(label)[0], shown) <= limit, label


def _admittance(no_load: float, of_elplek: bool) -> np.ndarray:
    """T1 or T2 with the equations of `TrafoDYMat`, or as the exact circuit."""
    x, r, ratio = 76.0, 30.0, 400 / 13800
    x11 = sqrt((13800 / sqrt(3) / no_load) ** 2 - r**2)
    x22, x12, r2 = ratio**2 * x11, ratio * (x11 - x / 2), r * ratio**2
    if not of_elplek:
        return np.linalg.inv([[1j * x11, 1j * x12], [1j * x12, r2 + 1j * x22]])
    currents = [[1j * x12, 1j * x22], [0, r2 * x11 + 1j * (x11 * x22 - x12**2)]]
    return np.linalg.solve(currents, np.array([[0, 1], [-x12, x11]], dtype=complex))


def test_the_primary_currents_are_those_of_elpleks_transformer_equations(diagram) -> None:
    result = solve_sld_dynamic_fault(diagram, "three_phase", times=[0.0])
    feeder = 1 / (0.08 + 0.76j)
    for of_elplek in (False, True):
        one, two = _admittance(0.1, of_elplek)[0, 0], _admittance(1.0, of_elplek)[0, 0]
        voltage = 13800 / sqrt(3) * feeder / (feeder + one + two)
        for label, current in (("CT1", one * voltage), ("CT3", two * voltage)):
            if of_elplek:
                shown = REPORTED["dynamic", "three_phase"][label][:2]
                assert _beyond([current], shown) <= 1e-5
            else:
                assert result.currents(label)[0][0] == pytest.approx(current, rel=1e-6)
