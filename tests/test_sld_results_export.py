"""Elplek's "Save Currents with Time" against files Elplek wrote."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import pytest

from elplek.sld import SldError, read_sld, sld_fault_position
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_results_export import (
    fault_position_text,
    format_currents_with_time,
    write_currents_with_time,
)

ROOT = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
NUMBER = re.compile(r"-?\d+\.?\d*(?:[Ee][-+]?\d+)?")
WHEN = datetime(2026, 11, 12, 16, 39, 18)


@pytest.fixture(scope="module")
def diagram():
    return read_sld(ROOT / "sld" / "earth_fault_base.sld")


def _reference(name: str) -> list[str]:
    return (ROOT / "exports" / name).read_bytes().decode("latin-1").split("\r\n")


@pytest.mark.parametrize(
    ("fault", "name"),
    [
        ("single_line_to_ground", "earth_fault_base.txt"),
        ("three_phase", "fault_three_phase.txt"),
        ("double_line_to_ground_ab", "fault_line_to_line_to_earth.txt"),
    ],
)
def test_same_text_as_elplek(diagram, fault, name):
    """All but the date and time, also the sequence columns with Elplek's phase c."""
    mine = format_currents_with_time(solve_sld_dynamic_fault(diagram, fault)).split("\r\n")
    reference = _reference(name)
    assert mine[:1] + mine[2:] == reference[:1] + reference[2:]


def test_line_to_line_fault(diagram):
    """The same text, but for the sum of the phases, which Elplek writes as up to 1e-3 A of
    rounding and the port as 0, and one current at the edge of its last digit."""
    result = solve_sld_dynamic_fault(diagram, "line_to_line_ab")
    mine = format_currents_with_time(result).split("\r\n")
    reference = _reference("fault_line_to_line.txt")
    assert len(mine) == len(reference)
    for ours, theirs in zip(mine[2:], reference[2:], strict=True):
        if ours == theirs:
            continue
        a, b = NUMBER.findall(ours), NUMBER.findall(theirs)
        for x, y in zip(a[:7] + a[9:], b[:7] + b[9:], strict=True):
            assert float(x) == pytest.approx(float(y), rel=2e-4)
        assert (a[7], a[8]) == ("0", "0.0")
        assert float(b[7]) < 2e-3


def test_header(diagram):
    result = solve_sld_dynamic_fault(diagram, "single_line_to_ground")
    lines = format_currents_with_time(result, when=WHEN).split("\r\n")
    assert lines[:4] == [
        "Earth fault - reference",
        "12.11.2026   4:39:18 PM",
        "Line to earth fault",
        "Fault at  the common point of Z1 CT1 ",
    ]


def test_selected_transformers(diagram):
    result = solve_sld_dynamic_fault(diagram)
    lines = format_currents_with_time(result, labels=["CT7"]).split("\r\n")
    assert "CT7" in lines and "CT1" not in lines
    assert len(lines) == 4 + 2 + len(result.times) + 1


def test_write(diagram, tmp_path):
    result = solve_sld_dynamic_fault(diagram)
    path = tmp_path / "currents.txt"
    write_currents_with_time(result, path, when=WHEN)
    assert path.read_bytes() == format_currents_with_time(result, when=WHEN).encode("latin-1")
    assert b"\xd8a" in path.read_bytes()


@pytest.mark.parametrize("path", sorted((ROOT / "sld").glob("*.sld")), ids=lambda p: p.name)
def test_fault_position_has_elplek_spaces(path):
    """With its spaces made single, it is `sld_fault_position`."""
    diagram = read_sld(path)
    try:
        expected = sld_fault_position(diagram)
    except ValueError:
        pytest.skip("not one short circuit in use")
    try:
        result = solve_sld_dynamic_fault(diagram, times=[0.0])
    except (SldError, ValueError) as error:
        pytest.skip(f"no dynamic fault: {error}")
    assert " ".join(fault_position_text(result).split()) == expected


def test_fault_at_a_component_is_refused(diagram):
    result = solve_sld_dynamic_fault(diagram, fault_at="CT7")
    with pytest.raises(SldError, match="drawn short circuit"):
        format_currents_with_time(result)
