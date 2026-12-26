from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from elplek.relay_curves import USER_POINTS, _tables
from elplek.sld import SldError
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_relays import (
    _definite_time,
    _inverse_time,
    _relay_currents,
    _relay_groups,
    sld_relay_activations,
)

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_combined_relays as reference  # noqa: E402
import compare_sld_relays as simple  # noqa: E402
from compare_sld_combined_relays import (  # noqa: E402
    ELECTROMECHANICAL,
    NONE,
    PGQ,
    RECLOSER,
    USER_DEFINED,
    Module,
    drawing,
)
from compare_sld_iec60909_fault import _drawn  # noqa: E402
from compare_sld_relays import DELTAS  # noqa: E402

TIMES = (0.0, 1.0, 2.0, 3.0, 4.0)


def activations(diagram):
    return sld_relay_activations(solve_sld_dynamic_fault(diagram, "single_line_to_ground"))


def relay(symbol: str, *modules: Module):
    count = 6 if symbol in (RECLOSER, USER_DEFINED) else 3
    return symbol, (*modules, *[NONE] * (count - len(modules)))


def test_activation_times_reproduce_elplek() -> None:
    for name, (error, limit) in reference.compare().items():
        assert error <= limit, name


def test_entries_of_the_modules() -> None:
    entries = activations(
        drawing({"CT37": relay(PGQ, Module(Is=200)), "CT38": relay(RECLOSER)}, simple=("CT38",))
    )
    modules = [(e.current_transformer, e.relays, e.quantity, e.unit) for e in entries]
    pgq, recloser = ("CT37-relay",), ("CT38-relay",)
    assert modules == [
        *(("CT37", pgq, quantity, 1) for quantity in "PGQ"),
        # the simple relay is a group of its own
        ("CT38", ("CT38-1",), None, 1),
        *(("CT38", recloser, quantity, unit) for quantity in "PGQ" for unit in (1, 2)),
    ]
    assert [entry.relay for entry in entries[:3]] == ["CT37-relay", None, None]


def test_place_of_a_combined_relay() -> None:
    diagram = drawing({"CT38": relay(PGQ)})
    assert [len(relays) for _, relays in _relay_groups(diagram)] == [1]
    x, y = next(c for c in diagram.components if c.label == "CT38").points[2]
    others = tuple(c for c in diagram.components if c.label != "CT38-relay")

    def groups(symbol: str, left: int, top: int, in_use: bool = True) -> int:
        component = _drawn(symbol, "relay", (0, 0), {})
        component = replace(component, in_use=in_use)
        dx, dy = (end - start for end, start in zip((left, top), (component.left, component.top)))
        moved = replace(component, left=component.left + dx, top=component.top + dy)
        return len(_relay_groups(replace(diagram, components=(*others, moved))))

    placed = next(c for c in diagram.components if c.label == "CT38-relay")
    assert groups(PGQ, placed.left, placed.top) == 1
    assert groups(PGQ, placed.left, placed.top, in_use=False) == 0
    # with its voltage connection at the current transformer it gets no current
    voltage = _drawn(PGQ, "relay", (x, y), {})
    assert groups(PGQ, voltage.left, voltage.top) == 0


def test_currents_of_the_quantities() -> None:
    sequences = np.array([[3.0, 2.0j, 1.0]])

    def currents(symbol: str, triple: bool, **parameters: float) -> dict[str, float]:
        component = _drawn(symbol, "CT", (0, 0), parameters)
        values = _relay_currents(component, sequences, triple)
        return {name: float(value[0]) for name, value in values.items()}

    star = currents("CurrTrafo_r", True)
    assert (star["G"], star["Q"]) == (pytest.approx(3), pytest.approx(6))
    assert currents("CurrTrafo_r", False)["Q"] == pytest.approx(2)
    total = currents("sumtrafo_r", False)
    assert total == {"P": pytest.approx(3), "G": pytest.approx(3), "Q": pytest.approx(2)}
    # behind a delta it is three times the current, whatever the option
    delta = currents("CurrTrafo_r", False, p1=100, p2=5, p3=1, p4=20, p5=1)
    assert (delta["G"], delta["Q"]) == (0, pytest.approx(6 / 20))


def test_definite_time_with_another_current_after_it() -> None:
    falling, rising = (10.0, 8.0, 6.0, 4.0, 2.0), (2.0, 4.0, 6.0, 8.0, 10.0)
    assert _definite_time(TIMES, falling, [(5.0, 3.0)], rising) == (None, -1)
    assert _definite_time(TIMES, falling, [(5.0, 2.0)], rising) == (2.0, 0)
    assert _definite_time(TIMES, falling, [(5.5, 2.5)]) == (None, -1)
    assert _definite_time(TIMES, falling, [(7.0, 2.0)], rising) == (2.5, 0)


def test_least_time_of_the_inverse_characteristic() -> None:
    constant = (6.0,) * len(TIMES)

    def time(least: float) -> float | None:
        return _inverse_time(TIMES, constant, lambda current: 1.5, 2.0, None, least)

    assert time(0.0) == pytest.approx(1.5)
    assert time(2.5) == 2.5


@pytest.mark.parametrize("fault_type", ["single_line_to_ground", "line_to_line_ab", "three_phase"])
def test_a_pgq_relay_acts_like_simple_ones(fault_type: str) -> None:
    """With the same characteristics, also between the two."""
    for name in ("between the two characteristics", "two definite times"):
        group = simple.CASES[name].relays["CT38"]
        (start, multiplier), = [entry[1:] for entry in group if entry[0] == simple.NORMAL]
        definite = tuple(entry[1:] for entry in group if entry[0] == simple.DEFINITE)
        module = Module(1, start, multiplier, definite=definite)
        fault = solve_sld_dynamic_fault(drawing({"CT38": relay(PGQ, module)}), fault_type)
        expected = simple.CASES[name].solve(fault_type)["CT38"].time_s
        assert sld_relay_activations(fault)[0].time_s == pytest.approx(expected)


def test_the_equation_of_elplek_s_folder() -> None:
    """Curve 1 of group 12 is InverseEPAC.equ, the normal inverse curve of group 1."""
    inverse = drawing({"CT37": relay(PGQ, Module(1, 200))})
    equation = drawing({"CT37": relay(PGQ, Module(1, 200, group=12))})
    (time, *_) = (entry.time_s for entry in activations(inverse))
    assert time is not None
    assert next(entry.time_s for entry in activations(equation)) == pytest.approx(time)
    fault = solve_sld_dynamic_fault(equation, "single_line_to_ground")
    assert sld_relay_activations(fault, folder_equations=())[0].time_s is None


def test_refusals() -> None:
    def refused(symbol: str, module: Module, message: str) -> None:
        with pytest.raises(SldError, match=message):
            activations(drawing({"CT37": relay(symbol, module)}))

    for points in (((1, 2), (2, 0), (3, 1)), ((0, 0), (2, 1)), ((1, 2), (-1, 0))):
        refused(USER_DEFINED, Module(1, 200, points=points), "a point that is not positive")
    late = Module(definite=((200, 20),))
    for symbol in (PGQ, ELECTROMECHANICAL, RECLOSER):
        refused(symbol, late, "t = 20 s is not within")
    # what has no settings needs no equation
    assert activations(drawing({"CT37": relay(PGQ, Module(1, 0, group=12))}))[0].time_s is None


def test_recloser_watches_the_phases_behind_a_delta() -> None:
    """From the fourth module on, after the definite time."""
    modules = [NONE] * 6
    modules[3] = Module(definite=((2, 0.02),))
    case = drawing({"CT38": (RECLOSER, tuple(modules))}, {"CT38": DELTAS["CT38"]})
    ground = activations(case)[3]
    assert (ground.quantity, ground.unit) == ("G", 2)
    assert ground.time_s == pytest.approx(0.0325, abs=0.005)
    modules[2], modules[3] = modules[3], NONE
    case = drawing({"CT38": (RECLOSER, tuple(modules))}, {"CT38": DELTAS["CT38"]})
    # the third one watches the negative sequence current, which is above 2 A all the time
    assert activations(case)[2].time_s is None


def test_a_user_defined_relay_acts_like_a_recloser_relay() -> None:
    """With the points of one of its curves."""
    table = _tables()["recloser"]
    curve = next(iter(table["curves"].values()))
    points = tuple(zip(table["currents"], curve, strict=True))[:USER_POINTS]
    settings = {"Is": 100, "k": 2, "adder": 0.1, "least": 0.2}
    modules = [Module(1, **settings, points=points)] * 6
    times = [
        [entry.time_s for entry in activations(drawing({"CT37": relay(symbol, *modules)}))]
        for symbol in (RECLOSER, USER_DEFINED)
    ]
    assert None not in times[0]
    assert times[1] == pytest.approx(times[0])
