"""The window for an equation as the curve of a relay."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QDialogButtonBox  # noqa: E402

from elplek.gui import draw  # noqa: E402
from elplek.gui.equations import EquationDialog  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.relay_equations import ELPLEK_EQUATIONS  # noqa: E402
from elplek.sld import read_sld  # noqa: E402
from elplek.sld_own_equations import RELAY, module_equation, own_equations  # noqa: E402

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
CASE = CASES / "sld" / "relay_equations.sld"


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.show()
    window.open_file(CASE)
    yield window
    for document in window.open:
        document.changes.setClean()
    window.close()


@pytest.fixture
def dialog(application):
    diagram = read_sld(CASE)
    dialog = EquationDialog(diagram, _relay(diagram), CASES)
    yield dialog
    dialog.close()


def _relay(diagram) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.kind == RELAY)


def _write(dialog, text: str) -> None:
    dialog.text.setText(text)
    dialog.text.textEdited.emit(text)


def _can_use(dialog) -> bool:
    return dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()


def _names(dialog) -> list[str]:
    return [dialog.table.item(row, 0).text() for row in range(dialog.table.rowCount())]


def test_it_begins_with_the_equation_of_the_relay(dialog) -> None:
    own = module_equation(dialog._diagram, dialog._place, 0)
    assert dialog.name.text() == own.name and dialog.equation() == own
    assert _can_use(dialog) and dialog.times.text().startswith("t(2·Is) = ")


def test_a_fault_is_shown_without_relays_whose_times_have_no_value(window) -> None:
    """R5 divides by zero with the constant current of an IEC 60909 fault."""
    window.method_actions.actions()[1].trigger()
    window.run_fault("3ph")
    assert window.study.method == "iec" and window.result is not None
    assert window.table.item(0, 2).text().startswith("2.872 kA")
    assert "Without the overcurrent relays: R5: Elplek stops" in window.messages.toPlainText()
    assert window.result.traces == ()


def test_the_names_follow_the_text(dialog) -> None:
    dialog.known.setCurrentIndex(0)
    dialog._show_known()
    assert not _can_use(dialog)  # it has no name yet
    assert "10.03 s" in dialog.times.text()  # the standard inverse curve at twice Is
    dialog.name.setText("Own")
    dialog._check()
    assert _can_use(dialog)
    dialog.table.item(1, 2).setText("0,28")
    assert dialog.equation().values[1] == ("A", 0.28)
    _write(dialog, "TM*A/(M^P-1)+K+Extra")
    assert _names(dialog) == ["TM", "A", "M", "P", "K", "Extra"]
    assert dialog.equation().values[1] == ("A", 0.28)  # it stays
    _write(dialog, "TM*A/(M^P-")
    assert not _can_use(dialog) and dialog.problem.isVisibleTo(dialog)
    _write(dialog, "A/(M^P-1)")
    assert _names(dialog) == ["A", "M", "P"] and _can_use(dialog)
    box = dialog.table.cellWidget(0, 1)  # A is the current now, and M a number
    box.setCurrentIndex(box.findData("current"))
    dialog._role_chosen(0)
    assert dialog.equation().current == 0
    box.setCurrentIndex(0)
    dialog._role_chosen(0)
    assert not _can_use(dialog)  # none is the current


def test_the_equation_of_elplek_needs_another_name_to_change(dialog) -> None:
    dialog.known.setCurrentIndex(1)
    dialog._show_known()
    assert dialog.equation() is ELPLEK_EQUATIONS[0] and _can_use(dialog)
    _write(dialog, dialog.text.text() + "+1")
    assert not _can_use(dialog)
    dialog.open_file(CASES / "equations" / "Alpha.equ")
    assert dialog.name.text() == "Alpha, decimal comma" and _can_use(dialog)


def test_the_window_uses_it_and_shows_its_name(window) -> None:
    place = _relay(window.diagram)
    window.view.select([place])
    window._show_properties()
    assert window.equation_button.isVisibleTo(window)
    dialog = EquationDialog(window.diagram, place, CASES, window)
    dialog.known.setCurrentIndex(0)
    dialog._show_known()
    dialog.name.setText("Own")
    before = own_equations(window.diagram)
    window._use_equation(place, dialog)
    assert module_equation(window.diagram, place, 0).name == "Own"
    row = [line.name for line in window._cells.rows].index("Equation")
    assert window.properties.item(row, 1).text() == "Own"
    window.changes.undo()
    assert own_equations(window.diagram) == before


def test_a_copied_relay_brings_its_equations(window) -> None:
    place = _relay(window.diagram)
    copied = draw.copy(window.diagram, [place])
    empty = draw.paste(draw.new_diagram(), copied, 0, 0)
    again = draw.paste(window.diagram, copied, 16, 0)
    for module in range(3):
        wanted = module_equation(window.diagram, place, module)
        assert module_equation(empty, 0, module) == wanted
        assert module_equation(again, len(again.components) - 1, module) == wanted
    assert own_equations(again) == own_equations(window.diagram)
