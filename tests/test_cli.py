from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest

from elplek import read_sld, sld_relay_activations, solve_sld_dynamic_fault
from elplek.cli import main
from elplek.sld_atp import format_atp

SLD = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases" / "sld"
GAI = str(SLD / "gai_2021_fig6.sld")


def run(capsys, *arguments: str) -> tuple[int, str, str]:
    status = main([str(a) for a in arguments])
    captured = capsys.readouterr()
    return status, captured.out, captured.err


def test_info(capsys) -> None:
    status, out, _ = run(capsys, "info", GAI)
    assert status == 0
    assert "Gai, Bodunov and Zhiltsov 2021, fig. 6" in out
    assert "Three-winding transformer      2    T8 T3" in out


def test_fault_as_csv_gives_the_currents_of_the_port(capsys) -> None:
    status, out, _ = run(capsys, "fault", GAI, "--type", "le", "--times", "0,0.1", "--csv")
    assert status == 0
    rows = list(csv.reader(io.StringIO(out)))
    assert rows[0][:4] == ["t (s)", "place", "Ia re", "Ia im"]
    fault = solve_sld_dynamic_fault(read_sld(GAI), "single_line_to_ground", times=[0, 0.1])
    current = fault.fault_currents[1][0]
    assert rows[2][:2] == ["0.1", "fault"]
    assert float(rows[2][2]) == pytest.approx(current.real, rel=1e-5)
    assert float(rows[2][3]) == pytest.approx(current.imag, rel=1e-5)
    assert rows[1][4:8] == ["0", "0", "0", "0"]  # phases b and c


def test_fault_with_current_transformers_and_old_state(capsys) -> None:
    status, out, _ = run(
        capsys, "fault", SLD / "lf_prefault_fault.sld", "--old-state", "load-flow", "--ct",
        "--times", "0",
    )  # fmt: skip
    assert status == 0
    assert "30047.7 A" in out
    assert [line.split()[1] for line in out.splitlines()[1:]] == ["fault", "CT1", "CT7", "ST1",
                                                                   "CTM"]  # fmt: skip


def test_iec(capsys) -> None:
    status, out, _ = run(capsys, "iec", GAI)
    assert status == 0
    assert "Ib:" in out and "ip:" in out
    status, out, _ = run(capsys, "iec", GAI, "--type", "le")
    assert status == 0
    assert "Ib:" not in out  # Elplek calculates it for the three-phase fault only


def test_load_flow(capsys) -> None:
    status, out, _ = run(capsys, "load-flow", SLD / "lf_generator_two_loads.sld")
    assert status == 0
    lines = out.splitlines()
    assert lines[0].split()[:3] == ["component", "kind", "terminal"]
    assert any(line.split()[:3] == ["T1", "Transformator", "1"] for line in lines)


def test_relays(capsys) -> None:
    diagram = SLD / "relay_parameter_groups.sld"
    status, out, _ = run(capsys, "relays", diagram, "--csv")
    assert status == 0
    rows = list(csv.reader(io.StringIO(out)))[1:]
    expected = sld_relay_activations(solve_sld_dynamic_fault(read_sld(diagram)))
    assert len(rows) == len(expected)
    acting = {row[0]: float(row[3]) for row in rows if row[3]}
    assert acting == {"CT1": 2.25, "CT2": 1.25, "CT3": 3.25, "CT4": 0.5, "CT5": 0.5,
                      "CT6": 2.25}  # fmt: skip


def test_export(capsys, tmp_path) -> None:
    target = tmp_path / "network.atp"
    status, _, _ = run(capsys, "export", SLD / "relay_coordination.sld", "--atp", target)
    assert status == 0
    text = target.read_bytes().decode("latin-1")
    assert text == format_atp(read_sld(SLD / "relay_coordination.sld"))


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (("fault", GAI, "--at", "XX"), "0 components are labelled 'XX'"),
        (("fault", SLD / "README.md"), "line 2"),
        (("info", SLD / "missing.sld"), "missing.sld"),
    ],
)
def test_errors_end_with_status_1(capsys, arguments, message) -> None:
    status, out, err = run(capsys, *arguments)
    assert status == 1
    assert err.startswith("pyplek: ") and message in err


def test_the_type_must_be_known(capsys) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["fault", GAI, "--type", "abc"])
    assert stop.value.code == 2


def test_distance_relays(capsys, monkeypatch) -> None:
    import sys

    from elplek import sld_distance_relays

    sys.path.insert(0, str(SLD.parent))
    from compare_sld_distance_relays import MHO, POLYGONAL, drawing

    diagram = drawing(MHO, POLYGONAL)
    monkeypatch.setattr("elplek.cli.read_sld", lambda path: diagram)
    status, out, _ = run(capsys, "distance", "network.sld", "--type", "le", "--csv")
    assert status == 0
    rows = list(csv.reader(io.StringIO(out)))
    assert rows[0] == ["relay", "CT", "function", "zone", "t (s)", "Z1 re", "Z1 im", "Z2 re",
                       "Z2 im", "Z3 re", "Z3 im"]  # fmt: skip
    expected = sld_distance_relays(solve_sld_dynamic_fault(diagram, "single_line_to_ground"))
    assert [row[:3] for row in rows[1:]] == [
        [relay.relay, relay.current_transformer, relay.function] for relay in expected
    ]
    mho = expected[0].shown
    assert rows[1][3:5] == [str(mho.zone), f"{mho.time_s:.4g}"]
    assert float(rows[1][5]) == pytest.approx(mho.impedances[0].real, rel=1e-5)
    status, out, _ = run(capsys, "distance", "network.sld", "--iec", "--both")
    assert status == 0
    assert [line.split()[2] for line in out.splitlines()[1:]] == ["ground", "phase"] * 2


def test_warnings_in_elpleks_order(capsys, tmp_path) -> None:
    """Elplek's "Warnings" box lists "dir" before "TIo"; the port finds TIo when it reads
    the diagram and the directionality only with the relays. The transformers of
    ``relay_coordination.sld`` have a small no-load current."""
    from dataclasses import replace

    from elplek.sld_write import write_sld

    def changed(component):
        if component.label != "q3":
            return component
        values = list(component.parameters)
        values[57] = 1.0  # module P directional
        return replace(component, parameters=tuple(values))

    diagram = read_sld(SLD / "relay_coordination.sld")
    path = tmp_path / "warnings.sld"
    write_sld(replace(diagram, components=tuple(map(changed, diagram.components))), path)
    status, _, err = run(capsys, "relays", path, "--iec")
    assert status == 0
    lines = [line for line in err.splitlines() if line.startswith("warning: ")]
    assert lines[:2] == [
        "warning: q3 : directionality not in use",
        "warning: T1,T2,T3,T4,T5: Small magnetization current. Default used. "
        "See parameter Hint",
    ]
