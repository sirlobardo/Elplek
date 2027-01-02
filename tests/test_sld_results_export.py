"""Elplek's "Save Currents with Time" against files Elplek wrote."""

from __future__ import annotations

import math
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from elplek.sld import SldError, read_sld, sld_fault_position
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_results_export import (
    fault_position_text,
    format_currents_with_time,
    format_impedances_with_time,
    write_currents_with_time,
    write_impedances_with_time,
)

ROOT = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
NUMBER = re.compile(r"-?\d+\.?\d*(?:[Ee][-+]?\d+)?")
WHEN = datetime(2026, 11, 12, 16, 39, 18)


@pytest.fixture(scope="module")
def diagram():
    return read_sld(ROOT / "sld" / "earth_fault_base.sld")


def _reference(name: str) -> list[str]:
    # Git may check the file out with LF or CRLF; Elplek writes CRLF, as the port does
    text = (ROOT / "exports" / name).read_bytes().decode("latin-1")
    return text.replace("\r\n", "\n").split("\n")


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


@pytest.fixture(scope="module")
def relays():
    """`relay_coordination.sld` with TL1's s1 as Elplek left it (see test_sld_atp)."""
    from elplek.sld_relay_coordination import _at

    diagram = read_sld(ROOT / "sld" / "relay_coordination.sld")
    line = next(i for i, c in enumerate(diagram.components) if c.label == "TL1")
    return _at(diagram, line, 0.679)


def _numbers(line: str) -> list[float]:
    return [float(x) for x in NUMBER.findall(line)]


@pytest.mark.parametrize("fault", ["three_phase", "single_line_to_ground", "line_to_line_ab"])
def test_impedances_at_the_first_instant(relays, fault):
    """At t = 0 the impedances are those that `sld_distance_relays` gives."""
    import cmath

    from elplek.sld_distance_relays import sld_distance_relays

    result = solve_sld_dynamic_fault(relays, fault)
    lines = format_impedances_with_time(result).split("\r\n")
    for relay in sld_distance_relays(result):
        start = lines.index(relay.relay)
        assert lines[start + 1].startswith("   time Zph(ab)  phase")
        values = _numbers(lines[start + 2])
        assert values[0] == 0
        expected = [*relay.phase.impedances, *relay.ground.impedances]
        for (size, angle), impedance in zip(
            zip(values[1::2], values[2::2], strict=True), expected, strict=True
        ):
            assert size == pytest.approx(abs(impedance), rel=1e-3)
            difference = (angle - cmath.phase(impedance) * 180 / cmath.pi + 180) % 360 - 180
            assert abs(difference) < 0.1


def test_impedances_head(relays):
    result = solve_sld_dynamic_fault(relays)
    lines = format_impedances_with_time(result, button="grnd", when=WHEN).split("\r\n")
    assert lines[:9] == [
        "Calpos Beispiel, short circuit on TL1",
        "12.11.2026   4:39:18 PM",
        "Three phase fault",
        'NOTE: The "auto-phase-grnd"-button is in the position "grnd"',
        "The type 21N equation (Zgr) is used in the short circuit calculations",
        "NOTE: both impedances reported here. 21 = Zph and 21N = Zgr.",
        " ",
        "Fault at ",
        "zm11",
    ]
    assert len(lines) == 9 + 1 + len(result.times) + 1
    with pytest.raises(ValueError, match="button"):
        format_impedances_with_time(result, button="up")


def test_write_impedances(relays, tmp_path):
    result = solve_sld_dynamic_fault(relays)
    path = tmp_path / "impedances.txt"
    write_impedances_with_time(result, path, when=WHEN)
    assert path.read_bytes() == format_impedances_with_time(result, when=WHEN).encode("latin-1")


def test_impedances_as_elplek(relays):
    """The file Elplek wrote after the three-phase fault on TL1: the same text but for the
    date, up to 0.332 s (one last digit at 0.026 s); later, up to 0.16 % and 0.1 degree.

    Elplek takes the relay's current, 0.3 to 0.4 A then, from the voltages at the ends of TL5,
    I = (V1 - V2) / Z with 0.067 ohm, and has them in 32 bits: a step of 200 V is 1.5e-5 V, and
    gives 0.23 mA. The differences are 2.4 of these steps at most, all of them."""
    result = solve_sld_dynamic_fault(relays)
    mine = format_impedances_with_time(result).split("\r\n")
    reference = _reference("relay_coordination_impedances_three_phase.txt")
    assert len(mine) == len(reference)
    assert mine[:1] + mine[2:11] == reference[:1] + reference[2:11]
    assert mine[8] == "Fault at "
    voltages = abs(result._voltages[:, 0, result._rows[1]])  # B3, where the relay is
    currents = result.currents("CT32")
    step = float(np.spacing(np.float32(200))) / abs(0.156 * (0.113 + 0.413j))  # A
    rows = [_numbers(line) for line in reference[11:] if line.strip()]
    for voltage, current, row in zip(voltages, currents, rows, strict=True):
        half_digit = 0.5 * 10 ** (math.floor(math.log10(row[1])) - 3)
        least, most = (voltage / (row[1] + sign * half_digit) for sign in (1, -1))
        assert least - 2.4 * step <= abs(current[0]) <= most + 2.4 * step
    for ours, theirs in zip(mine[11:], reference[11:], strict=True):
        a, b = _numbers(ours), _numbers(theirs)
        if b and b[0] < 0.3 and b[0] != 0.026:
            assert ours == theirs
        assert a[:1] == b[:1]
        for x, y in zip(a[1::2], b[1::2], strict=True):
            assert x == pytest.approx(y, rel=1.6e-3)
        for x, y in zip(a[2::2], b[2::2], strict=True):
            assert abs(x - y) <= 0.1 + 1e-9
