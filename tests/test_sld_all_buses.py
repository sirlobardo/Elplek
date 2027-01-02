from __future__ import annotations

import sys
import warnings
from cmath import phase, rect
from math import degrees, floor, log10, radians
from pathlib import Path

import pytest

from elplek.sld import read_sld
from elplek.sld_all_buses import (
    FAULTS,
    solve_sld_sequence_impedances_all_buses,
    solve_sld_superposition_all_buses,
)
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_load_flow import solve_sld_load_flow
from elplek.sld_sequence_impedances import solve_sld_sequence_impedances

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_beispiel as beispiel  # noqa: E402
import compare_sld_iec60909_ex3 as ex3  # noqa: E402

LABELS = ("B1", "B2", "B3", "B4", "B5", "B9", "B8", "B6", "B13", "B10", "B11", "B12", "B7")

# Elplek 0.995, "Short Circuit all buses" of beispiel.sld, busbars, Za = 0:
# its report, by bus in the order of LABELS. Superpos: Ia in A and degrees for
# each fault type in the order of FAULTS, and Ib of the line-line-earth fault.
SUPERPOSITION = (
    ((39821, -84.3), (18847, -86.4), (17371, -85.5), (17299, -85.5), (8567.9, -81.0),
     (16865, -85.2), (16944, -85.3), (7169.9, -79.6), (34216, -114.9), (10289, -117.1),
     (15681, -115.1), (11080, -116.7), (7034, -79.5)),
    ((34486, -54.3), (16319, -56.3), (15041, -55.5), (14979, -55.5), (7419.3, -51.0),
     (14603, -55.2), (14671, -55.2), (6208.9, -49.6), (29631, -84.9), (8891.5, -86.7),
     (13558, -84.8), (9582.8, -86.5), (6091.1, -49.5)),
    ((19745, -84.3), (983.51, -88.2), (973.84, -88.2), (974.51, -88.1), (866.36, -87.3),
     (970.51, -88.1), (970.86, -88.1), (815.85, -86.5), (0, 0), (0, 0), (0, 0), (0, 0),
     (814.83, -86.6)),
    ((35105, -65.1), (16313, -57.2), (15031, -56.4), (14969, -56.4), (7396.4, -52.8),
     (14592, -56.2), (14660, -56.2), (6184.9, -51.6), (29631, -84.9), (8891.6, -86.7),
     (13558, -84.8), (9582.8, -86.5), (6066.5, -51.5)),
)
SUPERPOSITION_LLE_B = (
    (35104, 136.5), (16330, 124.5), (15055, 125.5), (14994, 125.5), (7449.1, 130.7),
    (14619, 125.8), (14687, 125.8), (6240.3, 132.4), (29631, 95.1), (8891.5, 93.3),
    (13558, 95.2), (9582.8, 93.5), (6123.3, 132.5),
)
# Superpos with "old init.state" after the load flow ("Load Flow calculation" button).
FLOW_SUPERPOSITION = (
    ((39865, -84.3), (18951, -85.7), (17471, -84.8), (17397, -84.8), (8663, -79.8),
     (16963, -84.5), (17045, -84.6), (7326.6, -77.6), (35730, -110.0), (10348, -116.4),
     (15775, -114.4), (11146, -116.0), (7180.3, -77.6)),
    ((34524, -54.3), (16409, -55.7), (15128, -54.8), (15064, -54.8), (7501.6, -49.8),
     (14688, -54.5), (14759, -54.5), (6344.5, -47.6), (30943, -80.0), (8943, -86.0),
     (13639, -84.1), (9640.1, -85.8), (6217.8, -47.6)),
    ((19767, -84.3), (988.94, -87.5), (979.49, -87.5), (980.04, -87.5), (876, -86.1),
     (976.13, -87.4), (976.66, -87.4), (833.72, -84.5), (0, 0), (0, 0), (0, 0), (0, 0),
     (831.83, -84.7)),
    ((35144, -65.1), (16403, -56.6), (15118, -55.8), (15054, -55.7), (7478.5, -51.5),
     (14676, -55.5), (14748, -55.5), (6320, -49.6), (30943, -80.0), (8943, -86.0),
     (13639, -84.1), (9640.1, -85.8), (6192.7, -49.6)),
)
FLOW_SUPERPOSITION_LLE_B = (
    (35143, 136.5), (16420, 125.2), (15142, 126.1), (15078, 126.2), (7531.8, 132.0),
    (14703, 126.5), (14774, 126.5), (6376.6, 134.4), (30943, 100.0), (8943, 94.0),
    (13639, 95.9), (9640.1, 94.2), (6250.7, 134.4),
)
# Z012: |Z1| and its angle, Z2 the same, |Z0| and its angle.
IMPEDANCES = (
    (3.186, 84.3, 12.9, 84.3), (1.974, 86.4, 109.5, 88.3), (2.141, 85.5, 110.3, 88.2),
    (2.15, 85.5, 110.2, 88.2), (4.339, 81.3, 120.1, 88.0), (2.205, 85.2, 110.5, 88.2),
    (2.194, 85.2, 110.5, 88.2), (5.182, 80.3, 126.3, 87.8), (0.1413, 87.1, 8.485e5, 8.1),
    (0.2847, 82.9, 1e6, 0.0), (0.1842, 84.3, 1e6, 0.0), (0.2858, 83.6, 1e6, 0.0),
    (5.281, 80.1, 126.3, 87.8),
)  # fmt: skip


def _digits(value: float, digits: int = 5) -> float:
    """Half a unit of the last of Elplek's digits: five, or four for impedances."""
    if value == 0:
        return 0.0
    return 0.5 * 10 ** (floor(log10(value)) - digits + 1)


def _found(diagram, values) -> list[tuple[str, tuple[complex, complex, complex]]]:
    found = [
        (diagram.components[place].label, value)
        for place, value in values.items()
        if diagram.components[place].kind == "bus"
    ]
    assert [label for label, _ in found] == list(LABELS)
    return found


def _close(value: complex, size: float, angle: float, limit: float) -> None:
    """Within ``limit`` A or ohm of the shown value, and its angle within 0.05 degrees."""
    assert abs(value) == pytest.approx(size, abs=limit)
    if size:
        turned = degrees(phase(value / rect(1, radians(angle))))
        assert abs(turned) <= 0.05 + degrees(limit / size)


@pytest.mark.parametrize("from_flow", [False, True], ids=["nominal", "load_flow"])
@pytest.mark.parametrize("position", range(len(FAULTS)))
def test_beispiel_superposition_reproduces_elplek(position: int, from_flow: bool) -> None:
    """The limits are those of `compare_sld_beispiel`: 2e-4 of the current and 0.05 A."""
    diagram = beispiel.diagram()
    flow = solve_sld_load_flow(diagram, calculation="load_flow") if from_flow else None
    result = solve_sld_superposition_all_buses(diagram, FAULTS[position], load_flow=flow)
    expected = FLOW_SUPERPOSITION if from_flow else SUPERPOSITION
    expected_b = FLOW_SUPERPOSITION_LLE_B if from_flow else SUPERPOSITION_LLE_B
    for index, (label, values) in enumerate(_found(diagram, result.values)):
        size, angle = expected[position][index]
        _close(values[0], size, angle, _digits(size) + 2e-4 * size + 0.05)
        if position == 3:
            size, angle = expected_b[index]
            _close(values[1], size, angle, _digits(size) + 2e-4 * size + 0.05)


def test_beispiel_sequence_impedances_reproduce_elplek() -> None:
    """Elplek's Z2 is its Z1 here: the asynchronous machines keep their subtransient
    impedance in the negative sequence, and nothing else differs."""
    diagram = beispiel.diagram()
    result = solve_sld_sequence_impedances_all_buses(diagram)
    for index, (label, (z1, z2, z0)) in enumerate(_found(diagram, result.values)):
        size, angle, zero, zero_angle = IMPEDANCES[index]
        for value in (z1, z2):
            _close(value, size, angle, _digits(size, 4) + 2e-4 * size)
        _close(z0, zero, zero_angle, _digits(zero, 4) + 2e-4 * zero)


def test_superposition_is_the_first_instant_of_a_dynamic_fault() -> None:
    diagram = ex3.diagram()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        result = solve_sld_superposition_all_buses(diagram, places="voltmeters")
        dynamic = solve_sld_dynamic_fault(diagram, times=[0.0])
    (values,) = result.values.values()  # the short circuit; ex3 has no voltmeter
    assert values == pytest.approx(dynamic.fault_currents[0], rel=1e-5)


def test_the_button_z012_turns_the_motors() -> None:
    """At ex3's generator the button and the menu agree but for Z2, which the button has
    with the asynchronous machines at their slip 2 - s."""
    diagram = ex3.diagram()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        button = solve_sld_sequence_impedances(diagram)
        result = solve_sld_sequence_impedances_all_buses(diagram, places="voltmeters")
    (z1, z2, z0) = next(iter(result.values.values()))
    assert (z1, z0) == pytest.approx((button.positive, button.zero), abs=5e-4)
    assert abs(z2 - button.negative) > 1e-4


def test_wrong_arguments() -> None:
    diagram = read_sld(REFERENCE_CASES / "sld" / "gai_2021_fig6.sld")
    with pytest.raises(ValueError, match="fault_type"):
        solve_sld_superposition_all_buses(diagram, "line_to_line")
    with pytest.raises(ValueError, match="places"):
        solve_sld_sequence_impedances_all_buses(diagram, places="lines")
    with pytest.raises(ValueError, match="scenario"):
        solve_sld_superposition_all_buses(diagram, load_flow=object(), scenario="A")
