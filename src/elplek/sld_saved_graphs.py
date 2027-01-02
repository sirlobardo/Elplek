"""The graphs that are saved in a diagram: relays shown together, under a title.

Elplek saves three lists of them with the diagram. That of the coordination graph has the
overcurrent relays, each with its current transformer (``Save Relay List``, ``SaveButClick`` in
``relcurr.pas``). Those of the windows of the Mho and of the polygonal distance relays
(``Save/Recall/Delete``, ``TDist.SaveButClick`` in ``distance.pas``) have the relays in the
order in which they were chosen, and the lines and transformers that lead from the first one
to the others.

In the file every line has the flag of its list, and a line of two flags begins a graph:

* coordination, ``}``: the title, the number of relays, the identifiers of each relay and of its
  current transformer, for each relay the six positions of its number on Elplek's graph, and
  then notes, points and lines of that graph;
* distance relays, ``0xA4`` for Mho and ``0x80`` for polygonal ones: a number that tells what the
  next line is, and that line. 0 is the title; 1 a line or transformer, 2 the one before it, -1
  for none, 7 the pair of windings, 8 the color and 9 the width; 4 a relay, 5 the line or
  transformer that it is at the end of; 6 the place of the origin on the screen.

Elplek draws the lines and transformers of the list. The port finds them again from the diagram,
as in `elplek.sld_distance_coordination`, and needs only the relays. It writes them for Elplek,
which has at most six, adds each one in the forward direction only, and knows no impedances and
autotransformers there.

What Elplek has with a graph of the coordination and the port does not show, such as the notes,
stays in the file when the graph is replaced.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field, replace

from .sld import SldComponent, SldDiagram
from .sld_distance_coordination import sld_distance_paths
from .sld_relays import relays_at_transformers

COORDINATION, MHO, POLYGONAL = "coordination", "mho", "polygonal"
_FLAGS = {COORDINATION: "}", MHO: "\xa4", POLYGONAL: "\x80"}
_KINDS = {"Mho distance relay": MHO, "Polygonal distance relay": POLYGONAL}
_LARGEST = 16  # RelayArr, in relcurr.pas
_IMPEDANCES = 6  # gNimped
_NOWHERE = "0;0;" * 6  # the number of a relay is where Elplek puts it
_LINE = "Transmission line/km"
_THREE_WINDING = "Three-winding transformer"
_ALLOWED = (
    _LINE, "Transformator", "Transformator Y D", "Transformator D Y", "Transformator D D",
    _THREE_WINDING,
)  # fmt: skip


@dataclass(frozen=True)
class SavedGraph:
    """A graph and its relays, by their places among the components of the diagram.

    ``number`` is that of the graph among those of its ``kind``. ``missing`` is the number of
    relays that the diagram does not have any more.
    """

    kind: str
    number: int
    title: str
    relays: tuple[int, ...]
    missing: int = 0


@dataclass
class _Coordination:
    """``relays`` has the identifiers of a relay and its transformer, and the positions."""

    title: str = ""
    relays: list[tuple[str, str, str]] = field(default_factory=list)
    rest: list[str] = field(default_factory=lambda: [""])  # an empty note

    @classmethod
    def read(cls, lines: Sequence[str]) -> _Coordination:
        try:
            count = max(int(lines[1]), 0)
        except (IndexError, ValueError):
            count = 0
        if len(lines) < 2 * count + 2:
            count = 0
        named = lines[2 : 2 + 2 * count]
        after = [*lines[2 + 2 * count : 2 + 3 * count]]
        after += [_NOWHERE] * (count - len(after))
        return cls(lines[0] if lines else "", [*zip(named[::2], named[1::2], after)],
                   [*lines[2 + 3 * count :]])  # fmt: skip

    def lines(self) -> list[str]:
        named = [identifier for relay in self.relays for identifier in relay[:2]]
        positions = [relay[2] for relay in self.relays]
        return [self.title, str(len(self.relays)), *named, *positions, *self.rest]

    def identifiers(self) -> list[str]:
        return [relay[0] for relay in self.relays]

    def without(self, removed: Collection[str]) -> None:
        self.relays = [relay for relay in self.relays if not {*relay[:2]} & {*removed}]


@dataclass
class _Distance:
    """``impedances`` has the identifier, the number of the one before and the other data of
    each line or transformer, ``relays`` the identifier and the number of its impedance."""

    title: str = ""
    impedances: list[tuple[str, int, list[tuple[str, str]]]] = field(default_factory=list)
    relays: list[tuple[str, int]] = field(default_factory=list)
    rest: list[tuple[str, str]] = field(default_factory=list)

    @classmethod
    def read(cls, lines: Sequence[str]) -> _Distance:
        found = cls()
        for flag, data in zip(lines[::2], lines[1::2]):
            number = int(data) if data.strip().lstrip("-").isdecimal() else -1
            if flag == "0":
                found.title = data
            elif flag == "1":
                found.impedances.append((data, -1, []))
            elif flag == "2" and found.impedances:
                found.impedances[-1] = (found.impedances[-1][0], number, found.impedances[-1][2])
            elif flag in ("7", "8", "9") and found.impedances:
                found.impedances[-1][2].append((flag, data))
            elif flag == "4":
                found.relays.append((data, -1))
            elif flag == "5" and found.relays:
                found.relays[-1] = (found.relays[-1][0], number)
            else:
                found.rest.append((flag, data))
        return found

    def lines(self) -> list[str]:
        pairs = [("0", self.title)]
        for identifier, before, data in self.impedances:
            pairs += [("1", identifier), ("2", str(before)), *data]
        for identifier, at in self.relays:
            pairs += [("4", identifier), ("5", str(at))]
        return [text for pair in (*pairs, *self.rest) for text in pair]

    def identifiers(self) -> list[str]:
        return [relay[0] for relay in self.relays]

    def without(self, removed: Collection[str]) -> None:
        """Take relays, lines and transformers away; what was behind one is at its beginning."""
        new, kept = {-1: -1}, []
        for number, (identifier, before, data) in enumerate(self.impedances):
            before = new.get(before, -1)
            if identifier in removed:
                new[number] = before
            else:
                new[number] = len(kept)
                kept.append((identifier, before, data))
        self.impedances = kept
        self.relays = [
            (identifier, new.get(at, -1)) for identifier, at in self.relays
            if identifier not in removed
        ]  # fmt: skip


def _read(kind: str, lines: Sequence[str]) -> _Coordination | _Distance:
    return (_Coordination if kind == COORDINATION else _Distance).read(lines)


def _texts(diagram: SldDiagram, kind: str) -> list[list[str]]:
    """The lines of each graph of a kind, without their flags."""
    flag, graphs = _FLAGS[kind], []
    for line in diagram.other_lines:
        if line.startswith(flag * 2):
            graphs.append([])
        elif line.startswith(flag) and graphs:
            graphs[-1].append(line[1:])
    return graphs


def _with_texts(diagram: SldDiagram, kind: str, graphs: Sequence[Sequence[str]]) -> SldDiagram:
    flag = _FLAGS[kind]
    lines = [text for graph in graphs for text in (flag * 2, *(flag + line for line in graph))]
    others = [line for line in diagram.other_lines if not line.startswith(flag)]
    return replace(diagram, other_lines=(*others, *lines))


def saved_graphs(diagram: SldDiagram) -> tuple[SavedGraph, ...]:
    """The graphs of the diagram: those of the coordination, of Mho and of polygonal relays."""
    places = {c.identifier: i for i, c in enumerate(diagram.components) if c.identifier}
    found = []
    for kind in _FLAGS:
        for number, lines in enumerate(_texts(diagram, kind)):
            graph = _read(kind, lines)
            named = graph.identifiers()
            relays = tuple(dict.fromkeys(places[name] for name in named if name in places))
            missing = sum(name not in places for name in named)
            found.append(SavedGraph(kind, number, graph.title, relays, missing))
    return tuple(found)


def _identifier(diagram: SldDiagram, place: int) -> str:
    component = diagram.components[place]
    found = component.identifier
    if not found or sum(c.identifier == found for c in diagram.components) > 1:
        raise ValueError(
            f"{component.label or component.kind} has no identifier of its own in the file"
        )
    return found


def _coordination(diagram: SldDiagram, relays: Sequence[int], old: _Coordination) -> None:
    components = diagram.components
    transformers = {
        relay: transformer for transformer, group in relays_at_transformers(diagram)
        for relay in group
    }  # fmt: skip
    positions = {relay[0]: relay[2] for relay in old.relays}
    old.relays = []
    for place in relays:
        if place not in transformers:
            raise ValueError(f"{components[place].label} is not at a current transformer")
        name = _identifier(diagram, place)
        transformer = _identifier(diagram, transformers[place])
        old.relays.append((name, transformer, positions.get(name, _NOWHERE)))
    if len(old.relays) > _LARGEST:
        raise ValueError(f"Elplek has at most {_LARGEST} relays in a graph")


def _windings(component: SldComponent, impedance: complex) -> str:
    """12, 13 or 23 for the pair of windings, by the reactance between them."""
    if component.kind != _THREE_WINDING:
        return "0"
    size = abs(impedance.imag)
    names = {"12": "X1", "13": "X3", "23": "X2"}
    return min(names, key=lambda pair: abs(float(component[names[pair]]) - size))


def _distance(diagram: SldDiagram, relays: Sequence[int]) -> _Distance:
    """What Elplek adds for the relays: each line or transformer once."""
    result, numbers = _Distance(), {(): -1}
    paths = sld_distance_paths(diagram, relays[0], relays[1:])
    result.relays.append((_identifier(diagram, relays[0]), -1))
    for place, path in zip(relays[1:], paths):
        if path is None:
            raise ValueError(
                f"No line or transformer leads from {diagram.components[relays[0]].label} "
                f"to {diagram.components[place].label}"
            )
        way: tuple[tuple[int, str], ...] = ()
        for step in path.steps:
            component = diagram.components[step.place]
            if component.kind not in _ALLOWED:
                continue
            pair = _windings(component, step.end - step.start)
            longer = (*way, (step.place, pair))
            if longer not in numbers:
                if len(result.impedances) == _IMPEDANCES:
                    break
                numbers[longer] = len(result.impedances)
                data = [("7", pair), ("8", "0"), ("9", "2")]
                name = _identifier(diagram, step.place)
                result.impedances.append((name, numbers[way], data))
            way = longer
        result.relays.append((_identifier(diagram, place), numbers[way]))
    if origin := diagram.components[relays[0]].descriptions[8]:
        result.rest = [("6", origin)]
    return result


def with_saved_graph(
    diagram: SldDiagram, kind: str, title: str, relays: Sequence[int], number: int | None = None
) -> SldDiagram:
    """The diagram with one more graph, or with another one in place of that ``number``.

    ``relays`` are the places of the relays among the components. For distance relays the first
    one is that whose impedances the graph has, and the kind is that of this relay.
    """
    title = title.strip()
    if not title:
        raise ValueError("A graph needs a name")
    if title[0] in _FLAGS.values():
        raise ValueError(f"The name of a graph cannot begin with {title[0]}")
    if not relays:
        raise ValueError("No relay is shown")
    graphs = _texts(diagram, kind)
    if kind == COORDINATION:
        graph = _Coordination.read(graphs[number]) if number is not None else _Coordination()
        _coordination(diagram, relays, graph)
    else:
        if any(diagram.components[place].kind not in _KINDS for place in relays):
            raise ValueError("Only distance relays can be in this graph")
        graph = _distance(diagram, relays)
    graph.title = title
    if number is None:
        graphs.append(graph.lines())
    else:
        graphs[number] = graph.lines()
    return _with_texts(diagram, kind, graphs)


def distance_graph_kind(relay: SldComponent) -> str:
    """The list for the graphs that this distance relay is the first one of."""
    return _KINDS[relay.kind]


def without_saved_graph(diagram: SldDiagram, kind: str, number: int) -> SldDiagram:
    graphs = _texts(diagram, kind)
    del graphs[number]
    return _with_texts(diagram, kind, graphs)


def without_components(diagram: SldDiagram, identifiers: Collection[str]) -> SldDiagram:
    """The diagram with graphs that do not have these components, which are deleted.

    Elplek leaves them there and then cannot recall the graph as it was. A graph whose last
    relay is deleted goes too.
    """
    for kind in _FLAGS:
        graphs = []
        for lines in _texts(diagram, kind):
            if {*lines} & {*identifiers}:
                graph = _read(kind, lines)
                graph.without(identifiers)
                if not graph.relays:
                    continue
                lines = graph.lines()
            graphs.append(lines)
        if graphs != _texts(diagram, kind):
            diagram = _with_texts(diagram, kind, graphs)
    return diagram
