"""The dynamic faults of Elplek's example `ex3.sld` and the pages of Elplek's report window."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python-port" / "reference-cases"))
import compare_sld_dynamic_ex3 as reference  # noqa: E402

from elplek.asynchronous_fault import AsynchronousFaultNetwork  # noqa: E402
from elplek.mixed_machine_fault import _asynchronous_current_ratio  # noqa: E402


def test_the_whole_reports_are_read() -> None:
    example = reference.diagram()
    meters = {item.label for item in example.components if item.kind == "Current Transformer"}
    assert len(meters) == 51
    assert reference.read_page(reference.OUTPUT_VOLTAGES).keys() == meters
    for name, (_, time, _) in reference.EXPORTS.items():
        assert reference.read_page(name).keys() == (meters if time else {"fault", *meters})


def test_currents_are_those_of_elplek() -> None:
    errors = reference.compare()
    assert sum(not name.endswith("angle") for name in errors) == 9 * 51 * 3 + 6 * 3
    assert {name: pair for name, pair in errors.items() if not pair[0] <= pair[1]} == {}


def _network(machines: int) -> tuple[AsynchronousFaultNetwork, complex]:
    """One source and machines of j0.2, j0.3 ... ohm behind a common j0.1 ohm."""
    source, common = 0.05j, 0.1j
    parallel = source * common / (source + common)  # the machines' common part, source at rest
    own = np.diag([0.2j + 0.1j * number for number in range(machines)])
    transfer = np.full((machines, 1), common)
    ratio = np.full((1, machines), common / (source + common))
    return AsynchronousFaultNetwork(
        machines=(None,) * machines,
        impedance=own + common,
        network_angular_frequency=314.0,
        feeder_transfer=transfer,
        feeder_admittance=np.array([[1 / (source + common)]]),
        feeder_current_ratio=ratio,
        feeder_voltage=np.array([1.0 + 0j]),
    ), parallel


def test_current_ratio_with_the_other_machines_at_constant_voltage() -> None:
    network, parallel = _network(2)
    ratio = _asynchronous_current_ratio(network)
    # the voltage of one machine drives its current into the source, the common part and the other
    for machine, other in ((0, 0.3j), (1, 0.2j)):
        terminal = parallel * other / (parallel + other)
        assert ratio[0, machine] == pytest.approx(terminal / 0.05j)


def test_current_ratio_of_one_machine_is_the_hybrid_entry() -> None:
    network, _ = _network(1)
    assert _asynchronous_current_ratio(network) == pytest.approx(network.feeder_current_ratio)


def test_the_first_fault_current_needs_the_motors_steady_currents_of_zapp() -> None:
    """0.16 A from Elplek's with the impedance of the motors at the speed of the rotor."""
    errors = reference.compare()
    name = next(n for n in errors if n.startswith("line_to_earth, fault a") and "angle" not in n)
    assert errors[name][0] < 0.02
