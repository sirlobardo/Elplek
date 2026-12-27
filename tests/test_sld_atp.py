"""Elplek's ATP export (``atp.pas``) against files Elplek wrote.

relay_coordination.atp was written after "Yv=i". lf_transformer_connections.atp was written
by Elplek 0.9945 right after a load flow of lf_transformer_connections.sld, and it has the
load flow's voltages and currents: the feeder's internal voltage, the generator's terminal
voltage and loads of V / I. It has D-Y and D-D transformers, a capacitor bank and a line
with a load at its middle. export_open_line_unsymmetrical.atp was written after "Yv=i" of
export_open_line_unsymmetrical.sld, with an impedance, an unsymmetrical load earthed through
an impedance and an open line fault.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from elplek.sld import SldError, read_sld
from elplek.sld_atp import format_atp, node_names, six_char, six_neg_char, ten_char, write_atp
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_relay_coordination import _at

ROOT = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = ROOT / "sld" / "relay_coordination.sld"
REFERENCE = ROOT / "exports" / "relay_coordination.atp"
LOAD_FLOW_DIAGRAM = ROOT / "sld" / "lf_transformer_connections.sld"
LOAD_FLOW_REFERENCE = ROOT / "exports" / "lf_transformer_connections.atp"
UNSYMMETRICAL = "export_open_line_unsymmetrical"
NUMBER = re.compile(r"-?\d+\.?\d*(?:[Ee][-+]?\d+)?")
# The relay coordination calculator leaves the position of its last case in s1: Elplek
# exported the file after the case "LLE, zero sequence", which showed 0.679.
POSITION = 0.679


@pytest.fixture(scope="module")
def diagram():
    diagram = read_sld(DIAGRAM)
    line = next(i for i, c in enumerate(diagram.components) if c.label == "TL1")
    return _at(diagram, line, POSITION)


def _reference(path: Path = REFERENCE) -> list[str]:
    # Git may check the file out with LF or CRLF; Elplek writes CRLF, as the port does
    return path.read_bytes().decode("latin-1").replace("\r\n", "\n").split("\n")


def _differences(mine: list[str], reference: list[str]) -> int:
    """The lines that differ, after checking that only numbers differ, within 3e-5."""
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
    return different


def test_lines_end_in_cr_lf(diagram):
    text = format_atp(diagram)
    assert text.endswith("BLANK\r\n")
    assert "\n" not in text.replace("\r\n", "")


def test_file_matches_elplek(diagram):
    """The same lines, the numbers within 3e-5: the steady state of the port and the
    single precision results of Elplek differ in the fifth or sixth digit."""
    assert _differences(format_atp(diagram).split("\r\n"), _reference()) < 40


def test_file_after_a_load_flow_matches_elplek():
    """The two lines that differ are the angles of the sources, 0.1528148 for 0.1528178 and
    1.23366 for 1.23365 degrees."""
    diagram = read_sld(LOAD_FLOW_DIAGRAM)
    text = format_atp(diagram, load_flow=solve_sld_load_flow(diagram))
    assert _differences(text.split("\r\n"), _reference(LOAD_FLOW_REFERENCE)) == 2


def test_impedance_unsymmetrical_load_and_open_line_match_elplek():
    """One line differs, in the last digit of the feeder's angle: -0.0309970 for -0.0309969
    degrees."""
    text = format_atp(read_sld(ROOT / "sld" / f"{UNSYMMETRICAL}.sld"))
    reference = _reference(ROOT / "exports" / f"{UNSYMMETRICAL}.atp")
    assert _differences(text.split("\r\n"), reference) == 1


def test_file_after_yv_i_has_nominal_loads():
    lines = format_atp(read_sld(LOAD_FLOW_DIAGRAM)).split("\r\n")
    # Ld1 at 6000 V and 2 MVA, cos phi 0.85
    assert "  A4    A10                 15.39.4821" + " " * 41 + "0" in lines


def test_line_is_split_at_its_middle_node(diagram):
    lines = format_atp(diagram).split("\r\n")
    assert "1 A5    A46               0.04620.32123.2E-6" in lines
    assert "1 A46   A1                0.02180.15181.5E-6" in lines


def test_write_atp(diagram, tmp_path):
    path = tmp_path / "case.atp"
    write_atp(diagram, path)
    assert path.read_bytes() == format_atp(diagram).encode("latin-1")


def test_refuses_synchronous_motors(diagram):
    import dataclasses

    components = list(diagram.components)
    machine = "Asynchronous Motor or Generator"
    place = next(i for i, c in enumerate(components) if c.kind == machine)
    components[place] = dataclasses.replace(components[place], kind="Synch.Motor")
    with pytest.raises(SldError, match="not ported"):
        format_atp(dataclasses.replace(diagram, components=tuple(components)))


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (0.0, "   0.0"),
        (1e-12, "1.0e-9"),
        (3.2088e-6, "3.2E-6"),
        (0.04620, "0.0462"),
        (35.0, "   35."),
        (127017.0, "1.27E5"),
        (1e9, "1.0e8 "),
    ],
)
def test_six_char(value, text):
    assert six_char(value) == text


def test_six_neg_char():
    assert six_neg_char(-0.5) == "-0.500"


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (0.0, " 0.0      "),
        (50.0, "      50.0"),
        (0.1391497, " 0.1391497"),
        (-9.94943, "  -9.94943"),
    ],
)
def test_ten_char(value, text):
    assert ten_char(value) == text


def test_node_names():
    assert node_names(46) == ("A46   ", "B46   ", "C46   ")
    assert node_names(None) == ("      ",) * 3
    assert node_names(7, "RST")[0] == "R7    "


REFUSED = {
    "ampacity_limits.sld": "Three-winding transformer",
    "coupled_lines_two_voltages.sld": "Mutual impedance",
    "impedance_sum_loops.sld": "Three-winding transformer",
    "distance_open_breakers.sld": "Synch.Motor",
    "dynamic_two_synchronous_motors.sld": "Synch.Motor",
    "coordination_lists.sld": "Mutual impedance",
    "drawn_new_components.sld": "Mutual impedance",
    "dynamic_unsupplied_loads.sld": "Synch.Motor",
    "eight_coupled_lines.sld": "Mutual impedance",
    "gai_2021_fig6.sld": "Three-winding transformer",
    "iec_large_synchronous_motor.sld": "Synch.Motor",
    "iec_low_voltage_side.sld": "motor M[13]: .* the output in W",
    "iec_coupled_voltage_levels.sld": "Mutual impedance",
    "iec_four_coupled_lines.sld": "Mutual impedance",
    "iec_negative_mutual_impedance.sld": "Mutual impedance",
    "iec_open_line.sld": "Mutual impedance",
    "iec_station_neighbours.sld": "Three-winding transformer",
    "iec_station_rings.sld": "Synch.Motor",
    "iec_synchronous_motor_ends_station.sld": "Synch.Motor",
    "iec_synchronous_motor_system_voltages.sld": "Synch.Motor",
    "iec_three_winding_earthed_delta.sld": "Three-winding transformer",
    "iec_three_winding_low_voltage_primary.sld": "Three-winding transformer",
    "iec_three_winding_system_voltages.sld": "Three-winding transformer",
    "iec_terminating_star.sld": "Mutual impedance",
    "lf_parallel_tap_limits.sld": "load L1 has no voltage or current",
    "open_line_load_flow.sld": "Mutual impedance",
    "relay_coordination_mutual.sld": "Mutual impedance",
    "relay_parameter_groups_distance.sld": "Mutual impedance",
    "relay_parameter_groups_recloser.sld": "Mutual impedance",
    "relays_at_sum_transformers.sld": "Mutual impedance",
    "relays_directional_pgq_em_ud.sld": "Mutual impedance",
    "star_ground_current.sld": "Mutual impedance",
    "z012_synchronous_motor.sld": "Synch.Motor",
}


@pytest.mark.parametrize("path", sorted((ROOT / "sld").glob("*.sld")), ids=lambda p: p.name)
def test_reference_diagrams(path):
    """Every line fits the 80 columns of ATP; the kinds not ported are refused."""
    diagram = read_sld(path)
    if path.name in REFUSED:
        with pytest.raises(SldError, match=REFUSED[path.name]):
            format_atp(diagram)
        return
    lines = format_atp(diagram).split("\r\n")
    assert max(len(line) for line in lines) <= 80
    assert lines[-3:] == ["BEGIN NEW DATA CASE", "BLANK", ""]


@pytest.mark.parametrize(
    ("kind", "closures"),
    [
        ("Transformator D D", [" 1A2    B2", " 1B2    C2", " 1C2    A2", " 2A5    B5"]),
        ("Transformator D Y", [" 1A2    C2", " 1B2    A2", " 1C2    B2", " 2A5    XX9"]),
    ],
)
def test_delta_windings(kind, closures):
    """``TrafoATP`` closes a primary delta on B, C, A in a D-D transformer and on C, A, B in
    a D-Y one, and earths the delta windings through 1 Mohm."""
    import dataclasses

    diagram = read_sld(DIAGRAM)
    components = list(diagram.components)
    place = next(i for i, c in enumerate(components) if c.label == "T1")
    components[place] = dataclasses.replace(components[place], kind=kind, status=kind)
    text = format_atp(dataclasses.replace(diagram, components=tuple(components)))
    lines = text.split("\r\n")
    start = lines.index("C Transformer T1- - - - - - - - - - - - - - ")
    block = lines[start : start + 20]
    for closure in closures:
        assert any(line.startswith(closure) for line in block), closure
    assert "  A2                      1.0e+6" in block
