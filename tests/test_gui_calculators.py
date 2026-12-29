"""The calculators in the window, the given terminal voltages and the files with data."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

from elplek.gui import calculators  # noqa: E402
from elplek.gui.calculators_panel import CAPACITORS, K0, PER_UNIT, SUM  # noqa: E402
from elplek.gui.study import Study, run_study  # noqa: E402
from elplek.gui.terminal import study_of  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.impedance_sum import impedance_sum  # noqa: E402
from elplek.k0_calculator import line_k0  # noqa: E402
from elplek.sld import read_sld  # noqa: E402
from elplek.sld_atp import format_atp  # noqa: E402
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault  # noqa: E402
from elplek.sld_emtp import format_emtp  # noqa: E402
from elplek.sld_load_flow import solve_sld_load_flow  # noqa: E402
from elplek.sld_results_export import format_currents_with_time  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
RELAYS = CASES / "relay_coordination.sld"


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.show()
    window.open_file(RELAYS)
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


def _place(window, label: str) -> int:
    return next(i for i, c in enumerate(window.diagram.components) if c.label == label)


def _click(window, label: str) -> str:
    """What the view does when a component is clicked while one chooses."""
    window.view.picker(_place(window, label))
    return window.statusBar().currentMessage()


@pytest.mark.parametrize(
    ("number", "text"),
    [(12345.0, "12.345 kA"), (0.5, "500 mA"), (1.2345e-5, "12.345 µA"), (0.0, "0 A"),
     (3e-9, "3 nA"), (-2.5, "-2.5 A")],
)  # fmt: skip
def test_values_have_a_suitable_prefix(number: float, text: str) -> None:
    assert calculators.value(number, "A") == text


def test_a_tool_ends_the_choosing_in_the_diagram(window) -> None:
    window.show_calculator(SUM)
    window.calculators._buttons["add"].click()
    assert window.view.picker is not None
    window.view.set_tool("wire")
    assert window.view.picker is None and not window.calculators.picking
    assert window.view.tool == "wire" and "wire" in window.statusBar().currentMessage()
    window.show_coordination()
    next(iter(window.coordination._pickers)).click()  # which puts the tool away
    assert window.view.picker is not None and not window.view.tool
    window.view.set_tool("bus")
    assert window.view.picker is None and window.coordination.picking is None
    window.view.set_tool("")


def test_the_sum_is_that_of_the_calculator(window) -> None:
    window.show_calculator(SUM)
    panel = window.calculators
    panel._buttons["add"].click()
    for label in ("TL1", "TL7"):
        assert _click(window, label) == f"{label} was added to the sum"
    assert "Only transmission lines" in _click(window, "B1")
    expected = impedance_sum(window.diagram, ["TL1", "TL7"])
    assert panel.sum == expected and window.view._added == panel.places()
    _click(window, "T1")
    expected = impedance_sum(window.diagram, ["TL1", "TL7", "T1"], transformers=True)
    assert panel.sum == expected
    # it says to which voltage, and has no length to put into a line
    assert "Referred to" in panel.sum_text.text() and panel.put_button.isHidden()
    assert _click(window, "T1") == "T1 was taken out of the sum"
    assert list(panel.chosen) == ["TL1", "TL7"]
    window._escape()
    assert window.view.picker is None and not panel.picking


def test_a_point_on_the_way(window) -> None:
    window.show_calculator(SUM)
    panel = window.calculators
    panel._buttons["add"].click()
    _click(window, "TL1"), _click(window, "TL7")
    panel.fraction.setText("1")
    panel.fraction.textEdited.emit("1")
    assert (panel.found.label, panel.found.line_fraction) == ("TL7", pytest.approx(1))
    panel.show_button.click()
    assert window.selected == _place(window, "TL7")
    panel.fraction.setText("1.5")
    panel.fraction.textEdited.emit("1.5")
    assert panel.found is None and "from 0 to 1" in panel.fraction_text.text()


def test_the_sum_is_put_into_a_line(window) -> None:
    window.show_calculator(SUM)
    panel = window.calculators
    panel._buttons["add"].click()
    _click(window, "TL1"), _click(window, "TL7")
    total = panel.sum
    panel.put_button.click()
    assert "part of the sum" in _click(window, "TL1")
    before = window.diagram
    assert _click(window, "TL4").startswith("TL4 has the sum now")
    line = window.diagram.find("TL4")
    assert line["len"] == pytest.approx(total.length)
    assert line["len"] * line["X"] == pytest.approx(total.positive.imag, rel=1e-5)
    assert line["len"] * line["R0"] == pytest.approx(total.zero.real, rel=1e-5)
    window.changes.undo()
    assert window.diagram == before


def test_the_sum_follows_the_diagram(window) -> None:
    window.show_calculator(SUM)
    panel = window.calculators
    panel._buttons["add"].click()
    _click(window, "TL1"), _click(window, "TL7")
    panel.stop_picking()
    length = panel.sum.length
    window.view.select([_place(window, "TL7")])
    window._delete()
    assert list(panel.chosen) == ["TL1"] and panel.sum.length < length
    window.open_file(CASES / "relay_coordination_mutual.sld")  # each diagram has its own
    assert not panel.chosen and window.view._added == ()
    window.tabs.setCurrentIndex(0)
    assert list(panel.chosen) == ["TL1"]


def test_windings_and_z0_can_be_chosen(window) -> None:
    diagram = window.diagram
    wye_delta = next(c.label for c in diagram.components if c.kind == calculators.EARTHED)
    without = calculators.sum_of(diagram, {wye_delta: ""})
    assert ("Z0", "∞") in calculators.sum_rows(without)
    assert calculators.sum_of(diagram, {wye_delta: "Z0"}).zero != without.zero


def test_k0_of_a_line(window) -> None:
    window.show_calculator(K0)
    panel = window.calculators
    panel._buttons["line"].click()
    assert "not a transmission line" in _click(window, "T1")
    _click(window, "TL1")
    expected = line_k0(window.diagram, "TL1").k0
    assert f"{float(expected.magnitude):.5g}" in panel.k0_text.text()
    assert not panel.picking and "TL1" in panel.k0_source.text()
    shown = panel.k0_text.text()
    panel.form_box.setCurrentIndex(1)
    panel._convert()
    assert float(panel.z1[1].text()) > 45  # an angle
    assert shown[:60] == panel.k0_text.text()[:60]
    for field in panel.z1:
        field.setText("0")
    panel._typed_k0()
    assert "divided by zero" in panel.k0_text.text()


def test_a_capacitor_bank(window) -> None:
    window.show_calculator(CAPACITORS)
    panel = window.calculators
    assert "43.75 A" in panel.bank_text.text()  # as Elplek's window at its start
    assert panel.bank["faulted"].isHidden()
    panel.connection.setCurrentIndex(panel.connection.findData("two_wyes"))
    panel.bank["faulted"].setText("1")
    panel._show_capacitors()
    assert "Current between the neutrals" in panel.bank_text.text()
    panel.bank["series"].setText("0")
    panel._show_capacitors()
    assert "must be above 0" in panel.bank_text.text()


def test_a_capacitor_of_the_diagram(window) -> None:
    name = next(p for p in sorted(CASES.parent.rglob("*.sld"))
                if any(c.kind == "Capacitor" for c in read_sld(p).components))  # fmt: skip
    window.open_file(name)
    window.show_calculator(CAPACITORS)
    panel = window.calculators
    capacitor = next(c for c in window.diagram.components if c.kind == "Capacitor")
    panel._buttons["capacitor"].click()
    _click(window, capacitor.label)
    assert float(panel.bank["voltage"].text()) == pytest.approx(capacitor["V"], rel=1e-5)
    assert float(panel.bank["series"].text()) == capacitor["Ns"]


def test_per_unit(window) -> None:
    window.show_calculator(PER_UNIT)
    panel = window.calculators
    assert "0.4000 Ω" in panel.per_unit_text.text()  # 10 % of 20 kV and 100 MVA
    panel.percents[1].setText("20")
    panel._show_per_unit()
    assert "-0.4000 Ω" in panel.per_unit_text.text() and "–" in panel.per_unit_text.text()
    panel.bases[0].setText("x")
    panel._show_per_unit()
    assert "is not a number" in panel.per_unit_text.text()


def test_only_one_panel_beside_the_diagram(window) -> None:
    window.show_coordination()
    window.show_calculator(SUM)
    assert window.coordination_dock.isHidden() and not window.calculators_dock.isHidden()
    window.calculators._buttons["add"].click()
    window.show_coordination()
    assert window.calculators_dock.isHidden() and not window.calculators.picking


def test_the_last_line_of_the_results_is_not_cut(window) -> None:
    window.show_calculator(CAPACITORS)
    text = window.calculators.bank_text
    for width in (1400, 1100, 1700):
        window.resize(width, 700)
        QApplication.processEvents()
        assert text.height() >= text.heightForWidth(text.width()) > 100
        assert text.minimumHeight() == text.heightForWidth(text.width())


# -- given terminal voltages


def test_given_terminal_voltages(window) -> None:
    window.output_voltages.click()
    window.run_load_flow()
    assert window.result.title == "Given terminal voltages"
    flow = solve_sld_load_flow(window.diagram, calculation="output_voltages").load_flow
    powers = solve_sld_load_flow(window.diagram).load_flow
    assert flow.bus_voltages != powers.bus_voltages
    expected = run_study(window.diagram, Study("load-flow", output_voltages=True))
    assert window.result.frames == expected.frames
    assert expected.frames != run_study(window.diagram, Study("load-flow")).frames
    window.output_voltages.click()  # it calculates again
    assert window.result.title == "Load flow"


def test_the_terminal_shows_them_too() -> None:
    study, others = study_of(["load-flow", "a.sld", "--output-voltages"])
    assert study == Study("load-flow", output_voltages=True) and not others


# -- the files


@pytest.fixture
def saved(monkeypatch, tmp_path):
    """Choose this file in the dialog, and tell the name that was proposed."""
    proposed = []

    def choose(parent, title, name, files):
        proposed.append(Path(name).name)
        return str(tmp_path / "out"), files

    def refuse(*given):  # a dialog would wait for an answer
        raise AssertionError(given[-1])

    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose)
    monkeypatch.setattr(QMessageBox, "warning", refuse)
    return tmp_path / "out", proposed


def test_atp_and_emtp(window, saved) -> None:
    file, proposed = saved
    for kind, text in (("atp", format_atp), ("emtp", format_emtp)):
        window._export_data(kind)
        # Elplek's files may have the date in a comment
        assert file.read_text("latin-1").splitlines()[5:] == text(
            window.diagram, scenario=None).splitlines()[5:]  # fmt: skip
    assert proposed == ["relay_coordination.atp", "relay_coordination.dat"]


def test_currents_with_time(window, saved) -> None:
    file, proposed = saved
    window._export_data("currents")
    assert not proposed and "dynamic fault first" in window.statusBar().currentMessage()
    window.run_fault("le")
    window._export_data("currents")
    fault = solve_sld_dynamic_fault(
        replace(window.diagram, three_times_negative=True), "single_line_to_ground"
    )
    expected = format_currents_with_time(fault).splitlines()
    assert proposed == ["relay_coordination-currents.txt"]
    assert file.read_text("latin-1").splitlines()[3:] == expected[3:]
    window.view.select([_place(window, "zm11")])
    window._delete()
    window.run_fault("le")
    window._export_data("impedances")
    assert "no distance relay" in window.statusBar().currentMessage()


def test_impedances_with_time(window, saved) -> None:
    window.open_file(CASES / "relay_parameter_groups_distance.sld")
    window.run_fault("le")
    window._export_data("impedances")
    assert "Zph(ab)" in saved[0].read_text("latin-1")


def test_a_file_that_cannot_be_written(window, monkeypatch, tmp_path) -> None:
    told = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *given: told.append(given[1:]))
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *_: (str(tmp_path / "no" / "x.atp"), "")
    )
    window._export_data("atp")
    assert told[0][0] == "The file was not written"
