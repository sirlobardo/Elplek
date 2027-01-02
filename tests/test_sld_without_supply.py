"""Dynamic faults of diagrams with motors and loads that have no supply.

In iec_auxiliary_breakers.sld the motor MA3 and its transformer are behind the open breaker
Q3. Elplek 0.9945 calculated three dynamic faults from the nominal state, with the short
circuit dragged to the far side of the relay R4 and the file not saved.
`exports/dynamic_auxiliary_breakers_reports.txt` has its reports at 0 and 0.1 s, copied from
its report window.

The motor has neither voltage nor current, before or during the fault, and changes nothing
for the others (``IsFaultFeltHere``). The port's values, written down before they were read,
agree within half a unit of the last digit shown and 1e-4 of the largest current in the row.

dynamic_unsupplied_loads.sld has a synchronous motor and a load behind a closed breaker and
the same two behind an open one. Elplek 0.9945 calculated three faults from the nominal state
and three from its load flow ("use old initial state"), in
`exports/dynamic_unsupplied_loads_reports.txt`. The port's values, also written down first,
agree within half a unit of the last digit and 2e-6.

dynamic_separate_parts.sld has three stations with sources of their own that current transformers
out of use keep apart from the fault. Elplek 0.9945 calculated a three-phase fault at 0 and 1 s
and a line-to-earth one at 0 s, in `exports/dynamic_separate_parts_reports.txt`. At 1 s the
latter's CA1 has 212.4 - j154.3 A in phase a, read from its result box. The port's values,
written down first, agree within half a unit of the last digit and 4e-5 of the row's largest.
The rest is the place of the resistance in Elplek's D-Y and D-D equations: with it, 2e-6
are enough.
"""

from __future__ import annotations

import dataclasses
import re
import sys
import warnings
from cmath import rect
from math import pi, radians
from pathlib import Path

import numpy as np
import pytest

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(CASES))
from compare_sld_dynamic_ex3 import _at  # noqa: E402

from elplek import (  # noqa: E402
    elplek_nominal_load_admittance,
    solve_sld_dynamic_fault,
    solve_sld_initial_state,
    solve_sld_load_flow,
)
from elplek.sld import connect_sld, read_sld  # noqa: E402

REPORTS = CASES / "exports" / "dynamic_auxiliary_breakers_reports.txt"
SEPARATE_REPORTS = CASES / "exports" / "dynamic_separate_parts_reports.txt"
UNSUPPLIED = CASES / "sld" / "dynamic_unsupplied_loads.sld"
UNSUPPLIED_REPORTS = CASES / "exports" / "dynamic_unsupplied_loads_reports.txt"
CURRENT_TRANSFORMERS = ("CT", "CA1", "CA2", "CA3", "CA4")
FAULTS = ("three_phase", "line_to_line_ab", "single_line_to_ground")
BEHIND_R4 = (832, 240)
NUMBER = re.compile(r"-?(\d+)(?:\.(\d+))?(?:E([-+]?\d+))?$")
RELATIVE = 1e-4


def _reports() -> dict[tuple[str, float], str]:
    # Git may check the file out with CRLF
    text = REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (\w+) at (\S+) s\n", text, flags=re.MULTILINE)
    keys = zip(parts[1::3], map(float, parts[2::3]))
    return dict(zip(keys, parts[3::3], strict=True))


REPORTED = _reports()


def _half_unit(shown: str) -> float:
    match = NUMBER.match(shown)
    assert match, shown
    return 10.0 ** (int(match.group(3) or 0) - len(match.group(2) or "")) / 2


MACHINES = ("Feeder", "Generator", "Synch.Motor", "Asynchronous Motor or Generator")
APART = [("iec_autotransformer_open_tertiary_y.sld", "CT7"),
         ("coupled_lines_two_voltages.sld", "CG"), ("iec_station_neighbours.sld", "CG1"),
         ("relays_last_cases.sld", "CG"), ("iec_transformer_shifts.sld", "CY1")]  # fmt: skip


@pytest.mark.parametrize("fault_type", FAULTS)
@pytest.mark.parametrize(("name", "opened"), APART)
def test_a_part_with_a_source_of_its_own_keeps_its_state(name, opened, fault_type):
    """``IsFaultFeltHere`` leaves its machines out; the fault is that of the diagram without it.

    The part has no path to earth but its generators or motors, and the port had refused it.
    """
    drawing = read_sld(CASES / "sld" / name)
    drawing = _out_of_use(drawing, {_place(drawing, opened)})
    nodes = connect_sld(drawing)
    reached = {
        nodes[i][0] for i, c in enumerate(drawing.components)
        if c.kind == "Short Circuit" and c.in_use
    }  # fmt: skip
    while more := {n for ends in nodes if reached & set(ends) for n in ends if n} - reached:
        reached |= more
    apart = {i for i, ends in enumerate(nodes) if any(ends) and not reached & set(ends)}
    labels = [drawing.components[i].label for i in apart if drawing.components[i].kind in MACHINES]
    result = solve_sld_dynamic_fault(drawing, fault_type, times=[0.0, 0.05])
    alone = solve_sld_dynamic_fault(_out_of_use(drawing, apart), fault_type, times=[0.0, 0.05])
    assert labels
    for label in labels:
        first, later = result.currents(label)
        if label == "G1" and opened == "CT7":
            assert np.abs(first).max() > 100  # it feeds a load
        assert later == pytest.approx(first)
    assert np.array(result.fault_currents) == pytest.approx(
        np.array(alone.fault_currents), rel=1e-7, abs=1e-4
    )


@pytest.mark.parametrize("fault_type", FAULTS)
@pytest.mark.parametrize("first", [None, "A2"])
def test_the_network_of_a_separate_part_has_the_currents_before_the_fault(fault_type, first):
    """A2 has 1e6 S inside, 1e-7 of which to earth halved the voltages of its part once."""
    drawing = read_sld(CASES / "sld" / "iec_station_neighbours.sld")
    if first:  # the order of the components had changed the bus with the admittance
        place = _place(drawing, first)
        others = [c for i, c in enumerate(drawing.components) if i != place]
        drawing = dataclasses.replace(drawing, components=(drawing.components[place], *others))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        before = solve_sld_initial_state(drawing)
        fault = solve_sld_dynamic_fault(drawing, fault_type, times=[0.0, 0.05])
    for label in ("CH2", "CL2", "CG2", "CX2", "CH4", "CL4"):
        expected = np.array(before.currents(label))
        assert np.abs(expected).min() > 20
        for shown in fault.currents(label):
            assert np.array(shown) == pytest.approx(expected, rel=1e-5), label


def _separate_reports():
    text = SEPARATE_REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (\w+) at (\d) s\n", text, flags=re.MULTILINE)
    for fault_type, time, report in zip(parts[1::3], parts[2::3], parts[3::3], strict=True):
        rows = re.findall(r"^(C[AB]\d) +(.+)$", report, flags=re.MULTILINE)
        yield fault_type, int(time), {label: words.split() for label, words in rows}


def _elplek_transformer(result, transformer, motor) -> complex:
    """What Elplek's equations of a transformer make of the current that feeds a motor.

    `TrafoDYMat` leaves the resistance out of the winding equation of the wye, and
    `TrafoDDMat` puts R there instead of 3 R.
    """
    v1, v2, x, r, no_load = transformer.parameters[:5]
    no_load = max(no_load, 0.004 * 8e6 / (3**0.5 * v1))
    ratio = v2 / v1
    x11 = ((v1 / 3**0.5 / no_load) ** 2 - r**2) ** 0.5
    x22, x12 = ratio**2 * x11, ratio * (x11 - x / 2)
    leakage = 1j * (x11 * x22 - x12**2)
    load = result.currents(motor)[0][0] / result.voltages(motor)[0][0]
    if transformer.kind == "Transformator D Y":
        exact = [[1j * x11, 1j * x12], [1j * x12, r * ratio**2 + 1j * x22]]
        currents = [[1j * x12, 1j * x22], [0, r * ratio**2 * x11 + leakage]]
        voltages = [[0, 1], [-x12, x11]]
    else:
        exact = [[r + 1j * x11, 1j * x12], [1j * x12, 1j * x22]]
        first = r / 3 if transformer.kind == "Transformator D D" else r
        currents = [[first + 1j * x11, 1j * x12], [r * x22 + leakage, 0]]
        voltages = [[1, 0], [x22, -x12]]

    def primary(y):
        return y[0, 0] - y[0, 1] * y[1, 0] / (y[1, 1] + load)

    return primary(np.linalg.solve(currents, voltages)) / primary(np.linalg.inv(exact))


def test_the_currents_of_separate_parts_are_those_of_elplek():
    drawing = read_sld(CASES / "sld" / "dynamic_separate_parts.sld")
    reports = list(_separate_reports())
    assert [report[:2] for report in reports] == [
        ("three_phase", 0), ("three_phase", 1), ("single_line_to_ground", 0),
    ]  # fmt: skip
    for fault_type, time, rows in reports:
        result = solve_sld_dynamic_fault(drawing, fault_type, times=[0.0, 1.0])
        assert list(rows) == ["CA1", "CB1", "CB2", "CB3"]
        for label, words in rows.items():
            own = np.array(result.currents(label)[time])
            _assert_row(own, words, 4e-5)
            transformer = drawing.find(label.replace("C", "T"))
            own = own * _elplek_transformer(result, transformer, label.replace("C", "M"))
            _assert_row(own, words)
    at_one_second = result.currents("CA1")[1][0]
    assert f"{at_one_second.real:.4g} {at_one_second.imag:.4g}" == "212.4 -154.3"


def _place(drawing, label):
    return next(i for i, c in enumerate(drawing.components) if c.label == label)


def _out_of_use(drawing, places):
    return dataclasses.replace(drawing, components=tuple(
        dataclasses.replace(c, in_use=c.in_use and i not in places)
        for i, c in enumerate(drawing.components)
    ))  # fmt: skip


@pytest.fixture(scope="module")
def diagram():
    diagram = read_sld(CASES / "sld" / "iec_auxiliary_breakers.sld")
    short = next(item for item in diagram.components if item.kind == "Short Circuit")
    (x, y), (to_x, to_y) = short.points[0], BEHIND_R4
    moved = dataclasses.replace(short, left=short.left + to_x - x, top=short.top + to_y - y)
    components = tuple(moved if item is short else item for item in diagram.components)
    return dataclasses.replace(diagram, components=components)


@pytest.fixture(scope="module")
def without_the_motor(diagram):
    """The diagram without the breaker Q3 and everything behind it."""
    return _without(diagram, {"Q3", "CA3", "TA3", "MA3"})


def _solve(diagram, fault_type, **options):
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        return solve_sld_dynamic_fault(diagram, fault_type, **options)


def _sequences(phases):
    turn = rect(1, 2 * pi / 3)
    a, b, c = phases
    return (
        (a + turn * b + turn**2 * c) / 3,
        (a + turn**2 * b + turn * c) / 3,
        (a + b + c) / 3,
    )


def _assert_row(values, shown, relative=RELATIVE):
    largest = max(map(abs, values))
    parts = [part for value in values for part in (value.real, value.imag)]
    for part, digits in zip(parts, shown, strict=True):
        assert abs(part - float(digits)) <= _half_unit(digits) + relative * largest, shown


def test_the_reports_are_those_expected():
    assert sorted(REPORTED) == sorted((name, time) for name in FAULTS for time in (0.0, 0.1))


def _assert_agrees(result, time, report, transformers, relative=RELATIVE):
    phases, sequences = set(), set()
    lines = report.splitlines()
    for number, line in enumerate(lines):
        words = line.split()
        if "of the short circuit(s)" in line:
            _assert_row(result.fault_currents[0], lines[number + 2].split(), relative)
        if not words or words[0] not in transformers:
            continue
        own = [
            rect(size, radians(angle))
            for size, angle in _at(result.times, result.currents(words[0]), time)
        ]
        if len(words) == 8:
            phases.add(words[0])
            _assert_row(own, words[1:7], relative)
        else:
            # Elplek takes them from the phase currents that it has interpolated
            sequences.add(words[0])
            _assert_row(_sequences(own), words[1:], relative)
    assert phases == set(transformers)
    assert sequences == (set() if result.fault_type == "three_phase" else phases)


@pytest.mark.parametrize("key", sorted(REPORTED), ids=lambda key: f"{key[0]} {key[1]}")
def test_the_currents_are_those_of_elplek(diagram, key):
    fault_type, time = key
    _assert_agrees(_solve(diagram, fault_type), time, REPORTED[key], CURRENT_TRANSFORMERS)


@pytest.mark.parametrize("from_load_flow", [False, True])
@pytest.mark.parametrize("fault_type", FAULTS)
def test_the_motor_has_no_current_and_changes_nothing(
    diagram, without_the_motor, fault_type, from_load_flow
):
    def solve(drawing):
        flow = {"load_flow": solve_sld_load_flow(drawing)} if from_load_flow else {}
        return _solve(drawing, fault_type, **flow)

    result, other = solve(diagram), solve(without_the_motor)
    for label in ("MA3", "CA3"):
        assert not np.any(result.currents(label))
    assert not np.any(result.voltages("MA3"))
    np.testing.assert_allclose(result.fault_currents, other.fault_currents, rtol=1e-9, atol=1e-6)
    for label in ("CT", "MA1", "MA2", "MA4", "G1", "G2"):
        np.testing.assert_allclose(
            result.currents(label), other.currents(label), rtol=1e-9, atol=1e-6
        )


def _unsupplied_reports() -> dict[str, str]:
    text = UNSUPPLIED_REPORTS.read_bytes().decode("utf-8").replace("\r\n", "\n")
    parts = re.split(r"^== (.+)\n", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


@pytest.fixture(scope="module")
def unsupplied():
    return read_sld(UNSUPPLIED)


def _without(diagram, labels):
    assert labels <= {item.label for item in diagram.components}
    components = tuple(item for item in diagram.components if item.label not in labels)
    return dataclasses.replace(diagram, components=components)


@pytest.mark.parametrize("time", ["0", "0.1"])
@pytest.mark.parametrize("fault_type", FAULTS)
@pytest.mark.parametrize("state", ["nominal", "load_flow"])
def test_a_synchronous_motor_and_a_load_without_supply(unsupplied, state, fault_type, time):
    reports = _unsupplied_reports()
    assert len(reports) == 13
    flow = {"load_flow": solve_sld_load_flow(unsupplied)} if state == "load_flow" else {}
    result = _solve(unsupplied, fault_type, **flow)
    transformers = ("CT", "CB1", "CL1", "CM1", "CB2", "CL2", "CM2")
    report = reports[f"{state} {fault_type} at {time} s"]
    _assert_agrees(result, float(time), report, transformers, 2e-6)
    for label in ("CB2", "L2", "M2"):
        assert not np.any(result.currents(label))
    assert not np.any(result.voltages("L2"))


def test_the_load_flow_before_the_faults(unsupplied):
    flow = solve_sld_load_flow(unsupplied)
    turn = rect(1, 2 * pi / 3)
    rows = [line.split() for line in _unsupplied_reports()["load flow"].splitlines()]
    shown = {words[0]: words[1:7] for words in rows if len(words) == 8}
    for transformer, label in {"CL1": "L1", "CM1": "M1", "CL2": "L2", "CM2": "M2"}.items():
        current = flow[label].currents[0]
        _assert_row([current, current * turn**2, current * turn], shown[transformer], 2e-6)


@pytest.mark.parametrize("fault_type", [*FAULTS, "double_line_to_ground_ab"])
def test_the_branch_without_supply_changes_nothing(unsupplied, fault_type):
    other = _without(unsupplied, {"Q2", "CB2", "D2", "CL2", "L2", "CM2", "M2"})
    result, expected = _solve(unsupplied, fault_type), _solve(other, fault_type)
    np.testing.assert_allclose(
        result.fault_currents, expected.fault_currents, rtol=1e-9, atol=1e-6
    )


def test_a_load_without_current_has_its_nominal_admittance(unsupplied):
    """``LoadImped``; both loads have the same data."""
    flow = solve_sld_load_flow(unsupplied)
    supplied, dead = flow.load_admittances
    nominal = [elplek_nominal_load_admittance(load) for load in flow.data.loads]
    assert dead == nominal[1]
    assert supplied == pytest.approx(nominal[0], rel=1e-6)
    assert flow.load_flow.load_currents[1] == 0
