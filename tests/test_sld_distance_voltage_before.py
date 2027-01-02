"""Distance relays beside ideal and autotransformers, against Elplek 0.9945.

After an IEC 60909 fault Elplek adds the voltage before the fault to the change that the fault
makes, for the level and the phase that it finds for the relay's bus. In
distance_voltage_before.sld that bus is behind an ideal Y-D transformer (ZI), or at the
secondary (ZB, ZE) or the tertiary (ZT, a delta, and ZU, a wye) of an autotransformer; Elplek
counts neither of them as a transformer there. The relay ZH is behind the open breaker Q and
has a feeder of its own. The port wrote the diagram.

`exports/distance_voltage_before_reports.txt` has the reports of 14 IEC 60909 faults on the
buses B, I, T and D, and of two dynamic ones at their first instant. The diagram has a short
circuit on each of these buses, and one of them was in use at a time.

Elplek 0.9945 has another autotransformer than the 0.995 that the port follows (see
``test_sld_iec_autotransformer_open_tertiary.py``). The port's first values, written down before
Elplek was read, therefore differed from the reports. The comparison here gives the port the
model that fits 0.9945, with a tertiary that takes its voltage from the secondary side; the
rules of the relays are the port's own.
"""

from __future__ import annotations

import re
import sys
import warnings
from cmath import exp, phase, pi
from dataclasses import replace
from math import degrees
from pathlib import Path

import numpy as np
import pytest

from elplek.elplek_iec60909 import IecAutotransformer
from elplek.sld import read_sld
from elplek.sld_distance_relays import sld_distance_relays
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault

# the package has a function of the same name
relays_module = sys.modules["elplek.sld_distance_relays"]
CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
SOLVE = {"iec": solve_sld_iec_fault, "dynamic": solve_sld_dynamic_fault}
PLACES = {"B": (208, 224), "I": (624, 272), "T": (336, 208), "D": (656, 224)}
RELAYS = ["ZB", "ZT", "ZE", "ZU", "ZD", "ZI", "ZH"]
TRANSFORMERS = ["CB", "CT", "CE", "CU", "CD", "CI", "CH"]
# The delta holds the zero sequence voltage at zero: this fault has no impedance in Elplek.
SINGULAR = "iec T double_line_to_ground_ab"
COMMON = 0.01 + 0.01j
RELATIVE = 6e-5  # four values differ by 5.1e-5 to 5.5e-5 beyond half a unit, others less


def _reports() -> dict[str, str]:
    # Git may check the file out with CRLF
    path = CASES / "exports" / "distance_voltage_before_reports.txt"
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (.+)\n", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


REPORTED = _reports()


def _old_equations(self: IecAutotransformer, sequence: str) -> tuple[np.ndarray, np.ndarray]:
    """The autotransformer of Elplek 0.9945, in the form of `equations`."""
    v1, v2, v3 = self.voltages
    series = self.impedances[0]
    ratio = (v1 - v2) / v2
    common = COMMON + (3 * self.neutral if sequence == "zero" else 0)
    if sequence == "zero" and self.tertiary == "D":
        currents = [[-series, 0, 0], [-common, -common, 0], [0, 0, 0]]
        voltages = [[1, -1, 0], [0, 1, 0], [0, 0, 1]]
    else:
        lag = {"positive": 1, "negative": -1, "zero": 0}[sequence] * (self.tertiary == "D")
        turn = exp(1j * pi / 6 * lag)
        currents = [
            [-series + ratio * common, ratio * common, 0],
            [1, v2 / v1, v3 / v1 * turn],
            [0, 0, 0],
        ]
        voltages = [[1, -v1 / v2, 0], [0, 0, 0], [0, -v3 / v2, turn]]
    return np.array(currents, dtype=complex), np.array(voltages, dtype=complex)


@pytest.fixture(scope="module")
def diagram():
    return read_sld(CASES / "sld" / "distance_voltage_before.sld")


@pytest.fixture
def old_model(monkeypatch):
    monkeypatch.setattr(IecAutotransformer, "equations", _old_equations)


def _solve(diagram, key):
    method, bus, fault_type = key.split()
    components = tuple(
        replace(c, in_use=c.points[0] == PLACES[bus]) if c.kind == "Short Circuit" else c
        for c in diagram.components
    )
    with warnings.catch_warnings():
        # "negative resistance !?" in Elplek too, and reversed secondary currents
        warnings.simplefilter("ignore")
        return SOLVE[method](replace(diagram, components=components), fault_type)


def _half_unit(shown: str) -> float:
    digits, _, power = shown.partition("E")
    return 0.5 * 10.0 ** (int(power or 0) - len(digits.partition(".")[2]))


def _misfits(result, report, zones=True) -> list[tuple]:
    """The impedances and zones that are not what the report shows."""
    relays = {relay.relay: relay for relay in sld_distance_relays(result)}
    wrong = []
    for name, text in zip(
        ("ground", "phase"), report.split("impedance of distance relays")[1:], strict=True
    ):
        rows = [line.split() for line in text.splitlines() if line.startswith("Z")]
        assert [row[0] for row in rows] == list(relays) == RELAYS
        for label, _, *words in rows:
            measured = getattr(relays[label], name)
            for value, size, angle in zip(
                measured.impedances, words[0:6:2], words[1:6:2], strict=True
            ):
                shown = float(size)
                if shown < 1e-3 or shown >= 1e5:  # the rest of a zero voltage or current
                    fits = abs(value) < 1e-3 if shown < 1e-3 else abs(value) >= 1e5
                else:
                    turned = degrees(phase(value * exp(-1j * pi * float(angle) / 180)))
                    limit = _half_unit(size) + RELATIVE * shown
                    fits = abs(abs(value) - shown) <= limit and abs(turned) <= 0.052
                if not fits:
                    wrong.append((label, name, value, size, angle))
            if zones and len(words) > 6:  # three reports are without zones
                zone = None if words[6] == "------" else int(words[6][0])
                time = None if zone is None else float(words[7].rstrip("s"))
                if (measured.zone, measured.time_s) != (zone, pytest.approx(time)):
                    wrong.append((label, name, measured.zone, words[6:]))
    return wrong


def test_the_reports_are_those_expected():
    faults = "three_phase line_to_line_ab single_line_to_ground double_line_to_ground_ab".split()
    expected = {f"iec {bus} {fault}" for bus in "BIT" for fault in faults}
    expected |= {f"iec D {fault}" for fault in faults[:2]}
    expected |= {"dynamic B three_phase", "dynamic D line_to_line_ab"}
    assert set(REPORTED) == expected


@pytest.mark.parametrize("key", REPORTED)
def test_the_relays_show_what_elplek_shows(diagram, old_model, key):
    assert _misfits(_solve(diagram, key), REPORTED[key], zones=key != SINGULAR) == []


@pytest.mark.parametrize("key", REPORTED)
def test_the_currents_are_those_of_elplek(diagram, old_model, key):
    result = _solve(diagram, key)
    rows = [line.split() for line in REPORTED[key].splitlines() if re.match(r"C[BTEUDIH] ", line)]
    assert [row[0] for row in rows] == TRANSFORMERS
    for label, *words in rows:
        if key == SINGULAR and label == "CT":
            continue  # 1.3E7 A in Elplek
        shown = [complex(float(a), float(b)) for a, b in zip(words[::2], words[1::2], strict=True)]
        got = result[label][0] if key.startswith("iec") else result.currents(label)[0]
        largest = max(map(abs, shown))
        assert list(got) == pytest.approx(shown, abs=max(5e-4 * largest, 1e-5)), label


@pytest.mark.parametrize("fault_type", ["three_phase", "line_to_line_ab"])
def test_a_shift_of_the_ideal_transformer_would_show(diagram, old_model, monkeypatch, fault_type):
    """The relays beyond it differ if the voltage before the fault gets its 30 degrees."""
    ordinary = relays_module._phase_lags
    kind = diagram.find("TI").kind
    monkeypatch.setattr(relays_module, "_SHIFTING", (*relays_module._SHIFTING, kind))
    monkeypatch.setattr(
        relays_module,
        "_phase_lags",
        lambda component, ends: (0, 1) if component.kind == kind else ordinary(component, ends),
    )
    key = f"iec B {fault_type}"
    assert {row[0] for row in _misfits(_solve(diagram, key), REPORTED[key])} == {"ZI"}


def test_a_shift_of_the_delta_tertiary_would_show(diagram, old_model, monkeypatch):
    ordinary = relays_module._phase_lags
    monkeypatch.setattr(relays_module, "_SHIFTING", (*relays_module._SHIFTING, "Autotrafo"))
    delta = {c.label: c.points[0] for c in diagram.components if c.kind == "Autotrafo"}["AD"]

    def lags(component, ends):
        if component.kind == "Autotrafo":
            return (0, 0, 1 if component.points[0] == delta else 0)
        return ordinary(component, ends)

    monkeypatch.setattr(relays_module, "_phase_lags", lags)
    key = "iec B three_phase"
    assert {row[0] for row in _misfits(_solve(diagram, key), REPORTED[key])} == {"ZT"}
