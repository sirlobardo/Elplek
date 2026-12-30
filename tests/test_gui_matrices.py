"""The tab with Ybus and Zbus."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek.gui import language  # noqa: E402
from elplek.gui.edit import change_parameter  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402

FIRST = Path(__file__).parents[1] / "docs" / "first-network.sld"


@pytest.fixture
def window():
    make_application([])
    window = MainWindow()
    window.show()
    window.open_file(FIRST)
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


def _cells(window) -> list[list[str]]:
    table = window.matrices.table
    size = range(table.rowCount())
    return [[table.item(row, column).text() for column in size] for row in size]


def _choose(box, key) -> None:
    box.setCurrentIndex(box.findData(key))
    box.activated.emit(box.currentIndex())


def test_the_matrices_are_shown_when_they_are_asked_for(window) -> None:
    panel = window.matrices
    assert panel.found is None
    window.matrices_action.trigger()
    assert panel.isVisible() and _cells(window)[1][1] == "0.16821+j1.6767"
    assert panel.table.horizontalHeaderItem(2).text() == "B3"
    assert panel.note.isHidden() and panel.base.isHidden()
    _choose(panel.matrix, "ybus")
    assert _cells(window)[1][2] == "-0.24+j0.32"
    _choose(panel.sequence, "zero")
    assert _cells(window)[0][1] == "0"


def test_per_unit(window) -> None:
    window.show_matrices()
    panel = window.matrices
    _choose(panel.units, True)
    assert not panel.base.isHidden() and _cells(window)[1][1] == "0.088329+j0.88046"
    panel.base.setText("0")
    panel.base.editingFinished.emit()
    assert "above 0" in panel.note.text() and panel.table.rowCount() == 0


def test_the_matrices_follow_a_change_beside_a_study(window) -> None:
    window.run_load_flow()
    window.show_matrices()
    before = _cells(window)
    place = next(i for i, c in enumerate(window.diagram.components) if c.kind == "Feeder")
    window._change("X1", lambda d: change_parameter(d, place, "X1", "9"))
    assert window.bottom.currentWidget() is window.matrices
    assert _cells(window) != before
    window.changes.undo()
    assert _cells(window) == before
    assert window.result is not None


def test_a_row_shows_its_bus(window) -> None:
    window.show_matrices()
    window.matrices.table.cellClicked.emit(1, 0)
    chosen = window.view.scene().selectedItems()
    assert [item.component.label for item in chosen] == ["B2"]


def test_copying_and_saving(window, monkeypatch, tmp_path) -> None:
    window.show_matrices()
    assert window.table_buttons.isVisible() and window.table_copy.isEnabled()
    lines = window.matrices.spreadsheet(";", ",").splitlines()
    assert lines[0] == ";B1 (re);B1 (im);B2 (re);B2 (im);B3 (re);B3 (im)"
    assert lines[2].split(";")[3].startswith("0,16821")
    file = tmp_path / "zbus.csv"
    monkeypatch.setattr(
        "elplek.gui.window.QFileDialog.getSaveFileName", lambda *_: (str(file), "")
    )
    window.table_save.click()
    assert file.read_text(encoding="utf-8-sig").count("\n") >= 4


def test_an_empty_diagram(window) -> None:
    window.new_diagram()
    window.show_matrices()
    assert window.matrices.note.text() == "The diagram is empty"


def test_messages_in_portuguese() -> None:
    language.use("pt")
    try:
        for text in ("The network has 300 buses. The command pyplek matrices writes matrices of "
                     "this size", "The source at B1 has no impedance and is not in this matrix",
                     "no transformer, generator or feeder gives B4 a base voltage"):
            assert language.is_known(text)
    finally:
        language.use("en")
