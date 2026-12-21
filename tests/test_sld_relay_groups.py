from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from elplek import read_sld, sld_relay_activations, solve_sld_dynamic_fault
from elplek.sld_relay_groups import sld_relay_parameter_groups

SLD = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases" / "sld"


@pytest.fixture(scope="module")
def diagram():
    return read_sld(SLD / "relay_parameter_groups.sld")


def _group(diagram, label: str) -> float:
    return sld_relay_parameter_groups(diagram).find(label).parameters[87]


def test_the_breakers_choose_the_group(diagram) -> None:
    grouped = sld_relay_parameter_groups(diagram)
    # BR1 is open and BR2 closed
    assert {c.label: c.parameters[87] for c in grouped.components if c.kind.startswith("PGQ")} == {
        "R1": 2.0,  # BR1 open
        "R2": 1.0,  # automatic without conditions
        "R3": 3.0,  # group 2 wants BR2 open as well; group 3 BR2 closed
        "R4": 1.0,  # manual
        "R5": 2.0,  # already in group 2
        "R6": 2.0,  # BR1 closed OR BR2 closed
    }
    # the settings of the group, but not when it is already the group in use
    assert grouped.find("R1").parameters[30] == 2.25
    assert grouped.find("R5").parameters[30] == 0.5
    assert grouped.find("R4") is diagram.find("R4")


def test_closing_the_breaker_changes_the_group(diagram) -> None:
    closed = replace(
        diagram,
        components=tuple(
            replace(c, status="wire") if c.label == "BR1" else c for c in diagram.components
        ),
    )
    assert _group(closed, "R1") == 1.0
    assert _group(closed, "R3") == 1.0
    assert _group(closed, "R6") == 2.0  # still BR2 closed
    without = replace(diagram, other_lines=())
    assert _group(without, "R1") == 1.0 and _group(without, "R6") == 1.0


def test_the_relays_use_the_group(diagram) -> None:
    fault = solve_sld_dynamic_fault(diagram, "three_phase")
    times = {
        a.relays[0]: round(a.time_s, 2)
        for a in sld_relay_activations(fault)
        if a.time_s is not None
    }
    assert times == {"R1": 2.25, "R2": 1.25, "R3": 3.25, "R4": 0.5, "R5": 0.5, "R6": 2.25}


def test_other_relays() -> None:
    """A user defined relay takes its curves from the group, a distance relay the fields of
    its group, its names becoming Elplek's flag."""
    case = read_sld(SLD / "relay_coordination.sld")
    user, mho = case.find("ud1"), case.find("zm11")
    parameters = list(user.parameters)
    parameters[169] = 1.0  # automatic
    parameters[168] = 2.0  # in group 2
    mho_parameters = list(mho.parameters)
    mho_parameters[57] = 2.0
    case = replace(
        case,
        components=tuple(
            replace(c, parameters=tuple(parameters)) if c is user
            else replace(c, parameters=tuple(mho_parameters), extra_parameter=2) if c is mho
            else c
            for c in case.components
        ),
    )  # fmt: skip
    grouped = sld_relay_parameter_groups(case)
    new_user, new_mho = grouped.find("ud1"), grouped.find("zm11")
    assert new_user.parameters[168] == 1.0
    assert new_user.parameters[18] == 365.0  # the group, not the relay's 151
    assert new_user.parameters[174:178] == (13.8786, 300.021, 13.8786, 277.508)
    assert new_mho.parameters[57] == 1.0
    assert new_mho.parameters[0] == pytest.approx(0.95)
    assert new_mho.parameters[27] == 1.015625


def test_agrees_with_elplek() -> None:
    import sys

    sys.path.insert(0, str(SLD.parent))
    import compare_sld_relay_groups as reference

    results = reference.compare()
    assert all(port == elplek for port, elplek in results.values()), results


@pytest.mark.parametrize("which", ["compare_distance", "compare_recloser", "compare_switched"])
def test_other_relays_agree_with_elplek(which: str) -> None:
    """The distance, recloser and user defined relays change their groups as in Elplek."""
    import sys

    sys.path.insert(0, str(SLD.parent))
    import compare_sld_relay_groups as reference

    results = getattr(reference, which)()
    assert len(results) == 4
    assert all(port == elplek for port, elplek in results.values()), results


def test_the_other_files_need_the_change() -> None:
    """Without the change of the groups the relays of the two files would act otherwise."""
    from elplek import sld_distance_relays, sld_relay_activations, solve_sld_dynamic_fault

    distance = read_sld(SLD / "relay_parameter_groups_distance.sld")
    manual = replace(distance, components=tuple(
        replace(c, extra_parameter=0) if "distance" in c.kind else c
        for c in distance.components
    ))  # fmt: skip
    zones = {
        r.relay: r.phase.zone
        for r in sld_distance_relays(solve_sld_dynamic_fault(manual, "three_phase"))
    }
    assert zones == {"Mho": None, "polygonal": 2}
    recloser = read_sld(SLD / "relay_parameter_groups_recloser.sld")
    fault = solve_sld_dynamic_fault(replace(recloser, other_lines=()), "three_phase")
    times = {
        a.relays[0]: round(a.time_s, 3)
        for a in sld_relay_activations(fault) if a.quantity == "P" and a.time_s
    }  # fmt: skip
    assert times == {"RC": 0.5, "UD": 0.011}
