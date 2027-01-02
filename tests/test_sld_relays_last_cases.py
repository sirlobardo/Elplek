"""Recloser curves, currents below Is and equation files, against Elplek.

relays_last_cases.sld was written by the port: relays in a row between a feeder and the fault,
and one at a generator that also feeds the fault. RC1 to RC7 have the 42 recloser curves, EM1
to EM3 electromechanical relays, some with a current or a factor below the first current of
their table, and PG1 to PG4 and G user defined equations, some with a current below Is.

`exports/relays_last_cases_times.txt` has the times that Elplek 0.9945 wrote beside the
relays, one for each module, "-" where it wrote none and "?" under another text. Elplek cut
some long times off at the right; those have the digits that can be read. "I2" and "3*I2" are
the option "Use I2 (not 3*I2) in relays", ticked or not.

Elplek knew only ``InverseEPAC.equ`` at first. For the last eight faults it was started again
with the files of `equations` in its folder, which makes a list of four equations: Alpha,
InverseEPAC, Zeta and, from the folder right under it, Sub. Alpha has decimal commas, Zeta no
place for the adder. The diagram was not saved.

The port's times were written down first, and the port was not changed. In an IEC 60909 fault
Elplek gives a time also for a current below Is, even for none, and so does the port.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import replace
from pathlib import Path

import pytest

from elplek.relay_equations import ELPLEK_EQUATIONS, read_relay_equation
from elplek.sld import read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_relays import sld_relay_activations

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
RECLOSERS = tuple(f"RC{number}" for number in range(1, 8))
PRECISION = 1e-4  # beyond half a unit of the last digit


def _readings() -> dict[str, dict[str, list[str]]]:
    # Git may check the file out with CRLF
    path = CASES / "exports" / "relays_last_cases_times.txt"
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (.+)\n", text, flags=re.MULTILINE)
    return {
        name: {label: times for label, *times in map(str.split, filter(None, body.splitlines()))}
        for name, body in zip(parts[1::2], parts[2::2], strict=True)
    }


READINGS = _readings()


def _folder():
    alpha, zeta, sub = (
        read_relay_equation(CASES / "equations" / name)
        for name in ("Alpha.equ", "Zeta.equ", "curves/Sub.equ")
    )
    return (alpha, *ELPLEK_EQUATIONS, zeta, sub)


def _times(name: str) -> dict[str, list[float | None]]:
    kind, fault_type, negative, *files = name.split(", ")
    diagram = read_sld(CASES / "sld" / "relays_last_cases.sld")
    diagram = replace(diagram, three_times_negative=negative == "3*I2")
    solve = solve_sld_dynamic_fault if kind == "dynamic" else solve_sld_iec_fault
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        activations = sld_relay_activations(
            solve(diagram, fault_type), folder_equations=_folder() if files else ELPLEK_EQUATIONS
        )
    times: dict[str, list[float | None]] = {}
    for activation in activations:
        times.setdefault(activation.relays[0], []).append(activation.time_s)
    return times


def _agrees(time: float | None, shown: str) -> bool:
    if shown == "?":
        return True
    if shown == "-" or time is None:
        return shown == "-" and time is None
    whole, point, decimals = shown.partition(".")
    if point and len(decimals) < 2:  # cut off
        return 0 <= time - float(shown) + PRECISION < 10.0 ** -len(decimals) + 2 * PRECISION
    half = 0.5 * 10.0 ** -len(decimals)
    return abs(time - float(shown)) <= half + PRECISION * time


@pytest.mark.parametrize("name", READINGS)
def test_the_times_are_those_of_elplek(name):
    times = _times(name)
    for label, shown in READINGS[name].items():
        assert len(times[label]) == len(shown)
        different = [pair for pair in zip(times[label], shown, strict=True) if not _agrees(*pair)]
        assert not different, label


def test_every_recloser_curve_was_read():
    relays = read_sld(CASES / "sld" / "relays_last_cases.sld")
    curves = [round(curve) for label in RECLOSERS for curve in relays.find(label).parameters[:6]]
    assert curves == list(range(1, 43))
    read = {
        curve
        for shown in READINGS.values()
        if "RC1" in shown
        for curve, time in enumerate((time for label in RECLOSERS for time in shown[label]), 1)
        if time not in "-?"
    }
    assert read == set(curves)
