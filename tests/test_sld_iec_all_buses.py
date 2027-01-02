from __future__ import annotations

import sys
import warnings
from dataclasses import replace
from pathlib import Path

import pytest

from elplek.sld import SldError, read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault
from elplek.sld_iec_all_buses import PowerStationWarning, solve_sld_iec_all_buses

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_beispiel as beispiel  # noqa: E402
import compare_sld_iec60909_ex3 as ex3  # noqa: E402
from compare_sld_iec60909_fault import _changed  # noqa: E402

FAULTS = ("three_phase", "line_to_line_ab", "single_line_to_ground", "double_line_to_ground_ab")
LABELS = ("B1", "B2", "B3", "B4", "B4", "B6")

# Elplek 0.995, "Short Circuit all buses", IEC, busbars, all types: its report, by bus
# in the order of LABELS; Ia, Ib and Ic of each fault type in the order of FAULTS.
EX3 = {
    0j: (
        ((90159,) * 3, (28471,) * 3, (28471,) * 3, (25945,) * 3, (25945,) * 3, (54332,) * 3),
        ((78072, 78072, 0), (24656, 24656, 0), (24656, 24656, 0), (22469, 22469, 0),
         (22469, 22469, 0), (47053, 47053, 0)),
        ((91565, 0, 0), (10.743, 0, 0), (10.743, 0, 0), (22959, 0, 0), (22959, 0, 0),
         (54353, 0, 0)),
        ((90748, 91016, 0), (24656, 24657, 0), (24656, 24657, 0), (24390, 25034, 0),
         (24390, 25034, 0), (54684, 53997, 0)),
    ),
    1 + 2j: (
        ((5626.5,) * 3, (2598.3,) * 3, (2598.3,) * 3, (2576.8,) * 3, (2576.8,) * 3,
         (29555,) * 3),
        ((9217, 9217, 0), (4143.4, 4143.4, 0), (4143.4, 4143.4, 0), (4080, 4080, 0),
         (4080, 4080, 0), (33265, 33265, 0)),
        ((5631.6, 0, 0), (10.706, 0, 0), (10.706, 0, 0), (2547.7, 0, 0), (2547.7, 0, 0),
         (29541, 0, 0)),
        ((78691, 77476, 0), (24656, 24657, 0), (24656, 24657, 0), (22711, 22243, 0),
         (22711, 22243, 0), (50391, 45731, 0)),
    ),
}  # fmt: skip


def _shown(value: float) -> float:
    """Half a step of Elplek's five significant digits, and one more for its precision."""
    return 0.0 if value == 0 else 10 ** (len(str(int(value))) - 5)


@pytest.mark.parametrize("impedance", EX3)
@pytest.mark.parametrize("position", range(len(FAULTS)))
def test_ex3_reproduces_elplek(impedance: complex, position: int) -> None:
    """ex3 has its short circuit at the generator, by the auxiliary transformer: every
    place takes the power station's factors of a fault there."""
    diagram = ex3.diagram()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        result = solve_sld_iec_all_buses(
            diagram, FAULTS[position], fault_impedance=impedance
        )
    found = [
        (diagram.components[place].label, values)
        for place, values in result.currents.items()
        if diagram.components[place].kind == "bus"
    ]
    assert [label for label, _ in found] == list(LABELS)
    for (label, values), expected in zip(found, EX3[impedance][position], strict=True):
        for value, shown in zip(values, expected, strict=True):
            assert value == pytest.approx(shown, abs=_shown(shown)), label


BEISPIEL_LABELS = ("B1", "B2", "B3", "B4", "B5", "B9", "B8", "B6", "B13", "B10", "B11", "B12", "B7")
# The same with beispiel.sld and Za = 0: Ia, and Ib of the line-line-earth fault.
BEISPIEL = (
    (39895, 19905, 18428, 18349, 9298.1, 17917, 17999, 7787.5, 36931, 11852, 17254, 12388,
     7644.4),
    (34550, 17238, 15959, 15891, 8052.4, 15517, 15587, 6744.2, 31983, 10264, 14942, 10729,
     6620.3),
    (19774, 1102.1, 1091.9, 1092.3, 971.52, 1088.3, 1088.8, 915.21, 0, 0, 0, 0, 914.21),
    (35173, 17232, 15949, 15880, 8027.8, 15505, 15576, 6718.2, 31983, 10264, 14942, 10729,
     6593.7),
)
BEISPIEL_LLE_B = (
    35167, 17249, 15974, 15906, 8085, 15533, 15604, 6778.7, 31983, 10264, 14942, 10729, 6655.6
)  # fmt: skip


@pytest.mark.parametrize("position", range(len(FAULTS)))
def test_beispiel_reproduces_elplek(position: int) -> None:
    """beispiel's short circuit is not at its power station's generators, at B13: there
    the place takes the factors of a fault outside the station, 36931 A and not the
    36481 A of a single fault. The limits are those of `compare_sld_beispiel`: 2e-4 of the
    current and 0.05 A, for the port's IEC 60909 faults of this diagram."""
    diagram = beispiel.diagram()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PowerStationWarning)
        result = solve_sld_iec_all_buses(diagram, FAULTS[position])
    found = [
        (diagram.components[place].label, values)
        for place, values in result.currents.items()
        if diagram.components[place].kind == "bus"
    ]
    assert [label for label, _ in found] == list(BEISPIEL_LABELS)
    for index, (label, values) in enumerate(found):
        shown = BEISPIEL[position][index]
        assert values[0] == pytest.approx(shown, abs=_shown(shown) + 2e-4 * shown + 0.05), label
        if position == 3:
            shown = BEISPIEL_LLE_B[index]
            limit = _shown(shown) + 2e-4 * shown + 0.05
            assert values[1] == pytest.approx(shown, abs=limit), label


@pytest.mark.parametrize("fault_type", FAULTS)
def test_a_bus_without_a_station_is_a_single_fault(fault_type: str) -> None:
    diagram = read_sld(REFERENCE_CASES / "sld" / "gai_2021_fig6.sld")
    result = solve_sld_iec_all_buses(diagram, fault_type)
    (place, values), *others = result.currents.items()
    assert not others
    single = solve_sld_iec_fault(diagram, fault_type, fault_at=place)
    assert values == pytest.approx([abs(x) for x in single.solution.fault.phase_currents])


def test_a_bus_where_the_fault_alone_has_another_current_is_told() -> None:
    """The unit transformer of this station is far from the voltages around it."""
    diagram = read_sld(REFERENCE_CASES / "sld" / "earth_fault_base.sld")
    with pytest.warns(PowerStationWarning, match=r"alone at B3 has .* up to 36 %"):
        result = solve_sld_iec_all_buses(diagram)
    single = solve_sld_iec_fault(diagram, fault_at="B3").solution.fault.phase_currents
    assert result["B3"][0] / abs(single[0]) == pytest.approx(0.64, abs=0.005)
    with warnings.catch_warnings():
        warnings.simplefilter("error", PowerStationWarning)
        result = solve_sld_iec_all_buses(diagram, impedance_correction=False)
    single = solve_sld_iec_fault(
        diagram, fault_at="B3", impedance_correction=False
    ).solution.fault.phase_currents
    assert result["B3"][0] == pytest.approx(abs(single[0]))


def test_places_and_wrong_arguments() -> None:
    diagram = read_sld(REFERENCE_CASES / "sld" / "gai_2021_fig6.sld")
    assert list(solve_sld_iec_all_buses(diagram, places="voltmeters").currents) == [
        i for i, c in enumerate(diagram.components) if c.kind == "Short Circuit"
    ]  # a short circuit in use is always a place
    without = replace(
        diagram, components=tuple(c for c in diagram.components if c.kind != "Short Circuit")
    )
    with pytest.raises(SldError, match="no place"):
        solve_sld_iec_all_buses(without)
    with pytest.raises(ValueError, match="fault_type"):
        solve_sld_iec_all_buses(diagram, "line_to_line")
    with pytest.raises(ValueError, match="places"):
        solve_sld_iec_all_buses(diagram, places="lines")
    ideal = replace(diagram, components=tuple(
        _changed(c, R1=0, X1=0, R2=0, X2=0) if c.kind == "Feeder"
        else replace(c, left=c.left - 32, top=c.top - 32) if c.kind == "Short Circuit"
        else c
        for c in diagram.components
    ))  # fmt: skip  # the short circuit at the feeder
    with pytest.raises(SldError, match="feeder without impedance"):
        solve_sld_iec_all_buses(ideal)
