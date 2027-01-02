"""The phasors of the studies and their diagram in the window."""

from __future__ import annotations

import os
from cmath import phase
from math import degrees
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402
from PySide6.QtWidgets import QFileDialog  # noqa: E402

from elplek.gui.phasor_chart import MOST, _circle, arrows  # noqa: E402
from elplek.gui.phasors import Phasors, balanced, measuring_places  # noqa: E402
from elplek.gui.study import Study, run_study  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import read_sld  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
COORDINATION = CASES / "relay_coordination.sld"


@pytest.fixture(scope="module")
def diagram():
    return read_sld(COORDINATION)


@pytest.fixture(scope="module")
def application():
    return make_application([])


@pytest.fixture
def window(application):
    window = MainWindow()
    window.resize(1500, 900)
    window.show()
    assert window.open_file(COORDINATION)
    yield window
    window.changes.setClean()
    window.close()


def _place(diagram, label: str) -> int:
    return next(i for i, c in enumerate(diagram.components) if c.label == label)


def _select(window, *labels: str) -> None:
    scene = window.view.scene()
    scene.clearSelection()
    for item in scene.items_by_index:
        if item.component.label in labels:
            item.setSelected(True)


def test_the_sequences_and_the_phase_to_phase_voltages() -> None:
    entry = Phasors("B1", "V", balanced(100 + 0j))
    assert entry.sequences() == pytest.approx((100, 0, 0), abs=1e-9)
    assert abs(entry.between_phases()[0]) == pytest.approx(100 * 3**0.5)
    assert degrees(phase(entry.between_phases()[0])) == pytest.approx(30)
    assert Phasors("B1", "V", (3 + 0j,) * 3).sequences() == pytest.approx((0, 0, 3), abs=1e-9)


def test_an_earthed_phase_has_no_voltage(diagram) -> None:
    for method in ("dynamic", "iec"):
        source = run_study(diagram, Study(method, "le")).phasors
        current, voltage = source.at(None)
        assert abs(voltage.phases[0]) < 1e-3 * abs(voltage.phases[1])
        assert abs(current.phases[1]) < 1e-6 * abs(current.phases[0])
        # the sequence currents of this fault are the same
        one, two, zero = current.sequences()
        assert one == pytest.approx(two) == pytest.approx(zero)


def test_the_currents_have_one_direction_in_all_studies(diagram) -> None:
    """The feeder supplies the fault through T1 in both, so the angles are about the same."""
    found = [
        run_study(diagram, Study(method, "3ph")).phasors.at(_place(diagram, "T1"))
        for method in ("dynamic", "iec")
    ]
    assert [p.name for p in found[1]] == ["T1 (1)", "T1 (2)"]
    for dynamic, iec in zip(found[0], found[1]):
        apart = degrees(phase(dynamic.phases[0] / iec.phases[0]))
        assert dynamic.unit == iec.unit == "A" and abs(apart) < 10


def test_the_load_flow_has_the_powers_of_the_feeder(diagram) -> None:
    source = run_study(diagram, Study("load-flow")).phasors
    current, voltage = source.at(_place(diagram, "F1"))
    power = 3 * voltage.phases[0] * current.phases[0].conjugate()
    assert power.real == pytest.approx(-24.79e6, rel=1e-3)
    through, _ = source.at(_place(diagram, "CT6"))  # at the feeder
    assert abs(through.phases[0]) == pytest.approx(abs(current.phases[0]))
    assert source.at(None) == ()


def test_a_relay_has_its_current_transformer(diagram) -> None:
    components = diagram.components
    names = {components[r].label: components[ct].label
             for r, ct in measuring_places(diagram).items()}  # fmt: skip
    assert names["d1"] == "CT1" and names["q3"] == "CT118"


def test_a_component_not_in_the_calculation_has_none(diagram) -> None:
    source = run_study(diagram, Study("dynamic")).phasors
    assert source.at(_place(diagram, "q3")) == ()


def test_the_arrows() -> None:
    entries = [Phasors(f"CT{n}", "A", (1 + 0j, 1e-9j, 2j)) for n in range(MOST + 2)]
    found = arrows(entries, sequences=False, between=False)
    assert len(found) == 3 * MOST
    assert [arrow.name for arrow in found[:3]] == ["CT0 Ia", "CT0 Ib", "CT0 Ic"]
    assert found[1].value == 0 and found[1].texts() == ("0 A", "")
    assert found[0].color == found[3].color and found[0].style != found[3].style
    voltages = arrows([Phasors("B1", "V", balanced(1 + 0j))], sequences=False, between=True)
    assert [arrow.short for arrow in voltages] == ["Uab", "Ubc", "Uca"]


def test_the_outer_circle() -> None:
    assert [_circle(value) for value in (1000, 1047, 983.5, 0, 0.07)] == pytest.approx(
        [1000, 1200, 1000, 1, 0.08]
    )


def test_the_panel_follows_the_study_and_the_selection(window) -> None:
    chart, table = window.phasors.chart, window.phasors.table
    window.phasors_action.trigger()
    assert "Calculate" in chart.message and not window.phasors.copy_button.isEnabled()
    window.run_fault("le")
    assert chart.arrows[0].name == "Fault Ia" and "t = 0 s" in chart.heading
    _select(window, "d1")
    assert [title for title, _ in chart.groups()] == ["Currents of CT1", "Voltages of CT1"]
    assert table.rowCount() == 6 and table.item(0, 1).text() == "1.047 kA"
    before = chart.arrows
    window.time.setCurrentIndex(5)
    assert chart.arrows != before and "t = 0 s" not in chart.heading
    _select(window)  # nothing: the last one stays
    assert chart.arrows[0].name == "CT1 Ia"
    window.phasors.kind.setCurrentIndex(1)
    window.phasors.kind.activated.emit(1)
    assert [arrow.short for arrow in chart.arrows[:3]] == ["I1", "I2", "I0"]
    window.run_load_flow()
    assert chart.heading == "Load flow" and chart.arrows[0].name == "CT1 I1"
    window._delete()  # without a selection
    window.clear_results()
    assert not chart.arrows


def test_deleting_a_component_forgets_the_places(window) -> None:
    window.phasors_action.trigger()
    window.run_fault("3ph")
    _select(window, "CT13")
    assert window.phasors.chart.arrows[0].name == "CT13 Ia"
    window._delete()
    assert window.result is None or window.phasors.chart.arrows[0].name == "Fault Ia"


def test_the_diagram_is_copied_and_exported(window, tmp_path, monkeypatch) -> None:
    window.phasors_action.trigger()
    window.run_fault("lle")
    _select(window, "CT1", "CT7")
    window.phasors.copy_button.click()
    assert QGuiApplication.clipboard().image().width() == 3 * 760
    asked = []
    for name in ("p.png", "p.svg", "p.pdf"):

        def ask(parent, title, proposed, kinds, name=name):
            asked.append((Path(proposed).name, kinds))
            return str(tmp_path / name), ""

        monkeypatch.setattr(QFileDialog, "getSaveFileName", ask)
        window.phasors.export_button.click()
    assert asked[0][0] == "relay_coordination-phasors.png" and "html" not in asked[0][1]
    assert not QImage(str(tmp_path / "p.png")).isNull()
    assert "CT7 Uc" in (tmp_path / "p.svg").read_text(encoding="utf-8")
    assert (tmp_path / "p.pdf").read_bytes().startswith(b"%PDF")
