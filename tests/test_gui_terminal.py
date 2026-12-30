"""The terminal of the window."""

from __future__ import annotations

import os
import sys
from dataclasses import replace
from pathlib import Path
from time import monotonic

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from elplek.cli import commands, main  # noqa: E402
from elplek.impedance_sum import impedance_sum  # noqa: E402
from elplek.gui import terminal as terminal_module  # noqa: E402
from elplek.gui.calculators_panel import CAPACITORS, K0, PER_UNIT, SUM  # noqa: E402
from elplek.gui.study import Study, quantity  # noqa: E402
from elplek.gui.terminal import needs_diagram, program, split  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402

DIAGRAM = (
    Path(__file__).parents[1] / "python-port/reference-cases/sld/relay_coordination.sld"
)


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.resize(1500, 900)
    window.show()
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)
    yield window
    window.changes.setClean()
    window.close()


def _wait(done, seconds: float = 30) -> bool:
    end = monotonic() + seconds
    while not done() and monotonic() < end:
        QTest.qWait(10)
    return done()


def _enter(window, line: str) -> str:
    """What a command wrote, without the line itself."""
    panel = window.terminal
    panel.output.clear()
    panel.line.setText(line)
    QTest.keyClick(panel.line, Qt.Key.Key_Return)
    assert _wait(lambda: not panel.is_running())
    first, _, rest = panel.output.toPlainText().partition("\n")
    assert first == f"> {line}"
    return rest


def test_the_words_of_a_line() -> None:
    assert split(r'info "C:\my files\a b.sld" --csv') == ["info", r"C:\my files\a b.sld", "--csv"]
    assert split(r"export C:\a.sld --atp b#1.atp") == ["export", r"C:\a.sld", "--atp", "b#1.atp"]


@pytest.mark.parametrize(
    ("line", "needs"),
    [
        ("fault --type le", True),
        ("fault other.sld --type le", False),
        ("fault --help", False),
        ("export --atp network.atp", True),
        ("write copy.sld", True),
        ("write a.sld copy.sld", False),
        ("complex div 1 2", False),
        ("check", False),
        ("nothing", False),
        ("", False),
    ],
)
def test_the_commands_that_take_the_open_diagram(line, needs) -> None:
    assert needs_diagram(line.split()) is needs


def test_the_commands_know_their_diagrams() -> None:
    assert commands()["load-flow"][1] and not commands()["per-unit"][1]


def test_a_command_writes_what_it_does_outside(window, capsys) -> None:
    assert window.open_file(DIAGRAM)
    assert main(["fault", str(DIAGRAM), "--type", "le", "--ct"]) == 0
    outside = capsys.readouterr()
    assert _enter(window, "fault --type le --ct") == outside.out + outside.err
    assert _enter(window, "pyplek info") == _enter(window, "info")


def test_a_diagram_that_was_opened_from_its_folder(window, monkeypatch) -> None:
    monkeypatch.chdir(DIAGRAM.parents[1])
    assert window.open_file(Path("sld", DIAGRAM.name))
    assert "No such file" not in _enter(window, "info")


def test_changes_that_are_not_saved_count(window) -> None:
    assert window.open_file(DIAGRAM)
    before = _enter(window, "info")
    contents = DIAGRAM.read_bytes()
    window.view.scene().items_by_index[0].setSelected(True)
    window.delete_action.trigger()
    assert _enter(window, "info") != before
    assert DIAGRAM.read_bytes() == contents


def test_without_a_diagram(window) -> None:
    assert "Open a diagram first" in _enter(window, "load-flow")
    assert "load-flow" in _enter(window, "help")
    assert _enter(window, "complex div 1 2").strip()
    assert "invalid choice" in _enter(window, "nothing")
    assert "quotation" in _enter(window, 'info "a')


def _notes(window) -> dict[str, str]:
    components = window.diagram.components
    return {components[i].label: n.text() for i, n in window.view.scene().notes.items()}


@pytest.mark.parametrize(
    ("line", "study"),
    [
        ("fault --type le --at B8", Study("dynamic", "le", "B8")),
        ("iec --type ll --ct", Study("iec", "ll")),
        ("relays --type lle --at B2 --iec", Study("iec", "lle", "B2")),
        ("fault --at CT8", Study("dynamic", "3ph", "CT8")),
    ],
)
def test_the_window_shows_the_fault_of_a_command(window, line, study) -> None:
    assert window.open_file(DIAGRAM)
    window.terminal_action.trigger()
    _enter(window, line)
    assert replace(window.study, three_times_negative=None) == study
    assert window.method_actions.checkedAction().data() == study.method
    assert window.place.currentData() == study.fault_at
    assert [a.data() for a in window.fault_actions if a.isChecked()] == [study.fault]
    assert window.terminal.isVisible() and window.terminal.line.hasFocus()
    shown = _notes(window)
    window.clear_results()
    window.run_fault(study.fault)  # the button gives the same
    assert _notes(window) == shown


@pytest.mark.parametrize("line", ["fault --type le --at B8 --csv", "iec --type ll --at B8 --csv"])
def test_the_text_and_the_diagram_have_the_same_current(window, line) -> None:
    assert window.open_file(DIAGRAM)
    lines = _enter(window, line).splitlines()
    first = dict(zip(lines[0].split(","), lines[1].split(",")))
    currents = [
        abs(complex(*(float(value) for name, value in first.items() if name.startswith(phase))))
        for phase in ("Ia", "Ib", "Ic")
    ]
    assert _notes(window)["B8"].removeprefix("I″ ") == quantity(max(currents), "A")


def test_the_window_shows_the_load_flow_of_a_command(window) -> None:
    assert window.open_file(DIAGRAM)
    _enter(window, "load-flow --tap-changers")
    assert window.study == Study("load-flow", tap_changers=True)
    assert window.flow_action.isChecked() and window.tap_changers.isChecked()
    _enter(window, "load-flow")
    assert not window.tap_changers.isChecked() and _notes(window)


def test_the_window_shows_no_other_calculation_than_the_text(window) -> None:
    assert window.open_file(DIAGRAM)
    assert "because of --times" in _enter(window, "fault --times 0,0.1")
    assert "because of --no-correction" in _enter(window, "iec --no-correction")
    for line in ("info", f'fault "{DIAGRAM}"', "fault --help", "fault --at nowhere"):
        assert "does not show" not in _enter(window, line)
    assert window.study is None and not _notes(window)


def test_a_change_during_a_command(window) -> None:
    assert window.open_file(DIAGRAM)
    window.terminal.run("fault")
    window.show_changed(replace(window.diagram, frequency=60.0), ())
    assert _wait(lambda: not window.terminal.is_running())
    assert "has changed since" in window.terminal.output.toPlainText()
    assert window.study is None


def test_a_place_of_the_terminal_stays_after_a_change(window) -> None:
    assert window.open_file(DIAGRAM)
    _enter(window, "fault --at CT8")
    window.show_changed(replace(window.diagram, frequency=60.0), ())
    assert window.place.currentData() == "CT8" and _notes(window)


def test_what_was_entered_comes_back(window) -> None:
    for line in ("help", "complex div 1 2"):
        _enter(window, line)
    line = window.terminal.line
    for key, text in ((Qt.Key.Key_Up, "complex div 1 2"), (Qt.Key.Key_Up, "help"),
                      (Qt.Key.Key_Up, "help"), (Qt.Key.Key_Down, "complex div 1 2"),
                      (Qt.Key.Key_Down, "")):  # fmt: skip
        QTest.keyClick(line, key)
        assert line.text() == text


def test_a_command_can_be_stopped(window, monkeypatch) -> None:
    forever = "import time; print(1, flush=True); time.sleep(60)"
    monkeypatch.setattr(terminal_module, "program", lambda: (sys.executable, ["-c", forever]))
    panel = window.terminal
    panel.run("bench")
    assert _wait(lambda: "1" in panel.output.toPlainText())
    assert panel.stop_button.isEnabled()
    panel.stop()
    assert _wait(lambda: not panel.is_running(), 5)
    assert panel.output.toPlainText().endswith("Stopped.\n") and not panel.stop_button.isEnabled()
    panel.run("bench")
    window.close()  # and what still runs ends with it
    assert not panel.is_running()


def test_a_program_that_is_not_there(window, monkeypatch) -> None:
    monkeypatch.setattr(terminal_module, "program", lambda: ("no-such-program", []))
    assert "could not start" in _enter(window, "check")


def test_an_installed_window_has_the_program_beside_it(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "pyplek-gui.exe"))
    assert program() == (str(tmp_path / "pyplek.exe"), [])


def test_the_key_shows_and_hides_it(window) -> None:
    assert window.open_file(DIAGRAM)
    QTest.keyClick(window.view, Qt.Key.Key_F12)
    assert window.terminal.isVisible() and window.terminal_action.isChecked()
    assert window.terminal.line.hasFocus()
    QTest.keyClicks(window.terminal.line, "wb")
    assert window.terminal.line.text() == "wb" and not window.view.tool
    window.run_fault("le")
    assert window.table.isVisible() and not window.terminal_action.isChecked()
    window.terminal_action.trigger()
    window.clear_results()
    assert window.terminal.isVisible()  # only the results go
    QTest.keyClick(window.terminal.line, Qt.Key.Key_F12)
    assert window.bottom_dock.isHidden() and not window.terminal_action.isChecked()


# -- set, and the calculators


def _open(window, name: str = "relay_coordination.sld"):
    assert window.open_file(DIAGRAM.with_name(name))
    window.terminal_action.trigger()
    return window


def _one(window, label: str):
    return next(c for c in window.diagram.components if c.label == label)


def test_set_changes_the_open_diagram_and_can_be_undone(window) -> None:
    before = _open(window, "lf_yd_earthed_fault.sld").diagram
    old = _one(window, "F1")["X1"]
    text = _enter(window, "set F1.X1=0.9 F1.R1=0,2 Ld1.in_use=0")
    assert text.splitlines() == [f"F1.X1 = 0.9 (it was {old:g})",
                                 f"F1.R1 = 0.2 (it was {before.find('F1')['R1']:g})",
                                 "Ld1.in_use = 0 (it was 1)"]  # fmt: skip
    assert (_one(window, "F1")["X1"], _one(window, "F1")["R1"]) == (0.9, 0.2)
    assert not _one(window, "Ld1").in_use
    chosen = {window.diagram.components[i].label for i in window.view.selected_places()}
    assert chosen == {"F1", "Ld1"}
    assert window.terminal.isVisible() and window.focusWidget() is window.terminal.line
    window.changes.undo()
    assert window.diagram == before


def test_a_fault_after_set_is_that_of_the_new_values(window) -> None:
    _open(window, "lf_yd_earthed_fault.sld")
    _enter(window, "fault --type le")
    before = window.study
    _enter(window, "set F1.X1=0.9")
    text = _enter(window, "fault --type le --times 0")
    assert window.study == before and "changed since" not in text
    assert "0.9" in window.properties.item(2, 1).text()


@pytest.mark.parametrize(("line", "message"), [
    ("set F1.X1=0.9 F9.X1=1", "F9.X1=1: 0 components are labelled 'F9'"),
    ("set F1.X1=abc", "F1.X1=abc: 'abc' is not a number"),
    ("set F1.X1 = 2", "write it as LABEL.PARAMETER=VALUE"),
    ("set F1.x1=2", "has no 'x1', but Vpp"),
])  # fmt: skip
def test_set_changes_all_or_nothing(window, line, message) -> None:
    before = _open(window, "lf_yd_earthed_fault.sld").diagram
    assert message in _enter(window, line)
    assert window.diagram is before and window.changes.isClean()


def test_set_without_values_or_diagram(window) -> None:
    assert "set TL2.in_use=0" in _enter(window, "set")
    assert "set TL2.in_use=0" in _enter(window, "set --help")
    assert _enter(window, "set F1.X1=1") == "Open a diagram first.\n"
    assert "  set " in _enter(window, "help")


def test_the_messages_of_set_in_portuguese() -> None:
    from elplek.gui import language

    language.use("pt")
    try:
        assert language.tr("F9.X=1: 0 components are labelled 'F9'").endswith("têm o rótulo 'F9'")
        assert "não tem 'x1', mas" in language.tr("F1.x1=2: F1 (Feeder) has no 'x1', but Vpp, R1")
        assert language.tr("F1.X1 = 2 (it was 1)") == "F1.X1 = 2 (era 1)"
    finally:
        language.use("en")


def test_the_calculators_without_a_diagram(window) -> None:
    panel = window.calculators
    _enter(window, "per-unit --base-kv 13.8 --base-mva 10 --first 8")
    assert not window.calculators_dock.isHidden() and panel.currentIndex() == PER_UNIT
    assert [f.text() for f in (*panel.bases, *panel.percents)] == ["13.8", "10", "8", "1"]
    _enter(window, "capacitor --reactive-power 300000 --frequency 60 --connection two_wyes")
    assert panel.currentIndex() == CAPACITORS
    assert panel.bank["reactive_power"].text() == "300000"
    assert panel.connection.currentData() == "two_wyes"
    assert panel.bank_frequency.currentData() == "60"
    _enter(window, "capacitor --frequency 55")  # refused
    assert panel.bank_frequency.currentData() == "60"


def test_the_calculators_of_the_diagram(window) -> None:
    _open(window)
    panel = window.calculators
    lines = [c.label for c in window.diagram.components if c.kind == "Transmission line/km"][:2]
    text = _enter(window, f"k0 {lines[0]} --csv")
    assert panel.currentIndex() == K0 and lines[0] in panel.k0_source.text()
    assert text.splitlines()[3].startswith("k0")
    _enter(window, f"impedance-sum {' '.join(lines)}")
    assert panel.currentIndex() == SUM and list(panel.chosen) == lines
    assert panel.sum == impedance_sum(window.diagram, lines)
    panel.clear()
    assert "because of --set" in _enter(window, f"k0 {lines[0]} --set {lines[0]}.R=1")
    assert "cannot show" in _enter(window, f"impedance-sum {' '.join(lines)} --transformers")
    assert not panel.chosen
