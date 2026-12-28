"""Faults of `GPP.sld` and the pages of Elplek's report window."""

from __future__ import annotations

import sys
from cmath import rect
from math import radians
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python-port" / "reference-cases"))
import compare_sld_dynamic_ex3 as ex3  # noqa: E402
import compare_sld_gpp as reference  # noqa: E402
from compare_sld_dynamic_ex3 import _at  # noqa: E402

from elplek import (  # noqa: E402
    ElplekUnconnected,
    sld_load_flow_network,
    solve_elplek_load_flow,
    solve_sld_load_flow,
)


def test_the_whole_reports_are_read() -> None:
    example = reference.diagram()
    meters = {item.label for item in example.components if item.kind == "Current Transformer"}
    assert len(meters) == 14
    for name in reference.IEC_EXPORTS.values():
        assert reference.read_report(name)[0].keys() == {"fault", *meters}
    for name in (reference.OUTPUT_VOLTAGES, reference.NOT_CONVERGED, reference.FAULT_ON_B1):
        assert reference.read_dynamic(name).keys() == meters
    for name, (_, time) in reference.DYNAMIC_EXPORTS.items():
        assert reference.read_dynamic(name).keys() == (meters if time else {"fault", *meters})


def test_currents_are_those_of_elplek() -> None:
    errors = reference.compare()
    sizes = [name for name in errors if not name.endswith("angle")]
    assert len(sizes) == (4 * 15 + 14 + 8 + 4 * 15 + 14) * 3 + 4 * 2 + 14 * 3 * 2
    assert {name: pair for name, pair in errors.items() if not pair[0] <= pair[1]} == {}


def test_the_port_finds_a_load_flow() -> None:
    """Elplek converges only with the fault on B1, which must not change the port's currents."""
    for example in (reference.diagram(), reference.fault_on_b1()):
        flow = solve_sld_load_flow(example)
        for label in reference.GENERATORS:
            size, _ = reference.flow_current(example, flow, label)[0]
            assert size == pytest.approx(146.891, abs=0.001)


@pytest.mark.parametrize("module, corrections", [(reference, 2), (ex3, 4)])
def test_generators_taken_for_isolated_ones_do_not_converge(module, corrections) -> None:
    """The fault is drawn on their bus, and `FindCompOfNode` overwrites Elplek's flag."""
    data = sld_load_flow_network(module.diagram(), generator_powers=True)
    fault = next(
        nodes[0]
        for component, nodes in zip(data.diagram.components, data.nodes, strict=True)
        if component.kind == "Short Circuit"
    )
    assert {generator.bus_id for generator in data.generators} == {fault}

    def flow(flagged: bool):
        return solve_elplek_load_flow(
            data.network(),
            slack_voltages=data.slack_voltages,
            generators=data.generators,
            loads=data.loads,
            unconnected=ElplekUnconnected(
                generators=(flagged,) * len(data.generators), loads=(False,) * len(data.loads)
            ),
            elplek_stop=True,
        )

    assert flow(False).iterations == corrections
    with pytest.raises(ValueError, match="did not converge in 25 iterations"):
        flow(True)


def test_angles_between_instants_do_not_pass_180_degrees() -> None:
    old, new = rect(1.0, radians(170.0)), rect(3.0, radians(-170.0))
    [(size, angle)] = _at((0.0, 1.0), [(old,), (new,)], 0.25)
    assert size == pytest.approx(1.5)
    assert angle == pytest.approx(85.0)
