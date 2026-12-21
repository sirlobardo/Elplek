"""Odd diagrams end in a clear refusal, a ValueError (SldError among them), not a crash."""

from __future__ import annotations

import dataclasses
import random
import warnings
from pathlib import Path

import pytest

from elplek.bench import CALCULATIONS
from elplek.cli import main
from elplek.sld import SldDiagram, SldError, parse_sld, read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_initial_state import solve_sld_initial_state
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_sequence_impedances import solve_sld_sequence_impedances
from elplek.sld_symbols import SLD_PARAMETERS

SLD = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases" / "sld"


def _changed(name: str, label: str, **values: float) -> SldDiagram:
    """The diagram of the file, with parameters of one component changed."""
    diagram = read_sld(SLD / name)
    component = diagram.find(label)
    names = SLD_PARAMETERS[component.kind][0]
    parameters = list(component.parameters)
    for parameter, value in values.items():
        parameters[names.index(parameter.replace("_", '"'))] = value
    changed = dataclasses.replace(component, parameters=tuple(parameters))
    return dataclasses.replace(diagram, components=tuple(
        changed if c is component else c for c in diagram.components
    ))  # fmt: skip


@pytest.mark.parametrize("word", ["nan", "inf", "-INF", "1e400"])
def test_a_file_has_finite_numbers(word: str) -> None:
    text = (SLD / "lf_two_loads.sld").read_bytes().decode("latin-1")
    assert text.count("20000  0.04") == 1
    with pytest.raises(SldError, match=f"{word!r} is not a number"):
        parse_sld(text.replace("20000  0.04", f"{word}  0.04"))


@pytest.mark.parametrize(
    ("name", "label", "values", "message"),
    [
        ("asm_two_feeder_fault.sld", "T1", {"V1": 0.0}, "transformer T1: the voltage V1"),
        ("iec_open_line.sld", "F11", {"Vpp": 0.0}, "feeder F11: the voltage Vpp"),
    ],
)
def test_voltages_that_cannot_be(name, label, values, message) -> None:
    diagram = _changed(name, label, **values)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises(SldError, match=message):
            solve_sld_load_flow(diagram)


def test_a_tap_that_leaves_no_voltage() -> None:
    diagram = _changed("asm_yd_two_machine_fault.sld", "T2", tap=1e30)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises(SldError, match="transformer T2: the tap 1e\\+30 leaves no voltage"):
            solve_sld_initial_state(diagram)


def test_iec_without_reactance_at_the_fault() -> None:
    diagram = _changed("relay_equations.sld", "F1", X1=-1.0)  # Elplek takes X1 < 0 as 0
    with pytest.raises(ValueError, match="no reactance"):
        solve_sld_iec_fault(diagram, "three_phase")


def test_generator_without_zero_sequence_impedance() -> None:
    diagram = _changed("earth_fault_base.sld", "G1", Rs=0.0, X0=0.0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        solve_sld_dynamic_fault(diagram, "three_phase")  # without the zero sequence
        with pytest.raises(SldError, match="zero sequence impedance"):
            solve_sld_dynamic_fault(diagram, "single_line_to_ground")
        with pytest.raises(SldError, match="zero sequence impedance"):
            solve_sld_sequence_impedances(diagram)


def test_the_command_line_reports_an_overflow(capsys, tmp_path) -> None:
    text = (SLD / "earth_fault_z2.sld").read_bytes()
    target = tmp_path / "large.sld"
    assert text.count(b"1E8  121000  0.85") == 1  # the load Ld1: VA, Vn and pf
    target.write_bytes(text.replace(b"1E8  121000  0.85", b"1E8  1e300  0.85"))
    assert main(["initial-state", str(target)]) == 1
    assert "too large to calculate with" in capsys.readouterr().err


def test_changed_parameters_never_crash() -> None:
    """A few hundred calculations of diagrams with odd parameters, removed or moved
    components; ``pyplek``'s own search ran tens of thousands this way."""
    rng = random.Random(7)
    values = (0.0, -1.0, 1e30, 1e-30, -1e-9, 1e6, -1e30)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for path in sorted(SLD.glob("*.sld")):
            diagram = read_sld(path)
            for _ in range(2):
                components = list(diagram.components)
                index = rng.randrange(len(components))
                component = components[index]
                numbers = [k for k, p in enumerate(component.parameters) if isinstance(p, float)]
                choice = rng.choice(("parameter", "parameter", "remove", "move"))
                if choice == "remove":
                    del components[index]
                elif choice == "move":
                    components[index] = dataclasses.replace(component, left=component.left + 53)
                elif numbers:
                    parameters = list(component.parameters)
                    parameters[rng.choice(numbers)] = rng.choice(values)
                    components[index] = dataclasses.replace(
                        component, parameters=tuple(parameters)
                    )
                changed = dataclasses.replace(diagram, components=tuple(components))
                for name, calculation in CALCULATIONS.items():
                    try:
                        calculation(changed, "single_line_to_ground")
                    except (ValueError, OverflowError):
                        pass
