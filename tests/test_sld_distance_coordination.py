"""Where distance relays are in the impedance plane of another one.

In a three-phase fault without a source or load between them, all relays see the fault at the
same place of the plane. This checks the paths, the voltages and the directions together, with
the calculated currents and voltages.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile

import pytest

from elplek import AutotransformerCurrentWarning
from elplek.sld import SldDiagram, parse_sld
from elplek.sld_distance_coordination import _Network, _pairs, sld_distance_paths
from elplek.sld_distance_relays import sld_distance_relays
from elplek.sld_dynamic_fault import solve_sld_dynamic_fault
from elplek.sld_symbols import SLD_PARAMETERS

ARCHIVE = Path(__file__).resolve().parents[1] / "elplek_0995.zip"


def _with(diagram: SldDiagram, label: str, **changes) -> SldDiagram:
    components = tuple(replace(c, **changes) if c.label == label else c
                       for c in diagram.components)  # fmt: skip
    return replace(diagram, components=components)


@pytest.fixture(scope="module")
def demo() -> SldDiagram:
    """Elplek's own example, without the load between the relays."""
    with ZipFile(ARCHIVE) as archive:
        diagram = parse_sld(archive.read("ELPLEK/distDemo.sld").decode("latin-1"))
    return _with(diagram, "Ld1", in_use=False)


def _relays(diagram: SldDiagram) -> dict[str, int]:
    return {c.label: i for i, c in enumerate(diagram.components) if "distance relay" in c.kind}


def _check_places(diagram: SldDiagram, precision: float, without: str = "") -> None:
    fault = solve_sld_dynamic_fault(diagram, "three_phase")
    seen = {relay.relay: relay.phase.impedances[0] for relay in sld_distance_relays(fault)}
    places = {label: i for label, i in _relays(diagram).items() if label != "zm3"}  # a load
    assert len(places) == 6
    places.pop(without, None)
    for first, place in places.items():
        paths = sld_distance_paths(diagram, place, list(places.values()))
        for other, path in zip(places, paths):
            at = path.impedance + path.factor * seen[other]
            assert at == pytest.approx(seen[first], abs=precision * abs(seen[first])), other


def test_all_relays_see_the_fault_at_one_place(demo) -> None:
    _check_places(demo, 1e-3)  # the lines have a susceptance


@pytest.mark.parametrize("voltages", [(1000.0, 500.0), (500.0, 1000.0)])
def test_through_a_transformer(demo, voltages) -> None:
    names, defaults = SLD_PARAMETERS["Transformator"]
    values = dict(zip(names, defaults))
    values |= dict(V1=voltages[0], V2=voltages[1], R=0.2, X=0.9, R0=0.2, X0=0.9)
    values |= dict(Io1=1e-3, VAn=100.0)  # nearly no current at no load
    parameters = tuple(values[name] for name in names)
    diagram = _with(demo, "TL3", kind="Transformator", parameters=parameters)
    _check_places(diagram, 1e-3)
    relays = _relays(diagram)
    (path,) = sld_distance_paths(diagram, relays["zm1"], [relays["zm6"]])
    assert path.factor == pytest.approx((voltages[0] / voltages[1]) ** 2)


@pytest.mark.parametrize("delta", [1.0, 0.0])
def test_through_an_autotransformer(demo, delta) -> None:
    names, defaults = SLD_PARAMETERS["Autotrafo"]
    values = dict(zip(names, defaults))
    values |= dict(V1=1000.0, V2=600.0, V3=100.0, R1=0.2, X1=0.9, R2=0.1, X2=0.3, D=delta)
    diagram = _with(
        demo, "TL3", kind="Autotrafo", symbol="Autotrafo_a_img", width=27, height=32,
        parameters=tuple(values[name] for name in names),
    )  # fmt: skip
    # beside the secondary Elplek has the current in the other direction (``AutoTrafoRes``)
    with pytest.warns(AutotransformerCurrentWarning):
        _check_places(diagram, 1e-3, without="pd2")
    relays = _relays(diagram)
    (path,) = sld_distance_paths(diagram, relays["zm1"], [relays["zm6"]])
    (back,) = sld_distance_paths(diagram, relays["zm6"], [relays["zm1"]])
    assert path.factor * back.factor == pytest.approx(1)
    ratio = 1000 / 600
    if delta:  # at the primary, as Elplek's equations have it: Z1 + r (r + 2) Z2
        rest = (ratio - 1) * (ratio + 1) * (0.1 + 0.3j)
        assert path.factor == pytest.approx(ratio**2)
    else:
        rest = -((ratio - 1) ** 2) * (0.1 + 0.3j)
    step = next(step for step in path.steps if step.label == "TL3")
    assert step.end - step.start == pytest.approx(0.2 + 0.9j + rest)
    wrong = _with(diagram, "TL3", parameters=tuple(
        (values | {"V2": 2000.0})[name] for name in names
    ))  # fmt: skip
    assert sld_distance_paths(wrong, relays["zm1"], [relays["zm6"]]) == (None,)


def test_no_way_through_the_third_winding(demo) -> None:
    """With a negative reactance in its star, 1-3 and 3-2 together are less than 1-2."""
    names, defaults = SLD_PARAMETERS["Three-winding transformer"]
    values = dict(zip(names, defaults))
    values |= dict(V1=1000.0, V2=1000.0, V3=1000.0, X1=9.0, X2=3.0, X3=4.0)
    values |= dict(R1=0.0, R2=0.0, R3=0.0)
    place = next(i for i, c in enumerate(demo.components) if c.label == "TL3")
    component = replace(
        demo.components[place], kind="Three-winding transformer",
        parameters=tuple(values[name] for name in names),
    )  # fmt: skip
    network = _Network(replace(demo, components=()))
    network.windings = {0}
    for edge in _pairs(component, (1, 2, 3)):
        network.edges.setdefault(edge.start, []).append(replace(edge, place=0))
        network.edges.setdefault(edge.end, []).append(
            replace(edge, place=0, start=edge.end, end=edge.start)
        )
    size, way = network.paths(1)[2]
    assert size == pytest.approx(9) and len(way) == 1


def test_the_path(demo) -> None:
    relays = _relays(demo)
    pd2, zm4, zm5, zm3 = sld_distance_paths(
        demo, relays["zm6"], [relays[label] for label in ("pd2", "zm4", "zm5", "zm3")]
    )
    assert [step.label for step in pd2.steps] == ["TL5", "TL4"]
    assert pd2.steps[0].start == 0 and pd2.steps[1].start == pd2.steps[0].end
    assert pd2.steps[1].end == pd2.impedance == pytest.approx(-2 - 5j)  # behind the relay
    assert zm4.impedance == zm5.impedance == pytest.approx(1 + 1j)
    assert (zm4.factor, zm5.factor) == (1, -1)  # zm5 looks back
    assert zm3.factor == -1  # into another feeder of the bus
    cut = _with(demo, "TL4", in_use=False)
    assert sld_distance_paths(cut, relays["zm6"], [relays["pd2"], relays["zm7"]])[0] is None
