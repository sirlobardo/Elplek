"""The relay coordination calculator in the window."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path
from time import monotonic

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from elplek.gui.coordination import (  # noqa: E402
    Coordination,
    drawn_line,
    lines,
    settings_of,
    transformers,
)
from elplek.gui.study import Study, run_study  # noqa: E402
from elplek.gui.terminal import study_of  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import read_sld  # noqa: E402
from elplek.sld_relay_coordination import solve_sld_relay_coordination  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
FILE, CURVES = CASES / "relay_coordination.sld", CASES / "relays_directional_pgq_em_ud.sld"


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.show()
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


def _place(diagram, label: str) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.label == label)


def _click(window, label: str) -> None:
    item = window.view.scene().items_by_index[_place(window.diagram, label)]
    at = window.view.mapFromScene(item.sceneBoundingRect().center())
    QTest.mouseClick(window.view.viewport(), Qt.MouseButton.LeftButton, pos=at)


def _run(diagram, *values, fault: str = "3ph", **options):
    return run_study(diagram, Study("coordination", fault,
                                    coordination=Coordination(*values, **options)))  # fmt: skip


def _choose(panel, **labels: str) -> None:
    for name, label in labels.items():
        box = getattr(panel, name)
        box.setCurrentIndex(box.findData(label))
        assert box.currentIndex() >= 0


def test_what_can_be_chosen() -> None:
    diagram = read_sld(FILE)
    assert lines(diagram)[drawn_line(diagram)] == "TL1"
    assert transformers(diagram)["CT9"] == ("d11",) and transformers(diagram)["CT8"] == ()
    assert settings_of(diagram, "CT9") == []
    assert settings_of(diagram, "CT118") == [(40, "q3 Q"), (20, "q3 G"), (15, "q3 P")]
    mutual = read_sld(CASES / "relay_coordination_mutual.sld")
    assert list(lines(mutual).values()) == ["M2, line 1", "M2, line 2", "M2, line 3"]


def test_the_result_is_that_of_the_solver_and_of_the_fault() -> None:
    diagram = read_sld(FILE)
    known = solve_sld_relay_coordination(diagram, "CT6", "CT9", 4700)
    result = _run(diagram, "CT6", "CT9", 4700)
    assert result.summary == (
        f"Fault at {100 * known.position:.1f} % of TL1, from B2",
        "d6 (CT6) has a current of 4.7 kA",
        "d11 (CT9) has a current of 15.91 kA",
    )
    assert result.messages == result.summary  # the full calculation agrees here
    notes = result.frames[0].notes
    assert notes[_place(diagram, "CT9")] == "15.91 kA"
    assert result.place == next(
        i for i, c in enumerate(diagram.components) if c.kind == "Short Circuit"
    )
    assert notes[result.place].startswith("86.3 %\n")


def test_the_short_circuit_does_not_need_to_be_there() -> None:
    diagram = read_sld(FILE)
    known = _run(diagram, "CT6", "CT9", 4700)
    line = drawn_line(diagram)
    none = replace(
        diagram, components=tuple(c for c in diagram.components if c.kind != "Short Circuit")
    )
    place = _place(none, "TL1")
    result = _run(none, "CT6", "CT9", 4700, line=(place, 0))
    assert result.summary == known.summary and result.place == place
    assert drawn_line(none) is None and line is not None
    with pytest.raises(ValueError, match="Choose the line"):
        _run(none, "CT6", "CT9", 4700)


def test_between_buses_is_as_in_elplek() -> None:
    diagram = read_sld(FILE)
    where = {"between": ("B2", "B8")}
    assert "several ways" in _run(diagram, "CT6", "CT9", 4600, **where).summary[0]
    result = _run(diagram, "CT6", "CT9", 4600, avoid=("B4", "B5"), **where)
    # Elplek: TL7, 0.392 and 15567.6 A
    assert result.summary[0] == "Fault at 39.2 % of TL7, from B3"
    assert result.summary[-1] == "d11 (CT9) has a current of 15.57 kA"
    assert result.place == _place(diagram, "TL7")


def test_without_a_place_the_reason_is_told() -> None:
    diagram = read_sld(FILE)
    far = _run(diagram, "CT9", "CT6", 1000)
    assert far.can_increase and "also at the far end" in far.summary[0]
    more = _run(diagram, "CT9", "CT6", 1000, more_impedance=True)
    assert "with an impedance of" in more.summary[0]
    assert set(more.frames[0].notes) == {_place(diagram, "CT9"), _place(diagram, "CT6")}
    assert "too large" in _run(diagram, "CT9", "CT6", 1e6).summary[0]
    assert "cannot be coordinated" in _run(diagram, "CT7", "CT9", 8000).summary[0]
    for values, text in ((("CT9", "CT9", 1), "two different"), (("CT9", "CT6", 0), "setting")):
        with pytest.raises(ValueError, match=text):
            _run(diagram, *values)


def test_other_values_of_the_full_calculation_are_told() -> None:
    result = _run(read_sld(CURVES), "CT37", "CT36", 1000)
    assert len(result.messages) == len(result.summary) + 1
    assert result.frames[0].notes[_place(read_sld(CURVES), "CT37")] in result.messages[-1]


def test_the_panel(window) -> None:
    window.open_file(CURVES)
    window.coordination_action.trigger()
    panel = window.coordination
    assert window.coordination_dock.isVisible()
    panel.calculate.click()
    assert "Choose both relays first." in panel.answer.text() and window.result is None
    # a relay in the diagram stands for its current transformer
    window.separate_action.trigger()
    pick = {box: button for button, box in panel._pickers.items()}
    pick[panel.downstream].click()
    assert window.statusBar().currentMessage() == "Click it in the diagram"
    _click(window, "UD")
    assert panel.downstream.currentData() == "CT37" and panel.picking is None
    assert window.statusBar().currentMessage() == "UD (CT37) was chosen"
    assert not window.view.selected_places()
    assert panel.setting.currentText() == "10"
    pick[panel.upstream].click()
    _click(window, "Ld18")
    assert panel.picking is panel.upstream  # not a relay
    _click(window, "PGQ")
    assert panel.upstream.currentData() == "CT36"
    pick[panel.line].click()
    window._escape()
    assert panel.picking is None and not window.statusBar().currentMessage()
    chosen = window.diagram
    panel.setting.setEditText("1000")
    panel.calculate.click()
    assert "<b>PGQ (CT36) has a current of 1.002 kA</b>" in panel.answer.text()
    assert window.diagram is chosen  # nothing was moved
    panel.curves.click()
    assert window.curves_dock.isVisible()
    window.clear_results()
    assert not panel.answer.text()


def test_each_diagram_keeps_its_choices(window) -> None:
    window.open_file(FILE)
    window.show_coordination()
    panel = window.coordination
    _choose(panel, downstream="CT6", upstream="CT9", line="between", start="B2", end="B8")
    panel._show_rows()
    panel.setting.setEditText("4600")
    for check in panel._avoided:
        check.setChecked(check.text() in ("B4", "B5"))
    panel.calculate.click()
    text = panel.answer.text()
    assert "39.2 % of TL7" in text
    window.open_file(CURVES)
    assert panel.downstream.currentIndex() < 0 and not panel.answer.text()
    window.tabs.setCurrentIndex(0)
    assert panel.answer.text() == text
    assert panel.study().coordination.avoid == ("B4", "B5")


def test_a_command_of_the_terminal_is_shown(window) -> None:
    options = ("--reference CT6 --measurement CT9 --setting 4600 "
               "--between B2 B8 --forbidden B4 B5")  # fmt: skip
    study, others = study_of(["coordination", "x.sld", *options.split()])
    assert study.coordination.between == ("B2", "B8") and not others
    old = ["coordination", "x.sld", *options.split(), "--old-state", "load-flow"]
    assert study_of(old)[1] == ["--old-state"]
    window.open_file(FILE)
    window.terminal.run(f"coordination {options}")
    end = monotonic() + 30
    while window.terminal.is_running() and monotonic() < end:
        QTest.qWait(20)
    assert window.coordination_dock.isVisible()
    assert "39.2 % of TL7" in window.coordination.answer.text()
