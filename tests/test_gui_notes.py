"""The quantities, phases and voltages that the diagram shows, and what the pointer shows."""

from __future__ import annotations

import os
from math import sqrt
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPoint  # noqa: E402
from PySide6.QtGui import QHelpEvent  # noqa: E402
from PySide6.QtWidgets import QToolTip  # noqa: E402

from elplek.gui import window as gui  # noqa: E402
from elplek.gui.edit import change_parameter  # noqa: E402
from elplek.gui.notes import CURRENTS, PHASES, VOLTAGES, Shown, notes, power, tip  # noqa: E402
from elplek.gui.study import Study, quantity, run_study  # noqa: E402
from elplek.sld import read_sld  # noqa: E402

FILES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
FAULT = "earth_fault_base.sld"
FLOW = "lf_load_scaling.sld"


def _study(name: str, study: Study):
    diagram = read_sld(FILES / name)
    return diagram, run_study(diagram, study)


def _place(diagram, label: str) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.label == label)


def _values(result, place: int, unit: str, step: int = 0):
    return next(p for p in result.phasors.at(place, step) if p.unit == unit)


@pytest.mark.parametrize("study", [Study("dynamic", "le"), Study("iec", "ll")])
@pytest.mark.parametrize("name", [FAULT, "relay_coordination.sld", "relays_last_cases.sld"])
def test_the_first_choice_is_what_the_study_shows(name, study) -> None:
    if not (FILES / name).exists():
        pytest.skip("no such diagram")
    diagram, result = _study(name, study)
    last = len(result.frames) - 1
    texts, pieces = notes(diagram, result, last, Shown(), study.method)
    frame = result.frames[last]
    assert pieces == frame.pieces
    prefix = {place: text.removeprefix("I″ ") for place, text in frame.notes.items()}
    assert {place: text.removeprefix("I″ ") for place, text in texts.items()} == prefix


def test_the_load_flow_shows_what_it_did() -> None:
    diagram, result = _study(FLOW, Study("load-flow"))
    texts, _ = notes(diagram, result, 0, Shown(voltage="between"), "load-flow")
    assert texts == result.frames[0].notes


def test_a_phase_and_a_sequence_are_shown() -> None:
    diagram, result = _study(FAULT, Study("dynamic", "le"))
    place = next(i for i, c in enumerate(diagram.components)
                 if c.kind == "Current Transformer" and result.frames[0].notes.get(i))  # fmt: skip
    values = _values(result, place, "A")
    for phase, value in zip("abc120", (*values.phases, *values.sequences())):
        texts, _ = notes(diagram, result, 0, Shown(phase), "dynamic")
        assert texts[place] == f"I{phase} {quantity(abs(value), 'A')}"
        fault = _fault(result, phase)
        assert texts[result.place] == f"I{phase} {quantity(abs(fault), 'A')}"
    assert place not in notes(diagram, result, 0, Shown(current=""), "dynamic")[0]


def _fault(result, phase: str) -> complex:
    values = next(p for p in result.phasors.at(None, 0) if p.unit == "A")
    return dict(zip("abc120", (*values.phases, *values.sequences())))[phase]


def test_voltages_of_buses_in_a_fault() -> None:
    diagram, result = _study(FAULT, Study("dynamic", "le"))
    place = next(i for i, c in enumerate(diagram.components)
                 if c.kind == "bus" and i != result.place and result.phasors.at(i))  # fmt: skip
    diagram = change_parameter(diagram, place, "Vn", "20000")
    values = _values(result, place, "V")
    (a, b, c), between = values.phases, values.between_phases()

    def text(phase: str, voltage: str) -> str:
        return notes(diagram, result, 0, Shown(phase, voltage=voltage), "dynamic")[0][place]

    assert place not in notes(diagram, result, 0, Shown(), "dynamic")[0]
    assert text("worst", "earth") == quantity(min(abs(a), abs(b), abs(c)), "V")
    assert text("worst", "between") == quantity(min(map(abs, between)), "V")
    assert text("a", "earth") == f"Ua {quantity(abs(a), 'V')}"
    assert text("b", "between") == f"Ubc {quantity(abs(b - c), 'V')}"
    assert text("0", "between") == f"U0 {quantity(abs(a + b + c) / 3, 'V')}"
    assert text("c", "pu") == f"Uca {abs(c - a) / 20000:.3f} pu"
    positive = abs(values.sequences()[0])
    assert text("1", "pu") == f"U1 {sqrt(3) * positive / 20000:.3f} pu"


def test_the_table_of_a_fault_has_the_voltages_of_buses() -> None:
    diagram, result = _study(FAULT, Study("dynamic", "le"))
    frame = result.frames[0]
    assert {"Ua", "Ub", "Uc"} <= set(frame.columns)


def test_a_voltage_outside_the_limits_is_red() -> None:
    diagram, result = _study(FLOW, Study("load-flow"))
    place = next(i for i, c in enumerate(diagram.components)
                 if c.kind == "bus" and result.phasors.at(i))  # fmt: skip
    actual = abs(_values(result, place, "V").between_phases()[0])
    for nominal, red in ((actual, False), (actual / 2, True)):
        changed = change_parameter(diagram, place, "Vn", str(nominal))
        texts, pieces = notes(changed, result, 0, Shown(voltage="pu"), "load-flow")
        assert texts[place] == f"{actual / nominal:.3f} pu"
        assert (place in pieces) is red


def test_powers_of_current_transformers() -> None:
    diagram, result = _study(FLOW, Study("load-flow"))
    texts, _ = notes(diagram, result, 0, Shown(current="power"), "load-flow")
    # CTM is before the load Ld1, and all the power of the load goes through it
    place, load = _place(diagram, "CTM"), _place(diagram, "Ld1")
    assert texts[place] == texts[load] == "5.4 MW\n2.615 Mvar"
    found = power(_values(result, place, "A"), _values(result, place, "V"))
    texts, _ = notes(diagram, result, 0, Shown(current="factor"), "load-flow")
    assert texts[place] == f"pf {found.real / abs(found):.3g}" == "pf 0.9"
    assert _place(diagram, "ST1") not in texts  # a sum has no power


def test_iec_has_currents_instead_of_powers() -> None:
    diagram, result = _study(FAULT, Study("iec", "3ph"))
    current = notes(diagram, result, 0, Shown(), "iec")
    assert notes(diagram, result, 0, Shown(current="power"), "iec") == current


@pytest.mark.parametrize("path", sorted(FILES.glob("*.sld"))[::6], ids=lambda path: path.stem)
def test_every_choice_and_tip_works(path) -> None:
    try:
        diagram = read_sld(path)
    except ValueError:
        pytest.skip("not read")
    for study in (Study("dynamic", "le"), Study("iec", "le"), Study("load-flow")):
        try:
            result = run_study(diagram, study)
        except (ArithmeticError, LookupError, ValueError, RuntimeError):
            continue
        for phase in PHASES:
            for voltage in VOLTAGES:
                notes(diagram, result, 0, Shown(phase, voltage=voltage), study.method)
        for current in CURRENTS:
            notes(diagram, result, 0, Shown(current=current), study.method)
        for place in range(len(diagram.components)):
            tip(diagram, place, result)
    for place in range(len(diagram.components)):
        tip(diagram, place, None)


@pytest.fixture
def window():
    gui.make_application([])
    window = gui.MainWindow()
    window.resize(1200, 800)
    window.show()
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


def _texts(window) -> dict[int, str]:
    return {place: note.text() for place, note in window.view.scene().notes.items()}


def test_the_window_shows_another_phase_and_voltage(window) -> None:
    window.open_file(FILES / FAULT)
    window.run_fault("le")
    before = _texts(window)
    window._next_shown(window.shown_phase, "Phase")
    assert "Phase: phase a" == window.statusBar().currentMessage()
    assert any(text.startswith("Ia ") for text in _texts(window).values())
    window.time.setCurrentIndex(5)
    assert any(text.startswith("Ia ") for text in _texts(window).values())
    window._next_shown(window.shown_voltage, "Buses")
    assert any("Uab " in text for text in _texts(window).values())
    window.time.setCurrentIndex(0)
    window.shown_phase.setCurrentIndex(0)
    window.shown_voltage.setCurrentIndex(0)
    window._change_shown()
    assert _texts(window) == before


def test_the_load_flow_keeps_its_own_voltage(window) -> None:
    window.open_file(FILES / FLOW)
    window.run_load_flow()
    assert window.shown_voltage.currentData() == "between"
    assert "20 kV" in _texts(window).values()
    window.run_fault("3ph")
    if window.result is not None:
        assert window.shown_voltage.currentData() == ""


def test_the_pointer_shows_parameters_and_results(window) -> None:
    window.open_file(FILES / FLOW)
    place = _place(window.diagram, "Ld1")
    assert "VA" in window._tip(place) and "Load flow" not in window._tip(place)
    window.run_load_flow()
    text = window._tip(place)
    assert "Load Ld1" in text and "Load flow" in text and "173.2 A" in text
    item = window.view.scene().items_by_index[place]
    at = window.view.mapFromScene(item.boundingRect().center())
    event = QHelpEvent(QEvent.Type.ToolTip, at, window.view.viewport().mapToGlobal(at))
    window.view.viewportEvent(event)
    assert QToolTip.text() == text
    window.view.viewportEvent(QHelpEvent(QEvent.Type.ToolTip, QPoint(2, 2), QPoint(2, 2)))
