from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from elplek.cli import main
from elplek.sld import SldComponent, SldDiagram, read_sld
from elplek.sld_symbols import SLD_PARAMETERS
from elplek.sld_warnings import sld_warnings

SLD = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases" / "sld"
MACHINES = SLD / "z012_synchronous_motor.sld"  # generators G1, G2, motor Ms1, transformer T1


def changed(diagram: SldDiagram, label: str, **values: float) -> SldDiagram:
    """``diagram`` with new parameter values of component ``label``; names with a
    quote are given with ``_d`` (X_d = X", Xq_d = Xq") or ``_t`` (X_t = X')."""

    def with_values(component: SldComponent) -> SldComponent:
        if component.label != label:
            return component
        parameters = list(component.parameters)
        names = SLD_PARAMETERS[component.kind][0]
        for name, value in values.items():
            name = name.replace("_d", '"').replace("_t", "'")
            parameters[names.index(name)] = value
        return replace(component, parameters=tuple(parameters))

    return replace(diagram, components=tuple(map(with_values, diagram.components)))


def test_a_correct_diagram_has_no_warnings() -> None:
    assert sld_warnings(read_sld(MACHINES)) == ()


@pytest.mark.parametrize(
    ("label", "values", "expected"),
    [
        ("G2", {"X_t": 0.2}, "G2 : X, X', or X\" not correct, default values used !"),
        ("G2", {"X": 0.3}, "G2 : X, X', or X\" not correct, default values used !"),
        ("G2", {"Xq_t": 2.5}, "G2 : X, X', or X\" not correct, default values used !"),
        ("G2", {"Xq_d": 0.0}, "G2 : X, X', or X\" not correct, default values used !"),
        ("G2", {"T_t": 0.0}, "G2:  d-axis time constants not correct"),
        ("G2", {"T_d": 1.5}, "G2:  d-axis time constants not correct"),
        ("G2", {"Tq_t": 0.0}, "G2:  q-axis time constants not correct"),
        ("G2", {"Tq_d": 0.15}, "G2:  q-axis time constants not correct"),
        ("Ms1", {"Xd": 2.0}, "Ms1 : X, X', or X\" not correct, default values used !"),
        ("Ms1", {"Xq_t": 9.0}, "Ms1:  Xq' or Xq\" not correct"),
        ("Ms1", {"Tq_d": 0.0}, "Ms1:  Tq' or Tq\" not correct"),
        ("T1", {"R": 0.0}, "T1 : R0 or X0 > 0, while R1 or X1 = 0. Set R1 or X1 to > 0"),
        ("T1", {"Io1": 0.5}, "T1: Small magnetization current. Default used. See parameter Hint"),
    ],
)
def test_one_warning(label: str, values: dict[str, float], expected: str) -> None:
    assert sld_warnings(changed(read_sld(MACHINES), label, **values)) == (expected,)


def test_a_generator_gets_the_first_of_its_time_and_reactance_warnings() -> None:
    diagram = changed(read_sld(MACHINES), "G2", T_t=0.0, Xq_t=2.5, Tq_d=0.15)
    assert sld_warnings(diagram) == ("G2:  d-axis time constants not correct",)


def test_a_motor_gets_its_order_and_quadrature_warnings_together() -> None:
    diagram = changed(read_sld(MACHINES), "Ms1", Xd=2.0, Xq_t=9.0, Tq_d=0.0)
    assert sld_warnings(diagram) == (
        "Ms1 : X, X', or X\" not correct, default values used !",
        "Ms1:  Xq' or Xq\" not correct",
    )


def test_labels_are_joined_in_the_order_of_the_diagram() -> None:
    diagram = changed(changed(read_sld(MACHINES), "G2", X=0.3), "G1", X=0.3)
    assert sld_warnings(diagram) == (
        "G1,G2 : X, X', or X\" not correct, default values used !",
    )


def test_the_magnetizing_current_is_compared_with_the_nominal_current() -> None:
    diagram = changed(read_sld(MACHINES), "T1", VAn=10e6, Io1=1.5)
    # 0.4 % of 10 MVA at 15 kV is 1.54 A
    assert sld_warnings(diagram) == (
        "T1: Small magnetization current. Default used. See parameter Hint",
    )
    assert sld_warnings(changed(diagram, "T1", Io1=1.6)) == ()
    assert sld_warnings(changed(diagram, "T1", Io1=-0.1)) == ()  # taken as it is


def test_an_asynchronous_machine_without_its_locked_rotor_current() -> None:
    diagram = read_sld(SLD / "asm_motor_fault.sld")
    assert sld_warnings(diagram) == ()
    motor = next(c for c in diagram.components if c.kind == "Asynchronous Motor or Generator")
    assert sld_warnings(changed(diagram, motor.label, IsIn=30.0)) == (
        f"{motor.label} : cannot solve parameters of equiv.circuit. Default values used. "
        "Change eff, IsIn, or ...",
    )


def test_the_magnetizing_current_of_elpleks_load_flow() -> None:
    # the line that Elplek 0.9945 showed after a load flow
    assert sld_warnings(read_sld(SLD / "relay_coordination.sld")) == (
        "T1,T2,T3,T4,T5: Small magnetization current. Default used. See parameter Hint",
    )


def test_three_winding_transformers() -> None:
    assert sld_warnings(read_sld(SLD / "gai_2021_fig6.sld")) == (
        "3w Transformer T8: X23 >=    6.705",
        "3w Transformer T3: X23 >=    6.705",  # Elplek 0.9945 showed this line
    )


def test_the_command_line_shows_the_warnings(capsys) -> None:
    status = main(["info", str(SLD / "belyaeva_example6.sld")])
    err = capsys.readouterr().err
    assert status == 0
    assert err.splitlines() == [
        "warning: T1,T2,T3,T4 : R0 or X0 > 0, while R1 or X1 = 0. Set R1 or X1 to > 0"
    ]  # the line that Elplek 0.9945 showed after a line-to-earth fault
