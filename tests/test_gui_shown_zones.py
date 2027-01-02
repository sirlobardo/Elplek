"""The load zones and out-of-step zones of distance relays, changed as parameters."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek.gui.edit import change_parameter  # noqa: E402
from elplek.gui.report import as_text, parameter_report  # noqa: E402
from elplek.gui.settings import table, value  # noqa: E402
from elplek.sld import parse_sld, read_sld  # noqa: E402
from elplek.sld_distance_relays import sld_distance_characteristics  # noqa: E402
from elplek.sld_relay_groups import GroupConditions, with_relay_conditions  # noqa: E402
from elplek.sld_write import format_sld  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
VALUES = {
    "Forward load zone": {"Name": "load east", "Largest load": "50", "Angle +": "30",
                          "Angle -": "-30"},
    "Reverse load zone": {"Name": "back", "Largest load": "25", "Angle +": "150",
                          "Angle -": "210"},
    "Out-of-step zone 1": {"Name": "swing", "X top": "20", "X bottom": "-10", "R right": "8",
                           "R left": "-8"},
}  # fmt: skip


def _keys(diagram, place: int) -> dict[tuple[str, str], str]:
    found, title = {}, ""
    for row in table(diagram, place).rows:
        if not row.keys:
            title = row.name
        else:
            found[title, row.name] = row.keys[0]
    return found


@pytest.fixture(params=["Mho distance relay", "Polygonal distance relay"])
def relay(request):
    diagram = read_sld(CASES / "relay_parameter_groups_distance.sld")
    place = next(i for i, c in enumerate(diagram.components) if c.kind == request.param)
    # or the breakers would choose another group than the one that is changed
    diagram = with_relay_conditions(diagram, place, GroupConditions(), False)
    return diagram, place


def _with_zones(diagram, place: int):
    keys = _keys(diagram, place)
    diagram = change_parameter(diagram, place, keys["", "φ line"], "75")
    for title, values in VALUES.items():
        for name, text in values.items():
            diagram = change_parameter(diagram, place, keys[title, name], text)
    return diagram, keys


def test_they_are_in_the_graph(relay) -> None:
    diagram, place = relay
    changed, _ = _with_zones(diagram, place)
    changed = parse_sld(format_sld(changed))
    found = next(c for c in sld_distance_characteristics(changed) if c.place == place)
    forward, reverse = found.load_zones
    assert (forward.name, forward.angles) == ("load east", (-30, 30))
    assert (reverse.name, reverse.angles) == ("back", (150, 210))
    assert reverse.radius == pytest.approx(2 * forward.radius)
    (swing,) = found.out_of_step_zones
    assert swing.name == "swing" and max(c.imag for c in swing.corners) > 0


def test_they_are_kept_with_their_group(relay) -> None:
    diagram, place = relay
    changed, keys = _with_zones(diagram, place)
    group = keys["", "Settings group"]
    now = value(changed, place, group)
    other = change_parameter(changed, place, group, "5" if now != "5" else "6")
    back = change_parameter(other, place, group, now)
    for title, values in VALUES.items():
        for name, text in values.items():
            assert value(back, place, keys[title, name]) == text


def test_a_name_can_be_taken_away(relay) -> None:
    diagram, place = relay
    changed, keys = _with_zones(diagram, place)
    key = keys["Forward load zone", "Name"]
    with pytest.raises(ValueError, match="character"):
        change_parameter(changed, place, key, "a;b")
    changed = parse_sld(format_sld(change_parameter(changed, place, key, "")))
    assert value(changed, place, key) == ""


def test_the_report_tells_which_zone(relay) -> None:
    diagram, place = relay
    changed, _ = _with_zones(diagram, place)
    lines = [line.split() for line in as_text(parameter_report(changed)).splitlines()]
    title = lines.index(["Forward", "load", "zone"])
    assert lines[title + 1][-2:] == ["load", "east"]
    assert ["Out-of-step", "zone", "2"] not in lines
