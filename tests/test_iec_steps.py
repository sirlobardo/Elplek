"""The IEC 60909 calculation of a fault step by step, and its report."""

import re
import warnings
from dataclasses import replace
from math import exp, sqrt
from pathlib import Path

import pytest

from elplek.cli import main
from elplek.gui import language
from elplek.gui.calculation_report import calculation_report
from elplek.gui.report import as_html, as_text
from elplek.gui.study import Study
from elplek.sld import SldError, read_sld
from elplek.sld_fault_steps import FAULTS
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_iec_steps import sld_iec_fault_steps

ROOT = Path(__file__).parents[1]
CASES = ROOT / "python-port" / "reference-cases"
SLD = CASES / "sld"
REFUSED = "earthed terminal", "system voltages", "no limit"
EQUATIONS = {
    "KG": lambda k: k.ratio * k.c / (1 + k.x * k.sine),
    "KT": lambda k: 0.95 * k.c / (1 + 0.6 * k.x),
    "KS": lambda k: k.ratio**2 * k.c / (1 + k.x * k.sine),
    "KTA": lambda k: k.c / (1 - k.x * k.sine),
    "1": lambda k: 1,
}


@pytest.fixture(autouse=True)
def english():
    language.use("en")
    yield
    language.use("en")


@pytest.mark.parametrize("path", sorted(CASES.rglob("*.sld")), ids=lambda path: path.name)
def test_the_equations_give_the_results_of_the_program(path) -> None:
    diagram = read_sld(path)
    # a label for each bus, to find it by
    diagram = replace(diagram, components=tuple(
        replace(c, label=f"~{place}") if c.kind == "bus" else c
        for place, c in enumerate(diagram.components)
    ))  # fmt: skip
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for component in diagram.components:
            if component.kind != "bus" or not component.in_use:
                continue
            for fault in FAULTS:
                try:
                    steps = sld_iec_fault_steps(diagram, fault, fault_at=component.label)
                except NotImplementedError:
                    pytest.skip("it has an unsymmetrical load")
                except (SldError, ValueError) as error:
                    assert any(text in str(error) for text in REFUSED), error
                    continue
                solution = steps.solution
                size = max(map(abs, solution.fault.phase_currents))
                assert steps.phase_currents == pytest.approx(
                    solution.fault.phase_currents, abs=1e-6 * size + 1e-6
                )
                for factor in steps.factors:
                    assert EQUATIONS[factor.name](factor) == pytest.approx(factor.value)
                z = steps.peak_impedance
                kappa = 1.02 + 0.98 * exp(-3 * 0.4 * abs(z.real / z.imag))
                assert kappa == pytest.approx(solution.peak_factor)
                assert solution.peak_current == pytest.approx(
                    kappa * sqrt(2) * abs(solution.fault.phase_currents[0])
                )
                lost = sum(
                    (1 - p.mu * p.q) * 1j * p.reactance * p.current**2 for _, p in steps.breaking
                )
                if steps.level:
                    breaking = abs(steps.phase_currents[0] - lost / abs(steps.voltage))
                    assert breaking == pytest.approx(solution.breaking_current, abs=1e-6)


def test_the_factor_changes_the_impedance() -> None:
    diagram = read_sld(SLD / "dynamic_separate_parts.sld")
    steps = sld_iec_fault_steps(diagram, fault_at="DB3")
    factors = {k.place: k for k in steps.factors}
    assert {k.name for k in steps.factors} == {"KS", "KT"}
    for one in steps.components:
        if one.place in factors:
            assert one.positive == pytest.approx(factors[one.place].value * one.given, rel=1e-3)
    without = sld_iec_fault_steps(diagram, fault_at="DB3", impedance_correction=False)
    assert without.factors == ()
    feeders = [one for one in without.components if diagram.components[one.place].kind == "Feeder"]
    assert feeders and all(one.positive == pytest.approx(1.1 * one.given) for one in feeders)


def _text(name: str, fault: str, label: str, **options) -> str:
    study = Study("iec", fault, fault_at=label, **options)
    return as_text(calculation_report(read_sld(SLD / name), study))


def test_the_report() -> None:
    text = _text("dynamic_separate_parts.sld", "3ph", "DB3")
    fault = solve_sld_iec_fault(read_sld(SLD / "dynamic_separate_parts.sld"), fault_at="DB3")
    initial = abs(fault.solution.fault.phase_currents[0])
    breaking = fault.solution.breaking_current
    assert f"I″k = {initial:.0f} A" in text and f"Ib(0.1 s) = | Ia − ΔI | = {breaking:.0f} A" in text
    assert "KS = r² · c / (1 + x · sin φ)" in text and "KG =" not in text
    assert "It does not follow the text of the standard" in " ".join(text.split())
    text = _text("iec_station_rings.sld", "lle", "B3")
    assert "Ib(0.1 s) = I″k" in text and "Zp = (Z2 · Z0) / (Z2 + Z0)" in text
    text = _text("iec_station_rings.sld", "ll", "B3", impedance_correction=False)
    assert "Correction factors" not in text and "Without the correction factors" in text
    study = Study("iec", "3ph", fault_at="DB3")
    page = as_html(calculation_report(read_sld(SLD / "dynamic_separate_parts.sld"), study))
    assert "I″<sub>k</sub>" in page and "class='over'" in page


@pytest.mark.parametrize("bus", ["B1", "B2", "B3", "B4"])
def test_the_breaking_current_in_a_loop_is_that_of_elplek(bus) -> None:
    """Elplek 0.9945, `dynamic_transformer_loops.sld`, the box of the short circuit."""
    text = (CASES / "exports" / "dynamic_transformer_loops_iec.txt").read_text("latin-1")
    line = next(line for line in reversed(text.splitlines()) if line.startswith(f"{bus} "))
    diagram = read_sld(SLD / "dynamic_transformer_loops.sld")
    solution = solve_sld_iec_fault(diagram, fault_at=bus).solution
    found = abs(solution.fault.phase_currents[0]), solution.peak_current, solution.breaking_current
    assert found == pytest.approx(tuple(map(float, line.split()[1:])), rel=4e-5)


def test_transformers_of_different_shifts_in_a_loop() -> None:
    """The shifts change the currents there, and cannot be left out for the breaking current."""
    data = solve_sld_iec_fault(read_sld(SLD / "dynamic_transformer_loops.sld"), fault_at="B1").data
    assert len({clock % 12 for clock in data.bus_clocks.values()}) > 1
    found = data.solve().breaking_current
    assert found == pytest.approx(13162.32, abs=0.01)  # 12850 A without the shifts
    assert replace(data, bus_clocks=None).solve().breaking_current == pytest.approx(found)


def test_no_neutral_is_earthed() -> None:
    text = " ".join(_text("dynamic_separate_parts.sld", "le", "DB3").split())
    assert "No neutral is earthed here" in text


@pytest.mark.parametrize("fault", ["3ph", "ll", "le", "lle"])
@pytest.mark.parametrize("name, label", [
    ("dynamic_separate_parts.sld", "DB3"), ("iec_station_rings.sld", "B3"),
    ("iec_autotransformer_open_tertiary_d.sld", "B3"),
])  # fmt: skip
def test_everything_is_in_portuguese(fault, name, label) -> None:
    language.use("pt")
    for correction in (True, False):
        text = _text(name, fault, label, impedance_correction=correction)
        words = re.search(r"\b(the|of|and|fault|current|sequence|impedances?|Component|Value)\b",
                          text.split("Componentes", 1)[1])  # fmt: skip
        assert words is None, words


def test_the_texts_of_every_factor_are_in_portuguese() -> None:
    from elplek.gui.calculation_report import _FACTORS

    assert all(language.is_known(remark) for _, remark in _FACTORS.values())


def test_command(capsys, tmp_path) -> None:
    file = tmp_path / "calculation.html"
    wanted = ["report", str(SLD / "iec_station_rings.sld"), "--of", "iec-calculation", "--at", "B3"]
    assert main([*wanted, "--output", str(file)]) == 0
    assert "K<sub>S</sub>" in file.read_text(encoding="utf-8")
