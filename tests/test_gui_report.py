"""The reports, and the window that shows, prints and saves them."""

import os
import re
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from elplek.cli import main
from elplek.gui import language
from elplek.gui.edit import change_breaker, change_marked
from elplek.gui.report import as_html, as_text, marked, parameter_report, results_report
from elplek.gui.sheet import numbers
from elplek.gui.study import ALL_BUSES, Study, _measured_impedance, _ohm, run_study
from elplek.sld import SldDiagram, read_sld

SLD = Path(__file__).parents[1] / "python-port/reference-cases/sld"
NOW = datetime(2026, 1, 2, 3, 4)


@pytest.fixture(autouse=True)
def english():
    language.use("en")
    yield
    language.use("en")


def _place(diagram: SldDiagram, label: str) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.label == label)


def _report(name: str, study: Study, **options):
    diagram = read_sld(SLD / name)
    return results_report(diagram, run_study(diagram, study), study, now=NOW, **options)


def _tables(report) -> dict:
    return {table.title: table for table in report.tables}


def test_a_fault_with_its_relays_in_the_order_of_their_times() -> None:
    report = _report("relays_directional_pgq_em_ud.sld", Study("dynamic", "le"),
                     comments="first line\nsecond line", file="x.sld")  # fmt: skip
    facts = dict(report.facts)
    assert facts["Date"] == "2026-01-02 03:04" and facts["File"] == "x.sld"
    assert facts["Time"] == "0 s" and facts["Open breakers"] == "None"
    tables = _tables(report)
    relays = tables["Activation times of the relays"]
    assert [row[0] for row in relays.rows] == ["PGQ", "EM", "UD"]
    assert tables["Current of the fault"].rows[0][0] == "Fault"
    assert len(tables["Feeder"].rows) == 1  # its current is not in the table of the window
    # the three sequence currents of a line-to-earth fault are equal
    fault = tables["Symmetrical components of the currents"].rows[0]
    assert fault[1] == fault[2] == fault[3]
    text = as_text(report)
    assert "Comments:" in text and "\n" + " " * 20 + "second line\n" in text


def test_a_three_phase_fault_needs_no_symmetrical_components() -> None:
    report = _report("relays_directional_pgq_em_ud.sld", Study("iec", "3ph"))
    assert not any("Symmetrical" in title for title in _tables(report))


def test_a_load_flow_by_kind_with_taps_and_voltages_per_unit() -> None:
    report = _report("lf_tap_changer.sld", Study("load-flow", tap_changers=True))
    tables = _tables(report)
    assert tables["Transformator"].columns[-1] == "Tap"
    buses = tables["Voltages of the buses"]  # of 20 kV, with the nominal voltage of a new bus
    assert buses.columns == ("Component", "U", "Limits")
    assert buses.rows[0][2] == "Vn is still 1000 V"
    assert "Time" not in dict(report.facts)
    assert len(tables["Load"].rows) == 2


@pytest.mark.parametrize(("nominal", "text", "limits"), [
    (20e3, "1.000 pu", ""), (15e3, "1.333 pu", "outside the limits"),
    (1e3, "", "Vn is still 1000 V"),
])  # fmt: skip
def test_the_voltage_per_unit_of_a_bus(nominal: float, text: str, limits: str) -> None:
    diagram = read_sld(SLD / "lf_tap_changer.sld")
    place = _place(diagram, "B3")
    bus = replace(diagram.components[place], parameters=(nominal, 0.95, 1.05))
    components = (*diagram.components[:place], bus, *diagram.components[place + 1 :])
    diagram, study = replace(diagram, components=components), Study("load-flow", tap_changers=True)
    table = _tables(results_report(diagram, run_study(diagram, study), study))[
        "Voltages of the buses"
    ]
    row = dict(zip(table.columns, next(row for row in table.rows if row[0] == "B3")))
    assert (row.get("Per unit", ""), row.get("Limits", "")) == (text, limits)


@pytest.mark.parametrize("study, title", [
    (Study("iec", fault_at=ALL_BUSES), "Fault currents"),
    (Study("z012", fault_at=ALL_BUSES), "Sequence impedances"),
])  # fmt: skip
def test_every_bus_has_one_table(study: Study, title: str) -> None:
    report = _report("relay_coordination.sld", study)
    assert [table.title for table in report.tables] == [title]


def test_open_breakers_and_only_what_is_marked() -> None:
    diagram = read_sld(SLD / "relay_parameter_groups.sld")
    assert dict(parameter_report(diagram).facts)["Open breakers"] == "BR1"
    diagram = change_breaker(diagram, _place(diagram, "BR1"), True)
    assert dict(parameter_report(diagram).facts)["Open breakers"] == "None"
    for label in ("R1", "CT2"):
        diagram = change_marked(diagram, _place(diagram, label), True)
    ground = _place(diagram, "")
    assert change_marked(diagram, ground, True) == diagram  # it has no label for the mark
    assert len(marked(diagram)) == 2
    report = parameter_report(diagram, places=marked(diagram))
    assert {table.title for table in report.tables} == {
        "Components", "Current Transformer", "PGQ Overcurrent relay R1"
    }  # fmt: skip


def test_all_groups_of_settings_or_the_one_in_use() -> None:
    diagram = read_sld(SLD / "relay_parameter_groups.sld")
    places = [_place(diagram, "R1")]
    found = [t for t in parameter_report(diagram, places=places).tables if "R1" in t.title]
    assert [table.remark for table in found][:2] == ["Group 1, in use", "Group 2"]
    delays = [dict((row[0], row[1]) for row in table.rows)["Delay 1"] for table in found]
    assert delays == ["0.5", "2.25", "3.25", "4.25", "5.25", "6.25"]
    report = parameter_report(diagram, places=places, all_groups=False)
    assert [t.remark for t in report.tables if "R1" in t.title] == ["Group 1, in use"]


def test_zeros_and_meanings_are_a_choice() -> None:
    diagram = read_sld(SLD / "lf_tap_changer.sld")
    places = [_place(diagram, "T1")]
    few = _tables(parameter_report(diagram, places=places))["Transformator"]
    everything = _tables(parameter_report(diagram, places=places, zeros=True, meanings=True))
    many = everything["Transformator"]
    assert len(few.rows) < len(many.rows) == 58
    assert many.columns[-1] == "Meaning"
    assert not any(row[0].startswith("color") for row in few.rows)


@pytest.mark.parametrize("path", sorted(SLD.glob("*.sld")), ids=lambda path: path.stem)
def test_the_parameters_of_every_reference_case(path: Path) -> None:
    diagram = read_sld(path)
    for lang in ("en", "pt"):
        language.use(lang)
        report = parameter_report(diagram, meanings=True, zeros=True)
        for table in report.tables:
            assert {len(row) for row in table.rows} == {len(table.columns)}
        assert as_text(report) and as_html(report)


def test_small_impedances_are_in_milliohm() -> None:
    assert _ohm(0.012 + 0.03j) == "12 + j30 mΩ"
    assert _ohm(0.3 + 1j) == "0.3 + j1 Ω"
    assert _ohm(0j) == "0 + j0 Ω"
    assert _measured_impedance(0.05 + 0j) == "50 mΩ ∠ 0.0°"
    headers, cells = numbers(("Component", "Zab"), [("a", "50 mΩ ∠ 10.0°"), ("b", "2 Ω ∠ 5.0°")])
    assert headers[1:] == ["Zab (Ω)", "Zab angle (°)"]
    assert [line[1:] for line in cells] == [["0.05", "10"], ["2", "5"]]


def test_the_impedance_correction_can_be_left_out() -> None:
    diagram = read_sld(SLD / "iec_transformer_shifts.sld")
    with_it, without = (run_study(diagram, Study("iec", impedance_correction=on))
                        for on in (True, False))  # fmt: skip
    assert without.title.endswith("without impedance correction")
    assert with_it.frames[0].rows != without.frames[0].rows


def test_the_command(capsys, tmp_path) -> None:
    file = SLD / "relay_parameter_groups.sld"
    assert main(["report", str(file), "--of", "parameters", "--group-in-use"]) == 0
    text = capsys.readouterr().out
    assert "Open breakers: BR1" in text and "Groups without" not in text
    assert text.count("Delay 1") == 6  # one for each relay
    target = tmp_path / "report.html"
    assert main(["report", str(file), "--of", "iec", "--output", str(target)]) == 0
    assert "Fault" in target.read_text(encoding="utf-8")
    for wrong in (["--marked"], ["--output", "x.doc"], ["--time", "77"]):
        with pytest.raises(SystemExit):
            main(["report", str(file), *wrong])


# -- the window

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QFileDialog, QWidget  # noqa: E402

from elplek.gui.report_dialog import PARAMETERS, RESULTS, ReportDialog  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    found = MainWindow()
    found.show()
    assert found.open_file(SLD / "relay_parameter_groups.sld")
    yield found
    for one in found.open:
        one.changes.setClean()
    found.close()


def _dialog(window: MainWindow) -> ReportDialog:
    return ReportDialog(window.diagram, window.result, window.study, 0, window.path)


def test_the_mark_is_a_change_that_can_be_undone(window) -> None:
    places = [_place(window.diagram, label) for label in ("R1", "R2")]
    window.view.select(places)
    assert window.view.selected_places() == places
    assert not window.marked.isHidden() and not window.marked.isChecked()
    window.marked.click()
    assert marked(window.diagram) == tuple(sorted(places)) and window.marked.isChecked()
    dialog = _dialog(window)
    assert dialog.scope.currentText() == "Only the 2 marked ones"
    assert "F1" not in dialog.preview.toPlainText()
    dialog.scope.setCurrentIndex(0)
    assert "F1" in dialog.preview.toPlainText()
    window.changes.undo()
    assert marked(window.diagram) == ()


def test_the_window_shows_what_is_chosen_and_saves_it(window, tmp_path, monkeypatch) -> None:
    dialog = _dialog(window)
    assert [dialog.kind.itemData(i) for i in range(dialog.kind.count())] == [PARAMETERS]
    window.run_fault("3ph")
    dialog = _dialog(window)
    assert dialog.kind.currentData() == RESULTS and dialog.time.count() > 1
    dialog.time.setCurrentIndex(1)
    assert dict(dialog.report.facts)["Time"] == dialog.time.currentText()
    dialog.comments.setPlainText("for the <team>")
    assert "for the <team>" in dialog.preview.toPlainText()
    dialog._copy()
    assert "for the <team>" in QApplication.clipboard().text()
    for ending in (".pdf", ".txt", ".html"):
        target = tmp_path / f"report{ending}"
        monkeypatch.setattr(
            QFileDialog, "getSaveFileName", lambda *_, t=target: (str(t), "")
        )
        dialog._save()
        assert target.stat().st_size > 500
    assert (tmp_path / "report.pdf").read_bytes().startswith(b"%PDF")


def test_the_correction_in_the_window(window) -> None:
    window.method_actions.actions()[1].trigger()
    window.run_fault("3ph")
    assert window.study.impedance_correction
    window.impedance_correction.click()
    assert not window.study.impedance_correction
    assert "without impedance correction" in window.result.title


def test_the_window_of_the_reports_in_portuguese(window) -> None:
    window.run_fault("le")
    language.use("pt")
    dialog = _dialog(window)
    dialog.meanings.setChecked(True)
    texts = [dialog.preview.toPlainText()]
    dialog.kind.setCurrentIndex(1)
    texts.append(dialog.preview.toPlainText())
    for part in dialog.findChildren(QWidget):
        texts += [getattr(part, name)() for name in ("text", "currentText", "placeholderText")
                  if hasattr(part, name)]  # fmt: skip
    english = r"\b(the|of|and|is|are|with|not|only|all|fault|open|time|group|none|limits?)\b"
    assert [text for text in texts if re.search(english, text, re.I)] == []
