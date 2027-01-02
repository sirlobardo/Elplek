from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile

import pytest

from elplek.sld import SldComponent, SldDiagram, parse_sld
from elplek.sld_iec60909 import sld_iec_network, solve_sld_iec_fault

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python-port" / "reference-cases"))

import compare_sld_iec60909_auxiliary as reference  # noqa: E402
from compare_sld_iec60909_fault import SAVED, THREE_WINDING, YD, _drawn, _wire  # noqa: E402

X, Y = 160, 192  # the power station's bus


def drawn(symbol: str, label: str, x: int, y: int, **parameters: float) -> SldComponent:
    return _drawn(symbol, label, (x, y), parameters)


def wire(x1: int, y1: int, x2: int, y2: int) -> SldComponent:
    return _wire((x1, y1), (x2, y2))


def bus(x: int, y1: int, y2: int) -> SldComponent:
    result = replace(drawn("busv_a", "B1", x, y1), height=y2 - y1)
    assert result.points == ((x, y1), (x, y2))
    return result


def auxiliary(x: int, y: int, label: str = "T2") -> SldComponent:
    return drawn("TrafoDY_d", label, x, y, **reference.AUXILIARY)


def generator(x: int, y: int, label: str = "G1") -> SldComponent:
    return drawn("Gener_d", label, x, y, **reference.GENERATOR)


FEEDER = drawn("feeder_d", "F1", X, Y - 32, Vpp=20000, R1=0.04, X1=0.4, R0=0.16, X0=1.6)
UNIT = drawn("TrafoYD_d", "T1", X, Y - 32, **YD)
STATION = (FEEDER, UNIT, generator(X, Y))


def diagram(x: int, y: int, *components: SldComponent) -> SldDiagram:
    return replace(SAVED, components=(*components, drawn("Short_d", "", x, y)))


def at_auxiliary(x: int, y: int, *components: SldComponent) -> bool:
    """For a short circuit at this point of a drawing."""
    return sld_iec_network(diagram(x, y, *components)).fault_at_auxiliary


def test_faults_reproduce_elplek() -> None:
    errors = reference.compare()
    assert len(errors) == 82
    assert not {name: pair for name, pair in errors.items() if not pair[0] <= pair[1]}


@pytest.mark.parametrize(("x", "expected"), [(X, False), (X + 32, True), (X + 64, True)])
def test_branch_of_one_wire(x: int, expected: bool) -> None:
    branch = wire(X, Y, X + 64, Y), auxiliary(X + 64, Y)
    assert at_auxiliary(x, Y, *STATION, *branch) is expected


@pytest.mark.parametrize(
    ("symbol", "first"), [("CurrTrafo_r", X), ("CurrTrafo_l", X + 32), ("symbolh_a", X)]
)
def test_branch_of_a_current_transformer_or_a_breaker(symbol: str, first: int) -> None:
    device = drawn(symbol, "D1", first, Y)
    assert {(X, Y), (X + 32, Y)} <= set(device.points)
    parts = (*STATION, device, auxiliary(X + 32, Y))
    assert not at_auxiliary(X, Y, *parts)
    assert at_auxiliary(X + 32, Y, *parts)


def test_wire_that_cannot_be_stretched_is_one_resistance() -> None:
    curved = drawn("wireb_a", "", X, Y)
    (x1, y1), (x2, y2) = curved.points
    parts = (*STATION, curved, auxiliary(x2, y2))
    assert (x1, y1) == (X, Y)
    assert not at_auxiliary(X, Y, *parts)
    assert at_auxiliary(x2, y2, *parts)


def test_branch_without_a_transformer() -> None:
    branch = wire(X, Y, X + 64, Y), auxiliary(X + 64, Y)
    stub = wire(X - 64, Y, X, Y)
    assert not at_auxiliary(X - 64, Y, *STATION, *branch, stub)
    assert at_auxiliary(X + 64, Y, *STATION, *branch, stub)


def test_wire_between_the_generator_and_the_unit_transformer() -> None:
    """All that is between the ends of a wire is at one node to Elplek."""
    parts = (
        FEEDER, UNIT, wire(X, Y, X + 128, Y), generator(X + 128, Y),
        wire(X + 64, Y, X + 64, Y + 64), auxiliary(X + 64, Y + 64),
    )  # fmt: skip
    for x in range(X, X + 144, 16):
        assert not at_auxiliary(x, Y, *parts)
    assert at_auxiliary(X + 64, Y + 32, *parts)
    assert at_auxiliary(X + 64, Y + 64, *parts)


def test_two_auxiliary_transformers() -> None:
    parts = (
        *STATION, wire(X, Y, X + 64, Y), auxiliary(X + 64, Y),
        wire(X - 64, Y, X, Y), auxiliary(X - 64, Y, "T3"),
    )  # fmt: skip
    assert not at_auxiliary(X, Y, *parts)
    assert at_auxiliary(X + 64, Y, *parts)
    assert at_auxiliary(X - 64, Y, *parts)


def test_three_winding_transformer_as_auxiliary() -> None:
    values = {**THREE_WINDING, "V1": 6000, "V2": 3000, "V3": 400, "type": 1}
    unit = drawn("Trafo3w_d", "T2", X + 64, Y, **values)
    parts = (*STATION, wire(X, Y, X + 64, Y), unit)
    assert not at_auxiliary(X, Y, *parts)
    assert at_auxiliary(X + 64, Y, *parts)


def test_parallel_generators() -> None:
    parts = (
        *STATION, generator(X + 32, Y, "G2"), wire(X, Y, X + 32, Y),
        wire(X + 32, Y, X + 96, Y), auxiliary(X + 96, Y),
    )  # fmt: skip
    assert not at_auxiliary(X, Y, *parts)
    assert not at_auxiliary(X + 16, Y, *parts)
    assert not at_auxiliary(X + 32, Y, *parts)
    assert at_auxiliary(X + 96, Y, *parts)


def test_bus_is_one_node() -> None:
    parts = (
        *STATION, bus(X, Y, Y + 96), wire(X, Y + 64, X + 64, Y + 64), auxiliary(X + 64, Y + 64),
    )  # fmt: skip
    for y in (Y, Y + 32, Y + 64, Y + 96):
        assert not at_auxiliary(X, y, *parts)
    assert at_auxiliary(X + 32, Y + 64, *parts)
    assert at_auxiliary(X + 64, Y + 64, *parts)
    data = sld_iec_network(diagram(X + 64, Y + 64, *parts), fault_at="B1")
    assert not data.fault_at_auxiliary


def test_wire_across_a_bus() -> None:
    """Elplek moves the bus to the end of the wire if the fault is between its ends."""
    across = wire(X - 64, Y + 32, X + 128, Y + 32)
    parts = (*STATION, bus(X, Y, Y + 64), across, auxiliary(X + 128, Y + 32))
    assert at_auxiliary(X + 64, Y + 32, *parts)
    assert at_auxiliary(X + 128, Y + 32, *parts)
    assert not at_auxiliary(X, Y + 32, *parts)
    assert not at_auxiliary(X - 32, Y + 32, *parts)
    assert not at_auxiliary(X - 64, Y + 32, *parts)


def test_crossing_wires() -> None:
    """They are connected between their ends, where both are one node."""
    across = wire(X - 64, Y + 32, X + 128, Y + 32)
    parts = (*STATION, wire(X, Y, X, Y + 64), across, auxiliary(X + 128, Y + 32))
    assert at_auxiliary(X + 128, Y + 32, *parts)
    assert at_auxiliary(X + 64, Y + 32, *parts)  # the station is at the end of the other wire
    assert not at_auxiliary(X, Y, *parts)


def test_what_is_not_at_a_station() -> None:
    branch = wire(X, Y, X + 64, Y), auxiliary(X + 64, Y)
    assert at_auxiliary(X + 64, Y, *STATION, *branch)
    load = drawn("Load_d", "Ld1", X, Y)
    assert not at_auxiliary(X + 64, Y, *STATION, *branch, load)
    assert at_auxiliary(X + 64, Y, *STATION, *branch, replace(load, in_use=False))
    assert not at_auxiliary(X, Y - 32, *STATION, *branch)
    assert not at_auxiliary(X + 64, Y + 32, *STATION, *branch)


def test_components_out_of_use_do_not_connect() -> None:
    branch = wire(X, Y, X + 64, Y), auxiliary(X + 64, Y)
    along = replace(drawn("bush_a", "B1", X, Y), width=64)
    assert along.points == ((X, Y), (X + 64, Y))
    # the bus and the wire make a ring; the generator is connected to the first of them
    assert not at_auxiliary(X + 64, Y, along, *STATION, *branch)
    assert at_auxiliary(X + 64, Y, *STATION, *branch, along)
    assert at_auxiliary(X + 64, Y, replace(along, in_use=False), *STATION, *branch)


def test_only_the_last_generator_counts() -> None:
    branch = wire(X, Y, X + 64, Y), auxiliary(X + 64, Y)
    other = generator(X, Y - 32, "G2")
    assert at_auxiliary(X + 64, Y, other, *STATION, *branch)
    assert not at_auxiliary(X + 64, Y, *STATION, *branch, other)
    assert at_auxiliary(X + 64, Y, *STATION, *branch, replace(other, in_use=False))
    # one of the same station does not come after the others
    second = generator(X, Y, "G3")
    assert not at_auxiliary(X + 64, Y, STATION[2], other, *STATION[:2], second, *branch)


def test_bundled_example() -> None:
    """Elplek's example 3 has its short circuit on the branch to the transformer T17."""
    with ZipFile(ROOT / "elplek_0995.zip") as archive:
        example = parse_sld(archive.read("ELPLEK/ex3.sld").decode("latin-1"))
    assert solve_sld_iec_fault(example).data.fault_at_auxiliary
    assert not solve_sld_iec_fault(example, fault_at="G1").data.fault_at_auxiliary
    assert solve_sld_iec_fault(example, fault_at="CT50").data.fault_at_auxiliary
