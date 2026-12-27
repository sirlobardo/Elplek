"""The relays that are shown together under a title, as Elplek saves them."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile

import pytest

from elplek.sld import SldDiagram, parse_sld, read_sld
from elplek.sld_relays import relays_at_transformers
from elplek.sld_saved_graphs import (
    COORDINATION,
    MHO,
    POLYGONAL,
    saved_graphs,
    with_saved_graph,
    without_components,
    without_saved_graph,
)
from elplek.sld_symbols import SLD_PARAMETERS
from elplek.sld_write import format_sld

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def demo() -> SldDiagram:
    """Elplek's example, which has two graphs of Mho relays and one of polygonal ones."""
    with ZipFile(ROOT / "elplek_0995.zip") as archive:
        return parse_sld(archive.read("ELPLEK/distDemo.sld").decode("latin-1"))


@pytest.fixture(scope="module")
def overcurrent() -> SldDiagram:
    return read_sld(ROOT / "python-port/reference-cases/sld/relays_last_cases.sld")


def _labels(diagram: SldDiagram, places) -> list[str]:
    return [diagram.components[place].label for place in places]


def _place(diagram: SldDiagram, label: str) -> int:
    return [c.label for c in diagram.components].index(label)


def test_the_graphs_of_elplek(demo) -> None:
    found = [(g.kind, g.number, g.title, _labels(demo, g.relays)) for g in saved_graphs(demo)]
    assert found == [
        (MHO, 0, "zm1+lines only", ["zm1"]),
        (MHO, 1, "T2012.03.04_09:10:30", ["zm1", "pd2"]),
        (POLYGONAL, 0, "pd2 + zm6", ["pd2", "zm6"]),
    ]


def test_a_distance_graph_is_written_as_elplek_does(demo) -> None:
    """The same relays give Elplek's lines again, but for the place of the origin."""
    graph = saved_graphs(demo)[1]
    again = with_saved_graph(demo, graph.kind, graph.title, graph.relays, graph.number)
    ordered = sorted(again.other_lines, key=lambda line: line[0] != "\xa4")
    pairs = list(zip(demo.other_lines, ordered))
    different = [pair for pair in pairs if pair[0] != pair[1]]
    origin = demo.components[graph.relays[0]].descriptions[8]
    assert different == [("\xa40.220338985323906  0.765536725521088", "\xa4" + origin)]


def test_a_transformer_with_three_windings_has_its_pair(demo) -> None:
    names, defaults = SLD_PARAMETERS["Three-winding transformer"]
    values = dict(zip(names, defaults)) | dict(V1=1000.0, V2=1000.0, V3=1000.0,
                                               X1=5.0, X2=6.0, X3=7.0)  # fmt: skip
    components = list(demo.components)
    place = _place(demo, "TL3")
    components[place] = replace(
        components[place], kind="Three-winding transformer", symbol="Trafo3w_l_img", width=25,
        parameters=tuple(values[name] for name in names),
    )  # fmt: skip
    diagram = replace(demo, components=tuple(components))
    relays = [_place(diagram, "zm1"), _place(diagram, "pd2")]
    diagram = with_saved_graph(diagram, MHO, "new", relays)
    lines = [line[1:] for line in diagram.other_lines if line[0] == "\xa4"]
    at = len(lines) - 1 - lines[::-1].index(components[place].identifier)
    assert lines[at + 3 : at + 5] == ["7", "23"]  # from the second winding, above, to the third one


def test_a_coordination_graph(overcurrent) -> None:
    at = relays_at_transformers(overcurrent)
    relays = [relay for _, group in at for relay in group][:3]
    first = with_saved_graph(overcurrent, COORDINATION, " feeders ", relays)
    lines = [line for line in first.other_lines if line[0] == "}"]
    transformers = {relay: transformer for transformer, group in at for relay in group}
    names = [
        overcurrent.components[place].identifier
        for relay in relays for place in (relay, transformers[relay])
    ]  # fmt: skip
    assert lines == ["}}", "}feeders", "}3", *("}" + name for name in names),
                     *("}" + "0;0;" * 6,) * 3, "}"]  # fmt: skip
    back = parse_sld(format_sld(first))
    (graph,) = saved_graphs(back)
    assert (graph.title, graph.relays, graph.missing) == ("feeders", tuple(relays), 0)

    # what only Elplek shows stays: the places of the numbers, the notes and the markers
    changed = [line.replace("0;0;" * 6, "7;8;" * 6) for line in back.other_lines]
    own = replace(back, other_lines=(*changed, "}a note", "} )markers( ", "}m;1;2;3;4;5;6"))
    fewer = with_saved_graph(own, COORDINATION, "feeders", relays[1:], 0)
    lines = [line[1:] for line in fewer.other_lines if line[0] == "}"]
    assert lines[2] == "2" and lines[7:] == [
        *("7;8;" * 6,) * 2, "", "a note", " )markers( ", "m;1;2;3;4;5;6"
    ]  # fmt: skip
    assert saved_graphs(without_saved_graph(fewer, COORDINATION, 0)) == ()


def test_the_coordination_graphs_that_elplek_saved() -> None:
    """Elplek 0.9945 read two graphs of the port, and saved them with a third one of its own."""
    path = ROOT / "python-port/reference-cases/sld/coordination_lists.sld"
    diagram = read_sld(path)
    found = [(g.title, _labels(diagram, g.relays), g.missing) for g in saved_graphs(diagram)]
    three = ["rc1", "q1", "em1"]
    own = "port elplek threethree"
    assert found == [("port three", three, 0), ("port one", ["ud1"], 0), (own, three, 0)]

    # the same relays give the lines of Elplek, which has a note, a marker and a line after them
    lines = [line for line in diagram.other_lines if line[0] == "}"]
    note = lines.index("}note of Elplek")
    assert lines[note:] == [
        "}note of Elplek",
        "} )markers( ",
        "}marker 1; I = 50000A; t = 1s; V = 10000V;   ( 1 );-21;-18",
        "} )lines( ",
        "}aa; I = 50000A;   ( 1 );0.01;10.0;-4;0",
    ]
    empty = replace(
        diagram, other_lines=tuple(line for line in diagram.other_lines if line[0] != "}")
    )
    for title, labels in (("port three", three), ("port one", ["ud1"]), (own, three)):
        relays = [_place(diagram, label) for label in labels]
        empty = with_saved_graph(empty, COORDINATION, title, relays)
    again = [line for line in empty.other_lines if line[0] == "}"]
    assert again == [*lines[:note], "}"]

    # saving over a graph keeps what only Elplek shows, and the file stays as it was
    relays = [_place(diagram, label) for label in three]
    assert with_saved_graph(diagram, COORDINATION, own, relays, 2) == diagram
    written = format_sld(diagram).encode("latin-1").splitlines()
    saved = path.read_bytes().splitlines()
    assert saved[1] == b"version 0.9945"
    assert written[:1] + written[2:] == saved[:1] + saved[2:]


def test_deleted_components_leave_the_graphs(demo, overcurrent) -> None:
    pd2, line = (demo.components[_place(demo, name)].identifier for name in ("pd2", "TL1"))
    fewer = without_components(demo, {pd2})
    assert [_labels(demo, g.relays) for g in saved_graphs(fewer)] == [["zm1"], ["zm1"], ["zm6"]]
    fewer = without_components(demo, {line})
    lines = [text for text in fewer.other_lines if text[0] == "\xa4"]
    assert "\xa4" + line not in lines
    second = [text[1:] for text in lines[lines.index("\xa4\xa4", 1) + 3 :]]
    others = [demo.components[_place(demo, name)].identifier for name in ("TL2", "TL3")]
    more = ["7", "0", "8", "0", "9", "2"]
    assert second[:20] == ["1", others[0], "2", "-1", *more, "1", others[1], "2", "0", *more]
    assert second[22:26] == ["5", "-1", "4", pd2] and second[27] == "1"
    zm1 = demo.components[_place(demo, "zm1")].identifier
    titles = [graph.title for graph in saved_graphs(without_components(demo, {zm1}))]
    assert titles == ["T2012.03.04_09:10:30", "pd2 + zm6"]  # none without a relay
    assert without_components(demo, {"another"}) is demo


def test_what_cannot_be_saved(demo, overcurrent) -> None:
    relay = _place(demo, "zm1")
    for title, relays, text in (
        (" ", [relay], "needs a name"),
        ("}x", [relay], "cannot begin"),
        ("x", [], "No relay"),
        ("x", [_place(demo, "TL1")], "Only distance relays"),
    ):
        with pytest.raises(ValueError, match=text):
            with_saved_graph(demo, MHO, title, relays)
    with pytest.raises(ValueError, match="not at a current transformer"):
        with_saved_graph(demo, COORDINATION, "x", [relay])
    relays = [relay for _, group in relays_at_transformers(overcurrent) for relay in group]
    with pytest.raises(ValueError, match="at most 16"):
        with_saved_graph(overcurrent, COORDINATION, "x", (relays * 17)[:17])
