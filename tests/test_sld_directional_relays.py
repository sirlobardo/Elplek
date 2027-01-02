"""Directional overcurrent relays, with Elplek's results and the limits of `SeqZone`."""

from __future__ import annotations

import sys
from cmath import rect
from math import radians
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python-port" / "reference-cases"))
import compare_sld_directional_relays as reference  # noqa: E402
from compare_sld_iec60909_fault import _changed, _drawn  # noqa: E402

from elplek import (  # noqa: E402
    RelayWithoutVoltageWarning,
    sld_relay_activations,
    solve_sld_dynamic_fault,
)
from elplek.sld_relays import (  # noqa: E402
    _is_in_direction,
    _Measured,
    _relay_currents,
    _relay_phases,
)
from elplek.symmetrical_components import sequence_to_phase_currents  # noqa: E402

FAULTS = (reference.THREE_PHASE, reference.LINES, reference.EARTH, reference.LINES_EARTH)


def measured(voltage: complex, current: complex, prefault: complex = 0, symmetrical: bool = True):
    """The values in the positive sequence or, without symmetry, in the negative one."""
    phases = [
        sequence_to_phase_currents(0, *((value, 0) if symmetrical else (0, value)))
        for value in (voltage, current)
    ]
    return _Measured(*phases, prefault, symmetrical)


def test_directions_are_those_of_elplek() -> None:
    results = reference.compare()
    assert len(results) == (5 * 4 + 3) * 6
    assert {name: pair for name, pair in results.items() if pair[0] != pair[1]} == {}


def test_direction_of_a_three_phase_fault() -> None:
    def forward(voltage: float, prefault: float, current: complex, angle: float = 60) -> bool:
        return _is_in_direction(measured(voltage, current, prefault), True, 0, radians(angle))

    lagging = rect(1, radians(-60))
    assert forward(100, 1000, lagging)
    assert not forward(100, 1000, -lagging)
    # the least power is 1 % of the voltage before the fault times 1 A
    assert forward(100, 1000, 0.101 * lagging)
    assert not forward(100, 1000, 0.099 * lagging)
    # that voltage is taken below 0.1 V
    assert forward(0.05, 1000, 0.0101 * lagging)
    assert not forward(0.11, 1000, lagging)
    # without one the least power is 0.1
    assert forward(1, 0, 0.101 * lagging)
    assert not forward(1, 0, 0.099 * lagging)


def test_direction_of_an_unsymmetrical_fault() -> None:
    def forward(impedance: complex, line: float, current: float = 1.0) -> bool:
        values = measured(impedance * current, current, symmetrical=False)
        return _is_in_direction(values, True, line, radians(60))

    line = rect(1, radians(60))
    assert forward(-5 * line, 0.1)
    assert forward(0.49 * line, 1)
    assert not forward(0.51 * line, 1)
    # a negative sequence current of nearly zero has no direction
    assert not forward(-5 * line, 0.1, 0.0009)


def test_what_is_reverse_does_not_act() -> None:
    case = reference.CASES["primary current"]
    diagram = reference.drawing(case.limits)
    entries = sld_relay_activations(solve_sld_dynamic_fault(diagram, reference.THREE_PHASE))
    assert [(e.reverse, e.time_s, e.relay) for e in entries[:3]] == [
        (False, pytest.approx(0.1), "relay"),
        (True, None, None),
        (False, None, None),
    ]


def test_a_relay_without_a_bus_gives_a_warning() -> None:
    case = reference.CASES["relay without a voltage"]
    diagram = reference.drawing(case.limits, case.pickup, None, case.fault_point, False)
    with pytest.warns(RelayWithoutVoltageWarning, match="relay is directional"):
        sld_relay_activations(solve_sld_dynamic_fault(diagram, reference.LINES))


def test_a_sum_current_transformer_has_no_direction() -> None:
    """It gives the same current in all phases; this is from the source only."""
    diagram = reference.drawing(((1, 45),) * 6)
    components = tuple(
        _drawn("sumtrafo_d", "CT4", component.points[0], {})
        if component.label == "CT4"
        else component
        for component in diagram.components
    )
    summed = type(diagram)(**{**diagram.__dict__, "components": components})

    def directions(which) -> list[bool]:
        entries = sld_relay_activations(solve_sld_dynamic_fault(which, reference.EARTH))
        return [entry.reverse for entry in entries]

    assert directions(diagram) == [False] * 6
    assert directions(summed) == [True] * 6


@pytest.mark.parametrize("connection, shift", [(1, -1), (2, 1)])
def test_phase_currents_behind_a_delta(connection: int, shift: int) -> None:
    transformer = _changed(
        _drawn("CurrTrafo_r", "CT", (0, 0), {}), p1=100, p2=5, p3=connection, p4=20, p5=2
    )
    sequences = np.array([[3.0, 2.0j, 1.0]])
    phases = np.array([sequence_to_phase_currents(1.0, 3.0, 2.0j)])
    own = _relay_phases(transformer, phases)[0]
    expected = [(phases[0][i] - phases[0][(i - shift) % 3]) / 3**0.5 / 100 for i in range(3)]
    assert own == pytest.approx(expected)
    largest = _relay_currents(transformer, sequences, True)["P"][0]
    assert largest == pytest.approx(max(abs(value) for value in own))
