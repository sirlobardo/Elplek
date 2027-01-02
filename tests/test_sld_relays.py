from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from elplek.sld import SldComponent, SldDiagram, SldError
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_relays import (
    SldRelayActivation,
    _definite_time,
    _inverse_time,
    _relay_currents,
    _relay_groups,
    _simple_curve,
    sld_relay_activations,
)

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_relays as reference  # noqa: E402
from compare_sld_iec60909_fault import _drawn  # noqa: E402
from compare_sld_relays import DEFINITE, EXTREMELY, LONG, NORMAL, VERY, drawing  # noqa: E402

EARTH = "single_line_to_ground"
NORMAL_INVERSE = (0.02, 0.14)
VERY_INVERSE = (1.0, 13.5)
TIMES = (0.0, 1.0, 2.0, 3.0, 4.0)
FALLING = (10.0, 8.0, 6.0, 4.0, 2.0)
RISING = FALLING[::-1]


def groups(diagram: SldDiagram) -> dict[str, list[str]]:
    return {
        diagram.components[place].label: [relay.label for relay in relays]
        for place, relays in _relay_groups(diagram)
    }


def inverse_time(
    times: tuple[float, ...],
    currents: tuple[float, ...],
    curve: tuple[float, float, float, float],
    definite: tuple[float, float] | None,
) -> float | None:
    """With a curve of alpha, beta, Is and k."""
    return _inverse_time(times, currents, _simple_curve(*curve), curve[2], definite)


def activations(diagram: SldDiagram, **options) -> dict[str, SldRelayActivation]:
    fault = solve_sld_dynamic_fault(diagram, "three_phase", **options)
    return {entry.current_transformer: entry for entry in sld_relay_activations(fault)}


def test_activation_times_reproduce_elplek() -> None:
    for name, (error, limit) in reference.compare().items():
        assert error <= limit, name


def test_the_relay_that_acts() -> None:
    entry = reference.CASES["two definite times"].solve("three_phase")["CT38"]
    assert entry.relays == ("CT38-1", "CT38-2", "CT38-3")
    assert entry.relay == "CT38-3"
    entry = reference.CASES["two definite times"].solve(EARTH)["CT38"]
    assert entry.relay == "CT38-2"
    entry = reference.CASES["long time inverse"].solve("three_phase")["CT38"]
    assert entry.relay is None
    assert entry.time_s is None


def test_groups_of_relays() -> None:
    one = (DEFINITE, 1, 1)
    diagram = drawing({"CT37": (one,), "CT38": (one, one, one)})
    assert groups(diagram) == {"CT37": ["CT37-1"], "CT38": ["CT38-1", "CT38-2", "CT38-3"]}
    # the relays keep the order of the file, which may be another one than on the drawing
    backwards = replace(diagram, components=diagram.components[::-1])
    assert groups(backwards)["CT38"] == ["CT38-3", "CT38-2", "CT38-1"]
    # a gap ends the group
    without = replace(
        diagram, components=tuple(c for c in diagram.components if c.label != "CT38-2")
    )
    assert groups(without)["CT38"] == ["CT38-1"]
    unused = replace(
        diagram,
        components=tuple(replace(c, in_use=c.label != "CT37-1") for c in diagram.components),
    )
    assert "CT37" not in groups(unused)


def test_relays_to_the_left_of_the_first() -> None:
    diagram = drawing({"CT38": ((DEFINITE, 1, 1),)})
    x, y = next(c for c in diagram.components if c.label == "CT38-1").points[0]
    left = _drawn(DEFINITE, "left", (x - reference.WIDTH, y), {})
    diagram = replace(diagram, components=(*diagram.components, left))
    assert groups(diagram) == {"CT38": ["CT38-1", "left"]}


def test_definite_times() -> None:
    assert _definite_time(TIMES, FALLING, [(7.0, 1.5)]) == (1.5, 0)
    assert _definite_time(TIMES, FALLING, [(7.1, 1.5)]) == (None, -1)
    assert _definite_time(TIMES, RISING, [(5.0, 0.5)]) == (1.5, 0)
    # the crossing counts up to the next relay's time
    assert _definite_time(TIMES, RISING, [(5.0, 0.5), (4.0, 1.0)]) == (1.0, 1)
    assert _definite_time(TIMES, RISING, [(5.0, 0.5), (4.0, 2.0)]) == (1.5, 0)
    # one without settings takes no part
    assert _definite_time(TIMES, RISING, [(5.0, 0.5), (0.0, 1.0)]) == (1.5, 0)
    assert _definite_time(TIMES, RISING, [(5.0, 0.0), (4.0, 2.0)]) == (2.0, 1)
    # Elplek does not look into the last interval
    assert _definite_time(TIMES, RISING, [(9.0, 0.5)]) == (None, -1)


def test_inverse_time_of_a_constant_current() -> None:
    constant = (6.0,) * len(TIMES)

    def time(curve: tuple[float, float], start: float, multiplier: float) -> float | None:
        return inverse_time(TIMES, constant, (*curve, start, multiplier), None)

    assert time(NORMAL_INVERSE, 2.0, 0.1) == pytest.approx(0.1 * 0.14 / (3**0.02 - 1))
    assert time(VERY_INVERSE, 2.0, 0.1) == pytest.approx(0.1 * 13.5 / 2)
    # the curve lies beyond the calculated instants, or the current is not above Is
    assert time(VERY_INVERSE, 2.0, 1.0) is None
    assert time(VERY_INVERSE, 6.0, 0.1) is None


def test_inverse_time_of_a_current_that_exceeds_the_start_later() -> None:
    late = (1.0, 1.0, 3.0, 3.0, 3.0)
    # 3 A are 1.5 Is
    for multiplier, expected in ((0.12, 0.12 * 13.5 / 0.5), (0.2, None)):
        time = inverse_time(TIMES, late, (*VERY_INVERSE, 2.0, multiplier), None)
        assert time == (pytest.approx(expected) if expected else None)


def test_inverse_time_beside_a_definite_one() -> None:
    curve = (*VERY_INVERSE, 2.0, 0.1)
    # at 7 A the curve needs 0.54 s and the definite time 3 s; the current is there at 1.5 s
    assert inverse_time(TIMES, FALLING, curve, (7.0, 3.0)) == pytest.approx(1.5)
    # the curve does not count above the definite time's current, at 6 A from 2 s on
    assert inverse_time(TIMES, FALLING, curve, (6.0, 1.5)) is None
    # with a level that the current never reaches, the curve alone counts
    alone = inverse_time(TIMES, FALLING, curve, None)
    assert alone is not None
    assert 0.1 < alone < 0.5
    assert inverse_time(TIMES, FALLING, curve, (12.0, 3.0)) == pytest.approx(alone)


def transformer(symbol: str = "CurrTrafo_r", **parameters: float) -> SldComponent:
    return _drawn(symbol, "CT", (0, 0), parameters)


def test_current_of_the_relays() -> None:
    # 3 A, 4 A lagging by 90 degrees and no current
    phases = np.array([3.0, -4.0j, 0.0])
    turn = np.exp(2j * np.pi / 3)
    one = phases @ np.array([1, turn, turn**2]) / 3
    two = phases @ np.array([1, turn**2, turn]) / 3
    sequences = np.array([[one, two, phases.sum() / 3]])

    def current(component: SldComponent) -> float:
        return float(_relay_currents(component, sequences, True)["P"][0])

    assert current(transformer()) == pytest.approx(4)
    ratio = {"p1": 100, "p2": 5, "p4": 20}
    assert current(transformer(**ratio, p5=0)) == pytest.approx(4)
    assert current(transformer(**ratio, p5=1)) == pytest.approx(0.2)
    assert current(transformer(**ratio, p5=2)) == pytest.approx(0.04)
    for connection in (1, 2):
        delta = {**ratio, "p3": connection}
        assert current(transformer(**delta, p5=1)) == pytest.approx(5 / 3**0.5 / 20)
        # in primary amperes the connection has no influence
        assert current(transformer(**delta, p5=0)) == pytest.approx(4)
    # files of older versions have zeros
    assert current(transformer(p1=0, p2=0, p4=0, p5=2)) == pytest.approx(4)
    assert current(transformer("sumtrafo_r")) == pytest.approx(5)
    with pytest.raises(SldError, match="CT: a delta"):
        current(transformer("sumtrafo_r", p3=1, p5=1))


def test_a_definite_time_goes_before_a_faster_inverse_one() -> None:
    definite, inverse = (DEFINITE, 90, 1.0), (NORMAL, 90, 0.02)
    entry = activations(drawing({"CT38": (definite, inverse)}))["CT38"]
    assert (entry.time_s, entry.relay) == (1.0, "CT38-1")
    alone = activations(drawing({"CT38": (inverse,)}))["CT38"].time_s
    assert alone is not None
    assert alone < 0.2


def test_an_inverse_time_without_settings() -> None:
    for settings in ((0, 0.1), (90, 0)):
        entry = activations(drawing({"CT38": ((VERY, *settings),)}))["CT38"]
        assert (entry.time_s, entry.relay) == (None, None)


def test_refusals() -> None:
    two = drawing({"CT38": ((VERY, 90, 0.1), (EXTREMELY, 90, 0.1))})
    with pytest.raises(SldError, match="CT38 has more than one inverse time relay"):
        activations(two)
    late = drawing({"CT38": ((DEFINITE, 90, 20), (LONG, 90, 0.1))})
    with pytest.raises(SldError, match="CT38-1: t = 20 s is not within"):
        activations(late)
    with pytest.raises(ValueError, match="more than one instant"):
        activations(two, times=(0.0,))


def test_a_diagram_without_relays() -> None:
    assert activations(drawing({})) == {}
