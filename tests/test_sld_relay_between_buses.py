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
