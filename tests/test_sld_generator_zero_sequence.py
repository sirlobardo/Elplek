"""A generator whose zero sequence has no impedance: Rs, X0 and its earthing all 0.

Elplek's ``Generzero`` writes the generator's zero sequence as an impedance, so 0 is no
problem there; the port holds the generator's bus at 0 V in the zero sequence, as it
does for a feeder without impedance in the negative one. The values are those of
Elplek's report (View > Report, "Ap", "abc", "Ik''") after a line-to-earth fault on
generator_zero_sequence_zero.sld, earth_fault_base.sld with Rs = 0.
"""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from elplek.gui.edit import change_parameter
from elplek.sld import read_sld
from elplek.sld_all_buses import solve_sld_superposition_all_buses
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_sequence_impedances import solve_sld_sequence_impedances

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
SLD = CASES / "sld" / "generator_zero_sequence_zero.sld"
REPORT = CASES / "exports" / "generator_zero_sequence_zero_report.txt"


def _elpleks_sequences() -> dict[str, list[complex]]:
    """The initial sequence currents of the current transformers in Elplek's report."""
    lines = REPORT.read_text(encoding="utf-8").splitlines()
    start = max(i for i, line in enumerate(lines) if "The initial sequence currents" in line)
    found = {}
    for line in lines[start + 2:]:
        label, *numbers = line.split()
        values = [float(n) for n in numbers]
        found[label] = [complex(values[k], values[k + 1]) for k in (0, 2, 4)]
    return found


def _within_the_display(port: complex, shown: complex) -> bool:
    """Four or five significant digits of each part, as the report shows them."""
    return all(abs(p - s) <= max(abs(s) * 5e-4, 0.051)
               for p, s in ((port.real, shown.real), (port.imag, shown.imag)))  # fmt: skip


def test_the_sequence_currents_agree_with_elplek() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fault = solve_sld_dynamic_fault(read_sld(SLD), "single_line_to_ground", times=[0.0])
    elplek = _elpleks_sequences()
    assert sorted(elplek) == ["CT1", "CT7"]
    for label, shown in elplek.items():
        port = fault.sequence_currents(label, 0)[0]
        assert all(_within_the_display(p, s) for p, s in zip(port, shown)), (label, port)
    short = fault.fault_currents[0][0]
    assert _within_the_display(short, -466.2 - 1011j)


def test_the_generator_gives_the_zero_sequence_current() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fault = solve_sld_dynamic_fault(read_sld(SLD), "single_line_to_ground", times=[0.0])
    # a radial network: what CT7 measures comes from the generator
    assert fault.sequence_currents("G1", 0)[0][2] == pytest.approx(
        fault.sequence_currents("CT7", 0)[0][2]
    )


@pytest.mark.parametrize("fault_type", ["single_line_to_ground", "double_line_to_ground_ab"])
def test_a_fault_at_the_bus_of_the_generator(fault_type) -> None:
    """The impedance is 0 there. It was 1 ohm, and the current less than half."""
    diagram = read_sld(SLD)
    place = next(i for i, c in enumerate(diagram.components) if c.kind == "Generator")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fault = solve_sld_dynamic_fault(diagram, fault_type, fault_at="B3", times=[0.0])
        near = change_parameter(diagram, place, "X0", "1e-9")
        other = solve_sld_dynamic_fault(near, fault_type, fault_at="B3", times=[0.0])
    superposition = solve_sld_superposition_all_buses(diagram, fault_type)["B3"]
    currents = fault.fault_currents[0]
    assert currents == pytest.approx(other.fault_currents[0], rel=1e-6, abs=1e-3)
    assert currents == pytest.approx(superposition, rel=1e-6, abs=1e-3)
    assert fault.sequence_currents("G1", 0)[0] == pytest.approx(
        other.sequence_currents("G1", 0)[0], rel=1e-6, abs=1e-3
    )


def test_the_zero_sequence_impedance_is_the_rest_of_the_network() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        zero = solve_sld_sequence_impedances(read_sld(SLD)).zero
        base = solve_sld_sequence_impedances(read_sld(CASES / "sld" / "earth_fault_base.sld"))
    # the generator in parallel with the rest, now 0: less than before, and not 0
    assert 0 < abs(zero) < abs(base.zero)


def _elpleks_sums() -> dict[str, complex]:
    """The sum current transformers of Elplek's report: the sum of their three phases."""
    lines = REPORT.read_text(encoding="utf-8").splitlines()
    start = lines.index("Sum current transformers")
    found = {}
    for line in lines[start + 1:]:
        if not line.strip():
            break
        label, real, imaginary = line.split()
        found[label] = complex(float(real), float(imaginary))
    return found


def test_the_ground_current_trafo_carries_the_generators_current() -> None:
    """ST5 stands behind the "Ground current trafo" gct3 at G1's earthing (``grCTres``)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fault = solve_sld_dynamic_fault(read_sld(SLD), "single_line_to_ground", times=[0.0])
    elplek = _elpleks_sums()
    assert sorted(elplek) == ["ST1", "ST5"]
    for label, shown in elplek.items():
        assert _within_the_display(sum(fault.currents(label, 0)[0]), shown), label
    assert fault.currents("ST5", 0)[0] == pytest.approx(fault.currents("G1", 0)[0])


def test_the_ground_current_trafo_has_no_current_without_earth() -> None:
    # the link to the generator is made with its zero sequence
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fault = solve_sld_dynamic_fault(read_sld(SLD), "three_phase", times=[0.0])
    assert fault.currents("ST5", 0)[0] == (0, 0, 0)
    with pytest.raises(KeyError, match="no current"):
        fault.currents("gct3", 0)


IEC_REPORT = CASES / "exports" / "generator_zero_sequence_zero_iec_report.txt"


def test_the_ground_current_trafo_in_an_iec_60909_fault() -> None:
    """Elplek's report of the IEC 60909 line-to-earth fault on the same file."""
    from elplek.sld_iec60909 import solve_sld_iec_fault

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        diagram = read_sld(SLD)
        fault = solve_sld_iec_fault(diagram, "single_line_to_ground")
        three_phase = solve_sld_iec_fault(diagram, "three_phase")
    lines = IEC_REPORT.read_text(encoding="utf-8").splitlines()
    start = lines.index("Sum current transformers")
    shown = {}
    for line in lines[start + 1:start + 3]:
        label, real, imaginary = line.split()
        shown[label] = complex(float(real), float(imaginary))
    assert sorted(shown) == ["ST1", "ST5"]
    for label, value in shown.items():
        assert _within_the_display(sum(fault[label][0]), value), label
    assert fault["ST5"][0] == pytest.approx(fault["CT7"][0])
    assert three_phase["ST5"][0] == (0, 0, 0)
