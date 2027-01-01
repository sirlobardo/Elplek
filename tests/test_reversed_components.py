"""A component drawn the other way round is the same component.

The two ends of the lines, impedances, transformers and current transformers of all reference
diagrams change places here, and the data that belong to an end go with it.
"""

from __future__ import annotations

import copy
import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

import elplek.sld_load_flow_currents as load_flow_currents
from elplek import (
    AutotransformerCurrentWarning,
    TerminatingStarWarning,
    read_sld,
    solve_sld_dynamic_fault,
    solve_sld_iec_fault,
    solve_sld_load_flow,
)
from elplek.sld import _MUTUAL_NODES, SLD_PARAMETERS
from elplek.sld_load_flow import _MUTUAL, _MUTUAL_FIRST_LINE, _SERIES, _clock

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases"
PATHS = sorted(CASES.rglob("*.sld"))
FAULTS = "three_phase", "single_line_to_ground"
LINE, CURRENT = "Transmission line/km", "Current Transformer"
SAME = (*_SERIES, "Open line fault", _MUTUAL)
TRANSFORMERS = {
    "Transformator": "Transformator",
    "Transformator D D": "Transformator D D",
    "Transformator Y D": "Transformator D Y",
    "Transformator D Y": "Transformator Y D",
}
NOTHING_BEHIND = "CT9"  # of coordination_ground_current.sld, at a neutral: 0 A from that side


def _changed(component, kind=None, **values):
    kind = kind or component.kind
    old = dict(zip(SLD_PARAMETERS[component.kind][0], component.parameters, strict=True))
    old.update(values)
    names, defaults = SLD_PARAMETERS[kind]
    parameters = tuple(old.get(*pair) for pair in zip(names, defaults, strict=True))
    return replace(component, kind=kind, parameters=parameters)


def _other_side(unit):
    """The transformer with its data referred to what was the secondary."""
    square = (unit["V2"] / unit["V1"]) ** 2
    values = {name: unit[name] * square for name in ("X", "R")}
    values["Io1"] = unit["Io1"] * unit["V1"] / unit["V2"]
    for one, other in (("V1", "V2"), ("Vs1", "Vs2")):
        values[one], values[other] = unit[other], unit[one]
    if unit.kind != "Transformator D D":
        values |= {name: unit[name] * square for name in ("X0", "R0")}
    if unit.kind == "Transformator":
        for one, other in (("Rg1", "Rg2"), ("Xg1", "Xg2")):
            values[one], values[other] = unit[other], unit[one]
    elif unit.kind != "Transformator D D":
        old, new = ("1", "2") if unit.kind == "Transformator Y D" else ("2", "1")
        values |= {f"{name}{new}": unit[f"{name}{old}"] for name in ("Rg", "Xg")}
        values["+30?"] = _clock(unit)  # the lead of one side is the lag of the other
    return _changed(unit, TRANSFORMERS[unit.kind], **values)


def _reversed(component, kinds):
    if component.kind not in kinds:
        return component
    points = list(component.points)
    if component.kind == LINE:
        turned = _changed(component, s1=1 - component["s1"])
    elif component.kind == _MUTUAL:
        middle = f"p{_MUTUAL_FIRST_LINE - 1}"
        turned = _changed(component, **{middle: 1 - component[middle]})
    elif component.kind in TRANSFORMERS:
        turned = _other_side(component)
    else:
        turned = copy.copy(component)
    step = _MUTUAL_NODES if component.kind == _MUTUAL else len(points)
    for first in range(0, len(points), step):
        points[first], points[first + 1] = points[first + 1], points[first]
    turned.__dict__["points"] = tuple(points)  # the cached property
    return turned


def _labelled(path):
    """The diagram with a label for each bus, to find it by, and no fixed taps."""
    diagram = read_sld(path)
    components = []
    for place, component in enumerate(diagram.components):
        if component.kind == "bus":
            component = replace(component, label=f"~{place}")
        elif component.kind in TRANSFORMERS:
            component = _changed(component, tap=0.0)
        components.append(component)
    return replace(diagram, components=tuple(components))


def _turn(diagram, kinds):
    turned = tuple(_reversed(c, kinds) for c in diagram.components)
    return replace(diagram, components=turned)


def _solve(calculation):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return calculation()
        except (NotImplementedError, ValueError):
            return None


def _buses(diagram):
    return [c.label for c in diagram.components if c.kind == "bus" and c.in_use]


def _voltages(diagram):
    result = solve_sld_load_flow(diagram)
    found = result.load_flow.bus_voltages
    pairs = zip(diagram.components, result.data.nodes, strict=True)
    return [abs(found.get(own[0], 0)) for c, own in pairs if c.kind == "bus" and c.in_use]


def _dynamic(diagram, kind, bus):
    fault = solve_sld_dynamic_fault(diagram, kind, fault_at=bus, times=(0.0, 0.1))
    return [abs(current) for currents in fault.fault_currents for current in currents]


def _iec(diagram, kind, bus):
    solution = solve_sld_iec_fault(diagram, kind, fault_at=bus).solution
    others = solution.peak_current or 0.0, solution.breaking_current or 0.0
    return [*map(abs, solution.fault.phase_currents), *others]


@pytest.mark.parametrize(("kinds", "flow", "fault"), [
    (SAME, 1e-6, 1e-6),
    # the no-load current flows at the other side of their impedance
    (tuple(TRANSFORMERS), 1e-4, 2e-3),
], ids=["lines", "transformers"])  # fmt: skip
@pytest.mark.parametrize("path", PATHS, ids=lambda path: path.name)
def test_the_results_are_the_same(path, kinds, flow, fault) -> None:
    diagram = _labelled(path)
    if not any(c.kind in kinds for c in diagram.components):
        return
    turned = _turn(diagram, kinds)
    ways = [("load flow", _voltages, flow)]
    ways += [
        (f"{way.__name__} {kind} {bus}", lambda d, w=way, k=kind, b=bus: w(d, k, b), fault)
        for bus in _buses(diagram)
        for kind in FAULTS
        for way in (_dynamic, _iec)
    ]
    for name, way, limit in ways:
        values = _solve(lambda w=way: w(diagram))
        others = _solve(lambda w=way: w(turned))
        assert (values is None) == (others is None), name
        if values:
            assert others == pytest.approx(values, abs=limit * max(values) + 1e-6), name


def _measured(through, place):
    """The current of a current transformer, or None if a message tells that it is not all."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        current = through(place)
    told = AutotransformerCurrentWarning, TerminatingStarWarning
    return None if any(issubclass(one.category, told) for one in caught) else np.array(current)


@pytest.mark.parametrize("path", PATHS, ids=lambda path: path.name)
def test_a_reversed_current_transformer_shows_the_opposite_current(path) -> None:
    diagram = _labelled(path)
    places = [
        place
        for place, c in enumerate(diagram.components)
        if c.kind == CURRENT and c.in_use
        and (path.name, c.label) != ("coordination_ground_current.sld", NOTHING_BEHIND)
    ]  # fmt: skip
    if not places:
        return
    turned = _turn(diagram, (CURRENT,))
    ways = [("load flow", solve_sld_load_flow)]
    ways += [
        (f"{kind} {bus}", lambda d, k=kind, b=bus: solve_sld_dynamic_fault(
            d, k, fault_at=b, times=(0.0,)
        ))
        for bus in _buses(diagram)
        for kind in FAULTS
    ]  # fmt: skip
    for name, way in ways:
        results = [_solve(lambda w=way, d=d: w(d)) for d in (diagram, turned)]
        assert (results[0] is None) == (results[1] is None), name
        if results[0] is None:
            continue
        pairs = []
        for place in places:
            one, other = (
                _measured(
                    (lambda p, r=r: load_flow_currents._through(r, p))
                    if name == "load flow"
                    else r._through,
                    place,
                )
                for r in results
            )
            if one is not None and other is not None:
                pairs.append((diagram.components[place].label, one, other))
        # Elplek's 10 uS at loads and 2 uS at open lines are in no current
        size = max((abs(one).max() for _, one, _ in pairs), default=0.0)
        for label, one, other in pairs:
            assert abs(one + other).max() <= 5e-5 * size + 2e-3, (name, label)


def test_a_star_beside_a_current_transformer_in_a_load_flow() -> None:
    """The star's current is left out, as in a fault, and a message tells it."""
    diagram = read_sld(CASES / "sld" / "iec_terminating_star.sld")
    with pytest.warns(TerminatingStarWarning, match="^CT36 shows a current without that of the"):
        shown = load_flow_currents.sld_load_flow_current(
            solve_sld_load_flow(_turn(diagram, (CURRENT,))), "CT36"
        )
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        true = load_flow_currents.sld_load_flow_current(solve_sld_load_flow(diagram), "CT36")
    assert abs(shown) < 1e-6
    assert abs(true) > 100
