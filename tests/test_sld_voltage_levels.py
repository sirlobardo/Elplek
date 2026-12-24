"""The nominal voltage levels of a diagram, and relay curves at a common one."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from elplek.sld import SLD_PARAMETERS, read_sld
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_relay_characteristics import (
    SldRelayCharacteristic,
    sld_relay_characteristics,
    sld_relay_fault_currents,
)
from elplek.sld_voltage_levels import sld_voltage_levels

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"


def _levels(diagram) -> dict[str, float | None]:
    return {
        component.label: level
        for component, level in zip(diagram.components, sld_voltage_levels(diagram))
    }


def _with(diagram, label: str, **values: float):
    components = list(diagram.components)
    place = next(i for i, c in enumerate(components) if c.label == label)
    names = SLD_PARAMETERS[components[place].kind][0]
    parameters = list(components[place].parameters)
    for name, value in values.items():
        parameters[names.index(name)] = value
    components[place] = replace(components[place], parameters=tuple(parameters))
    return replace(diagram, components=tuple(components))


def test_the_levels_are_those_of_the_windings() -> None:
    levels = _levels(read_sld(CASES / "relay_coordination.sld"))
    assert levels["CT6"] == levels["F1"] == levels["T1"] == 220_000
    assert levels["CT9"] == levels["CT118"] == levels["B8"] == levels["TL1"] == 65_000
    assert levels["CT10"] == levels["CT3"] == levels["Asm1"] == 5_500
    assert levels["CT11"] == levels["CT4"] == 5_200
    assert levels["CT5"] == 5_800


def test_a_winding_goes_before_a_source() -> None:
    diagram = read_sld(CASES / "relay_coordination.sld")
    assert _levels(_with(diagram, "F1", Vpp=230_000))["CT6"] == 220_000
    assert _levels(_with(diagram, "T1", V1=0))["CT6"] == 220_000  # that of the feeder
    assert _levels(read_sld(CASES / "drawn_new_components.sld"))["CT1"] == 10_000


def test_an_autotransformer_has_two_levels() -> None:
    diagram = read_sld(CASES / "iec_autotransformer_open_tertiary_y.sld")
    assert {level for level in sld_voltage_levels(diagram) if level} == {20_000, 6_000}


def test_all_references_have_levels() -> None:
    read = 0
    for path in CASES.glob("*.sld"):
        diagram = read_sld(path)
        levels = sld_voltage_levels(diagram)
        assert len(levels) == len(diagram.components)
        assert any(levels), path.name
        read += 1
    assert read > 60


def test_a_curve_is_referred_to_another_voltage() -> None:
    curve = SldRelayCharacteristic("CT", ("r",), ((100, 5.0), (1000, 0.5)), voltage=10_000)
    referred = curve.referred_to(50_000)
    assert referred.points == ((20, 5.0), (200, 0.5))
    assert referred.voltage == 50_000
    assert referred.time(60) == pytest.approx(curve.time(300))
    back = referred.referred_to(10_000)
    assert [i for i, _ in back.points] == pytest.approx([i for i, _ in curve.points])
    assert curve.referred_to(None) is curve and curve.referred_to(10_000) is curve
    unknown = replace(curve, voltage=None)
    assert unknown.referred_to(50_000) is unknown


def test_the_currents_at_both_sides_of_a_transformer_are_the_same_at_one_voltage() -> None:
    diagram = read_sld(CASES / "relay_coordination.sld")
    fault = solve_sld_dynamic_fault(diagram, "three_phase")
    curves = sld_relay_characteristics(diagram)
    currents = dict(zip([(c.relays, c.quantity) for c in curves], sld_relay_fault_currents(fault)))
    by_name = {(c.relays, c.quantity): c for c in curves}
    high, low = (("q3",), "P"), (("ud1",), "P")
    share = by_name[low].share_at(by_name[high].voltage)
    assert share == pytest.approx(5_500 / 65_000)
    for (before, _), (after, _) in list(zip(currents[high], currents[low]))[:5]:
        assert after * share == pytest.approx(before, rel=0.01)
