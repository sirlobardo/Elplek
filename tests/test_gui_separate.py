"""Taking components apart that are drawn on top of each other."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek.gui.curves import CurveChart, ShownCurve  # noqa: E402
from elplek.gui.follow import follow, taken_along  # noqa: E402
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


def test_what_goes_along_can_be_used_for_several_distances() -> None:
    diagram = read_sld(RELAYS)
    for place in range(len(diagram.components)):
        mover = taken_along(diagram, (place,))
        for shift in ((8, 0), (0, -24), (-40, 0), (8, 0)):
            again = follow(diagram, (place,), *shift, mover)
            alone = follow(diagram, (place,), *shift)
            assert (again.left, again.shift) == (alone.left, alone.shift)
            assert [c.points for c in again.diagram.components] == [
                c.points for c in alone.diagram.components
            ]


def test_few_moves_are_tried_with_their_wires(monkeypatch) -> None:
    # it takes long, so not for the moves after which as much would overlap
    tried = []
    monkeypatch.setattr(
        "elplek.gui.separate.follow", lambda *given: tried.append(given) or follow(*given)
    )
    found = separate(read_sld(RELAYS))
    assert found.moves == 2 and len(tried) < 300


def test_what_belongs_on_another_stays() -> None:
    # a short circuit on a line, and an earthing with its transformer
    for name in ("relay_coordination", "earth_fault_base"):
        assert not overlaps(read_sld(next(CASES.parent.rglob(f"{name}.sld"))))


@pytest.fixture
def window(application):
    window = MainWindow()
    window.show()
    yield window
    for one in window.open:
        one.changes.setClean()
    window.close()


def test_the_command_can_be_undone(window) -> None:
    window.open_file(RELAYS)
    before = window.diagram
    window.separate_action.trigger()
    assert not overlaps(window.diagram)
    after = window.diagram
    window.separate_action.trigger()
    assert window.diagram is after  # nothing is left to do
    window.changes.undo()
    assert window.diagram == before


def test_a_bar_offers_it(window) -> None:
    window.open_file(CASES / "relay_coordination.sld")
    assert not window.offer.isVisible()
    window.open_file(RELAYS)
    assert window.offer.isVisible()
    window.tabs.setCurrentIndex(0)
    assert not window.offer.isVisible()
    window.tabs.setCurrentIndex(1)
    assert window.offer.isVisible()
    window.offer_accept.click()
    assert not overlaps(window.diagram) and not window.offer.isVisible()
    window.changes.undo()
    assert overlaps(window.diagram) and not window.offer.isVisible()


def test_the_bar_can_be_refused(window) -> None:
    window.open_file(RELAYS)
    before = window.diagram
    window.offer_refuse.click()
    assert not window.offer.isVisible() and window.diagram is before
    window.close_diagram(0)
    assert not window.offer.isVisible()
    window.open_file(RELAYS)
    assert not window.offer.isVisible()
    window.open_file(CASES / "relay_parameter_groups_recloser.sld")  # another file
    assert window.offer.isVisible()


def test_the_bar_goes_when_nothing_overlaps_any_more(window) -> None:
    window.open_file(RELAYS)
    window.show_changed(separate(window.diagram).diagram, ())
    assert not window.offer.isVisible()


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
