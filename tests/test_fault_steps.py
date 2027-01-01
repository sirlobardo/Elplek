"""The calculation of a fault step by step, and its report."""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from elplek.cli import main
from elplek.gui import language
from elplek.gui.calculation_report import calculation_report, has_calculation
from elplek.gui.edit import change_parameter
from elplek.gui.report import Formula, Fraction, Report, as_html, as_text
from elplek.gui.study import ALL_BUSES, Study
from elplek.sld import SldError, read_sld
from elplek.sld_all_buses import solve_sld_superposition_all_buses
from elplek.sld_bus_matrices import sld_bus_matrices
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_fault_steps import FAULTS, sld_fault_steps
from elplek.sld_load_flow import _value

ROOT = Path(__file__).parents[1]
CASES = ROOT / "python-port" / "reference-cases"
FIRST = ROOT / "docs" / "first-network.sld"
SYNCHRONOUS = ("Generator", "Synch.Motor")
NOT_PORTED = {
    "export_open_line_unsymmetrical.sld", "unsymmetrical_load_machines.sld",
    "iec_low_voltage_side.sld",
}  # fmt: skip


def _first_bus(diagram) -> str | None:
    labels = [c.label for c in diagram.components]
    return next((c.label for c in diagram.components
                 if c.kind == "bus" and c.in_use and c.label and labels.count(c.label) == 1),
                None)  # fmt: skip


@pytest.mark.parametrize("path", sorted(CASES.rglob("*.sld")), ids=lambda path: path.name)
def test_the_current_is_that_of_the_superposition(path) -> None:
    diagram = read_sld(path)
    label = _first_bus(diagram)
    if label is None or path.name in NOT_PORTED:
        pytest.skip("no fault can be calculated at a bus of it")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for fault in FAULTS:
            try:
                steps = sld_fault_steps(diagram, fault, fault_at=label)
            except SldError as error:
                assert "terminating star" in str(error) or "no limit" in str(error)
                continue
            try:
                other = solve_sld_superposition_all_buses(diagram, fault)[label]
            except SldError:  # one of the other buses has a feeder without impedance
                continue
            assert steps.phase_currents == pytest.approx(other, rel=1e-6, abs=1e-3)
            if steps.phase_voltages is not None:  # what the fault joins has one voltage
                a, b, _ = steps.phase_voltages[steps.row]
                left = a - b if fault == "line_to_line_ab" else a
                assert abs(left) < 1e-6 * abs(steps.before[steps.row])
            if not any(c.kind in SYNCHRONOUS and c.in_use for c in diagram.components):
                assert steps.phase_currents == pytest.approx(steps.dynamic, rel=1e-6, abs=0.01)


@pytest.mark.parametrize("name, label", [
    ("dynamic_two_synchronous_motors.sld", "BB"), ("iec_large_synchronous_motor.sld", "BA"),
])  # fmt: skip
def test_only_the_quadrature_axis_differs(name, label) -> None:
    diagram = read_sld(CASES / "sld" / name)
    steps = sld_fault_steps(diagram, fault_at=label)
    assert abs(steps.phase_currents[0]) != pytest.approx(abs(steps.dynamic[0]), rel=1e-3)
    text = as_text(calculation_report(diagram, Study("dynamic", fault_at=label)))
    assert "Xq″" in text
    for place, component in enumerate(diagram.components):
        if component.kind in SYNCHRONOUS:
            value = repr(_value(component, 'X"'))
            diagram = change_parameter(diagram, place, 'Xq"', value)
    steps = sld_fault_steps(diagram, fault_at=label)
    assert abs(steps.phase_currents[0]) == pytest.approx(abs(steps.dynamic[0]), rel=1e-8)


@pytest.mark.parametrize("fault", FAULTS)
def test_the_voltages_are_those_of_the_dynamic_fault(fault) -> None:
    diagram = read_sld(FIRST)
    steps = sld_fault_steps(diagram, fault, fault_at="B3")
    dynamic = solve_sld_dynamic_fault(diagram, fault, fault_at="B3", times=(0.0,))
    for row, (component, terminal) in enumerate((("F1", 0), ("T1", 1), ("Ld1", 0))):
        other = dynamic.voltages(component, terminal)[0]
        assert steps.phase_voltages[row] == pytest.approx(tuple(other), abs=0.01)


def test_the_impedances_of_the_components() -> None:
    steps = sld_fault_steps(read_sld(FIRST), "single_line_to_ground", fault_at="B3")
    found = {(steps.diagram.components[c.place].label, c.sides): c for c in steps.components}
    assert found["TL1", (1, 2)].positive == pytest.approx(1.5 + 2j)
    assert found["TL1", (1, 2)].zero == pytest.approx(2.5 + 6.5j)
    transformer = found["T1", (2, 1)]
    assert abs(transformer.positive) == pytest.approx(0.08 * 13800**2 / 10e6, rel=1e-3)
    assert abs(found["T1", (1, 2)].positive / transformer.positive) == pytest.approx(25, rel=1e-3)
    assert abs(found["T1", (1, 2)].zero) > 0.999e6  # the delta
    assert abs(found["Ld1", ()].zero) == float("inf")


def test_the_report() -> None:
    diagram = read_sld(FIRST)
    report = calculation_report(diagram, Study("dynamic", "le", fault_at="B3"), "x.sld", "mine")
    text = as_text(report)
    assert "I1 = (7490.2 V ∠ -33.14°) / (15.997 Ω ∠ 67.87°) = 468.22 A ∠ -101.01°" in text
    assert "Ia = 3 · I1 = 1404.7 A" in text and "mine" in text
    assert text.count("Ybus (S)") == 3 and "The difference" not in text
    page = as_html(report)
    assert "I<sub>1</sub>" in page and "class='over'" in page
    text = as_text(calculation_report(diagram, Study("dynamic", "3ph", fault_at="B2")))
    assert "Ia = V / Z1 =" in text and "4648.3 A" in text and "Z0" not in text


def test_an_equation_is_escaped() -> None:
    formula = Formula("1", ("x_1 <", Fraction("a & b", "c + d")))
    assert "x1 < a & b / (c + d)" in as_text(Report("t", tables=(formula,)))
    page = as_html(Report("t", tables=(formula,)))
    assert "x<sub>1</sub>&nbsp;&lt;" in page and "a&nbsp;&amp;&nbsp;b" in page


def test_a_fault_without_a_way_to_earth() -> None:
    diagram = read_sld(CASES / "sld" / "dynamic_transformer_loops.sld")
    steps = sld_fault_steps(diagram, "single_line_to_ground", fault_at="M3")
    assert steps.phase_currents == (0, 0, 0) and steps.phase_voltages is None
    assert abs(steps.dynamic[0]) < 1e-3
    text = as_text(calculation_report(diagram, Study("dynamic", "le", fault_at="M3")))
    assert "Ia = 3 · I1 = 0 A" in text and "Z0 = ∞" in text and "5. Check" in text


def test_what_has_no_calculation() -> None:
    assert has_calculation(Study("dynamic", "le", fault_at="B2"))
    assert has_calculation(Study("iec", "le", fault_at="B2"))
    for study in (None, Study("iec", "le", fault_at=ALL_BUSES), Study("load-flow"),
                  Study("dynamic", "le", fault_at=ALL_BUSES)):  # fmt: skip
        assert not has_calculation(study)
    with pytest.raises(ValueError, match="one place"):
        calculation_report(read_sld(FIRST), Study("dynamic", "ll", fault_at=ALL_BUSES))
    with pytest.raises(ValueError, match="fault_type"):
        sld_fault_steps(read_sld(FIRST), "none", fault_at="B2")
    # a closed open line fault away from it
    with pytest.raises(SldError, match="^the fault is at a terminating star"):
        sld_fault_steps(read_sld(CASES / "sld" / "open_line_generators_star.sld"), fault_at="A")


@pytest.mark.parametrize("place", [None, "F11", "Ld18", "Ld19"])
def test_a_terminating_star_is_a_short_circuit_for_two_sequences(place) -> None:
    diagram = read_sld(CASES / "sld" / "iec_terminating_star.sld")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        found = [sld_fault_steps(diagram, fault, fault_at=place) for fault in FAULTS]
        left_out = sld_bus_matrices(diagram)
    for steps in found:
        assert steps.phase_currents == pytest.approx(steps.dynamic, rel=1e-9, abs=1e-6)
    steps = found[0]
    kinds = {diagram.components[one.place].kind for one in steps.components}
    assert "Mutual impedance" not in kinds  # its lines have one matrix together
    stars = [one for one in steps.components
             if diagram.components[one.place].kind == "Terminating Star"]  # fmt: skip
    # one has 5 + j3 ohm at its neutral, the other one nothing
    assert [(one.positive, one.negative, one.zero) for one in stars] == [
        (0, 0, 15 + 9j), (0, 0, complex(float("inf")))
    ]  # fmt: skip
    # the matrices of Elplek's "Z012" have no star
    row = left_out.nodes.index(steps.matrices.nodes[steps.row])
    assert abs(left_out.impedance["positive"][row, row]) > 1.01 * abs(steps.impedances[0])


def test_two_phases_without_and_with_earth() -> None:
    diagram = read_sld(FIRST)
    steps = sld_fault_steps(diagram, "line_to_line_ab", fault_at="B3")
    one, two, zero = steps.sequence_currents
    assert steps.reference == "c" and one == -two and zero == 0
    assert abs(steps.phase_currents[0]) == pytest.approx(3**0.5 * abs(one))
    assert steps.phase_currents[2] == pytest.approx(0, abs=1e-9)
    text = as_text(calculation_report(diagram, Study("dynamic", "ll", fault_at="B3")))
    assert "I1 = − I2 = V / (Z1 + Z2)" in text and "1704.2 A" in text and "Z0" not in text
    steps = sld_fault_steps(diagram, "double_line_to_ground_ab", fault_at="B3")
    a, b, c = steps.phase_currents
    assert a + b == pytest.approx(3 * steps.sequence_currents[2])
    assert abs(c) < 1e-9
    text = as_text(calculation_report(diagram, Study("dynamic", "lle", fault_at="B3")))
    assert "Zp = (Z2 · Z0) / (Z2 + Z0)" in text and "Ia + Ib = 3 · I0 = 1089.1 A" in text


def test_two_phases_to_earth_without_a_way_to_earth() -> None:
    diagram = read_sld(CASES / "sld" / "dynamic_transformer_loops.sld")
    steps = sld_fault_steps(diagram, "double_line_to_ground_ab", fault_at="M3")
    other = sld_fault_steps(diagram, "line_to_line_ab", fault_at="M3")
    assert steps.phase_currents == other.phase_currents and steps.phase_voltages is None
    text = as_text(calculation_report(diagram, Study("dynamic", "lle", fault_at="M3")))
    assert "without earth" in text and "5. Check" in text


@pytest.mark.parametrize("fault", ["3ph", "ll", "le", "lle"])
@pytest.mark.parametrize("name, label", [
    (FIRST, "B3"), (CASES / "sld" / "dynamic_transformer_loops.sld", "M3"),
])  # fmt: skip
def test_everything_is_in_portuguese(fault, name, label) -> None:
    language.use("pt")
    try:
        text = as_text(calculation_report(read_sld(name), Study("dynamic", fault, fault_at=label)))
    finally:
        language.use("en")
    for word in (" the ", " fault", "Bus ", "Before", "sequence", "Component ", "Check"):
        assert word not in text
    assert "Memorial de cálculo" in text and "Tensão pré-falta" in text


def test_command(capsys, tmp_path) -> None:
    file = tmp_path / "calculation.html"
    wanted = ["report", str(FIRST), "--of", "calculation", "--type", "3ph", "--at", "B2"]
    assert main([*wanted, "--output", str(file)]) == 0
    assert "Z<sub>1</sub>" in file.read_text(encoding="utf-8")


def test_the_window(monkeypatch) -> None:
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from elplek.gui.report_dialog import CALCULATION, ReportDialog
    from elplek.gui.study import run_study
    from elplek.gui.window import make_application

    make_application([])
    diagram = read_sld(FIRST)
    for method, there in (("dynamic", "1404.7"), ("iec", "κ · √2 · I″k")):
        study = Study(method, "le", fault_at="B3")
        dialog = ReportDialog(diagram, run_study(diagram, study), study, 0, FIRST)
        at = dialog.kind.findData(CALCULATION)
        assert at >= 0
        dialog.kind.setCurrentIndex(at)
        assert there in dialog.preview.toPlainText().replace("\xa0", " ")
        assert not dialog.form.isRowVisible(dialog.scope)
