"""The powers of the load flows of all reference diagrams.

That all sources give what all loads and losses take follows from the currents at the nodes
(`test_currents_at_nodes.py`). Here each component is looked at: what does not generate takes
active power, and lines and transformers take the 3 R I^2 of their data.
"""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from elplek import WyeTertiaryWarning, read_sld, solve_sld_iec_fault, solve_sld_load_flow
from elplek.gui.edit import change_parameter
from elplek.sld_load_flow import (
    _LINE,
    _gives_out,
    _line_impedance,
    _line_susceptance,
    _parallel,
)

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases"
WYE = "distance_voltage_before.sld"
GENERATE = "Feeder", "Generator", "Load"  # the VA of a load may be negative


def _taken(component, state) -> float:
    """The active power that the component keeps."""
    return sum(
        -power.real if _gives_out(component, terminal) else power.real
        for terminal, power in enumerate(state.powers)
    )


def _loss(component, state, tap: float) -> float:
    """3 R I^2 with the R of the file."""
    if component.kind == "Transmission line/km":
        charging = 0.5j * _line_susceptance(component) * state.voltages[0] / _LINE
        through = state.currents[0] - charging
        return 3 * _line_impedance(component, "R", "X").real * abs(through) ** 2
    resistance = component["R"] / _parallel(component, "parall") / (1 + tap)
    at = 0
    if component.kind == "Transformator D Y":  # Elplek has the resistance at the other side
        at = 1
        resistance *= (component["V2"] * (1 + tap) / component["V1"]) ** 2
    return 3 * resistance * abs(state.currents[at]) ** 2


@pytest.mark.parametrize("path", sorted(CASES.rglob("*.sld")), ids=lambda path: path.name)
def test_the_components_take_the_power_of_their_losses(path) -> None:
    diagram = read_sld(path)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            result = solve_sld_load_flow(diagram)
        except (NotImplementedError, ValueError) as error:
            pytest.skip(f"no load flow: {error}")
    taps = dict(zip(result.data.transformer_indices, result.taps, strict=True))
    for place, (component, state) in enumerate(zip(diagram.components, result.states, strict=True)):
        if state is None or component.kind in GENERATE:
            continue
        if component.kind == "Autotrafo" and component["D"] == 0:
            continue  # see below
        nodes = result.data.nodes[place]
        is_line = component.kind == "Transmission line/km"
        if is_line and len(nodes) > 2 and nodes[2]:
            # the state has the two ends; the rest goes out at the middle
            continue
        size = max(map(abs, state.powers))
        taken = _taken(component, state)
        assert taken >= -1e-8 * size - 1e-6, component.label
        if (is_line and all(nodes[:2])) or component.kind.startswith("Transformator"):
            loss = _loss(component, state, taps.get(place, 0.0))
            assert taken == pytest.approx(loss, abs=1e-8 * size + 1e-6), component.label


def _with_wye() -> tuple:
    diagram = read_sld(next(CASES.rglob(WYE)))
    return diagram, next(i for i, c in enumerate(diagram.components) if c.label == "AY")


def test_a_wye_tertiary_gives_power_that_nothing_supplies() -> None:
    """`AutoTrafoeqY`: with a load at the tertiary more power comes out than goes in."""
    diagram, place = _with_wye()
    unit = diagram.components[place]
    factor = unit["V2"] / unit["V1"] + (unit["V1"] - unit["V2"]) / unit["V2"]
    with pytest.warns(WyeTertiaryWarning, match=f"^AY: .* {factor:.3g} times V3") as caught:
        result = solve_sld_load_flow(diagram)
    assert len([one for one in caught if one.category is WyeTertiaryWarning]) == 1  # not for AD
    state = result["AY"]
    assert _taken(unit, state) < -0.5 * state.powers[2].real < 0
    first, second, third = state.voltages
    drop = complex(unit["R3"], unit["X3"]) * state.currents[2] * _LINE
    at_no_load = (second + (unit["V1"] - unit["V2"]) / unit["V2"] * first) * unit["V3"] / unit["V1"]
    assert third + drop == pytest.approx(at_no_load, rel=1e-4)


def test_a_delta_tertiary_has_no_message() -> None:
    diagram, place = _with_wye()
    with warnings.catch_warnings():
        warnings.simplefilter("error", WyeTertiaryWarning)
        result = solve_sld_load_flow(change_parameter(diagram, place, "D", "1"))
    assert _taken(diagram.components[place], result["AY"]) > 0


def test_the_message_comes_with_iec_60909_too() -> None:
    diagram = read_sld(next(CASES.rglob("iec_autotransformer_open_tertiary_y.sld")))
    with pytest.warns(WyeTertiaryWarning, match="^AT1: at no load the wye tertiary has"):
        solve_sld_iec_fault(diagram, "three_phase")
