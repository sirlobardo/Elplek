"""The characteristics must say the same as the activation times, which Elplek confirmed."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from elplek.gui import draw, edit
from elplek.relay_curves import MAX_TIME
from elplek.sld import SldError, read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_relay_characteristics import (
    sld_relay_characteristics,
    sld_relay_fault_currents,
)
from elplek.sld_relays import _relay_groups, sld_relay_activations

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"


def _with_relays() -> list[Path]:
    found = []
    for path in sorted(CASES.glob("*.sld")):
        if _relay_groups(read_sld(path)):
            found.append(path)
    return found


@pytest.mark.parametrize("path", _with_relays(), ids=lambda path: path.stem)
def test_the_points_rise_and_follow_the_activations(path: Path) -> None:
    diagram = read_sld(path)
    curves = sld_relay_characteristics(diagram)
    for curve in curves:
        currents = [current for current, _ in curve.points]
        assert currents == sorted(currents)
        assert all(0 < time <= MAX_TIME for _, time in curve.points)
        assert curve.time(1e-9) is None
    for solve in (solve_sld_dynamic_fault, solve_sld_iec_fault):
        try:
            fault = solve(diagram)
            activations = sld_relay_activations(fault)
        except (SldError, ValueError):
            continue  # not every diagram has a fault
        paths = sld_relay_fault_currents(fault)
        assert len(curves) == len(activations) == len(paths)
        for curve, activation, points in zip(curves, activations, paths):
            assert (curve.current_transformer, curve.relays, curve.quantity, curve.unit) == (
                activation.current_transformer,
                activation.relays,
                activation.quantity,
                activation.unit,
            )


def _activations_on_curves(path: Path, solve):
    fault = solve(read_sld(path))
    return [
        (curve, activation.time_s, points)
        for curve, activation, points in zip(
            sld_relay_characteristics(fault.data.diagram),
            sld_relay_activations(fault),
            sld_relay_fault_currents(fault),
        )
        if activation.time_s is not None
    ]


@pytest.mark.parametrize(
    "name", ["relays_last_cases", "relay_coordination", "drawn_new_components",
             "relays_directional_pgq_em_ud", "relays_at_sum_transformers"]
)  # fmt: skip
def test_a_relay_acts_where_its_current_meets_its_curve(name: str) -> None:
    acting = _activations_on_curves(CASES / f"{name}.sld", solve_sld_dynamic_fault)
    assert acting
    for curve, time, points in acting:
        if (curve.relays, curve.quantity) == (("G",), "P"):
            # its definite current is below the set current of its equation, for which Elplek
            # has a time there too: it acts below the end of the vertical line
            assert curve.points[0] == (700, MAX_TIME)
            continue
        current = float(np.interp(time, [t for _, t in points], [i for i, _ in points]))
        # Elplek joins the instants by straight lines, and the current may be at a step
        near = [curve.time(current * share) for share in np.linspace(0.97, 1.03, 61)]
        near = [t for t in near if t is not None]
        assert near, (curve, time)
        assert min(near) * 0.97 <= time <= max(near) * 1.03, (curve.relays, curve.quantity)


@pytest.mark.parametrize("name", ["relays_last_cases", "relay_coordination"])
def test_a_constant_current_gives_the_time_of_the_curve(name: str) -> None:
    acting = _activations_on_curves(CASES / f"{name}.sld", solve_sld_iec_fault)
    assert acting
    below = set()
    for curve, time, points in acting:
        if points[0][0] < curve.points[0][0]:
            below.add(curve.relays[0])
        else:
            assert curve.time(points[0][0]) == pytest.approx(time, rel=2e-3)
    # Elplek has a time below the set current for user defined equations, and for an
    # electromechanical relay up to 0.1 times the set current before its table
    assert below == ({"EM1", "PG1", "PG2", "PG3", "PG4", "G"} if "last" in name else set())


def _drawn(symbol: str, *settings: dict[str, object]):
    """A relay at a current transformer of 400/5 A, set in secondary amperes."""
    diagram = draw.add(draw.new_diagram(), "CurrTrafo_d_img", 320, 320)
    diagram = draw.add(diagram, symbol, *diagram.components[0].points[2])
    for place, values in enumerate(({"p1": 400, "p2": 5, "p5": 1}, *settings)):
        for key, text in values.items():
            diagram = edit.change_parameter(diagram, place, key.replace("_", " "), str(text))
    return diagram


def test_a_curve_has_primary_currents_and_steps() -> None:
    """IEC normal inverse from 5 A (400 A primary), 20 A in 0.5 s and 50 A in 0.1 s."""
    settings = {"p1": 1, "p4": 1, "p7": 5, "p16": 0.2, "p28": 20, "p31": 0.5, "p34": 50,
                "p37": 0.1}  # fmt: skip
    (phase, ground, negative) = sld_relay_characteristics(_drawn("PGQrelay_d_img", settings))
    assert (ground.points, negative.points) == ((), ())
    assert phase.time(399) is None
    assert phase.time(800) == pytest.approx(0.2 * 0.14 / (2**0.02 - 1), rel=1e-3)
    assert phase.time(1599) == pytest.approx(0.2 * 0.14 / (4**0.02 - 1), rel=1e-3)
    assert phase.points[-4:] == ((1600, 0.5), (4000, 0.5), (4000, 0.1), (100000, 0.1))
    assert [phase.time(i) for i in (2000, 3999, 5000)] == [0.5, 0.5, 0.1]
    # up to a largest primary current, as Elplek's graph
    diagram = _drawn("PGQrelay_d_img", settings | {"p55": 8000})
    assert sld_relay_characteristics(diagram)[0].points[-1] == (8000, 0.1)


def test_a_definite_time_alone_begins_at_the_top() -> None:
    (curve, *_) = sld_relay_characteristics(_drawn("RCrelay_d_img", {"p49": 10, "p55": 0.3}))
    assert curve.points == ((800, MAX_TIME), (800, 0.3), (100000, 0.3))


def test_a_user_defined_curve_goes_through_its_points() -> None:
    settings = {"p7": 5, "p25": 1, "points_0": "1.5 2 5 0.5 20 0.1", "p13": 1}
    (curve, *_) = sld_relay_characteristics(_drawn("UDrelay_d_img", settings))
    for ratio, time in ((1.5, 2), (5, 0.5), (20, 0.1)):
        assert curve.time(400 * ratio) == pytest.approx(time, rel=1e-6)


def test_a_new_relay_has_no_curve() -> None:
    assert [c.points for c in sld_relay_characteristics(_drawn("PGQrelay_d_img"))] == [()] * 3
