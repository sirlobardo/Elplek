"""The currents at every node of all reference diagrams add up to nothing (Kirchhoff).

What a current transformer measures is the sum of what the components on its first side give
out. Here that side is one node, with all its components, so the sum has to be zero.
"""

from __future__ import annotations

import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

import elplek.sld_dynamic_fault as dynamic
import elplek.sld_iec60909 as iec
import elplek.sld_load_flow_currents as load_flow
from elplek import read_sld, solve_sld_load_flow
from elplek.gui.edit import change_parameter
from elplek.sld import connect_sld

ROOT = Path(__file__).parents[1]
CASES = ROOT / "python-port" / "reference-cases"
FAULTS = "three_phase", "single_line_to_ground"
LINE = "Transmission line/km"
# Elplek gives no current of a neutral, leaves out that of a star, and reverses one of an
# autotransformer
LEFT_OUT = "Ground current trafo", "Terminating Star", "Autotrafo"


@pytest.mark.parametrize("path", sorted(CASES.rglob("*.sld")), ids=lambda path: path.name)
def test_the_currents_at_a_node_add_up_to_nothing(path, monkeypatch) -> None:
    diagram = read_sld(path)
    # a label for each bus, to find it by
    diagram = replace(diagram, components=tuple(
        replace(c, label=f"~{place}") if c.kind == "bus" else c
        for place, c in enumerate(diagram.components)
    ))  # fmt: skip
    nodes = connect_sld(diagram)
    used = [(c, own) for c, own in zip(diagram.components, nodes, strict=True) if c.in_use]
    left_out = {node for c, own in used if c.kind in LEFT_OUT for node in own}
    left_out |= {own[2] for c, own in used if c.kind == "Generator" and len(own) > 2}
    checked = {node for _, own in used for node in own if node} - left_out
    side: set[int] = set()
    for module in (dynamic, iec, load_flow):
        monkeypatch.setattr(module, "_current_transformer_side", lambda *_: (nodes, side))

    def largest(through) -> float:
        found = 0.0
        for node in checked:
            side.clear()
            side.add(node)
            found = max(found, abs(through()).max())
        return found

    # the IEC 60909 faults leave out the capacitance of lines, but Elplek shows its current
    without = diagram
    for place, component in enumerate(diagram.components):
        if component.kind == LINE:
            without = change_parameter(without, place, "S", "0")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            result = solve_sld_load_flow(diagram)
        except (NotImplementedError, ValueError):
            pass
        else:
            size = max(abs(c) for state in result.states if state for c in state.currents)
            sums = largest(lambda: np.array([load_flow._through(result, 0)]))
            assert sums <= 5e-5 * size + 1e-3
        buses = [c.label for c in diagram.components if c.kind == "bus" and c.in_use]
        for bus in buses:
            for kind in FAULTS:
                try:
                    fault = dynamic.solve_sld_dynamic_fault(
                        diagram, kind, fault_at=bus, times=(0.0,)
                    )
                except (NotImplementedError, ValueError):
                    pass
                else:
                    size = max(map(abs, fault.fault_currents[0]))
                    assert largest(lambda f=fault: f._through(0)) <= 1e-6 * size + 1e-3, bus
                try:
                    initial = iec.solve_sld_iec_fault(without, kind, fault_at=bus)
                except (NotImplementedError, ValueError):
                    continue
                size = max(map(abs, initial.solution.fault.phase_currents))
                sums = largest(lambda f=initial: np.array(f._through(0)))
                assert sums <= 1e-6 * size + 1e-3, bus
