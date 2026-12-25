"""Taking components apart that are drawn on top of each other."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek.gui.curves import CurveChart, ShownCurve  # noqa: E402
from elplek.gui.separate import _misleading, _nets, overlaps, separate  # noqa: E402
from elplek.gui.study import Study, run_study  # noqa: E402
from elplek.gui.window import MainWindow, make_application  # noqa: E402
from elplek.sld import read_sld  # noqa: E402
from elplek.sld_relay_characteristics import sld_relay_characteristics  # noqa: E402

CASES = Path(__file__).parents[1] / "python-port" / "reference-cases" / "sld"
RELAYS = CASES / "relays_directional_pgq_em_ud.sld"


@pytest.fixture(scope="module")
def application():
    return make_application([])


def _results(diagram) -> dict[str, str]:
    frames = run_study(diagram, Study("dynamic", "le")).frames
    return {diagram.components[i].label: text for i, text in frames[0].notes.items()}


@pytest.mark.parametrize(
    "name, left",
    [("relays_directional_pgq_em_ud", 0), ("relay_parameter_groups_recloser", 0),
     ("relays_at_sum_transformers", 1), ("relay_coordination_mutual", 0)],
)  # fmt: skip
def test_the_same_network_without_overlaps(name: str, left: int) -> None:
    diagram = read_sld(CASES / f"{name}.sld")
    found = separate(diagram)
    assert overlaps(diagram) and found.moves
    assert len(overlaps(found.diagram)) == found.left == left
    assert _nets(found.diagram) == _nets(diagram)
    assert _misleading(found.diagram) <= _misleading(diagram)
    assert _results(found.diagram) == _results(diagram)


def test_what_belongs_on_another_stays() -> None:
    # a short circuit on a line, and an earthing with its transformer
    for name in ("relay_coordination", "earth_fault_base"):
        assert not overlaps(read_sld(next(CASES.parent.rglob(f"{name}.sld"))))


def test_the_command_can_be_undone(application) -> None:
    window = MainWindow()
    window.show()
    window.open_file(RELAYS)
    assert "on top of each other" in window.statusBar().currentMessage()
    before = window.diagram
    window.separate_action.trigger()
    assert not overlaps(window.diagram)
    after = window.diagram
    window.separate_action.trigger()
    assert window.diagram is after  # nothing is left to do
    window.changes.undo()
    assert window.diagram == before
    window.changes.setClean()
    window.close()


def test_a_curve_under_another_is_wider(application) -> None:
    curves = [c for c in sld_relay_characteristics(read_sld(RELAYS)) if c.quantity == "P"]
    colors = {"PGQ": "#2A78D6", "UD": "#EB6834"}
    shown = [
        ShownCurve(c.relays[0], c, colors[c.relays[0]]) for c in curves if c.relays[0] in colors
    ]
    chart = CurveChart()
    chart.show_curves(shown)
    first, *others = chart._widths()
    assert shown[0].name == "PGQ" and first > 2 and set(others) == {2}
