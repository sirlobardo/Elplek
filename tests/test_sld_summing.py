from __future__ import annotations

import sys
from cmath import exp, rect
from dataclasses import replace
from math import pi, radians, sqrt
from pathlib import Path

import numpy as np
import pytest

from elplek.sld import SldComponent, SldDiagram, SldError, parse_sld
from elplek.sld_distance_relays import sld_distance_relays
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_summing import current_transformer_settings, summed_currents

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_summing_transformer as reference  # noqa: E402
from compare_sld_iec60909_fault import _changed, _drawn, _wire  # noqa: E402
from compare_sld_summing_transformer import (  # noqa: E402
    ADDED,
    DELTAS,
    PRIMARY,
    SECONDARY,
    SUMMING,
    drawing,
)

EARTH = "single_line_to_ground"


def added(diagram: SldDiagram) -> dict[str, complex]:
    """The factors by label."""
    place = next(i for i, c in enumerate(diagram.components) if c.label == SUMMING)
    return {
        diagram.components[other].label: factor
        for other, factor in summed_currents(diagram, place)
    }


def with_component(diagram: SldDiagram, label: str, **changes: object) -> SldDiagram:
    components = tuple(
        replace(c, **changes) if c.label == label else c for c in diagram.components
    )
    return replace(diagram, components=components)


def test_currents_and_times_reproduce_elplek() -> None:
    for name, (error, limit) in reference.compare().items():
        assert error <= limit, name


def test_coefficients() -> None:
    factors = added(drawing(PRIMARY, DELTAS))
    assert list(factors) == [SUMMING, *ADDED]
    assert factors[SUMMING] == pytest.approx(rect(1.5, radians(20)))
    # the settings of the others do not count for primary currents
    assert factors["CT36"] == pytest.approx(rect(0.7, radians(-40)))
    assert factors["CT38"] == pytest.approx(rect(2, radians(110)))


def test_secondary_currents() -> None:
    factors = added(drawing(SECONDARY, DELTAS))
    assert factors[SUMMING] == pytest.approx(rect(1.5, radians(20)))
    # a delta turns by 30 degrees and gives sqrt(3) times the current
    assert factors["CT36"] == pytest.approx(rect(0.7 * 40 / 80 * sqrt(3), radians(-40 + 30)))
    assert factors["CT38"] == pytest.approx(rect(2 * 40 / 300 * sqrt(3), radians(110 - 30)))
    star = added(drawing(SECONDARY, {"CT36": {"p4": 80}}))
    assert star["CT36"] == pytest.approx(rect(0.7 * 40 / 80, radians(-40)))
    # any summing mode but zero
    assert added(drawing({**SECONDARY, "p24": 2}, DELTAS)) == factors


def test_the_order_is_that_of_the_components() -> None:
    assert added(drawing(PRIMARY, {}, added=ADDED[::-1])) == added(drawing(PRIMARY, {}))


def test_one_that_is_missing_leaves_its_coefficients_to_the_next() -> None:
    first = rect(0.7, radians(-40))
    diagram = drawing(PRIMARY, {})
    assert added(drawing(PRIMARY, {}, added=("CT38",)))["CT38"] == pytest.approx(first)
    for changes in ({"in_use": False}, {"identifier": "another"}):
        factors = added(with_component(diagram, "CT36", **changes))
        assert list(factors) == [SUMMING, "CT38"]
        assert factors["CT38"] == pytest.approx(first)


def test_only_plain_current_transformers_are_added() -> None:
    diagram = with_component(drawing(PRIMARY, {}), "CT36", kind="Sum Current Transformer")
    assert list(added(diagram)) == [SUMMING, "CT38"]


def test_nothing_is_added_without_identifiers() -> None:
    diagram = drawing(PRIMARY, {}, added=())
    assert list(added(diagram)) == [SUMMING]
    # an old file may have no such description, and other components no identifier
    for descriptions in ((), ("",) * 12):
        short = with_component(diagram, SUMMING, descriptions=descriptions)
        short = with_component(short, "CT36", identifier="")
        assert list(added(short)) == [SUMMING]


def test_the_list_has_ten_rows() -> None:
    diagram = drawing(PRIMARY, {})
    plain = diagram.find("CT36")
    more = tuple(
        replace(plain, label=f"C{i}", identifier=f"identifier no. {i}") for i in range(11)
    )
    diagram = replace(diagram, components=(*diagram.components, *more))
    names = "".join(f"identifier no. {i}$" for i in range(11))
    descriptions = ("", "", "", "", "", names)
    factors = added(with_component(diagram, SUMMING, descriptions=descriptions))
    assert list(factors) == [SUMMING, *(f"C{i}" for i in range(10))]
    # the same identifier twice, as after copying by hand
    diagram = replace(diagram, components=(*diagram.components, more[0]))
    with pytest.raises(SldError, match="too many"):
        added(with_component(diagram, SUMMING, descriptions=descriptions))


def test_identifiers_from_a_file() -> None:
    def text(symbol: str, left: int, label: str, parameters: str, identifier: str) -> str:
        count = len(parameters.split())
        return (
            f";\n{symbol}_img_m\n{left} 320 32 20 1\n{count}\n{parameters}\n{label}\n0 0\n"
            f";{identifier}\n1 1 0 0\n2\n"
        )

    numbers = " ".join(["1 0 3 90", *["0"] * 53])
    diagram = parse_sld(
        "?\nversion 0.9932\n"
        + text("CurrTrafo_r", 320, "A;;;;;;;;;;;;", "0 " * 33, "2026 1 1 1 1 1 1 1")
        + text("CTspec_r", 384, f"{SUMMING};1;2;3;4;5;2026 1 1 1 1 1 1 1$;;;;;;", numbers, "x")
        + "!\ntest\n#\n 50.0\n"
    )
    assert added(diagram) == {SUMMING: 1, "A": pytest.approx(3j)}


def test_elplek_reads_one_identifier_per_15_characters() -> None:
    diagram = drawing(PRIMARY, {})
    for label, identifier in (("CT36", "short 1"), ("CT38", "short 2")):
        diagram = with_component(diagram, label, identifier=identifier)
    # 16 characters: only the first one is looked at
    listed = ("", "", "", "", "", "short 1$short 2$")
    assert list(added(with_component(diagram, SUMMING, descriptions=listed))) == [
        SUMMING,
        "CT36",
    ]
    # 30 characters, and the search stops at an empty one
    for names, found in (("short 1$short 2$" + " " * 14, ["CT36", "CT38"]),
                         ("short 1$$short 2$" + " " * 13, ["CT36"])):  # fmt: skip
        listed = ("", "", "", "", "", names)
        diagram = with_component(diagram, SUMMING, descriptions=listed)
        assert list(added(diagram)) == [SUMMING, *found]


def test_settings_without_sense_are_replaced() -> None:
    plain = _drawn("CurrTrafo_r", "CT", (0, 0), {"p2": -5, "p3": 3, "p4": 0, "p5": -1})
    summing = _drawn(
        "CTspec_r", "SCT", (0, 0), {"p2": 7, "p4": 7, "p26": 0, "p27": -1, "p28": -2, "p29": 3}
    )
    for transformer in (plain, summing):
        assert current_transformer_settings(transformer) == (1, 0, 1, 0)
    valid = _changed(summing, p26=5, p27=2, p28=40, p29=1)
    assert current_transformer_settings(valid) == (5, 2, 40, 1)
    with pytest.raises(SldError, match="p28 is not a number"):
        current_transformer_settings(_with_text(summing, 28))


def _with_text(component: SldComponent, number: int) -> SldComponent:
    parameters = list(component.parameters)
    parameters[number - 1] = "text"
    return replace(component, parameters=tuple(parameters))


def test_the_sum_at_every_instant() -> None:
    plain = solve_sld_dynamic_fault(drawing({"p1": 1}, {}, added=()), EARTH)
    result = solve_sld_dynamic_fault(drawing(PRIMARY, {}), EARTH)
    own, first, second = (np.array(plain.currents(x)) for x in (SUMMING, *ADDED))
    expected = (
        rect(1.5, radians(20)) * own
        + rect(0.7, radians(-40)) * first
        + rect(2, radians(110)) * second
    )
    assert len(expected) > 10
    np.testing.assert_allclose(np.array(result.currents(SUMMING)), expected, rtol=1e-9)


def test_a_delta_turns_every_sequence_alike() -> None:
    """Not a - b, which would have no zero sequence."""
    parameters = {"p1": 0, "p3": 1, "p24": 1, "p28": 1}
    diagram = drawing(parameters, {"CT36": {"p3": 1, "p4": 1}}, added=("CT36",))
    result = solve_sld_iec_fault(diagram, EARTH)
    turned = [exp(1j * pi / 6) * current for current in result["CT36"][0]]
    assert result[SUMMING][0] == pytest.approx(turned)
    assert abs(sum(result[SUMMING][0])) > 100


def test_distance_relays_get_the_sum() -> None:
    impedances = []
    for parameters in (PRIMARY, {**PRIMARY, "p1": 3, "p3": 1.4, "p5": 4}):
        diagram = drawing(parameters, {})
        x, y = diagram.find(SUMMING).points[2]
        bus = _wire((x + 32, y - 32), (x + 32, y))
        relay = _drawn("measZ_l", "Mho", (x + 32, y), {})
        diagram = replace(diagram, components=(*diagram.components, bus, relay))
        (entry,) = sld_distance_relays(solve_sld_iec_fault(diagram, EARTH))
        assert entry.current_transformer == SUMMING
        impedances.append(entry.ground.impedances[0])
    assert impedances[0] == pytest.approx(2 * impedances[1])
