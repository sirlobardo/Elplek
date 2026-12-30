"""``--set``, which calculates with other values than those of the file."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest

from elplek import read_sld, solve_sld_dynamic_fault
from elplek.cli import commands, main
from elplek.sld_write import write_sld

SLD = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases" / "sld"
FILE = SLD / "lf_yd_earthed_fault.sld"


def _run(capsys, *arguments: object) -> tuple[int, str, str]:
    status = main([str(a) for a in arguments])
    out, err = capsys.readouterr()
    return status, out, err


def _with(diagram, label: str, **values: float):
    components = list(diagram.components)
    place = next(i for i, c in enumerate(components) if c.label == label)
    from elplek.sld_symbols import SLD_PARAMETERS

    names = SLD_PARAMETERS[components[place].kind][0]
    new = [values.get(name, old) for name, old in zip(names, components[place].parameters)]
    components[place] = replace(components[place], parameters=tuple(new))
    return replace(diagram, components=tuple(components))


def test_a_fault_with_other_values_and_the_file_stays(capsys) -> None:
    before = FILE.read_bytes()
    _, usual, _ = _run(capsys, "fault", FILE, "--type", "le", "--times", "0", "--csv")
    status, out, _ = _run(capsys, "fault", FILE, "--type", "le", "--times", "0", "--csv",
                          "--set", "F1.X1=0.9", "--set", "F1.R1 = 0,2")  # fmt: skip
    assert status == 0 and out != usual
    other = _with(read_sld(FILE), "F1", X1=0.9, R1=0.2)
    current = solve_sld_dynamic_fault(other, "single_line_to_ground", times=[0]).fault_currents[0]
    cells = out.splitlines()[1].split(",")
    assert complex(float(cells[2]), float(cells[3])) == pytest.approx(current[0], rel=1e-5)
    assert FILE.read_bytes() == before


def test_a_component_out_of_use(capsys, tmp_path) -> None:
    diagram = read_sld(FILE)
    components = [replace(c, in_use=False) if c.label == "Ld1" else c for c in diagram.components]
    write_sld(replace(diagram, components=tuple(components)), tmp_path / "out.sld")
    _, expected, _ = _run(capsys, "load-flow", tmp_path / "out.sld")
    status, out, _ = _run(capsys, "load-flow", FILE, "--set", "Ld1.in_use=0")
    assert status == 0 and out == expected
    assert out != _run(capsys, "load-flow", FILE)[1]
    assert _run(capsys, "load-flow", tmp_path / "out.sld", "--set", "Ld1.in_use=1")[1] != out


def test_a_line_out_of_use_is_not_the_flag_of_its_curve(capsys, tmp_path) -> None:
    file = SLD / "gai_2021_fig6.sld"
    label = next(c.label for c in read_sld(file).components if c.kind == "Transmission line/km")
    status, _, _ = _run(capsys, "write", file, tmp_path / "a.sld", "--set", f"{label}.in_use=0")
    line = next(c for c in read_sld(tmp_path / "a.sld").components if c.label == label)
    assert status == 0 and not line.in_use


def test_write_keeps_the_values(capsys, tmp_path) -> None:
    status, _, _ = _run(capsys, "write", FILE, tmp_path / "a.sld", "--set", "F1.X1=0.9")
    assert status == 0
    changed = {c.label: c for c in read_sld(tmp_path / "a.sld").components}
    assert changed["F1"]["X1"] == 0.9


def test_the_warnings_are_those_of_the_new_values(capsys) -> None:
    usual = _run(capsys, "info", FILE)[1].splitlines()
    lines = _run(capsys, "info", FILE, "--set", "Ld1.VA=0")[1].splitlines()
    assert any("Ld1" in line and "VA" in line for line in lines if line not in usual)


@pytest.mark.parametrize(("text", "message"), [
    ("F1.X1", "LABEL.PARAMETER=VALUE"), ("X1=2", "LABEL.PARAMETER=VALUE"),
    ("F1.X1=", "LABEL.PARAMETER=VALUE"), ("F9.X1=2", "0 components are labelled 'F9'"),
    ("F1.x1=2", "F1 (Feeder) has no 'x1', but Vpp, R1, X1"), ("F1.X1=abc", "'abc' is not a number"),
    ("F1.X1=nan", "not a number"), ("F1.in_use=2", "in_use is 1 or 0"),
])  # fmt: skip
def test_what_is_refused(capsys, text, message) -> None:
    status, out, err = _run(capsys, "fault", FILE, "--set", text)
    assert status == 1 and not out
    assert err.startswith(f"pyplek: --set {text}: ") and message in err


def test_a_label_that_two_components_have(capsys, tmp_path) -> None:
    diagram = read_sld(FILE)
    same = [replace(c, label="Ld1") if c.label == "Ld2" else c for c in diagram.components]
    write_sld(replace(diagram, components=tuple(same)), tmp_path / "same.sld")
    _, _, err = _run(capsys, "fault", tmp_path / "same.sld", "--set", "Ld1.VA=2")
    assert "2 components are labelled 'Ld1'" in err


def test_every_command_with_a_diagram_has_it(capsys) -> None:
    for name, (_, needs_diagram) in commands().items():
        with pytest.raises(SystemExit):
            main([name, "--help"])
        found = re.search(r"--set LABEL", capsys.readouterr().out)
        assert bool(found) == bool(needs_diagram), name


def test_the_window_does_not_show_its_own_result_for_other_values() -> None:
    pytest.importorskip("PySide6")
    from elplek.gui.terminal import study_of

    assert study_of(["fault", "a.sld", "--set", "F1.X1=2"])[1] == ["--set"]
    assert study_of(["fault", "a.sld"])[1] == []


def test_relays_have_the_names_of_their_lines(capsys) -> None:
    from elplek.gui import language
    from elplek.gui.edit import set_value, value_of

    diagram = read_sld(SLD / "coordination_lists.sld")
    relay = next(c.label for c in diagram.components if c.kind == "PGQ Overcurrent relay")
    transformer = next(c.label for c in diagram.components if c.kind == "Current Transformer")
    for name, key in (("Set current P", "p7"), ("Pickup 1 G", "p29"), ("Settings group", "p88")):
        text = f"{relay}.{name}=3"
        assert set_value(diagram, text) == set_value(diagram, f"{relay}.{key}=3")
        assert value_of(set_value(diagram, text), text)[1:] == (f"{relay}.{name}", "3")
    with pytest.raises(ValueError, match="but Set current P or Set current G or Set current Q$"):
        set_value(diagram, f"{relay}.Set current=3")
    with pytest.raises(ValueError, match="Curve group P/G/Q, .*Settings group, .*, in_use$"):
        set_value(diagram, f"{relay}.I=3")
    primary = set_value(diagram, f"{transformer}.p1=400")
    language.use("pt")  # the window has its own names, and the English ones stay
    try:
        assert set_value(diagram, f"{transformer}.Primário=400") == primary
        assert set_value(diagram, f"{transformer}.Primary=400") == primary
        assert language.current() == "pt"
    finally:
        language.use("en")


def test_a_name_that_several_lines_have_is_refused() -> None:
    from elplek.gui import draw
    from elplek.gui.edit import change_label, set_value
    from elplek.sld_symbols import SLD_SYMBOLS

    symbol = next(name for name, s in SLD_SYMBOLS.items() if s.kind == "Mho distance relay")
    diagram = change_label(draw.add(draw.new_diagram(), symbol, 160, 160), 0, "Z")
    assert set_value(diagram, "Z.Z1N=5").components[0]["p14"] == 5
    with pytest.raises(ValueError, match="has no 'X top'"):
        set_value(diagram, "Z.X top=5")


def test_another_setting_changes_the_time_of_a_relay(capsys) -> None:
    file = SLD / "coordination_lists.sld"
    relay = next(c.label for c in read_sld(file).components if c.kind == "PGQ Overcurrent relay")
    usual = _run(capsys, "relays", file, "--type", "3ph")
    other = _run(capsys, "relays", file, "--type", "3ph", "--set", f"{relay}.Delay 1 P=0.25",
                 "--set", f"{relay}.Pickup 1 P=1")  # fmt: skip
    assert usual[0] == other[0] == 0 and other[1] != usual[1] and "0.25" in other[1]
