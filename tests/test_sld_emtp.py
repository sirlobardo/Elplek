"""Elplek's EMTP export (``emtp.pas``) against files Elplek wrote.

relay_coordination.dat was written after "Yv=i", lf_transformer_connections.dat by Elplek
0.9945 right after a load flow of lf_transformer_connections.sld (see test_sld_atp), and
export_open_line_unsymmetrical.dat after "Yv=i" of export_open_line_unsymmetrical.sld, with an
impedance, an unsymmetrical load and an open line fault.
"""

from __future__ import annotations

import cmath
import dataclasses
import math
import re
from pathlib import Path

import pytest
from test_sld_atp import without_capacitance

from elplek.sld import SldError, read_sld
from elplek.sld_emtp import _EmtpExport, fifteen_char, format_emtp, write_emtp
from elplek.sld_initial_state import solve_sld_initial_state
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_relay_coordination import _at

ROOT = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = ROOT / "sld" / "relay_coordination.sld"
REFERENCE = ROOT / "exports" / "relay_coordination.dat"
NUMBER = re.compile(r"-?\d+\.?\d*(?:[Ee][-+]?\d+)?")
POSITION = 0.679  # TL1's s1 when Elplek exported (see test_sld_atp)
LOAD_FLOW_DIAGRAM = ROOT / "sld" / "lf_transformer_connections.sld"
LOAD_FLOW_REFERENCE = ROOT / "exports" / "lf_transformer_connections.dat"


@pytest.fixture(scope="module")
def diagram():
    diagram = read_sld(DIAGRAM)
    line = next(i for i, c in enumerate(diagram.components) if c.label == "TL1")
    return _at(diagram, line, POSITION)


def _with_kind(diagram, label, kind):
    components = list(diagram.components)
    place = next(i for i, c in enumerate(components) if c.label == label)
    components[place] = dataclasses.replace(components[place], kind=kind, status=kind)
    return dataclasses.replace(diagram, components=tuple(components))


def test_file_matches_elplek(diagram):
    """The same lines. Five differ in the last digit of a number, from the equivalent
    circuits of the induction machines, which Elplek fits in single precision, and one in
    the angle of the generator, -2.77e-6 degrees in Elplek against the given 0."""
    mine = format_emtp(diagram).split("\r\n")
    # Git may check the file out with LF or CRLF; Elplek writes CRLF, as the port does
    reference = REFERENCE.read_bytes().decode("latin-1").replace("\r\n", "\n").split("\n")
    mine, reference = without_capacitance(mine), without_capacitance(reference)
    assert len(mine) == len(reference)
    different = 0
    for number, (ours, theirs) in enumerate(zip(mine, reference, strict=True), 1):
        if ours == theirs:
            continue
        different += 1
        assert NUMBER.sub("#", ours).replace(" ", "") == NUMBER.sub("#", theirs).replace(
            " ", ""
        ), number
        for a, b in zip(NUMBER.findall(ours), NUMBER.findall(theirs), strict=True):
            assert float(a) == pytest.approx(float(b), rel=1e-6, abs=1e-5), number
    assert different == 6


def test_file_after_a_load_flow_matches_elplek():
    """The same lines. Two differ in the sixth digit: the angle of the feeder, 0.1528148 for
    0.1528178 degrees, and the generator's internal voltage from the load flow, 11209.8 V at
    7.1725 degrees for 11209.9 V at 7.17249 degrees. In "Yv=i" it is Vn / sqrt(3) at fi.
    The earthing of T1's secondary, which Elplek leaves out, is there on purpose."""
    diagram = read_sld(LOAD_FLOW_DIAGRAM)
    mine = format_emtp(diagram, load_flow=solve_sld_load_flow(diagram)).split("\r\n")
    earthing = mine.pop(mine.index("*  Transformer  T1 - - - - - - - - - - ") + 1)
    assert earthing.split() == ["A8", "1.E6", "1.E6", "0"]
    for phase in "ABC":
        place = next(i for i, line in enumerate(mine) if line.startswith(f"52{phase}4    A8"))
        mine[place] = mine[place].replace("A8", "  ")
    reference = (
        LOAD_FLOW_REFERENCE.read_bytes().decode("latin-1").replace("\r\n", "\n").split("\n")
    )
    mine, reference = without_capacitance(mine), without_capacitance(reference)
    assert len(mine) == len(reference)
    different = 0
    for number, (ours, theirs) in enumerate(zip(mine, reference, strict=True), 1):
        if ours == theirs:
            continue
        different += 1
        assert NUMBER.sub("#", ours).replace(" ", "") == NUMBER.sub("#", theirs).replace(
            " ", ""
        ), number
        for a, b in zip(NUMBER.findall(ours), NUMBER.findall(theirs), strict=True):
            assert float(a) == pytest.approx(float(b), rel=3e-5, abs=1e-6), number
    assert different == 2
    assert "50A18   A23         50.0    11547. 0.0       0.001    " in format_emtp(
        diagram
    ).split("\r\n")


def test_impedance_unsymmetrical_load_and_open_line_match_elplek():
    """One line differs, in the last digit of the feeder's angle: -0.0309970 for -0.0309969
    degrees."""
    name = "export_open_line_unsymmetrical"
    mine = format_emtp(read_sld(ROOT / "sld" / f"{name}.sld")).split("\r\n")
    path = ROOT / "exports" / f"{name}.dat"
    reference = path.read_bytes().decode("latin-1").replace("\r\n", "\n").split("\n")
    mine, reference = without_capacitance(mine), without_capacitance(reference)
    assert len(mine) == len(reference)
    different = [
        (ours, theirs) for ours, theirs in zip(mine, reference, strict=True) if ours != theirs
    ]
    assert len(different) == 1
    ours, theirs = different[0]
    assert NUMBER.sub("#", ours) == NUMBER.sub("#", theirs)
    for a, b in zip(NUMBER.findall(ours), NUMBER.findall(theirs), strict=True):
        assert float(a) == pytest.approx(float(b), rel=1e-5)


def test_synchronous_motors_and_load_without_supply_match_elplek(monkeypatch):
    """All 93 lines are the same without the three-winding transformers and the mutual
    impedance of the diagram, for which Elplek writes nothing."""
    monkeypatch.setattr(_EmtpExport, "three_winding", lambda *_: None)
    monkeypatch.setattr(_EmtpExport, "mutual_lines", lambda *_: None)
    name = "export_motors_three_winding_mutual"
    mine = format_emtp(read_sld(ROOT / "sld" / f"{name}.sld")).split("\r\n")
    path = ROOT / "exports" / f"{name}.dat"
    reference = path.read_bytes().decode("latin-1").replace("\r\n", "\n").split("\n")
    assert mine == reference


def test_line_is_not_split(diagram):
    """``LineEMTP`` writes one section between the first two nodes of a line."""
    assert " 1A5    A1                0.06800.47301.6679" in format_emtp(diagram).split("\r\n")


def test_coupled_coils_in_single_precision(diagram):
    lines = format_emtp(diagram).split("\r\n")
    assert "51A2    A8                     1.21000004       127016.992  " in lines
    assert "52A5    A9                                      37524.5352  " in lines


def test_write_emtp(diagram, tmp_path):
    path = tmp_path / "case.dat"
    write_emtp(diagram, path)
    assert path.read_bytes() == format_emtp(diagram).encode("latin-1")


def test_synchronous_motor():
    """The internal voltage is V - (Rs + jXd) I, with the current into the motor
    (``SMotRes``), and X0 the efficiency, 0.97, as in the ATP export."""
    diagram = read_sld(ROOT / "sld" / "dynamic_two_synchronous_motors.sld")
    state = solve_sld_initial_state(diagram)
    internal = state.voltages("M1")[0] - complex(0.01, 4.4) * state.currents("M1")[0]
    lines = format_emtp(diagram).split("\r\n")
    start = next(i for i, line in enumerate(lines) if "synchronous machine M1 " in line)
    block = lines[start : start + 11]
    assert block[1] == "*  .   . Synchronous motor, constant speed assumed"
    size, angle = float(block[2][24:34]), float(block[2][34:44])
    assert size == pytest.approx(abs(internal), rel=1e-5)
    assert angle == pytest.approx(math.degrees(cmath.phase(internal)), rel=1e-5)
    assert block[6] == (
        " 0.0100000 0.001           4.4       4.4 0.9000000       1.0 0.5510000 0.6000000"
    )
    assert block[8] == (
        "      -1.0-0.6000000-0.0300000-0.0400000 0.9700000" + " 0        " * 3
    )


def test_load_without_voltage_has_its_nominal_impedance():
    """``NominalLoadPar``: 6 kV, 1 MVA, cos phi 0.8, as in the ATP export."""
    lines = format_emtp(read_sld(ROOT / "sld" / "lf_parallel_tap_limits.sld")).split("\r\n")
    place = next(i for i, line in enumerate(lines) if line.startswith("*  Load  L1 "))
    assert lines[place + 1].startswith("  A59   A61                 28.8  21.6")


@pytest.mark.parametrize(
    ("kind", "closures"),
    [
        ("Transformator D D", ["51A2    B2", "51B2    C2", "51C2    A2", "52A5    B5"]),
        ("Transformator D Y", ["51A2    C2", "51B2    A2", "51C2    B2", "52A5          "]),
    ],
)
def test_delta_windings(diagram, kind, closures):
    """``TrafoEMTP`` closes a primary delta on B, C, A in a D-D transformer and on C, A, B in
    a D-Y one, whose secondary is earthed directly, as Rg2 and Xg2 are 0 and X0 is X."""
    lines = format_emtp(_with_kind(diagram, "T1", kind)).split("\r\n")
    start = lines.index("*  Transformer  T1 - - - - - - - - - - ")
    block = lines[start : start + 14]
    for closure in closures:
        assert any(line.startswith(closure) for line in block), closure
    assert any(line.startswith("  A2  ") and "1.E6" in line for line in block)


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (0.0, " 0.0           "),
        (1.21, "     1.21000004"),
        (127016.992, "     127016.992"),
        (4.204, "          4.204"),
        (35.0, "           35.0"),
    ],
)
def test_fifteen_char(value, text):
    assert fifteen_char(value) == text


@pytest.mark.parametrize("path", sorted((ROOT / "sld").glob("*.sld")), ids=lambda p: p.name)
def test_reference_diagrams(path):
    """Lines fit 80 columns, but for the faults commented out with "*", one longer in Elplek too."""
    diagram = read_sld(path)
    if path.name == "iec_low_voltage_side.sld":
        with pytest.raises(SldError, match="motor M[13]: .* the output in W"):
            format_emtp(diagram)
        return
    lines = format_emtp(diagram).split("\r\n")
    assert max(len(line) for line in lines if not line.startswith("*  ")) <= 80
    assert lines[-3:] == ["$ end of voltage output", "$ end of data", ""]
