"""Faults at transformers in the circuits that the exported files describe.

ATP and EMTP are not here. The branches and transformers of the files are read back and solved
at the frequency of the network, and the faults compared with the port's calculation. Elplek's own
files fail this: they have the tap and "+30?" as the earthing of a D-Y transformer, or no
earthing, and the ATP file has one unit of transformers in parallel.
"""

from __future__ import annotations

import math
from cmath import rect
from pathlib import Path

import numpy as np
import pytest

from elplek.gui import draw, edit
from elplek.sld import connect_sld, read_sld
from elplek.sld_atp import format_atp
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_emtp import format_emtp
from elplek.sld_load_flow import solve_sld_load_flow

OMEGA = 2 * math.pi * 50
FEEDER = {"Vpp": 20000, "R1": 0.4, "X1": 4, "R2": 0.4, "X2": 4, "R0": 1, "X0": 9}
TRANSFORMER = {"V1": 20000, "V2": 400, "R": 2, "X": 24, "R0": 2, "X0": 24, "Io1": 0.5,
               "VAn": 1000, "Rg2": 0, "Xg2": 0}  # fmt: skip


def _diagram(**values):
    diagram = draw.add(draw.new_diagram(), "feeder_d_img", 160, 80)
    diagram = draw.add(diagram, "TrafoDY_d_img", 160, 80)
    diagram = draw.add_line(diagram, "bus", [(96, 112), (320, 112)])
    diagram = draw.add(diagram, "Short_d_img", 160, 112)
    for place, wanted in ((0, FEEDER), (1, TRANSFORMER | values)):
        for name, value in wanted.items():
            diagram = edit.change_parameter(diagram, place, name, str(value))
    return diagram


class Circuit:
    """The admittances between the named nodes of a file."""

    def __init__(self) -> None:
        self.parts: list[tuple[list[tuple[str, str]], np.ndarray]] = []

    def add(self, ends: list[tuple[str, str]], impedance) -> None:
        impedance = np.atleast_2d(np.array(impedance, dtype=complex))
        self.parts.append((ends, np.linalg.inv(impedance)))

    def currents(self, sources: dict[str, complex], faulted: list[str]) -> list[complex]:
        """The currents into the nodes that are earthed, with these voltages of the sources."""
        names = sorted({n.strip() for ends, _ in self.parts for pair in ends for n in pair} - {""})
        at = {name: i for i, name in enumerate(names)}
        # the delta of a three-winding transformer has no path to earth in the file
        matrix = 1e-9 * np.eye(len(names), dtype=complex)
        for ends, admittance in self.parts:
            incidence = np.zeros((len(ends), len(names)))
            for row, (one, other) in enumerate(ends):
                for name, sign in ((one, 1), (other, -1)):
                    if name.strip():
                        incidence[row, at[name.strip()]] += sign
            matrix += incidence.T @ admittance @ incidence
        known = {at[n]: v for n, v in sources.items()} | {at[n]: 0j for n in faulted}
        free = [i for i in range(len(names)) if i not in known]
        voltage = np.zeros(len(names), dtype=complex)
        for i, value in known.items():
            voltage[i] = value
        voltage[free] = np.linalg.solve(
            matrix[np.ix_(free, free)], -matrix[np.ix_(free, list(known))] @ voltage[list(known)]
        )
        return [-(matrix @ voltage)[at[name]] for name in faulted]


def _number(text: str) -> float:
    return float(text) if text.strip() else 0.0


def _branch(circuit: Circuit, line: str) -> None:
    impedance = complex(_number(line[26:32]), _number(line[32:38]))
    if susceptance := _number(line[38:44]):
        impedance -= 1e6j / susceptance
    circuit.add([(line[2:8], line[8:14])], impedance)


def _pi_circuit(circuit: Circuit, rows) -> None:
    """The rows of the lower triangle, and half of the susceptance at each end."""
    impedance = np.zeros((len(rows), len(rows)), dtype=complex)
    for i, (ends, elements) in enumerate(rows):
        assert len(elements) == i + 1
        for j, (z, b) in enumerate(elements):
            impedance[i, j] = impedance[j, i] = z
            assert b == 0 or i == j
        for node in ends:
            circuit.add([(node, "")], 1 / (0.5e-6j * elements[-1][1]))
    circuit.add([ends for ends, _ in rows], impedance)


def _atp(text: str, count: int = 2) -> Circuit:
    """``count`` is the number of windings of the transformers."""
    circuit, windings, magnetizing, precise = Circuit(), [], 0.0, False
    lines = text.split("\r\n")
    lines = lines[lines.index("/BRANCH") + 1 :]
    for line in lines[: next(i for i, x in enumerate(lines) if x.startswith(("/", "BLANK")))]:
        if line.startswith("C") or line.strip() == "9999":
            continue
        if line.startswith("$VINTAGE"):
            precise = line.endswith("1")
            if precise:
                pi: list[tuple[tuple[str, str], list[tuple[complex, float]]]] = []
            else:
                _pi_circuit(circuit, pi)
            continue
        if precise:
            r, x, b = (float(line[i : i + 16]) for i in (26, 42, 58))
            if line[:26].strip():
                assert int(line[:2]) == len(pi) + 1
                pi.append(((line[2:8], line[8:14]), []))
            pi[-1][1].append((complex(r, x), b))
            continue
        if line.startswith("  TRANSFORMER"):
            if line[26:38].strip():
                magnetizing = OMEGA * float(line[32:38]) / float(line[26:32])
                windings = []
            ends = []
        elif line[:2] in (" 1", " 2", " 3"):
            if line[26:].strip():
                windings.append(tuple(map(_number, (line[26:32], line[32:38], line[38:44]))))
            ends.append((line[2:8], line[8:14]))
            if len(ends) == count:
                turns = np.array([v for _, _, v in windings]) / windings[0][2]
                leakage = np.diag([complex(r, x) for r, x, _ in windings])
                circuit.add(ends, leakage + 1j * magnetizing * np.outer(turns, turns))
        elif not line.startswith(" " * 13) and line[26:].strip():
            _branch(circuit, line)
    return circuit


def _emtp(text: str, _count: int = 2) -> Circuit:
    circuit, coils = Circuit(), []
    lines = text.split("\r\n")
    lines = iter(lines[lines.index("* impedances") + 1 : lines.index("$  end of branch data ")])
    for line in lines:
        if line[:2].strip().isdigit():
            if line.startswith("51"):
                coils.append([])
            assert int(line[:2]) == 51 + len(coils[-1])
            coils[-1].append(((line[2:8], line[8:14]), []))
        elif line.startswith("*") or line[2:8].strip():
            if not line.startswith("*"):
                _branch(circuit, line)
            continue
        coils[-1][-1][1].append(complex(_number(line[26:42]), _number(line[43:58])))
    for rows in coils:
        impedance = np.zeros((len(rows), len(rows)), dtype=complex)
        for i, (_, elements) in enumerate(rows):
            assert len(elements) == i + 1
            impedance[i, : i + 1] = impedance[: i + 1, i] = elements
        circuit.add([ends for ends, _ in rows], impedance)
    return circuit


PROGRAMS = {
    "atp": lambda diagram, count=2: _atp(format_atp(diagram), count),
    "emtp": lambda diagram, count=2: _emtp(format_emtp(diagram), count),
}

CASES = [
    {},
    {"X0": 20, "R0": 1.5},  # below Z, so that a negative impedance is at the neutral
    {"X0": 60, "R0": 9},
    {"Rg2": 0.05, "Xg2": 0.02},
    {"Rg2": 0.05, "tap": 5, "+30?": 1, "X0": 21},
    {"X0": 0.01, "R0": 0},
    {"Rg2": 1e6, "Xg2": 1e6, "tap": 2.5, "+30?": 1},  # not earthed
]


@pytest.mark.parametrize("kind", ["atp", "emtp"])
@pytest.mark.parametrize("values", CASES, ids=str)
def test_faults_have_the_currents_of_the_calculation(kind, values) -> None:
    diagram = _diagram(**values)
    text, read = (format_atp(diagram), _atp) if kind == "atp" else (format_emtp(diagram), _emtp)
    circuit = read(text)
    source, *_ = connect_sld(diagram)[0]
    bus = connect_sld(diagram)[2][0]
    # the feeder is A2 behind its impedance to A1; its neutral has the zero sequence
    behind = next(ends[0][0].strip()[1:] for ends, _ in circuit.parts
                  if ends[0][1].strip() == f"A{source}")  # fmt: skip
    voltages = {f"{p}{behind}": rect(20000 / math.sqrt(3), math.radians(angle))
                for p, angle in (("A", 0), ("B", -120), ("C", 120))}  # fmt: skip
    for fault, phases in (("single_line_to_ground", "A"), ("three_phase", "ABC")):
        known = solve_sld_dynamic_fault(diagram, fault)
        expected = abs(known.fault_currents[0][0])
        current = abs(circuit.currents(voltages, [f"{p}{bus}" for p in phases])[0])
        # ATP's file has the reactance of the secondary with two digits, 0.0013 for 0.00126
        tolerance = 4e-3 if kind == "atp" else 1e-3
        assert current == pytest.approx(expected, rel=tolerance, abs=0.05), fault


WINDINGS = {
    "trafoyy_d_img": {"Rg1": 3, "Xg1": 2, "Rg2": 0.004, "Xg2": 0.002, "X0": 20, "R0": 1.5},
    "TrafoYD_d_img": {"Rg1": 3, "Xg1": 2, "X0": 20, "R0": 1.5},
    "TrafoDY_d_img": {"Rg2": 0.004, "Xg2": 0.002, "X0": 60, "R0": 9},
    "TrafoDD_d_img": {},
}


@pytest.mark.parametrize("units", [1, 2, 3])
@pytest.mark.parametrize("side", ["primary", "secondary"])
@pytest.mark.parametrize("symbol", WINDINGS)
@pytest.mark.parametrize("kind", ["atp", "emtp"])
def test_parallel_units(kind, symbol, side, units) -> None:
    """Elplek's ATP file has one unit, and its EMTP file does not divide R0, X0 and the earthing
    of a primary in wye by the units."""
    diagram = draw.add(draw.new_diagram(), "feeder_d_img", 160, 80)
    diagram = draw.add(diagram, symbol, 160, 80)
    diagram = draw.add_line(diagram, "bus", [(96, 112), (320, 112)])
    diagram = draw.add(diagram, "Short_d_img", 160, 80 if side == "primary" else 112)
    # the neutral of this feeder has no impedance: the voltages behind it are those to earth
    feeder = FEEDER | {"R0": 0.4, "X0": 4}
    values = {n: v for n, v in TRANSFORMER.items() if n not in ("R0", "X0", "Rg2", "Xg2")}
    for place, wanted in ((0, feeder), (1, values | WINDINGS[symbol] | {"parall": units})):
        for name, value in wanted.items():
            diagram = edit.change_parameter(diagram, place, name, str(value))
    text, read = (format_atp(diagram), _atp) if kind == "atp" else (format_emtp(diagram), _emtp)
    circuit = read(text)
    nodes = connect_sld(diagram)
    behind = next(ends[0][0].strip()[1:] for ends, _ in circuit.parts
                  if ends[0][1].strip() == f"A{nodes[0][0]}")  # fmt: skip
    voltages = {f"{p}{behind}": rect(20000 / math.sqrt(3), math.radians(angle))
                for p, angle in (("A", 0), ("B", -120), ("C", 120))}  # fmt: skip
    for fault, phases in (("single_line_to_ground", "A"), ("three_phase", "ABC")):
        expected = abs(solve_sld_dynamic_fault(diagram, fault).fault_currents[0][0])
        faulted = [f"{p}{nodes[3][0]}" for p in phases]
        current = abs(circuit.currents(voltages, faulted)[0])
        assert current == pytest.approx(expected, rel=5e-3, abs=0.05), fault


# the star of these windings has a negative reactance in winding 1, 2 or 3, or in none
STARS = {"none": {}, "first": {"X2": 3}, "second": {"X2": 1}, "third": {"X1": 40}}
THREE_WINDINGS = {"V1": 20000, "V2": 6000, "V3": 3000, "X1": 8, "X3": 20, "X2": 1.3,
                  "R1": 0.3, "R2": 0.03, "R3": 0.02}  # fmt: skip
RATIOS = [
    (1, 1, 1),
    (0.9, 0.9, 0.9),
    (0.85, 0.9, 0.9),
    (1.5, 3, 2),
    (0.8, 1, 1),
    (1, 1, 1.4),
]
EARTHINGS = [{}, {"R1g": 2, "X1g": 1, "R2g": 0.5, "X2g": 0.25, "R3g": 0.05, "X3g": 0.1}]


@pytest.mark.parametrize("program", ["atp", "emtp"])
@pytest.mark.parametrize("star", STARS)
@pytest.mark.parametrize("earthing", EARTHINGS, ids=("direct", "impedances"))
@pytest.mark.parametrize("ratios", RATIOS, ids=str)
@pytest.mark.parametrize("side", [1, 2, 3])
@pytest.mark.parametrize("kind", [1, 2], ids=("YYY", "YYD"))
def test_three_windings(program, kind, side, ratios, earthing, star) -> None:
    """Z0_12, Z0_13 and Z0_23 are those of the pairs of windings."""
    diagram = draw.add(draw.new_diagram(), "feeder_d_img", 160, 80)
    diagram = draw.add(diagram, "Trafo3w_d_img", 160, 80)
    transformer = diagram.components[1]
    x, y = transformer.points[side - 1]
    diagram = draw.add(diagram, "Short_d_img", x, y)
    feeder = FEEDER | {"R1": 0.1, "X1": 1, "R2": 0.1, "X2": 1, "R0": 0.1, "X0": 1}
    values = THREE_WINDINGS | STARS[star] | earthing | {"type": kind}
    values |= dict(zip(("Z0_12", "Z0_13", "Z0_23"), ratios, strict=True))
    for place, wanted in ((0, feeder), (1, values)):
        for name, value in wanted.items():
            diagram = edit.change_parameter(diagram, place, name, str(value))
    circuit = PROGRAMS[program](diagram, 3)
    # a calculation in time is stable: the transformer takes energy and gives none
    for _, admittance in circuit.parts:
        if len(admittance) == 3:
            assert min(np.linalg.eigvalsh(np.linalg.inv(admittance).imag)) > 0
    nodes = connect_sld(diagram)
    behind = next(ends[0][0].strip()[1:] for ends, _ in circuit.parts
                  if ends[0][1].strip() == f"A{nodes[0][0]}")  # fmt: skip
    voltages = {f"{p}{behind}": rect(20000 / math.sqrt(3), math.radians(angle))
                for p, angle in (("A", 0), ("B", -120), ("C", 120))}  # fmt: skip
    for fault, phases in (("single_line_to_ground", "A"), ("three_phase", "ABC")):
        expected = abs(solve_sld_dynamic_fault(diagram, fault).fault_currents[0][0])
        faulted = [f"{p}{nodes[2][0]}" for p in phases]
        current = abs(circuit.currents(voltages, faulted)[0])
        assert current == pytest.approx(expected, rel=4e-3, abs=0.05), fault


@pytest.mark.parametrize("program", ["atp", "emtp"])
@pytest.mark.parametrize("joined", [True, False], ids=("joined", "open"))
@pytest.mark.parametrize("fault_at", ["end", "middle"])
@pytest.mark.parametrize("lines", [2, 3, 8])
def test_coupled_lines(program, lines, fault_at, joined) -> None:
    """The mutual impedances of parallel lines, each of other data, in the zero sequence."""
    end = 160 + 32 * lines
    diagram = draw.add(draw.new_diagram(), "feeder_d_img", 160, 160)
    diagram = draw.add(diagram, "mutual8_d_img", 160, 160)
    values = {"p1": lines, "p90": 0.3}
    for pair in range(lines * (lines - 1) // 2):
        values |= {f"p{2 + 3 * pair}": 9, f"p{3 + 3 * pair}": 0.14 + 0.01 * (pair % 3),
                   f"p{4 + 3 * pair}": 0.4 + 0.03 * (pair % 7)}  # fmt: skip
    for line in range(lines):
        data = (10 + line, 0.1 + 0.01 * line, 0.35 + 0.01 * line, 0.3, 1.2 + 0.05 * line, 3e-6)
        values |= {f"p{91 + 7 * line + i}": value for i, value in enumerate(data)}
    feeder = FEEDER | {"R0": 0.4, "X0": 4}
    for place, wanted in ((0, feeder), (1, values)):
        for name, value in wanted.items():
            diagram = edit.change_parameter(diagram, place, name, str(value))
    diagram = draw.add_line(diagram, "bus", [(144, 160), (end, 160)])
    if joined:
        diagram = draw.add_line(diagram, "bus", [(144, 192), (end, 192)])
    diagram = draw.add(diagram, "Short_d_img", 192, 192 if fault_at == "end" else 176)
    circuit = PROGRAMS[program](diagram)
    nodes = connect_sld(diagram)
    behind = next(ends[0][0].strip()[1:] for ends, _ in circuit.parts
                  if ends[0][1].strip() == f"A{nodes[0][0]}")  # fmt: skip
    voltages = {f"{p}{behind}": rect(20000 / math.sqrt(3), math.radians(angle))
                for p, angle in (("A", 0), ("B", -120), ("C", 120))}  # fmt: skip
    for fault, phases in (("single_line_to_ground", "A"), ("three_phase", "ABC")):
        expected = abs(solve_sld_dynamic_fault(diagram, fault).fault_currents[0][0])
        faulted = [f"{p}{nodes[-1][0]}" for p in phases]
        current = abs(circuit.currents(voltages, faulted)[0])
        assert current == pytest.approx(expected, rel=1e-5), fault


def test_columns_of_a_coupled_circuit() -> None:
    """The columns of the example of a line in the "EMTP Reference Models" of the IEEE PSRC."""
    path = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases" / "sld"
    lines = format_atp(read_sld(path / "eight_coupled_lines.sld")).split("\r\n")
    start = lines.index("$VINTAGE, 1")
    block = lines[start : lines.index("$VINTAGE, 0") + 1]
    assert len(block) == 24 * 25 // 2 + 2
    # MU1: 5 km with 0.1 + j0.35 and 0.25 + j1.2 ohm/km, 1 mS/km, and 30 % in this part
    gap = " " * 12
    assert block[1] == " 1A1    A3    " + gap + "    2.250000E-01    9.500001E-01    1.500000E+03"
    assert block[2] == " 2B1    B3    " + gap + "    7.500000E-02    4.250000E-01    0.000000E+00"
    assert block[3] == " " * 26 + "    2.250000E-01    9.500001E-01    1.500000E+03"
    # with line 2: 4 km with 0.05 + j0.25 ohm/km, a third of 30 %
    assert block[7][26:] == "    2.000000E-02    1.000000E-01    0.000000E+00"


@pytest.mark.parametrize("after", ["Yv=i", "load flow"])
@pytest.mark.parametrize("write", [format_atp, format_emtp], ids=("atp", "emtp"))
def test_loads_with_the_same_label(write, after) -> None:
    """Elplek lets labels repeat, and each load keeps its own impedance."""
    diagram = draw.add(draw.new_diagram(), "feeder_d_img", 160, 160)
    diagram = draw.add_line(diagram, "bus", [(144, 160), (320, 160)])
    diagram = draw.add(diagram, "Load_d_img", 192, 160)
    diagram = draw.add(diagram, "Load_d_img", 256, 160)
    for place, values in ((0, FEEDER), (2, {"VA": 1e6, "Vn": 20000}), (3, {"VA": 4e6, "Vn": 20000})):
        for name, value in values.items():
            diagram = edit.change_parameter(diagram, place, name, str(value))

    def text(diagram):
        flow = solve_sld_load_flow(diagram) if after == "load flow" else None
        return write(diagram, load_flow=flow)

    first, second = (edit.change_label(diagram, 3, label) for label in ("other", "same"))
    second = edit.change_label(second, 2, "same")
    first = edit.change_label(first, 2, "same")
    assert text(second) == text(first).replace("other", "same")
