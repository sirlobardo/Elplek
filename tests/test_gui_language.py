"""The window in Portuguese, and the choice of the language."""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QObject, QPointF  # noqa: E402
from PySide6.QtGui import QAction  # noqa: E402
from PySide6.QtWidgets import QMessageBox, QWidget  # noqa: E402

import elplek  # noqa: E402
from elplek.gui import colors, language, notes, several, study  # noqa: E402
from elplek.gui import window as window_module  # noqa: E402
from elplek.gui.draw import PALETTE  # noqa: E402
from elplek.gui.language import _PLACE, chosen, is_known, tr  # noqa: E402
from elplek.gui.parameters import MEANINGS  # noqa: E402
from elplek.gui.portuguese import KINDS, TEXTS  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld_symbols import SLD_PARAMETERS  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def portuguese():
    language.use("pt")
    yield
    language.use("en")


@pytest.fixture
def window(application, portuguese):
    window = MainWindow()
    window.resize(1500, 900)
    window.show()
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


def _place(window, label: str) -> int:
    return next(i for i, c in enumerate(window.diagram.components) if c.label == label)


# -- the catalog


def test_english_texts_stay_as_they_are():
    assert tr("Load flow") == "Load flow"
    assert tr("generator G1 has no positive power P") == "generator G1 has no positive power P"


@pytest.mark.parametrize(
    ("text", "translation"),
    [
        ("Load flow", "Fluxo de carga"),
        ("Three-phase fault, dynamic", "Curto-circuito trifásico, dinâmico"),
        ("generator G1 has no positive power P", "o gerador G1 não tem potência P positiva"),
        ("line 3: 'x' is not a number", "linha 3: 'x' não é um número"),
        ("The group is a whole number from 1 to 6", "Aqui cabe um número inteiro de 1 a 6: grupo"),
        ("Set current of relay d1", "Corrente de ajuste de Relé d1"),
        ("a load", "carga"),
        ("3 components are labelled 'B1'", "componentes com o rótulo 'B1': 3"),
        ("Qualquer outra coisa", "Qualquer outra coisa"),
        ("", ""),
    ],
)
def test_texts_with_values(portuguese, text, translation):
    assert tr(text) == translation


def test_a_translation_has_the_values_of_its_text():
    for text, translation in (TEXTS | KINDS).items():
        places = _PLACE.findall(text)
        used = _PLACE.findall(translation)
        assert len(places) == len(used), text
        numbers = [int(number) if number else i for i, (number, _) in enumerate(used)]
        assert sorted(numbers) == list(range(len(places))), text
        assert translation.strip() and text.startswith(" ") == translation.startswith(" "), text


def test_the_constant_tables_are_translated():
    texts = [*PALETTE, *study.FAULT_NAMES.values(), several.VARIES, *window_module._GROUPS]
    texts += [*window_module._KEY_NAMES.values(), *window_module._GRAPH_FILES.values()]
    texts += [*notes.PHASES.values(), *notes.CURRENTS.values(), *notes.VOLTAGES.values()]
    texts += [name for names in several.SYMBOLS.values() for name in names.values()]
    texts += [name for color in colors.NAMES.values() for name in (color, color.capitalize())]
    texts += [meaning for kind in MEANINGS.values() for meaning, _ in kind.values() if meaning]
    assert [text for text in texts if not is_known(text)] == []


def test_the_texts_are_those_of_the_program():
    """A text that was changed in the program must be changed in the catalog too."""
    words = set()
    for file in Path(elplek.__file__).parent.rglob("*.py"):
        if file.name != "portuguese.py":
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    words.update(re.findall(r"\w+", node.value.lower()))
    for text in TEXTS | KINDS:
        rest = set(re.findall(r"\w+", _PLACE.sub(" ", text).lower()))
        assert rest <= words, text


# -- the window


ENGLISH = re.compile(
    r"\b(the|of|and|is|are|with|not|to|for|at|open|close|copy|select|fault|bus|load|line|current"
    r"|voltage|time|phase|relay|breaker|transformer|show|components?|delete|results?)\b", re.I,
)  # fmt: skip


def _shown(window) -> set[str]:
    texts = set()
    for part in window.findChildren(QAction):
        texts |= {part.text(), part.toolTip()}
    for part in window.findChildren(QWidget):
        texts.add(part.toolTip())
        for name in ("text", "currentText", "placeholderText", "toPlainText"):
            if hasattr(part, name):
                texts.add(getattr(part, name)())
    tables = window.properties, window.table, window.phasors.table
    for table in tables:
        for column in range(table.columnCount()):
            texts |= {table.horizontalHeaderItem(column).text()}
            texts |= {
                table.item(row, column).text()
                for row in range(table.rowCount()) if table.item(row, column)
            }  # fmt: skip
    return texts | {window.statusBar().currentMessage()}


@pytest.mark.parametrize(
    "name", ["relay_coordination.sld", "distance_open_breakers.sld", "lf_tap_changer.sld"]
)
def test_nothing_in_the_window_is_in_english(window, monkeypatch, name):
    missing = set()
    translate = language._portuguese

    def noted(text):
        found = translate(text)
        if found is None:
            missing.add(text)
        return found

    monkeypatch.setattr(language, "_portuguese", noted)
    window.open_file(CASES / name)
    window.curves_action.trigger()
    window.phasors_action.trigger()
    shown = _shown(window)
    kinds = {component.kind: i for i, component in enumerate(window.diagram.components)}
    for place in kinds.values():
        window.view.select([place])
        window.properties.setCurrentCell(0, 1)
        window.menu_for(place, QPointF())
        shown |= _shown(window) | {window._tip(place)}
    window.view.select(range(len(window.diagram.components)))
    window.menu_for(0, QPointF())
    window.run_load_flow()
    shown |= _shown(window)
    for method in window.method_actions.actions():
        method.trigger()
        for fault in study.FAULT_NAMES:
            window.run_fault(fault)
            shown |= _shown(window)
    for tool in window.tools.values():
        tool.click()
        shown.add(window.statusBar().currentMessage())
    window._show_keys()
    box = window.findChildren(QMessageBox)[-1]
    shown.add(re.sub("<[^>]*>", " ", box.text()))
    box.close()
    title = window.diagram.title
    own = {title, "English", "&English"}  # and the names of parameters, which are symbols
    own |= {name for names, _ in SLD_PARAMETERS.values() for name in names}
    left = {
        text for text in shown | missing
        if ENGLISH.search(re.sub("<[^>]*>", " ", text).replace(title, ""))
        and text not in own and name not in text and "fault --type" not in text
    }  # fmt: skip
    assert left == set()


def test_the_menus_have_a_letter_for_each_entry(window):
    for menu in window.menuBar().actions():
        letters = re.findall(r"&(\w)", " ".join(a.text() for a in menu.menu().actions()))
        assert len({letter.lower() for letter in letters}) == len(letters), menu.text()
    bar = re.findall(r"&(\w)", " ".join(a.text() for a in window.menuBar().actions()))
    assert len({letter.lower() for letter in bar}) == len(bar)


def test_changes_and_results(window):
    window.open_file(CASES / "relay_coordination.sld")
    assert window.place.currentText() == "Curto-circuito do diagrama"
    window.run_fault("3ph")
    assert window.statusBar().currentMessage().startswith("Curto-circuito trifásico, dinâmico")
    assert window.table.item(0, 0).text() == "Curto-circuito"
    window.table.selectRow(0)  # the fault, found by its translated name
    assert window.diagram.components[window.selected].kind == "Short Circuit"
    window.view.select([_place(window, "d1")])
    assert window.heading.text() == "Relé"
    window.name.setText("d99")
    window.name.editingFinished.emit()
    assert window.changes.undoText() == "rótulo de Relé d1"
    window.view.select([_place(window, "B1")])
    window._turn()
    assert window.place.currentText() == "Curto-circuito do diagrama"
    window.view.select([_place(window, "Ld1")])
    row = next(r for r, line in enumerate(window._cells.rows) if line.name == "VA")
    window.properties.item(row, 1).setText("x")
    assert window.problem.text() == "'x' não é um número."


def test_a_component_that_the_terminal_named_stays_the_place(window):
    window.open_file(CASES / "relay_coordination.sld")
    window._choose_place(0, "T1")
    assert window.place.currentText() == "Em T1"
    window.view.select([_place(window, "Ld1")])
    window.name.setText("Ld9")
    window.name.editingFinished.emit()
    assert window.place.currentText() == "Em T1"


def test_find_knows_both_names(window):
    window.open_file(CASES / "relay_coordination.sld")
    window._begin_find()
    for text in ("equivalente do sistema", "feeder"):
        window.find_bar.field.setText(text)
        assert window.diagram.components[window.selected].kind == "Feeder"


def test_an_error_leads_to_its_component(window):
    window.open_file(CASES / "relay_coordination.sld")
    window._show_error("transformer T1: the voltage V1 must be above 0", study.Study("load-flow"))
    assert "a tensão V1 precisa ser maior que 0" in window.messages.toPlainText()
    assert f"href=\"{_place(window, 'T1')}\"" in window.messages.toHtml()


def test_the_graph_as_a_page(window):
    window.open_file(CASES / "relay_coordination.sld")
    window.curves_action.trigger()
    window.curves.all_button.click()
    page = window.curves.chart.page("Curvas")
    assert '<html lang="pt-BR">' in page and "Corrente primária (A)" in page
    assert "Passe o cursor" in page
    assert "@" not in page.partition("<script")[0].replace("@media", "")


# -- the choice


def test_the_language_of_the_system_unless_one_is_chosen():
    assert chosen(None, ["pt-BR", "en-US"]) == chosen("system", ["pt"]) == "pt"
    assert chosen(None, ["en-US", "pt-BR"]) == chosen("other", []) == "en"
    assert chosen("en", ["pt-BR"]) == "en" and chosen("pt", ["de"]) == "pt"


def test_the_choice_is_kept_for_the_next_start(application):
    class Application(QObject):
        translators = 0

        def installTranslator(self, _) -> None:  # noqa: N802
            self.translators += 1

    window = MainWindow()
    try:
        actions = {action.data(): action for action in window.language_actions.actions()}
        assert actions["system"].isChecked()
        actions["pt"].trigger()
        (box,) = window.findChildren(QMessageBox)
        assert "started again" in box.text()
        box.close()
        assert window.select_action.text() == "&Select"  # not before
        program = Application()
        window_module._take_language(program)
        assert language.current() == "pt" and program.translators == 1
        after = MainWindow()
        assert after.select_action.text() == "&Selecionar"
        assert after.language_actions.checkedAction().data() == "pt"
        after.close()
    finally:
        language.use("en")
        window.close()
