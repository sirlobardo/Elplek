from __future__ import annotations

import sys
from pathlib import Path

import pytest

from elplek.sld import SldError
from elplek.sld_relay_between_buses import (
    _find_link,
    _Path,
    sld_relay_coordination_between_buses_fault_impedance,
    solve_sld_relay_coordination_between_buses,
)
from elplek.sld_relay_coordination import solve_sld_relay_coordination

REFERENCE_CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(REFERENCE_CASES))

import compare_sld_beispiel as beispiel  # noqa: E402

FORBIDDEN = ("B4", "B5")


@pytest.fixture(scope="module")
def diagram():
    return beispiel.diagram()


def test_the_path_between_the_buses(diagram) -> None:
    lines, message = _find_link(diagram, "B2", "B8", ())
    assert (lines, message) == ([], "Error. Probably parallel paths between buses")
    lines, message = _find_link(diagram, "B2", "B8", FORBIDDEN)
    assert [line.label for line in lines] == ["TL1", "TL7"] and message == ""
    assert not any(line.reversed for line in lines)
    # the first search leaves out the lines on other buses: TL7 alone
    assert [line.label for line in _find_link(diagram, "B3", "B8", ())[0]] == ["TL7"]
    assert [line.label for line in _find_link(diagram, "B8", "B3", ())[0]] == ["TL7"]
    assert _find_link(diagram, "B8", "B3", ())[0][0].reversed
    with pytest.raises(ValueError):
        _find_link(diagram, "B2", "TL1", ())


def test_the_fault_goes_along_the_path(diagram) -> None:
    path = _Path(diagram, ("CT9", "CT6"), "three_phase", 0j, None)
    lines, _ = _find_link(diagram, "B2", "B8", FORBIDDEN)
    ends = [abs(path.at_end(line, end).reference[0]) for line in lines
            for end in (line.up, line.down)]  # fmt: skip
    assert ends[1] == pytest.approx(ends[2])  # B3, from either line
    assert ends == sorted(ends, reverse=True)
    for setting, line in ((16000.0, 0), (15500.0, 1)):
        result = solve_sld_relay_coordination_between_buses(
            diagram, "CT9", "CT6", setting, "B2", "B8", forbidden=FORBIDDEN
        )
        assert result.line == line and result.converged and result.message == ""
        assert ends[2 * line] > setting > ends[2 * line + 1]
        assert result.reference_current == pytest.approx(setting, abs=1.0)


def test_end_of_zone_and_multi_z(diagram) -> None:
    result = solve_sld_relay_coordination_between_buses(
        diagram, "CT9", "CT6", 8000.0, "B2", "B8", forbidden=FORBIDDEN
    )
    assert result.message == "End of zone not found (Ikz > Isz)"
    search = sld_relay_coordination_between_buses_fault_impedance(
        diagram, "CT9", "CT6", 8000.0, "B2", "B8", forbidden=FORBIDDEN
    )
    assert search.position is None
    assert search.reference_current == pytest.approx(8000.0, abs=1.0)
    # all the lines: TL1 0.59 km and TL7 4 km
    tl1, tl7 = diagram.find("TL1"), diagram.find("TL7")
    total = complex(
        tl1["R"] * tl1["len"] + tl7["R"] * tl7["len"], tl1["X"] * tl1["len"] + tl7["X"] * tl7["len"]
    )
    assert search.fault_impedance == pytest.approx(search.multiplier * total, rel=1e-6)
    with pytest.raises(SldError):
        sld_relay_coordination_between_buses_fault_impedance(
            diagram, "CT9", "CT6", 16000.0, "B2", "B8", forbidden=FORBIDDEN
        )


def test_messages(diagram) -> None:
    large = solve_sld_relay_coordination_between_buses(
        diagram, "CT9", "CT6", 20000.0, "B2", "B8", forbidden=FORBIDDEN
    )
    assert large.message == "current setting too large"
    between = solve_sld_relay_coordination_between_buses(
        diagram, "CT9", "CT7", 15500.0, "B2", "B8", forbidden=FORBIDDEN
    )
    assert between.warning == "Warning: Current transformer between buses"
    assert between.line == 1
    strange = solve_sld_relay_coordination_between_buses(
        diagram, "CT7", "CT9", 1000.0, "B2", "B8", forbidden=FORBIDDEN
    )
    assert strange.message == "Warning: Current increases in CT9 and decreases in CT7"


def test_old_initial_state(diagram) -> None:
    with pytest.raises(ValueError):
        solve_sld_relay_coordination_between_buses(
            diagram, "CT9", "CT6", 16000.0, "B2", "B8", old_initial_state="nominal"
        )
    nominal = _Path(diagram, ("CT9", "CT6"), "three_phase", 0j, None)
    flow = _Path(diagram, ("CT9", "CT6"), "three_phase", 0j, None, "load_flow")
    assert abs(flow.before[0][0] - nominal.before[0][0]) > 1.0
    result = solve_sld_relay_coordination(
        _on_tl1(diagram), "CT7", "CT8", 2500.0, old_initial_state="load_flow"
    )
    assert result.converged and result.reference_current == pytest.approx(2500.0, abs=1.0)


def _on_tl1(diagram):
    import dataclasses

    components = list(diagram.components)
    place = next(i for i, c in enumerate(components) if c.kind == "Short Circuit")
    short = components[place]
    x, y = short.points[0]
    components[place] = dataclasses.replace(
        short, left=short.left + 384 - x, top=short.top + 192 - y
    )
    return dataclasses.replace(diagram, components=tuple(components))


# Elplek 0.995 on beispiel.sld (2026-12-16). Elplek puts the setting on the transformer
# of zone C-D (here the reference) and shows the current at that of zone A-B (here the
# measurement): (reference, measurement, setting, upstream, downstream, forbidden, fault,
# current, old initial state, line, position, measured current, warning)
ELPLEK = [
    ("CT6", "CT9", 4800, "B2", "B8", FORBIDDEN, "three_phase", "positive", None,
     0, 0.575, 16244.6, ""),
    ("CT6", "CT9", 4600, "B2", "B8", FORBIDDEN, "three_phase", "positive", None,
     1, 0.392, 15567.6, ""),
    ("CT9", "CT7", 15500, "B2", "B8", FORBIDDEN, "three_phase", "positive", None,
     1, 0.550, 11235.7, "Warning: Current transformer between buses"),
    ("CT7", "CT9", 11000, "B3", "B8", (), "three_phase", "positive", None,
     0, 0.636, 15466.5, ""),
    ("CT7", "CT9", 11000, "B3", "B8", (), "three_phase", "positive", "load_flow",
     0, 0.649, 15460.9, ""),
    ("CT7", "CT9", 6000, "B3", "B8", (), "line_to_line_ab", "positive", "load_flow",
     0, 0.310, 7829.7, ""),
    ("CT7", "CT9", 700, "B3", "B8", (), "single_line_to_ground", "zero", "load_flow",
     0, 0.314, 991.732, ""),
    ("CT7", "CT9", 700, "B3", "B8", (), "single_line_to_ground", "zero", None,
     0, 0.288, 986.037, ""),
]  # fmt: skip


@pytest.mark.parametrize("case", ELPLEK, ids=range(len(ELPLEK)))
def test_agrees_with_elplek(diagram, case) -> None:
    reference, measurement, setting, up, down, forbidden, fault, current, old = case[:9]
    line, position, measured, warning = case[9:]
    result = solve_sld_relay_coordination_between_buses(
        diagram, reference, measurement, setting, up, down, fault,
        current=current, forbidden=forbidden, old_initial_state=old,
    )  # fmt: skip
    assert result.converged and result.line == line and result.warning == warning
    # the line to earth fault near B3 without the old state: 0.2867 against 0.288
    assert result.position == pytest.approx(position, abs=1.5e-3)
    assert result.measured_current == pytest.approx(measured, rel=1e-4)


def test_messages_agree_with_elplek(diagram) -> None:
    end = solve_sld_relay_coordination_between_buses(
        diagram, "CT6", "CT9", 4000, "B2", "B8", forbidden=FORBIDDEN
    )
    assert end.message == "End of zone not found (Ikz > Isz)"
    search = sld_relay_coordination_between_buses_fault_impedance(
        diagram, "CT6", "CT9", 4000, "B2", "B8", forbidden=FORBIDDEN
    )
    assert search.text == "Z = 0.07 + j 0.29"
    assert search.measured_current == pytest.approx(13536.7, rel=1e-5)
    for setting in (8000, 16000):
        large = solve_sld_relay_coordination_between_buses(
            diagram, "CT6", "CT9", setting, "B2", "B8", forbidden=FORBIDDEN
        )
        assert large.message == "current setting too large"
    increases = solve_sld_relay_coordination_between_buses(
        diagram, "CT7", "CT9", 1000, "B2", "B8", forbidden=FORBIDDEN
    )
    assert increases.message == "Warning: Current increases in CT9 and decreases in CT7"
    assert increases.measured_current == pytest.approx(15773.4, rel=1e-5)
    parallel = solve_sld_relay_coordination_between_buses(
        diagram, "CT6", "CT9", 4800, "B2", "B8"
    )
    assert parallel.message == "Error. Probably parallel paths between buses"
