"""The breakers that choose the group of settings of a relay, changed in the window."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek.gui.conditions import ConditionsDialog, breaker_names  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import parse_sld, read_sld  # noqa: E402
from elplek.sld_relay_groups import (  # noqa: E402
    GroupConditions,
    is_automatic,
    relay_conditions,
    sld_relay_parameter_groups,
    with_relay_conditions,
)
from elplek.sld_write import format_sld  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
FILES = ("relay_parameter_groups", "relay_parameter_groups_recloser",
         "relay_parameter_groups_distance")  # fmt: skip


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.show()
    yield window
    for document in window.open:
        document.changes.setClean()
    window.close()


def _conditional(diagram) -> list[int]:
    return [place for place, _ in enumerate(diagram.components)
            if any(c for g in relay_conditions(diagram, place).breakers for c in g)]  # fmt: skip


@pytest.mark.parametrize("name", FILES)
def test_the_same_conditions_give_the_lines_of_elplek(name: str) -> None:
    diagram = read_sld(CASES / f"{name}.sld")
    places = _conditional(diagram)
    assert places
    again = diagram
    for place in places:
        relay = diagram.components[place]
        again = with_relay_conditions(
            again, place, relay_conditions(diagram, place), is_automatic(relay)
        )
    own = {diagram.components[place].identifier for place in places}
    lines, taking = [], False
    for line in diagram.other_lines:  # Elplek also writes relays without conditions
        if line.startswith("]0"):
            taking = line[3:] in own
        if taking and line.startswith("]"):
            lines.append(line)
    assert [line for line in again.other_lines if line.startswith("]")] == lines
    assert again.components == diagram.components


@pytest.mark.parametrize("name", FILES)
def test_a_relay_gets_and_loses_conditions(name: str) -> None:
    diagram = read_sld(CASES / f"{name}.sld")
    place = _conditional(diagram)[0]
    breaker = next(i for i, c in enumerate(diagram.components) if c.kind == "Breaker")
    closed = diagram.components[breaker].status in ("wire", "breaker-2")
    conditions = GroupConditions()
    conditions.breakers[4][2] = breaker, closed, True
    conditions.either[4] = True
    changed = parse_sld(format_sld(with_relay_conditions(diagram, place, conditions, True)))
    assert relay_conditions(changed, place) == conditions
    grouped = sld_relay_parameter_groups(changed).components[place]
    name = {"Mho distance relay": "p58", "Polygonal distance relay": "p72"}.get(grouped.kind)
    if name is None:
        name = "p88" if grouped.kind in ("PGQ Overcurrent relay", "Electromechanical relay") \
            else "p169"  # fmt: skip
    assert grouped[name] == 5
    manual = with_relay_conditions(changed, place, GroupConditions(), False)
    assert not is_automatic(manual.components[place]) and place not in _conditional(manual)
    assert sld_relay_parameter_groups(manual).components[place] == manual.components[place]


def test_a_component_without_its_own_identifier_is_refused() -> None:
    diagram = read_sld(CASES / f"{FILES[0]}.sld")
    place = _conditional(diagram)[0]
    components = list(diagram.components)
    components[place] = replace(components[place], identifier="1", label="d1")
    diagram = replace(diagram, components=tuple(components))
    conditions = GroupConditions()
    conditions.breakers[0][0] = place, True, True
    with pytest.raises(ValueError, match="d1 has no identifier"):
        with_relay_conditions(diagram, place, conditions, True)


def test_the_names_of_breakers() -> None:
    diagram = read_sld(CASES / f"{FILES[0]}.sld")
    places = [i for i, c in enumerate(diagram.components) if c.kind == "Breaker"]
    components = list(diagram.components)
    for place, label in zip(places, ("Q1", "Q1")):
        components[place] = replace(components[place], label=label)
    diagram = replace(diagram, components=tuple(components))
    names = breaker_names(diagram, set())
    assert [names[place] for place in places[:2]] == ["Q1", "Q1 (2)"]


def test_the_window_changes_them(window, monkeypatch) -> None:
    assert window.open_file(CASES / f"{FILES[0]}.sld")
    diagram = window.diagram
    place = _conditional(diagram)[0]
    window.view.select([place])
    assert window.group_button.isVisible()
    dialog = ConditionsDialog(diagram, place, window)
    before = relay_conditions(diagram, place)
    assert dialog.conditions() == before
    chosen = before.group(diagram.components)
    assert dialog.result.text().endswith(f"group {chosen}")
    assert dialog.pages.tabText(chosen - 1).endswith("✓")
    row = dialog.rows[0][0]
    row.breaker.setCurrentIndex(1)
    row.breaker.activated.emit(1)
    assert row.active.isChecked()
    met = [row.now.text()]
    row.position.setCurrentIndex(1)
    met.append(row.now.text())
    assert sorted(met) == ["met now", "not met now"]
    row.position.setCurrentIndex(met.index("met now"))
    assert dialog.result.text().endswith("group 1")
    window._use_conditions(place, dialog)
    assert relay_conditions(window.diagram, place) == dialog.conditions()
    window.changes.undo()
    assert window.diagram == diagram
    dialog.automatic.setChecked(False)
    window._use_conditions(place, dialog)
    assert not is_automatic(window.diagram.components[place])
    monkeypatch.setattr(ConditionsDialog, "exec", lambda self: 0)
    now = window.diagram
    window.group_button.click()
    assert window.diagram == now
