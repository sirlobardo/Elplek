from __future__ import annotations

import csv
import io
import subprocess
import sys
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


def test_what_is_not_ported_is_told_in_one_line(capsys) -> None:
    for arguments in (["iec"], ["fault"], ["report", "--of", "iec"]):
        name, *options = arguments
        file = SLD / "unsymmetrical_load_machines.sld"
        status, _, error = run(capsys, name, file, *options)
        assert status == 1
        assert error.splitlines()[-1] == "pyplek: Unsymmetrical load U1 is not ported"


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
        (("fault", GAI, "--times", "0,1e9"), "times above 3600 s are not calculated"),
        (("fault", GAI, "--times", "0,nan"), "times must be finite"),
        (("complex", "add", "1+2j", "nan+1j"), "'nan+1j' is not R+Xj"),
        (("complex", "scale", "1+2j", "inf"), "'inf' is not a number"),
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


@pytest.mark.parametrize(
    ("arguments", "kind"),
    [
        (("capacitor", "--steps", "nan"), "float"),
        (("per-unit", "--base-kv", "1", "--base-mva", "1", "--first", "inf"), "float"),
        (("all-buses", GAI, "--method", "superposition", "--fault-impedance", "nan"), "complex"),
        (("all-buses", GAI, "--method", "superposition", "--fault-impedance", "1+1e999j"),
         "complex"),
    ],
)  # fmt: skip
def test_options_must_have_finite_numbers(capsys, arguments, kind) -> None:
    with pytest.raises(SystemExit) as stop:
        main([str(argument) for argument in arguments])
    assert stop.value.code == 2
    assert f"invalid {kind} value: '{arguments[-1]}'" in capsys.readouterr().err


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


RELAYS = str(SLD / "relay_coordination.sld")


def _rows(out: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(out)))


def _complex(row: list[str], first: int) -> complex:
    return complex(float(row[first]), float(row[first + 1]))


def test_z012(capsys) -> None:
    from elplek.sld_sequence_impedances import solve_sld_sequence_impedances

    status, out, _ = run(capsys, "z012", RELAYS, "--csv")
    assert status == 0
    rows = {row[0]: _complex(row, 1) for row in _rows(out)[1:]}
    expected = solve_sld_sequence_impedances(read_sld(RELAYS))
    assert rows["zero"] == pytest.approx(expected.zero, rel=1e-5)
    assert rows["positive"] == pytest.approx(expected.positive, rel=1e-5)


@pytest.mark.parametrize("method", ["iec", "superposition", "z012"])
def test_all_buses(capsys, method: str) -> None:
    from elplek.sld_all_buses import (
        solve_sld_sequence_impedances_all_buses,
        solve_sld_superposition_all_buses,
    )
    from elplek.sld_iec_all_buses import solve_sld_iec_all_buses

    status, out, _ = run(capsys, "all-buses", RELAYS, "--method", method, "--type", "le",
                         "--csv")  # fmt: skip
    assert status == 0
    rows = _rows(out)[1:]
    diagram = read_sld(RELAYS)
    assert rows[0][0] == "B1"
    if method == "iec":
        currents = solve_sld_iec_all_buses(diagram, "single_line_to_ground").currents
        assert float(rows[0][1]) == pytest.approx(next(iter(currents.values()))[0], rel=1e-5)
        return
    if method == "z012":
        values = solve_sld_sequence_impedances_all_buses(diagram).values
    else:
        values = solve_sld_superposition_all_buses(diagram, "single_line_to_ground").values
    assert _complex(rows[0], 1) == pytest.approx(next(iter(values.values()))[0], rel=1e-5)


def test_initial_state_and_open_line(capsys) -> None:
    from elplek.sld_open_line import solve_sld_open_line_fault

    status, out, _ = run(capsys, "initial-state", RELAYS, "--csv")
    assert status == 0
    assert _rows(out)[1][:3] == ["F1", "0", "a"]
    path = SLD / "iec_open_line.sld"
    status, out, _ = run(capsys, "open-line", path, "--phases", "2", "--csv")
    assert status == 0
    row = next(r for r in _rows(out) if r[:3] == ["M2", "1", "b"])
    expected = solve_sld_open_line_fault(read_sld(path), 2).currents("M2", 1)[1]
    assert _complex(row, 5) == pytest.approx(expected, rel=1e-5)


def test_save_impedances(capsys, tmp_path) -> None:
    target = tmp_path / "impedances.txt"
    status, _, _ = run(capsys, "fault", RELAYS, "--type", "le", "--times", "0,0.1",
                       "--save-impedances", target, "--button", "grnd")  # fmt: skip
    assert status == 0
    assert 'button is in the position "grnd"' in target.read_text(encoding="latin-1")


def test_coordination(capsys) -> None:
    common = ("coordination", RELAYS, "--reference", "CT7", "--measurement", "CT8",
              "--setting", "100")  # fmt: skip
    status, out, _ = run(capsys, *common)
    assert status == 0 and "End of zone not found (Ikz > Isz)" in out
    status, out, _ = run(capsys, *common, "--multi-z", "--csv")
    rows = dict(_rows(out)[1:])
    assert rows["Elplek's text"] == "Z = 1.55 + j 6.09"
    assert float(rows["measured current (A)"]) == pytest.approx(26.3649, rel=1e-5)
    status, out, _ = run(capsys, "coordination", RELAYS, "--reference", "CT9",
                         "--measurement", "CT6", "--setting", "16000", "--between", "B2",
                         "B8", "--forbidden", "B4", "B5", "--csv")  # fmt: skip
    rows = dict(_rows(out)[1:])
    assert rows["lines"] == "TL1 TL7" and rows["faulted line"] == "TL1"
    assert rows["converged"] == "yes"


def test_calculators(capsys, tmp_path) -> None:
    from elplek.capacitor_bank import capacitor_bank
    from elplek.impedance_sum import impedance_sum

    status, out, _ = run(capsys, "impedance-sum", RELAYS, "TL1", "TL2", "--csv")
    assert status == 0
    expected = impedance_sum(read_sld(RELAYS), ["TL1", "TL2"])
    assert _complex(_rows(out)[1], 1) == pytest.approx(expected.positive, rel=1e-5)
    status, out, _ = run(capsys, "k0", RELAYS, "TL1", "--csv")
    assert _rows(out)[3][:2] == ["k0", "0.9359315"]
    status, out, _ = run(capsys, "capacitor", "--reactive-power", "300000", "--csv")
    rows = dict(_rows(out)[1:])
    bank = capacitor_bank(reactive_power=300000)
    assert float(rows["bank current"]) == pytest.approx(bank.bank_current, rel=1e-5)
    status, out, _ = run(capsys, "per-unit", "--base-kv", "20", "--base-mva", "100",
                         "--first", "8", "--csv")  # fmt: skip
    assert dict(_rows(out)[1:])["first"] == "0.3200"
    target = tmp_path / "copy.sld"
    status, _, _ = run(capsys, "write", RELAYS, target)
    assert status == 0
    # Git may check the file out with LF or CRLF; Elplek writes CRLF, as the port does
    saved = Path(RELAYS).read_bytes().replace(b"\r\n", b"\n")
    assert target.read_bytes().replace(b"\r\n", b"\n") == saved


@pytest.mark.parametrize(
    ("arguments", "button", "result"),
    [
        (("add", "1+1j", "2-3j"), "+", None),
        (("div", "0.1+0.4j", "2@30"), ":", None),
        (("k0", "0.103+0.403j", "0.14+1.599j"), "k0", None),
        (("mulconj-result", "1+1j", "2-1j", "--result", "3"), "x*+R", "3"),
        (("sqrt", "-4+1j"), "sqrt", "-4+1j"),
    ],
)
def test_complex_calculator(capsys, arguments, button, result) -> None:
    from elplek.k0_calculator import calculate

    status, out, _ = run(capsys, "complex", *arguments, "--csv")
    assert status == 0
    numbers = [n for n in arguments[1:] if n not in ("--result", result)] or [result]
    a, b = [_number_of(text) for text in (numbers * 2)[:2]]
    r = None if result is None else _number_of(result)
    expected = calculate(button, a, b, r)
    assert _rows(out)[-1] == ["result", expected.real, expected.imaginary,
                              expected.magnitude, expected.angle]  # fmt: skip


def _number_of(text: str):
    from elplek.k0_calculator import CalculatorNumber

    if "@" in text:
        return CalculatorNumber.polar(*map(float, text.split("@")))
    value = complex(text)
    return CalculatorNumber.rectangular(value.real, value.imag)


def test_complex_calculator_one_number(capsys) -> None:
    status, out, _ = run(capsys, "complex", "conj", "1+2j", "--csv")
    assert status == 0 and _rows(out)[-1][:3] == ["result", "1.0", "-2.0"]
    status, out, _ = run(capsys, "complex", "scale", "1+2j", "0.59", "--csv")
    assert _rows(out)[-1][:3] == ["result", "0.58999997", "1.1799999"]
    status, out, _ = run(capsys, "complex", "neg", "1-2j", "--csv")
    assert _rows(out)[-1][:3] == ["result", "-1.0", "+2.0"]
    status, out, _ = run(capsys, "complex", "scale", "-1-2j", "-.5", "--csv")
    assert _rows(out)[-1][:3] == ["result", "0.5", "1.0"]


def test_negative_numbers_are_not_options() -> None:
    from elplek.cli import _negative_numbers

    assert _negative_numbers(["complex", "add", "-4+1j", "-.5@30", "--csv", "-"]) == [
        "complex", "add", "(-4+1j)", "(-.5@30)", "--csv", "-"
    ]
    assert _negative_numbers(["fault", "-4"]) == ["fault", "-4"]


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (("add", "1"), "add needs 2 numbers"),
        (("add", "1+x", "2"), "is not R+Xj nor MAG@DEG"),
        (("add-result", "1", "2"), "add-result needs --result"),
    ],
)
def test_complex_calculator_errors(capsys, arguments, message) -> None:
    status, _, err = run(capsys, "complex", *arguments)
    assert status == 1 and message in err


def test_write_separates_overlapping_components(capsys, tmp_path) -> None:
    source, target = SLD / "relays_directional_pgq_em_ud.sld", tmp_path / "tidy.sld"
    _, out, _ = run(capsys, "info", source)
    assert "pairs of components on top of each other: 6 (see" in out
    status, out, _ = run(capsys, "write", source, target, "--separate")
    assert status == 0
    assert out == "tidy.sld: pairs of components on top of each other: 6 before, 0 now\n"
    assert "on top of each other" not in run(capsys, "info", target)[1]
    assert run(capsys, "fault", target, "--ct") == run(capsys, "fault", source, "--ct")
    # nothing changes where nothing has to
    plain, same = tmp_path / "plain.sld", tmp_path / "same.sld"
    run(capsys, "write", GAI, plain)
    assert ": 0 before, 0 now" in run(capsys, "write", GAI, same, "--separate")[1]
    assert same.read_bytes() == plain.read_bytes()


def test_separating_needs_no_graphical_interface(tmp_path) -> None:
    code = (
        "import sys; sys.modules['PySide6'] = None; from elplek.cli import main; "
        "sys.exit(main(sys.argv[1:]))"
    )
    source, target = SLD / "relay_coordination_mutual.sld", tmp_path / "tidy.sld"
    done = subprocess.run(
        [sys.executable, "-c", code, "write", str(source), str(target), "--separate"],
        capture_output=True, text=True, timeout=60,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    assert target.exists()


def test_version(capsys) -> None:
    from importlib.metadata import version

    with pytest.raises(SystemExit) as end:
        main(["--version"])
    assert end.value.code == 0
    assert capsys.readouterr().out == f"pyplek {version('pyplek')}\n"
