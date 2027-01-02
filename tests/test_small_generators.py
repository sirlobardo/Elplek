"""Small generators in a load flow, which Elplek takes for isolated ones.

There are no values of Elplek here: that it does so is from `Unconnected` and `SolveLoadFlow`.
"""

from __future__ import annotations

import re
import warnings
from pathlib import Path

import pytest

from elplek import GeneratorPowerWarning, read_sld, solve_sld_load_flow
from elplek.gui.edit import change_parameter
from elplek.gui.language import is_known

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases"
VOLTAGE = 13800.0


def _changed(diagram, label, **values):
    place = next(i for i, c in enumerate(diagram.components) if c.label == label)
    for name, value in values.items():
        diagram = change_parameter(diagram, place, name, repr(value))
    return diagram


def _plant(power: float):
    """A generator of this nominal power with X = 2 per unit on a 13.8 kV network of 50 MVA."""
    diagram = read_sld(CASES / "sld" / "lf_generator_load.sld")
    base, network = VOLTAGE**2 / power, VOLTAGE**2 / 50e6
    diagram = _changed(diagram, "F1", Vpp=VOLTAGE, R1=0.1 * network, X1=network)
    diagram = _changed(diagram, "T1", V1=VOLTAGE, V2=VOLTAGE, X=network / 20, R=0.0)
    diagram = _changed(diagram, "Ld1", VA=1e6, Vn=VOLTAGE)
    return _changed(diagram, "G1", Vn=VOLTAGE, Rs=0.0, X=2 * base, P=0.8 * power, VAn=power)


def _solved(diagram, **options):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = solve_sld_load_flow(diagram, **options)
    return result, [str(w.message) for w in caught if w.category is GeneratorPowerWarning]


def test_a_generator_without_its_power_is_told() -> None:
    result, (told,) = _solved(_plant(3e6))
    assert abs(result.load_flow.generator_powers[0].real) < 1e3
    assert re.match(r"G1 gives out \S+ MW here and not its 2\.4 MW: like Elplek, ", told)
    assert is_known(told)


def test_nothing_is_told_of_one_with_its_power() -> None:
    result, told = _solved(_plant(10e6))
    assert 3 * result.load_flow.generator_powers[0].real == pytest.approx(8e6, rel=1e-3)
    assert not told


def test_given_output_voltages_have_no_power_to_miss() -> None:
    assert not _solved(_plant(3e6), calculation="output_voltages")[1]


@pytest.mark.parametrize("path", sorted(CASES.rglob("*.sld")), ids=lambda path: path.name)
def test_no_reference_diagram_has_such_a_generator(path) -> None:
    """Those of `lf_parallel_tap_limits.sld` have no feeder, and there the loads decide."""
    try:
        assert not _solved(read_sld(path))[1]
    except (NotImplementedError, ValueError):
        pytest.skip("it has no load flow")
