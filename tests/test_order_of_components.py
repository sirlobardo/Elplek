"""The results do not depend on the order of the components in the file, or a warning tells it.

All reference diagrams are calculated again with their components in the opposite order.
"""

from __future__ import annotations

import warnings
from dataclasses import replace
from pathlib import Path

import pytest

from elplek import (
    DrawingOrderWarning,
    SourceVoltageWarning,
    read_sld,
    solve_sld_dynamic_fault,
    solve_sld_iec_fault,
    solve_sld_load_flow,
)
from elplek.gui.edit import change_parameter

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases"
FAULTS = "three_phase", "single_line_to_ground"
# its transformers give one bus 10460 and 10500 V: Elplek takes the first one and refuses more
# than 0.5 % between them
TWO_VOLTAGES = "distance_open_breakers.sld"


def _calculated(calculation):
    """The values, or None if it is refused, and whether a warning tells of the order."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            values = calculation()
        except (NotImplementedError, ValueError):
            values = None
    told = (DrawingOrderWarning, SourceVoltageWarning)
    return values, any(issubclass(one.category, told) for one in caught)


def _load_flow(diagram):
    states = solve_sld_load_flow(diagram).states
    # also by their place in the drawing, as labels may repeat
    pairs = zip(diagram.components, states, strict=True)
    found = [(c.label, c.left, c.top, s) for c, s in pairs if s]
    found.sort(key=lambda item: item[:3])
    return [abs(value) for *_, state in found for value in state.currents]


def _dynamic(diagram, kind, bus):
    fault = solve_sld_dynamic_fault(diagram, kind, fault_at=bus, times=(0.0, 0.1))
    return [abs(current) for currents in fault.fault_currents for current in currents]


def _iec(diagram, kind, bus):
    solution = solve_sld_iec_fault(diagram, kind, fault_at=bus).solution
    others = solution.peak_current or 0.0, solution.breaking_current or 0.0
    return [*map(abs, solution.fault.phase_currents), *others]


@pytest.mark.parametrize("path", sorted(CASES.rglob("*.sld")), ids=lambda path: path.name)
def test_the_opposite_order_gives_the_same(path) -> None:
    diagram = read_sld(path)
    # a label for each bus, to find it by
    diagram = replace(diagram, components=tuple(
        replace(c, label=f"~{place}") if c.kind == "bus" else c
        for place, c in enumerate(diagram.components)
    ))  # fmt: skip
    opposite = replace(diagram, components=diagram.components[::-1])
    buses = [c.label for c in diagram.components if c.kind == "bus" and c.in_use]
    ways = [("load flow", _load_flow)]
    ways += [
        (f"{way.__name__} {kind} {bus}", lambda d, w=way, k=kind, b=bus: w(d, k, b))
        for bus in buses
        for kind in FAULTS
        for way in (_dynamic, _iec)
    ]
    for name, way in ways:
        values, told = _calculated(lambda w=way: w(diagram))
        others, told_too = _calculated(lambda w=way: w(opposite))
        if told or told_too:
            continue
        assert (values is None) == (others is None), name
        if values:
            limit = 0.005 if path.name == TWO_VOLTAGES and "_iec" in name else 1e-5
            size = max(values)
            assert others == pytest.approx(values, abs=limit * size + 2e-3), name


def _of_order(calculation) -> list[str]:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        calculation()
    return [str(w.message) for w in caught if issubclass(w.category, DrawingOrderWarning)]


def test_different_generators_on_one_bus() -> None:
    diagram = read_sld(CASES / "sld" / "lf_parallel_generators.sld")
    (told,) = _of_order(lambda: solve_sld_load_flow(diagram))
    assert told.startswith("G1, G2: how these generators on one bus share the reactive power")
    assert not _of_order(lambda: solve_sld_load_flow(diagram, calculation="output_voltages"))
    second = next(i for i, c in enumerate(diagram.components) if c.label == "G2")
    power = str(diagram.find("G1")["P"])
    assert not _of_order(lambda: solve_sld_load_flow(change_parameter(diagram, second, "P", power)))


def test_the_last_generator_decides_about_the_auxiliary_transformer() -> None:
    diagram = read_sld(CASES / "sld" / "iec_auxiliary_transformers.sld")
    place = [i for i, c in enumerate(diagram.components) if c.kind == "bus" and c.in_use][4:]
    opposite = replace(diagram, components=diagram.components[::-1])
    last = len(diagram.components) - 1
    found = {
        i: (
            _of_order(lambda i=i: solve_sld_iec_fault(diagram, fault_at=i)),
            _of_order(lambda i=i: solve_sld_iec_fault(opposite, fault_at=last - i)),
        )
        for i in place
    }
    assert not any(file for file, _ in found.values())  # the station of the faults is the last
    told = [text for _, texts in found.values() for text in texts]
    assert told and all(text.startswith("GA1: this generator comes last") for text in told)
