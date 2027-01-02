from __future__ import annotations

import sys
import warnings
from dataclasses import replace
from pathlib import Path

import pytest

from elplek.sld import (
    DirectionalityNotInUseWarning,
    SldComponent,
    SldDiagram,
    SldError,
    read_sld,
)
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_relays import (
    _constant_definite_time,
    _initial_relay_currents,
    sld_relay_activations,
)

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_combined_relays as combined  # noqa: E402
import compare_sld_iec60909_relays as reference  # noqa: E402
from compare_sld_combined_relays import PGQ, Module  # noqa: E402
from compare_sld_iec60909_fault import _drawn  # noqa: E402
from compare_sld_relays import DEFINITE, NORMAL, VERY, drawing  # noqa: E402

EARTH = "single_line_to_ground"
MOTOR_CURRENT = 665.31  # A at CT38 in a three-phase fault


def motor_relay(*modules: Module) -> SldDiagram:
    modules = (*modules, *[Module()] * (3 - len(modules)))
    return combined.drawing({"CT38": (PGQ, modules)})


def times(diagram: SldDiagram, fault_type: str = "three_phase") -> list[float | None]:
    return reference.module_times(solve_sld_iec_fault(diagram, fault_type), "CT38")


@pytest.mark.filterwarnings("ignore::elplek.sld.DirectionalityNotInUseWarning")
def test_times_and_currents_reproduce_elplek() -> None:
    for name, (error, limit) in reference.compare().items():
        assert error <= limit, name


def test_definite_times_of_a_constant_current() -> None:
    settings = [(7.0, 1.0), (5.0, 0.0), (4.0, 3.0), (3.0, 2.0)]
    assert _constant_definite_time(8.0, settings) == (1.0, 0)
    assert _constant_definite_time(7.0, settings) == (1.0, 0)
    # the next level counts, also when a lower one would be faster
    assert _constant_definite_time(6.0, settings) == (3.0, 2)
    assert _constant_definite_time(2.0, settings) == (None, -1)


def test_the_relay_that_acts() -> None:
    relays = ((DEFINITE, 700, 0.1), (NORMAL, 90, 0.05), (DEFINITE, 600, 2))
    (entry,) = sld_relay_activations(solve_sld_iec_fault(drawing({"CT38": relays})))
    assert (entry.time_s, entry.relay) == (2, "CT38-3")
    (entry,) = sld_relay_activations(solve_sld_iec_fault(drawing({"CT38": relays}), EARTH))
    assert entry.relay == "CT38-2"


def test_inverse_time_is_not_limited() -> None:
    """It may be far beyond the instants of a dynamic fault, and above the smallest I0."""

    def time(start: float, multiplier: float) -> float | None:
        relays = ((VERY, start, multiplier), (DEFINITE, 300, 0.0))
        return times(drawing({"CT38": relays}))[0]

    expected = 13.5 * 20 / (MOTOR_CURRENT / 600 - 1)
    assert expected > 1000
    assert time(600, 20) == pytest.approx(expected, rel=1e-3)
    assert time(670, 20) is None
    assert time(600, 0) is None
    two = drawing({"CT38": ((VERY, 90, 0.1), (NORMAL, 90, 0.1))})
    with pytest.raises(SldError, match="CT38 has more than one inverse time relay"):
        times(two)


def test_the_option_for_the_negative_sequence_has_no_influence() -> None:
    diagram = reference.CASES["PGQ, groups 1, 2, 3, 4 and 8"].diagram
    once = replace(diagram, three_times_negative=False)
    assert times(diagram, EARTH) == times(once, EARTH)


def test_currents_of_the_relays() -> None:
    phases = (3 + 0j, -4j, 0j)
    plain = _initial_relay_currents(_drawn("CurrTrafo_r", "CT", (0, 0), {}), phases)
    turn = -0.5 + 0.75**0.5 * 1j
    assert plain["P"] == pytest.approx([4])
    assert plain["G"] == pytest.approx([5])
    assert plain["Q"] == pytest.approx([abs(3 + turn**2 * -4j) / 3])
    total = _initial_relay_currents(_drawn("sumtrafo_r", "CT", (0, 0), {}), phases)
    assert total["P"] == pytest.approx([5])
    assert total["G"] == pytest.approx([15])
    assert total["Q"] == pytest.approx([0], abs=1e-12)


def test_modules() -> None:
    inverse = Module(1, 90, 0.5)
    (fast, *_) = times(motor_relay(inverse))
    assert fast is not None
    # the smallest response time, and the smallest current of the curve
    assert times(motor_relay(replace(inverse, least=fast + 1)))[0] == fast + 1
    assert times(motor_relay(replace(inverse, Is=700)))[0] is None
    # a definite time goes first
    definite = replace(inverse, definite=((500, 9.0), (100, 1.0), (800, 0.1)))
    assert times(motor_relay(definite))[0] == 9
    # InverseEPAC.equ of Elplek's folder is the same curve
    equation = replace(inverse, group=12)
    assert times(motor_relay(equation))[0] == pytest.approx(fast)


def test_directionality_of_relay_coordination_reproduces_elplek() -> None:
    """q3 of ``relay_coordination.sld`` with its module P directional (parameter 58 = 1).

    Elplek 0.9945 showed "q3 : directionality not in use" and tP = 0.10 beside q3 after a
    three-phase IEC 60909 fault of that file, changed and not saved.
    """
    diagram = read_sld(REFERENCE_CASES / "sld" / "relay_coordination.sld")

    def directional(component: SldComponent) -> SldComponent:
        if component.label != "q3":
            return component
        values = list(component.parameters)
        values[57] = 1.0
        return replace(component, parameters=tuple(values))

    changed = replace(diagram, components=tuple(map(directional, diagram.components)))
    with pytest.warns(DirectionalityNotInUseWarning) as caught:
        activations = sld_relay_activations(solve_sld_iec_fault(changed))
    assert [str(w.message) for w in caught] == ["q3 : directionality not in use"]
    (acting,) = (a for a in activations if a.relay == "q3")
    assert (acting.quantity, round(acting.time_s, 2)) == ("P", 0.1)


def test_a_directional_module_acts_with_elpleks_warning() -> None:
    plain = Module(1, 90, 0.5)
    with pytest.warns(DirectionalityNotInUseWarning) as caught:
        directional = times(motor_relay(Module(), replace(plain, directional=1)))
    assert directional == times(motor_relay(Module(), plain))
    assert [str(w.message) for w in caught] == ["CT38-relay : directionality not in use"]
    # the dynamic fault examines the direction and does not warn
    with warnings.catch_warnings():
        warnings.simplefilter("error", DirectionalityNotInUseWarning)
        sld_relay_activations(
            solve_sld_dynamic_fault(motor_relay(replace(plain, directional=1)))
        )
