from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_sequence_impedances import solve_sld_sequence_impedances

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_gai_2021_fig6 as gai  # noqa: E402
from compare_sld_iec60909_fault import _changed, _drawn  # noqa: E402

MACHINES = REFERENCE_CASES / "sld" / "sync_two_generator_asm_fault.sld"


def test_elplek_0995_without_machines() -> None:
    """What Elplek 0.995 showed, with the feeder at 0 ohm on screen."""
    found = solve_sld_sequence_impedances(gai.without_impedance(read_sld(gai.DIAGRAM)))
    for value in (found.thevenin, found.transient, found.transient_negative):
        assert value == pytest.approx(found.positive, abs=1e-9)
    assert found.positive.real == pytest.approx(5.5446, abs=5e-5)
    assert found.positive.imag == pytest.approx(19.738, abs=5e-4)
    assert found.negative == pytest.approx(found.positive, abs=5e-4)
    assert found.zero.real == pytest.approx(3.6617, abs=5e-5)
    assert found.zero.imag == pytest.approx(35.307, abs=5e-4)


def _without(diagram, kind: str):
    return replace(diagram, components=tuple(
        replace(c, in_use=False) if c.kind == kind else c for c in diagram.components
    ))  # fmt: skip


def test_the_transient_network_leaves_out_asynchronous_machines() -> None:
    diagram = read_sld(MACHINES)
    found = solve_sld_sequence_impedances(diagram)
    alone = solve_sld_sequence_impedances(_without(diagram, "Asynchronous Motor or Generator"))
    assert found.transient == pytest.approx(alone.transient, rel=1e-12)
    assert found.transient_negative == pytest.approx(alone.transient_negative, rel=1e-12)
    assert abs(found.positive) < abs(alone.positive)
    assert abs(found.positive) < abs(found.transient) < abs(found.thevenin)


def test_a_fault_at_a_feeder_without_impedance() -> None:
    diagram = gai.without_impedance(read_sld(gai.DIAGRAM))
    at_the_feeder = replace(diagram, components=(
        *_without(diagram, "Short Circuit").components,
        _drawn("Short_d", "", (128, 64), {}),
    ))  # fmt: skip
    found = solve_sld_sequence_impedances(at_the_feeder)
    assert found.positive == found.negative == found.thevenin == 0
    assert abs(found.zero) > 0


def test_elplek_0995_with_machines() -> None:
    """What Elplek 0.995's "Z012" showed for two generators, a motor and a load."""
    found = solve_sld_sequence_impedances(read_sld(MACHINES))
    shown = {
        "thevenin": (38.547, 66.201),
        "transient": (5.123, 24.726),
        "transient_negative": (4.1753, 20.816),
        "positive": (3.9878, 19.578),
        "negative": (4.0211, 19.577),
        "zero": (2.3474, 8.8935),
    }
    for name, (resistance, reactance) in shown.items():
        value = getattr(found, name)
        assert value.real == pytest.approx(resistance, abs=6e-4), name
        assert value.imag == pytest.approx(reactance, abs=6e-4), name


_EX3 = {
    0.0: {
        "thevenin": (0.0124, 0.2504),
        "transient": (0.0022, 0.1807),
        "transient_negative": (0.0015, 0.1456),
        "positive": (0.0021, 0.1361),
        "negative": (0.0023, 0.1361),
        "zero": (0.0017, 0.1303),
    },
    5.0: {
        "thevenin": (0.0134, 0.2621),
        "transient": (0.0023, 0.1868),
        "transient_negative": (0.0015, 0.1495),
        "positive": (0.0021, 0.1395),
        "negative": (0.0024, 0.1396),
        "zero": (0.0018, 0.1334),
    },
}


@pytest.mark.parametrize("tap", sorted(_EX3))
def test_elplek_0995_with_a_three_winding_transformer_and_a_tap(tap: float) -> None:
    """Elplek's example `ex3.sld`, and with a tap of 5 % in T4 set on screen."""
    from compare_sld_iec60909_ex3 import diagram

    example = diagram()
    example = replace(example, components=tuple(
        _changed(c, tap=tap) if c.label == "T4" else c for c in example.components
    ))  # fmt: skip
    found = solve_sld_sequence_impedances(example)
    for name, (resistance, reactance) in _EX3[tap].items():
        value = getattr(found, name)
        assert value.real == pytest.approx(resistance, abs=6e-5), name
        assert value.imag == pytest.approx(reactance, abs=6e-5), name


def test_elplek_0995_with_a_synchronous_motor() -> None:
    """`sync_two_generator_asm_fault.sld` with a synchronous motor for the asynchronous one."""
    found = solve_sld_sequence_impedances(
        read_sld(REFERENCE_CASES / "sld" / "z012_synchronous_motor.sld")
    )
    shown = {
        "thevenin": (33.86, 70.351),
        "transient": (4.8512, 23.713),
        "transient_negative": (3.9691, 19.872),
        "positive": (3.9632, 19.839),
        "negative": (3.9691, 19.872),
        "zero": (2.3474, 8.8935),
    }
    for name, (resistance, reactance) in shown.items():
        value = getattr(found, name)
        assert value.real == pytest.approx(resistance, abs=6e-4), name
        assert value.imag == pytest.approx(reactance, abs=6e-4), name
