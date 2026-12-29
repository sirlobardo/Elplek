"""Elplek's ATP export (``atp.pas``) against files Elplek wrote.

relay_coordination.atp was written after "Yv=i". lf_transformer_connections.atp was written
by Elplek 0.9945 right after a load flow of lf_transformer_connections.sld, and it has the
load flow's voltages and currents: the feeder's internal voltage, the generator's terminal
voltage and loads of V / I. It has D-Y and D-D transformers, a capacitor bank and a line
with a load at its middle. export_open_line_unsymmetrical.atp was written after "Yv=i" of
export_open_line_unsymmetrical.sld, with an impedance, an unsymmetrical load earthed through
an impedance and an open line fault. export_motors_three_winding_mutual.atp was written after
"Yv=i" of the diagram of that name, with synchronous motors, one with data out of order,
three-winding transformers, a mutual impedance of three lines and a load without supply.
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import pytest

from elplek.sld import SldComponent, SldError, read_sld
from elplek.sld_atp import (
    _motor_parameters,
    format_atp,
    node_names,
    six_char,
    six_neg_char,
    ten_char,
    write_atp,
)
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_relay_coordination import _at
from elplek.sld_symbols import SLD_PARAMETERS

ROOT = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
DIAGRAM = ROOT / "sld" / "relay_coordination.sld"
REFERENCE = ROOT / "exports" / "relay_coordination.atp"
LOAD_FLOW_DIAGRAM = ROOT / "sld" / "lf_transformer_connections.sld"
LOAD_FLOW_REFERENCE = ROOT / "exports" / "lf_transformer_connections.atp"
UNSYMMETRICAL = "export_open_line_unsymmetrical"
NUMBER = re.compile(r"-?\d+\.?\d*(?:[Ee][-+]?\d+)?")
NEW_COMPONENTS = "export_motors_three_winding_mutual"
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


def without_capacitance(lines: list[str]) -> list[str]:
    """The lines without the capacitance of the transmission lines, for which Elplek squares
    the susceptance and the port does not (test_exported_lines)."""
    result = list(lines)
    for number, line in enumerate(lines):
        if "transmission line" in line:
            for phase in range(number + 1, number + 4):
                result[phase] = result[phase][:-6]
    return result


def _differences(mine: list[str], reference: list[str]) -> int:
    """The lines that differ, after checking that only numbers differ, within 3e-5."""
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
    1.23366 for 1.23365 degrees. The earthing of T1's secondary is that of the diagram on
    purpose, 1e6 + j1e6 ohm; Elplek has the tap and "+30?" there (test_exported_transformers).
    T2 has two parallel units, and Elplek writes one of them."""
    diagram = read_sld(LOAD_FLOW_DIAGRAM)
    lines = format_atp(diagram, load_flow=solve_sld_load_flow(diagram)).split("\r\n")
    reference = _reference(LOAD_FLOW_REFERENCE)
    earthing = lines.index("C  sec. earthing impedance of trafo T1") + 1
    assert lines[earthing].split() == ["XX8", "1.E6", "1.E6"]
    assert reference[earthing].split() == ["XX8", "2.50440.9490"]
    second = lines.index("C Transformer T2- - - - - - - - - - - - - - ") + 1
    for line, mine, elplek in (
        (second, "1.95 62.07A12", "0.9750 62.07A12"),
        (second + 1, "1.95           62.07", "0.9750           62.07"),
        (second + 3, "0.29252.559419500.", "0.58505.118819500."),
        (second + 4, "0.00.0346 6000.", "0.00.0692 6000."),
    ):
        assert mine in lines[line]
        assert elplek in reference[line]
    for line in (second + 4, second + 3, second + 1, second, earthing):
        del lines[line], reference[line]
    assert _differences(lines, reference) == 2


def test_impedance_unsymmetrical_load_and_open_line_match_elplek():
    """One line differs, in the last digit of the feeder's angle: -0.0309970 for -0.0309969
    degrees."""
    text = format_atp(read_sld(ROOT / "sld" / f"{UNSYMMETRICAL}.sld"))
    reference = _reference(ROOT / "exports" / f"{UNSYMMETRICAL}.atp")
    assert _differences(text.split("\r\n"), reference) == 1


def test_motors_three_winding_transformers_and_mutual_impedance_match_elplek():
    """All lines are the same but some of the transformers (test_exported_transformers): those
    of the zero sequence, X1 of W1, which is negative, and R3 of the delta of W2. The lines
    with mutual impedances, which Elplek writes without them, are left out."""
    text = format_atp(read_sld(ROOT / "sld" / f"{NEW_COMPONENTS}.sld"))
    reference = _reference(ROOT / "exports" / f"{NEW_COMPONENTS}.atp")
    mine, reference = without_earthing(text.split("\r\n")), without_earthing(reference)
    first, last = mine.index("$VINTAGE, 1") - 1, len(mine) - mine[::-1].index("$VINTAGE, 0")
    assert last - first == 2 * (45 + 3)
    del mine[first:last]
    first = reference.index("C  transmission line   MU - - - - - - - - - - - - ")
    del reference[first : first + 6 * 4]
    pairs = [(a, b) for a, b in zip(mine, reference, strict=True) if a != b]
    first, delta = " 1A1    XX9   " + " " * 12, " 3A17   B17   " + " " * 12
    assert pairs == [
        (first + "0.5000-1.18825981.", first + "0.50001.0E-525981."),
        (delta + "0.09000.5917 6000.", delta + "0.03000.5917 6000."),
    ]


def without_earthing(lines: list[str]) -> list[str]:
    """The lines without the impedances between the neutrals of transformers and earth."""
    marks = [n for n, line in enumerate(lines) if "earthing impedance of trafo" in line]
    return [line for n, line in enumerate(lines) if n not in marks and n - 1 not in marks]


def test_file_after_yv_i_has_nominal_loads():
    lines = format_atp(read_sld(LOAD_FLOW_DIAGRAM)).split("\r\n")
    # Ld1 at 6000 V and 2 MVA, cos phi 0.85
    assert "  A4    A10                 15.39.4821" + " " * 41 + "0" in lines


def test_line_is_split_at_its_middle_node(diagram):
    lines = format_atp(diagram).split("\r\n")
    assert "1 A5    A46               0.04620.32121.1325" in lines
    assert "1 A46   A1                0.02180.15180.5354" in lines


def test_write_atp(diagram, tmp_path):
    path = tmp_path / "case.atp"
    write_atp(diagram, path)
    assert path.read_bytes() == format_atp(diagram).encode("latin-1")


def _block(text: str, start: str, count: int) -> list[str]:
    lines = text.split("\r\n")
    place = next(i for i, line in enumerate(lines) if start in line)
    return lines[place : place + count]


def test_synchronous_motor():
    """``GeneratorATP`` writes a motor as a generator, with its efficiency, 0.97, for X0.

    X" 0.551 of M1 is below X' 0.9, and T", Xq', Xq", Tq' and Tq" are in order, too.
    """
    text = format_atp(read_sld(ROOT / "sld" / "dynamic_two_synchronous_motors.sld"))
    block = _block(text, "synchronous machine M1 ", 14)
    assert block[1] == "C  .   . Synchronous motor, constant speed assumed"
    assert block[2].startswith("59A4      ")
    assert block[9] == (
        " 0.0100000 0.0040901       4.4       4.4 0.9000000       1.0 0.5510000 0.6000000"
    )
    assert block[11] == (
        "       1.0 0.6000000 0.0300000 0.0400000 0.9700000      1.E6      1.E6 0.0040901"
    )


def test_synchronous_motor_out_of_order():
    """The replacements of ``GetSMotPar``, ``ReadSMotReact`` and ``ReadSMotqPar``."""
    motor = read_sld(ROOT / "sld" / "dynamic_two_synchronous_motors.sld").find("M1")
    zeros = dataclasses.replace(motor, parameters=(0.0,) * len(motor.parameters))
    data = _motor_parameters(zeros, 50.0)
    x = 314.159e-6
    assert (data.rs, data.xd2d, data.xdd, data.xd) == pytest.approx(
        (1e-4, x, 1.5 * x, 2.25 * x)
    )
    assert (data.xqd, data.xq2d) == pytest.approx((1.125 * x, 0.5625 * x))
    assert (data.tdd, data.td2d, data.tqd, data.tq2d) == pytest.approx((0.01, 5e-3, 0.01, 5e-3))


def test_three_winding_transformer():
    """Y-Y-D of 158/38.5/11 kV. X1 is -143.7 ohm, more than a transformer can have beside the
    others, and becomes 1e-5 ohm as in Elplek; R3 of the delta is three times 0.00434 ohm.
    With X23 = 23.7752 ohm,
    400.415 at 158 kV, X2 = (41.6067 - 71.3257 + 400.415) / 2 (38.5/158)^2 = 11.005 and
    X3 = (400.415 - 41.6067 + 71.3257) / 2 (11/91.221)^2 = 3.1273 ohm."""
    text = format_atp(read_sld(ROOT / "sld" / "gai_2021_fig6.sld"))
    assert _block(text, "C Transformer T8-", 15) == [
        "C Transformer T8- - - - - - - - - - - - - - ",
        "  TRANSFORMER             0.6041290.37A8    " + " " * 35 + "0",
        "          0.6041          290.37",
        "            9999",
        " 1A4                      0.89631.0E-591221.",
        " 2A6                      0.053211.00522228.",
        " 3A7    B7                0.01303.127311000.",
        "  TRANSFORMER A8                      B8    ",
        " 1B4          ",
        " 2B6          ",
        " 3B7    C7    ",
        "  TRANSFORMER A8                      C8    ",
        " 1C4          ",
        " 2C6          ",
        " 3C7    A7    ",
    ]


def test_three_winding_transformer_with_earthings():
    """Y-Y-Y: (Z0 - Z) / 3 is an earthing impedance. At 45 kV Z0 - Z is 3 (1.00625 + j8) for the
    windings 1-2, 6 (1.1075 + j20) for 1-3 and -0.75 (1.11375 + j30.375) for 2-3."""
    diagram = read_sld(ROOT / "sld" / "ampacity_limits.sld")
    values = {"R1g": 2.0, "X2": 6.0, "X3": 20.0, "Z0_12": 4.0, "Z0_13": 7.0, "Z0_23": 0.25}
    components = list(diagram.components)
    place = next(i for i, c in enumerate(components) if c.label == "W3")
    unit = components[place]
    parameters = list(unit.parameters)
    for name, value in values.items():
        parameters[SLD_PARAMETERS[unit.kind][0].index(name)] = value
    components[place] = dataclasses.replace(unit, parameters=tuple(parameters))
    text = format_atp(dataclasses.replace(diagram, components=tuple(components)))
    block = _block(text, "C Transformer W3-", 21)
    # X12 8, X13 20, X23 30.375 at 45 kV: X1 -1.1875, X2 9.1875 (20/45)^2, X3 21.1875 (10/45)^2
    assert block[4:7] == [
        " 1A4    XX55              0.5000-1.18825981.",
        " 2A50   XX56              0.10001.814811547.",
        " 3A51   XX57              0.03001.04635773.5",
    ]
    assert block[15:21] == [
        "C  prim. earthing impedance of trafo W3",
        "  XX55  " + " " * 18 + "3.749827.797",
        "C  sec. earthing impedance of trafo W3",
        "  XX56  " + " " * 18 + "-0.147 -3.91",
        "C  tert. earthing impedance of trafo W3",
        "  XX57  " + " " * 18 + "0.02300.6026",
    ]


def without_coupling(component: SldComponent) -> SldComponent:
    """The parameters 2 to 85 are the length, R and X of the pairs of lines."""
    given = component.parameters
    return dataclasses.replace(component, parameters=(given[0], *(0.0,) * 84, *given[85:]))


def test_mutual_impedance_has_independent_lines():
    """``MutualLineATP``: 5 km split at 0.3, with (R0 - R1) / 3 and (X0 - X1) / 3 between the
    phases. Without mutual impedances the port writes the lines as Elplek does."""
    diagram = read_sld(ROOT / "sld" / "eight_coupled_lines.sld")
    components = list(diagram.components)
    place = next(i for i, c in enumerate(components) if c.label == "MU1")
    components[place] = without_coupling(components[place])
    text = format_atp(dataclasses.replace(diagram, components=tuple(components)))
    assert text.count("C  transmission line   MU1 ") == 16
    gap = " " * 12
    own, mutual = "0.22500.9500 1500.", "0.07500.4250      "
    assert _block(text, "transmission line   MU1 ", 4)[1:] == [
        "1 A1    A3    " + gap + own,
        "2 B1    B3    " + gap + mutual + own,
        "3 C1    C3    " + gap + mutual * 2 + own,
    ]
    assert "1 A3    A2    " + gap + "0.52502.2167 3500." in text


@pytest.mark.parametrize(
    ("changes", "values"),
    [
        ({}, "  28.8  21.6      "),  # 6 kV, 1 MVA, cos phi 0.8
        ({"m": 2.0}, "  14.4  10.8      "),
        ({"pf": -0.8}, "   0.0   36.      "),
    ],
)
def test_load_without_voltage_has_its_nominal_impedance(changes, values):
    """``NominalLoadPar``."""
    diagram = read_sld(ROOT / "sld" / "lf_parallel_tap_limits.sld")
    components = list(diagram.components)
    place = next(i for i, c in enumerate(components) if c.label == "L1")
    parameters = dict(zip(("VA", "Vn", "pf", "m"), components[place].parameters, strict=True))
    parameters.update(changes)
    components[place] = dataclasses.replace(
        components[place], parameters=tuple(parameters.values())
    )
    changed = dataclasses.replace(diagram, components=tuple(components))
    line = "  A59   A61               " + values
    assert _block(format_atp(changed), "C  Load  L1 ", 2)[1].startswith(line)


def test_load_without_power_has_the_impedance_of_1_va():
    """Ld1 has a voltage, 6 kV, but no current."""
    diagram = read_sld(LOAD_FLOW_DIAGRAM)
    components = list(diagram.components)
    place = next(i for i, c in enumerate(components) if c.label == "Ld1")
    values = (0.0, 6000.0, 1.0, 1.0)
    components[place] = dataclasses.replace(components[place], parameters=values)
    changed = dataclasses.replace(diagram, components=tuple(components))
    line = _block(format_atp(changed), "C  Load  Ld1 ", 2)[1]
    assert line.startswith("  A4    A10                3.6E7   0.0")


def test_load_without_voltage_has_the_scenario():
    """Scenario A of L1 is 1 VA at 1 V with cos phi 1: 1 ohm."""
    diagram = read_sld(ROOT / "sld" / "lf_parallel_tap_limits.sld")
    line = _block(format_atp(diagram, scenario="A"), "C  Load  L1 ", 2)[1]
    assert line.startswith("  A59   A61               ") and line.split()[2] == "1."


def test_refuses_more_than_16_line_sections():
    """Lines with mutual impedances do not count: they are not written as Elplek does."""
    diagram = read_sld(ROOT / "sld" / "coupled_lines_two_voltages.sld")
    assert format_atp(diagram).count("$VINTAGE, 1") == 6
    components = tuple(
        without_coupling(c) if c.kind == "Mutual impedance" else c for c in diagram.components
    )
    with pytest.raises(SldError, match="at most 16 line sections"):
        format_atp(dataclasses.replace(diagram, components=components))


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
        (455.625, "455.63"),  # Delphi rounds a tie up
        (4.90625, "4.9063"),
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
    "iec_low_voltage_side.sld": "motor M[13]: .* the output in W",
}


@pytest.mark.parametrize("path", sorted((ROOT / "sld").glob("*.sld")), ids=lambda p: p.name)
def test_reference_diagrams(path):
    """Every line fits the 80 columns of ATP."""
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
        ("Transformator D Y", [" 1A2    C2", " 1B2    A2", " 1C2    B2", " 2A5          "]),
    ],
)
def test_delta_windings(kind, closures):
    """``TrafoATP`` closes a primary delta on B, C, A in a D-D transformer and on C, A, B in
    a D-Y one, and earths the delta windings through 1 Mohm. The secondary of the D-Y one is
    earthed directly, as Rg2 and Xg2 are 0 and X0 is X."""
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
