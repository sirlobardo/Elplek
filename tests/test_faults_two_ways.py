"""The four faults at every bus of all reference diagrams, by superposition and as dynamic faults.

Both are the same at the beginning, but for two things that only the dynamic fault has: the
quadrature axis of synchronous machines, which is made equal to the direct one here, and Elplek's
simplified effect of synchronous and asynchronous machines on each other.
"""

from __future__ import annotations

import warnings
from dataclasses import replace
from pathlib import Path

import pytest

from elplek.gui.edit import change_parameter
from elplek.sld import SldError, read_sld
from elplek.sld_fault_steps import FAULTS, sld_fault_steps
from elplek.sld_load_flow import _value

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases"
SYNCHRONOUS = ("Generator", "Synch.Motor")
ASYNCHRONOUS = "Asynchronous Motor or Generator"
REFUSED = "no limit", "the fault is at a terminating star", "must be positive"


@pytest.mark.parametrize("path", sorted(CASES.rglob("*.sld")), ids=lambda path: path.name)
def test_both_ways_give_the_same_current(path) -> None:
    diagram = read_sld(path)
    for place, component in enumerate(diagram.components):
        if component.kind in SYNCHRONOUS:
            transient, subtransient = _value(component, "X'"), _value(component, 'X"')
            if transient <= subtransient:  # Elplek replaces it so
                transient = 1.5 * subtransient
            diagram = change_parameter(diagram, place, "Xq'", repr(transient))
            diagram = change_parameter(diagram, place, 'Xq"', repr(subtransient))
    # a label for each bus, to find it by
    diagram = replace(diagram, components=tuple(
        replace(c, label=f"~{place}") if c.kind == "bus" else c
        for place, c in enumerate(diagram.components)
    ))  # fmt: skip
    kinds = {c.kind for c in diagram.components if c.in_use}
    largest = 0.015 if ASYNCHRONOUS in kinds and kinds & set(SYNCHRONOUS) else 1e-6
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for component in diagram.components:
            if component.kind != "bus" or not component.in_use:
                continue
            for fault in FAULTS:
                try:
                    steps = sld_fault_steps(diagram, fault, fault_at=component.label)
                except NotImplementedError:
                    pytest.skip("it has an unsymmetrical load")
                except SldError as error:
                    assert any(text in str(error) for text in REFUSED), error
                    continue
                size = max(map(abs, steps.dynamic))
                assert steps.phase_currents == pytest.approx(
                    steps.dynamic, abs=max(largest * size, 0.002)
                ), (component.label, fault)
