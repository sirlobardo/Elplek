"""Faults from a load flow with D-Y transformers and an earthed generator, with Elplek.

lf_delta_wye_earthed_generator.sld was written by the port. A 20 kV bus B1 feeds two D-Y
transformers: T1 to the 6.3 kV bus B2, solidly earthed and with "+30?" = 1, and T2 to B4,
with "+30?" = 0 and an impedance in the neutral. B2 has a generator whose neutral is solidly
earthed, a load and a line TL1 to B3; B4 has an asynchronous motor and a load. Elplek
0.9945 opened it, calculated the load flow and then, with "use old initial state", the four
fault types at the middle of TL1 and on B2, B4 and B1; the short circuit was dragged on the
screen and the file was not saved. A line-to-earth fault on B2 was also read at 0.1 s.

`exports/lf_delta_wye_earthed_generator_reports.txt` has Elplek's reports, copied from its
report window. The port's values were written down before they were read.

The same diagram was then used in the relay coordination calculator, CT3 with the setting and
CT2 measuring, with "calculate 2" and with "multi Z", which looks for a fault impedance. The
window's own fields for a fault impedance cannot be reached in Elplek: their box and the menu
that shows it are hidden. The first comparison showed an error of the port, which had the
generator's Xq" in the shares of the fault current; Elplek has X" only.
"""

from __future__ import annotations

import re
from dataclasses import replace
from math import floor, log10, pi, sqrt
from pathlib import Path

import numpy as np
import pytest

from elplek import sld_dynamic_fault
from elplek.sld import read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_initial_state import solve_sld_initial_state
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_load_flow_currents import sld_load_flow_current
from elplek.sld_relay_coordination import (
    sld_relay_coordination_fault_impedance,
    solve_sld_relay_coordination,
)
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = CASES / "sld" / "lf_delta_wye_earthed_generator.sld"
REPORTS = CASES / "exports" / "lf_delta_wye_earthed_generator_reports.txt"
FAULT_TYPES = {
    "three_phase": "three_phase",
    "line_to_line": "line_to_line_ab",
    "single_line_to_ground": "single_line_to_ground",
    "double_line_to_ground": "double_line_to_ground_ab",
}
CURRENT_TRANSFORMERS = [f"CT{number}" for number in range(1, 7)]


def _reports() -> dict[str, dict[str, list[str]]]:
    # Git may check the file out with CRLF
    text = REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (.*)\n", text, flags=re.MULTILINE)
    return {
        title: {
            words[0]: words[1:7]
            for words in map(str.split, body.splitlines())
            if words and words[0] in CURRENT_TRANSFORMERS
        }
        for title, body in zip(parts[1::2], parts[2::2], strict=True)
    }


REPORTED = _reports()
FAULTS = [title for title in REPORTED if title.startswith("fault")]


def _beyond_half_a_unit(shown: dict[str, list[str]], currents) -> float:
    """The largest difference beyond half a unit of the fourth digit, relative to the
    largest current in its row."""
    worst = 0.0
    assert sorted(shown) == CURRENT_TRANSFORMERS
    for label, row in shown.items():
        mine = [part for current in currents(label) for part in (current.real, current.imag)]
        for digits, value in zip(row, mine, strict=True):
            given = float(digits)
            half = 0.5 * 10.0 ** (floor(log10(abs(given))) - 3) if given else 5e-4
            # a line without load has currents near zero: they are not compared relatively
            worst = max(worst, (abs(value - given) - half) / max(*map(abs, mine), 1.0))
    return worst


@pytest.fixture(scope="module")
def diagram():
    return read_sld(DIAGRAM)


@pytest.fixture(scope="module")
def load_flow(diagram):
    return solve_sld_load_flow(diagram)


def test_the_reports_are_those_expected():
    places = ("TL1", "B2", "B4", "B1")
    expected = [f"fault on {at} at 0 s: {name}" for at in places for name in FAULT_TYPES]
    assert sorted(FAULTS) == sorted([*expected, "fault on B2 at 0.1 s: single_line_to_ground"])
    assert set(REPORTED) - set(FAULTS) == {"load flow", "initial state"}


def test_load_flow_and_initial_state_reproduce_elplek(diagram, load_flow):
    def balanced(label):
        current = sld_load_flow_current(load_flow, label)
        turn = complex(-0.5, 3**0.5 / 2)
        return current, current * turn**2, current * turn

    state = solve_sld_initial_state(diagram)
    assert _beyond_half_a_unit(REPORTED["initial state"], state.currents) < 3e-4
    assert _beyond_half_a_unit(REPORTED["load flow"], balanced) < 3e-5


@pytest.mark.parametrize("title", FAULTS)
def test_faults_from_the_load_flow_reproduce_elplek(diagram, load_flow, title):
    at, time, name = re.match(r"fault on (\w+) at (\S+) s: (\w+)", title).groups()
    fault = solve_sld_dynamic_fault(
        diagram,
        FAULT_TYPES[name],
        load_flow=load_flow,
        fault_at=None if at == "TL1" else at,  # drawn at the middle of TL1
    )

    def shown(label):  # Elplek interpolates between the times that it has calculated
        phases = zip(*fault.currents(label), strict=True)
        return [np.interp(float(time), fault.times, list(phase)) for phase in phases]

    assert _beyond_half_a_unit(REPORTED[title], shown) < 1.2e-4


def _single(value) -> float:
    return float(np.float32(value))


def _elplek_part(data, place, tap, rows, earth, *, original=sld_dynamic_fault._passive_part):
    """A D-Y transformer with the equations of `TrafoDYMat` and `TrfDYzero`.

    `Trafoimp` holds the inductances in 32 bits, and the resistance is missing in the equation
    of the wye.
    """
    part = original(data, place, tap, rows, earth)
    component = data.diagram.components[place]
    if component.kind != "Transformator D Y":
        return part
    v1, v2, x, r, no_load, x0 = component.parameters[:6]
    power = component.parameters[SLD_PARAMETERS[component.kind][0].index("VAn")]
    omega = _single(2 * pi * 50)
    open_circuit = _single(0.57735 * v1 / max(no_load, _single(0.004 * power / (v1 * sqrt(3)))))
    raw = _single(sqrt(open_circuit**2 - r**2) / omega)
    l22, l11 = _single(v2**2 * raw / v1**2), _single(3 * raw)
    half = _single(_single(x * sqrt(3) / (2 * omega)) * sqrt(3))
    l12 = _single((l11 - half) * sqrt(l22 / l11))
    x11, x22, x12 = omega * l11 / 3, omega * l22, omega * l12 / sqrt(3)
    leakage, ratio = x11 * x22 - x12**2, v2 / v1
    currents = [[1j * x12, 1j * x22], [0, r * ratio**2 * x11 + 1j * leakage]]
    elplek = np.linalg.solve(np.array(currents), np.array([[0, 1], [-x12, x11]], dtype=complex))

    def changed(matrix):
        # its third row is a point inside the transformer, without a source
        own = matrix[:2, :2] - np.outer(matrix[:2, 2], matrix[2, :2]) / matrix[2, 2]
        turn = np.exp(1j * pi / 6 * round(np.angle(own[0, 1] / elplek[0, 1]) / (pi / 6)))
        result = matrix.copy()
        result[:2, :2] += elplek * np.array([[1, turn], [1 / turn, 1]]) - own
        return result

    zero = part.zero
    if zero is not None:
        zero = zero.copy()
        zero[1, 1] = 1 / (1 / zero[1, 1] + 1j * x0 * (leakage / x11 / x - ratio**2))
    return replace(
        part, positive=changed(part.positive), negative=changed(part.negative), zero=zero
    )


def test_the_rest_is_the_transformers_of_elplek(diagram, load_flow, monkeypatch):
    """The leakage reactance is the difference of numbers some 2900 times larger.

    Only the fault has Elplek's transformers here; the load flow before it is the port's.
    """

    def beyond() -> list[float]:
        found = []
        for title in FAULTS:
            at, time, name = re.match(r"fault on (\w+) at (\S+) s: (\w+)", title).groups()
            if float(time):
                continue
            fault = solve_sld_dynamic_fault(
                diagram,
                FAULT_TYPES[name],
                times=[0.0],
                load_flow=load_flow,
                fault_at=None if at == "TL1" else at,
            )
            for label, row in REPORTED[title].items():
                mine = [part for i in fault.currents(label)[0] for part in (i.real, i.imag)]
                largest = max(map(abs, mine))
                for digits, value in zip(row, mine, strict=True):
                    given = float(digits)
                    half = 0.5 * 10.0 ** (floor(log10(abs(given))) - 3) if given else 5e-4
                    if abs(value - given) > half and largest > 1:
                        found.append((abs(value - given) - half) / largest)
        return found

    exact = beyond()
    monkeypatch.setattr(sld_dynamic_fault, "_passive_part", _elplek_part)
    rest = beyond()
    assert len(exact) > 100 and max(exact) > 1e-4
    assert len(rest) < 50 and max(rest) < 3.7e-5


# "calculate 2": fault, current, setting at CT3, position, current at the other transformer
CALCULATED = [
    ("three_phase", "phase_a", 3000, "CT2", 0.798, 2299.16),
    ("three_phase", "phase_a", 3000, "CT4", 0.798, 852.395),
    ("three_phase", "phase_a", 3000, "CT1", 0.798, 725.012),
    ("line_to_line_ab", "phase_a", 3000, "CT2", 0.663, 2426.53),
    ("line_to_line_ab", "largest", 3000, "CT2", 0.663, 2426.53),
    ("line_to_line_ab", "positive", 1700, "CT2", 0.687, 1424.71),
    ("line_to_line_ab", "negative", 1700, "CT2", 0.655, 1183.2),
    ("single_line_to_ground", "phase_a", 2400, "CT2", 0.650, 1799.25),
    ("single_line_to_ground", "zero", 2400, "CT2", 0.639, 1336.49),
    ("double_line_to_ground_ab", "zero", 1700, "CT2", 0.692, 946.679),
    ("double_line_to_ground_ab", "phase_a", 4000, "CT2", 0.461, 3028.68),
]


@pytest.mark.parametrize(
    ("fault_type", "current", "setting", "label", "position", "measured"), CALCULATED
)
def test_coordination_agrees_with_elplek(
    diagram, fault_type, current, setting, label, position, measured
):
    result = solve_sld_relay_coordination(
        diagram, "CT3", label, setting, fault_type, current=current
    )
    assert result.position == pytest.approx(position, abs=6e-4)
    assert result.measured_current == pytest.approx(measured, rel=1e-4)


def test_a_current_that_increases_is_reported_as_elplek_does(diagram):
    """Elplek: "Current increases in CT6 and decreases in CT3", at most 207.727 A."""
    result = solve_sld_relay_coordination(diagram, "CT3", "CT6", 3000, "three_phase")
    assert result.position is None
    assert result.measured_current == pytest.approx(207.727, rel=2e-4)


# "multi Z" after "End of zone not found": the impedance and the current at CT2
WITH_IMPEDANCE = [
    ("three_phase", "phase_a", 2000, 0.12, 0.35, 1629.07),
    ("line_to_line_ab", "phase_a", 2000, 0.10, 0.29, 1740.7),
    ("line_to_line_ab", "positive", 1000, 0.27, 0.81, 972.74),
    ("single_line_to_ground", "phase_a", 1200, 0.28, 0.83, 1057.01),
    ("single_line_to_ground", "zero", 1200, 0.25, 0.73, 668.244),
    ("single_line_to_ground", "zero", 300, 3.06, 8.95, 167.061),
    ("double_line_to_ground_ab", "zero", 600, 0.47, 1.38, 334.122),
]


@pytest.mark.parametrize(
    ("fault_type", "current", "setting", "resistance", "reactance", "measured"), WITH_IMPEDANCE
)
def test_fault_impedance_agrees_with_elplek(
    diagram, fault_type, current, setting, resistance, reactance, measured
):
    search = sld_relay_coordination_fault_impedance(
        diagram, "CT3", "CT2", setting, fault_type, current=current
    )
    # Elplek cuts the digits after the second one
    assert -1e-3 < search.fault_impedance.real - resistance < 0.01
    assert -1e-3 < search.fault_impedance.imag - reactance < 0.01
    assert search.measured_current == pytest.approx(measured, rel=1.2e-4)


def test_no_fault_impedance_is_enough_with_two_phases_together(diagram):
    """The impedance is to earth, so phase a keeps the line-to-line current: Elplek shows
    nothing, and the port neither."""
    search = sld_relay_coordination_fault_impedance(
        diagram, "CT3", "CT2", 2000, "double_line_to_ground_ab", current="phase_a"
    )
    assert search.fault_impedance is None


@pytest.mark.parametrize("quadrature", [(0.0, 0.0), (0.9, 0.8), (0.9, 1.0), (2.4, 2.0)])
def test_the_quadrature_reactances_have_no_effect(diagram, quadrature):
    names = SLD_PARAMETERS["Generator"][0]
    components = list(diagram.components)
    place = next(i for i, c in enumerate(components) if c.kind == "Generator")
    values = list(components[place].parameters)
    values[names.index("Xq'")], values[names.index('Xq"')] = quadrature
    components[place] = replace(components[place], parameters=tuple(values))
    changed = replace(diagram, components=tuple(components))
    result = solve_sld_relay_coordination(changed, "CT3", "CT2", 3000, "three_phase")
    assert result.measured_current == pytest.approx(2299.16, rel=1e-4)
