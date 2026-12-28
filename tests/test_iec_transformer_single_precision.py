"""What is left of the differences in IEC 60909 faults with Elplek's inductances in 32 bits.

`Trafoimp` holds the inductances L11, L22 and L12 of a two-winding transformer in single
precision, and the matrix procedures take the leakage reactance from `L11*L22 - L12*L12`. The
no-load reactance is up to some thousand times the leakage reactance, so the rounding changes
the latter by some parts in 1e5. The port keeps 64 bits. Here it gets Elplek's inductances, and
nothing else is changed: most of its differences from Elplek's reports then disappear.
"""

from __future__ import annotations

import importlib
import sys
from math import floor, log10, pi, sqrt
from pathlib import Path

import numpy as np
import pytest

from elplek.elplek_iec60909 import IecTransformer
from elplek.sld import read_sld

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "python-port" / "reference-cases")]
import compare_iec60909_fault as first_comparisons  # noqa: E402

# the diagrams with power stations or synchronous motors, whose tests have the reports:
# values beyond half a unit of the last digit, before and with the inductances of Elplek
DIAGRAMS = {
    "large_synchronous_motor": (21, 1),
    "synchronous_motor_ends_station": (14, 0),
    "synchronous_motor_system_voltages": (20, 0),
    "ideal_transformer_ends_station": (27, 7),
    "auxiliary_breakers": (12, 2),
    "auxiliary_transformers": (33, 1),
    "power_station_connections": (27, 3),
    "transformer_shifts": (75, 34),
}


def _single(value: float) -> float:
    return float(np.float32(value))


def elplek_coil_reactances(self: IecTransformer, factor: float) -> tuple[float, float, float]:
    """`IecTransformer._coil_reactances` in the order of `Trafoimp`, at 50 Hz."""
    first, second = (3 if kind == "D" else 1 for kind in self.connection.split("-"))
    omega = _single(2 * pi * 50)
    v1, v2 = self.from_voltage, self.to_voltage
    resistance = _single(_single(factor) * _single(self.impedance.real))
    leakage = _single(_single(factor) * _single(self.impedance.imag))
    open_circuit = _single(0.57735 * v1 / _single(self.magnetizing_current))
    raw = _single(sqrt(open_circuit**2 - resistance**2) / omega)
    l11 = _single(first * raw)
    l22 = _single(second * _single(v2**2 * raw / v1**2))
    half = _single(leakage * first / (2 * sqrt(3) * omega))
    half = _single(half * sqrt(3))
    l12 = min(_single((l11 - half) * sqrt(l22 / l11)), _single(sqrt(l11 * l22)))
    return omega * l11 / first, omega * l22 / second, omega * l12 / sqrt(first * second)


def _beyond(module) -> list[float]:
    """How far values are beyond half a unit, relative to the largest current of their row."""
    diagram = read_sld(module.DIAGRAM)
    found = []
    for key, report in module.REPORTED.items():
        if key == getattr(module, "UNDETERMINED", None):
            continue
        fault = module._fault(diagram, key)
        solution = fault.solution
        rows = module._rows(report)
        currents = {label: fault[label][0] for label in module.CURRENT_TRANSFORMERS}
        currents["fault"] = solution.fault.phase_currents
        assert sorted(rows) == sorted(currents)
        for label, shown in rows.items():
            parts = [part for i in currents[label] for part in (i.real, i.imag)]
            largest = max(map(abs, currents[label]))
            for part, digits in zip(parts, shown, strict=True):
                rest = abs(part - float(digits)) - module._half_unit(digits)
                if rest > 0:
                    found.append(rest / largest)
        for name, value in (("Ip", solution.peak_current), ("Ib", solution.breaking_current)):
            digits = module._shown(report, name)
            rest = abs(value - float(digits)) - module._half_unit(digits)
            if rest > 0:
                found.append(rest / value)
    return found


@pytest.mark.parametrize("name", DIAGRAMS)
def test_the_differences_beside_power_stations_and_synchronous_motors(name, monkeypatch):
    module = importlib.import_module(f"test_sld_iec_{name}")
    exact = _beyond(module)
    monkeypatch.setattr(IecTransformer, "_coil_reactances", elplek_coil_reactances)
    rest = _beyond(module)
    before, after = DIAGRAMS[name]
    # a value at the edge of its last digit may fall on either side on another computer
    assert len(exact) >= before - 2 and max(exact) > 3e-5
    assert len(rest) <= after + 2 and max(rest, default=0.0) < 2e-6


def test_the_differences_of_the_first_comparisons(monkeypatch):
    """Every value read from Elplek's boxes with an ordinary two-winding transformer."""
    others = ("autotransformer", "ideal", "coupled lines")  # not made by `Trafoimp`

    def beyond() -> list[float]:
        found = []
        for case, errors in first_comparisons.compare().items():
            if any(word in case for word in others):
                continue
            for error, limit in errors.values():
                # a limit is half a unit, which is 5 times a power of ten, and a remainder
                half = 5 * 10.0 ** floor(log10(limit / 5 * (1 + 1e-9)))
                if error > half:
                    found.append(error - half)
        return found

    exact = beyond()
    monkeypatch.setattr(IecTransformer, "_coil_reactances", elplek_coil_reactances)
    rest = beyond()
    assert len(exact) > 200 and max(exact) > 12
    assert len(rest) <= 3 and max(rest, default=0.0) < 1e-3
