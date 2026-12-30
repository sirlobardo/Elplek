"""Ybus and Zbus, which are compared with the sequence impedances at each bus."""

from __future__ import annotations

import csv
import io
import warnings
from pathlib import Path

import numpy as np
import pytest

from elplek.cli import main
from elplek.sld import SldError, read_sld
from elplek.sld_bus_matrices import SEQUENCES, rectangular, sld_bus_matrices
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_initial_state import solve_sld_initial_state
from elplek.sld_sequence_impedances import solve_sld_sequence_impedances

ROOT = Path(__file__).parents[1]
CASES = ROOT / "python-port" / "reference-cases"
FIRST = ROOT / "docs" / "first-network.sld"
NOT_PORTED = {  # what every calculation refuses
    "export_open_line_unsymmetrical.sld", "unsymmetrical_load_machines.sld",
    "iec_low_voltage_side.sld",
}  # fmt: skip


@pytest.mark.parametrize("path", sorted(CASES.rglob("*.sld")), ids=lambda path: path.name)
def test_the_diagonal_is_what_a_fault_sees(path) -> None:
    diagram = read_sld(path)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if path.name in NOT_PORTED:
            with pytest.raises((SldError, NotImplementedError)):
                sld_bus_matrices(diagram)
            return
        found = sld_bus_matrices(diagram)
        labels = [component.label for component in diagram.components]
        for row, places in enumerate(found.places):
            alone = [p for p in places if labels.count(labels[p]) == 1]
            if not alone or diagram.components[alone[0]].kind != "bus":
                continue
            seen = solve_sld_sequence_impedances(diagram, fault_at=labels[alone[0]])
            for name in SEQUENCES:
                value = found.impedance[name][row, row]
                if np.isfinite(value):
                    assert value == pytest.approx(getattr(seen, name), rel=1e-8, abs=1e-9)
                else:  # Elplek puts 1e-10 S to earth there
                    assert abs(getattr(seen, name)) > 1e9


def test_the_buses_are_first_and_in_order() -> None:
    names = sld_bus_matrices(read_sld(CASES / "published" / "iec_tr_60909_4.sld")).names
    assert names[:10] == ("B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8", "HG1", "HG2")
    names = sld_bus_matrices(read_sld(CASES / "published" / "ieee_14_bus.sld")).names
    assert names.index("B2") < names.index("B10")


def test_one_matrix_is_the_inverse_of_the_other() -> None:
    found = sld_bus_matrices(read_sld(FIRST))
    assert found.names == ("B1", "B2", "B3")
    assert found.voltages == (69000, 13800, 13800)
    for one in (found, found.per_unit(100e6)):
        for name in SEQUENCES:
            assert one.admittance[name] @ one.impedance[name] == pytest.approx(np.eye(3), abs=1e-9)
    pu, ohm = found.per_unit(100e6).impedance, found.impedance
    assert pu["positive"][1, 1] == pytest.approx(ohm["positive"][1, 1] * 100e6 / 13800**2)
    assert pu["positive"][0, 1] == pytest.approx(
        ohm["positive"][0, 1] * 100e6 / (69000 * 13800)
    )


def test_a_fault_from_the_matrix() -> None:
    """The page on the bus matrices: the current at B2, and the voltage that B1 has then."""
    diagram = read_sld(FIRST)
    positive = sld_bus_matrices(diagram).impedance["positive"]
    before = solve_sld_initial_state(diagram)
    current = before.voltages("T1", 1)[0] / positive[1, 1]
    during = before.voltages("F1")[0] - positive[0, 1] * current
    fault = solve_sld_dynamic_fault(diagram, "three_phase", fault_at="B2")
    assert current == pytest.approx(fault.fault_currents[0][0], rel=1e-6)
    assert during == pytest.approx(fault.voltages("F1")[0][0], rel=1e-6)
    assert abs(current) == pytest.approx(4648, abs=0.5)
    assert abs(during) == pytest.approx(35412, abs=0.5)
    assert np.degrees(np.angle(during)) == pytest.approx(0.21, abs=0.005)


def test_the_line_and_the_turn_of_the_transformer() -> None:
    """Between B2 and B3 there is only the line. The transformer turns by 30 degrees."""
    found = sld_bus_matrices(read_sld(FIRST)).admittance["positive"]
    assert 1 / -found[1, 2] == pytest.approx(1.5 + 2j)
    assert found[1, 2] == found[2, 1]
    assert abs(found[0, 1]) == pytest.approx(abs(found[1, 0]))
    turn = np.degrees(np.angle(found[0, 1] / found[1, 0]))
    assert abs(turn) == pytest.approx(60)


def test_a_source_without_impedance_and_a_part_without_earth() -> None:
    from elplek.gui.edit import change_parameter

    diagram = read_sld(FIRST)
    place = next(i for i, c in enumerate(diagram.components) if c.kind == "Feeder")
    for name in ("R1", "X1"):
        diagram = change_parameter(diagram, place, name, "0")
    found = sld_bus_matrices(diagram)
    assert found.infinite["positive"] == (0,)
    assert not found.impedance["positive"][0].any()
    seen = solve_sld_sequence_impedances(diagram, fault_at="B3").positive
    assert found.impedance["positive"][2, 2] == pytest.approx(seen)


@pytest.mark.parametrize("value, text", [
    (0j, "0"), (1.5 + 2j, "1.5+j2"), (-0.24 - 0.32j, "-0.24-j0.32"), (-3j, "-j3"),
    (2 + 1e-14j, "2"), (complex(float("inf")), "inf"),
])  # fmt: skip
def test_numbers(value, text) -> None:
    assert rectangular(value) == text


def test_command(capsys) -> None:
    assert main(["matrices", str(FIRST), "--matrix", "zbus", "--sequence", "positive"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "Zbus, positive sequence (ohm)"
    assert lines[1].split() == ["B1", "B2", "B3"]
    assert lines[3].split()[2] == "0.16821+j1.6767"
    assert main(["matrices", str(FIRST), "--csv", "--base-mva", "100"]) == 0
    output = capsys.readouterr()
    rows = list(csv.DictReader(io.StringIO(output.out)))
    assert len(rows) == 3 * 2 * 9 and {row["unit"] for row in rows} == {"pu"}
    assert not output.err
