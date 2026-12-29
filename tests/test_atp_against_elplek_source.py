"""The ATP export beside Elplek's own source, with more data than its files have.

``pascal_source`` runs ``Trafo3WATP``, ``MutualLineATP`` with ``WriteATPline``, and
``GetSMotPar`` as they are in ``elpleksource.zip``. The formats of the numbers and the names of
the nodes are the port's; `test_sld_atp` compares them with files that Elplek wrote.
"""

from __future__ import annotations

import random
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from pascal_source import SOURCE, Record, constants, procedure, single
from test_sld_atp import without_coupling

from elplek.sld import SldDiagram, read_sld
from elplek.sld_atp import (
    _Export,
    _motor_parameters,
    _neutral_name,
    node_names,
    six_char,
    six_signed_char,
)
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases" / "sld"
pytestmark = pytest.mark.skipif(not SOURCE.exists(), reason="only in the repository")
THREE_WINDING, MUTUAL = "Three-winding transformer", "Mutual impedance"


class Changing:
    """A function in the place of a procedure that changes the arguments ``results``."""

    def __init__(self, function, *results: int) -> None:
        self.function, self.results = function, results

    def __call__(self, *arguments):
        return self.function(*arguments)


class Component:
    """What the procedures ask of a component of Elplek."""

    def __init__(self, export: _Export, place: int) -> None:
        self.component, self.nodes = export.diagram.components[place], export.nodes[place]
        # Trafo3wimp guesses the no-load current from the phase voltage
        voltage = max(self.getpar(1, 0), 0) / 3**0.5
        self.var2_s = single(max(0.002 * voltage**0.5, 0.04))

    def getpar(self, place, _):
        return single(self.component.parameters[place - 1])

    def getvar(self, *_):
        return 1.0

    def getnode(self, place, *_):
        return self.nodes[place - 1]

    def getlabel(self, *_):
        """The label is given."""


def _changed(diagram: SldDiagram, place: int, values: dict[int, float]) -> SldDiagram:
    components = list(diagram.components)
    parameters = list(components[place].parameters)
    for index, value in values.items():
        parameters[index - 1] = value
    components[place] = replace(components[place], parameters=tuple(parameters))
    return replace(diagram, components=tuple(components))


def _others() -> dict:
    return {
        **constants("elplex.pas"), **constants("utildef.pas"), **constants("imagodef.pas"),
        "sixchar": six_char, "sixsignedchar": six_signed_char, "gmutualmax": 8,
        "tpedat": lambda data: data, "tpcompset": lambda data: data,
    }  # fmt: skip


def _data(export: _Export, place: int) -> SimpleNamespace:
    lines: list[str] = []
    return SimpleNamespace(
        ipset=SimpleNamespace(appl_hz=export.frequency), pcomp=Component(export, place),
        pilist=SimpleNamespace(add=lines.append), branch=0, lines=lines,
    )  # fmt: skip


def _places(kind: str) -> list[tuple[SldDiagram, int]]:
    diagrams = [read_sld(path) for path in sorted(CASES.glob("*.sld"))]
    return [
        (diagram, place)
        for diagram in diagrams
        for place, c in enumerate(diagram.components)
        if c.kind == kind and c.in_use
    ]


def _without_zero_sequence(lines: list[str]) -> list[str]:
    """The lines without the neutrals and what is between them and earth."""
    marks = [n for n, line in enumerate(lines) if "earthing impedance of trafo" in line]
    kept = [line for n, line in enumerate(lines) if n not in marks and n - 1 not in marks]
    return [
        line[:8] + " " * 6 + line[14:] if line[8:10] in ("XX", "  ") and line[0] == " " else line
        for line in kept
    ]


def _as_in_elplek(lines: list[str], theirs: list[str], delta: bool) -> list[str]:
    """The port's lines with Elplek's 1e-5 ohm for a negative reactance, and its R3 of a delta."""
    result = list(lines)
    for number in (4, 5, 6):
        if "-" in lines[number][32:33] and theirs[number][32:38] == "1.0E-5":
            result[number] = result[number][:32] + "1.0E-5" + result[number][38:]
    if delta:
        ours, other = (float(line[26:32]) for line in (lines[6], theirs[6]))
        assert ours == pytest.approx(3 * other, abs=2e-3, rel=2e-3)
        result[6] = result[6][:26] + theirs[6][26:32] + result[6][32:]
    return result


def test_three_winding_transformers() -> None:
    """All lines where Z0 is Z, and otherwise those that the zero sequence does not change:
    Elplek takes the ratios of the pairs of windings for single windings."""
    known = {
        "nodenames": Changing(lambda node, *_: node_names(node), 1, 2, 3),
        "neutralname": Changing(lambda node, r, x, _: _neutral_name(node, r, x), 3),
    }
    chosen = random.Random(3)
    names = SLD_PARAMETERS[THREE_WINDING][0]
    numbers = {name: names.index(name) + 1 for name in names}
    compared = whole = 0
    for original, place in _places(THREE_WINDING):
        label = original.components[place].label
        others = _others() | {"lbl": label}
        reference = procedure("Trafo3WATP", "atp.pas", known, others)
        for turn in range(40):
            values = {}
            if turn:
                values = {
                    numbers[name]: chosen.choice((0.0, chosen.uniform(-1, 9)))
                    for name in ("X1", "X2", "X3", "R1", "R2", "R3")
                    + ("R1g", "X1g", "R2g", "X2g", "R3g", "X3g")
                } | {numbers[f"Z0_{n}"]: chosen.choice((-1.0, 0.0, 0.5, 1.0, 3.0))
                     for n in (12, 13, 23)}  # fmt: skip
                values[numbers["type"]] = chosen.choice((1.0, 2.0))
            export = _Export(_changed(original, place, values), None)  # type: ignore[arg-type]
            export.three_winding(place)
            data = _data(export, place)
            reference.run(data, lbl=label)
            mine, theirs = export.lists.impedances, data.lines
            unit = _changed(original, place, values).components[place]
            mine = _as_in_elplek(mine, theirs, unit["type"] == 2)
            # Elplek writes 0 for a negative earthing impedance of windings 2 and 3
            lost = any(unit[name] < 0 for name in ("R2g", "X2g", "R3g", "X3g"))
            if lost or any(unit[f"Z0_{n}"] not in (-1, 0, 1) for n in (12, 13, 23)):
                mine, theirs = _without_zero_sequence(mine), _without_zero_sequence(theirs)
            else:
                whole += 1
            _same(mine, theirs)
            compared += 1
    assert compared == 480
    assert whole > 60


def _same(mine: list[str], theirs: list[str]) -> None:
    """The same lines, but for the last digit where Elplek's single precision is at a tie."""
    assert len(mine) == len(theirs)
    for ours, elplek in zip(mine, theirs, strict=True):
        if ours == elplek:
            continue
        assert ours[:26] == elplek[:26] and len(ours) == len(elplek), (ours, elplek)
        for start in range(26, len(ours), 6):
            one, other = ours[start : start + 6], elplek[start : start + 6]
            if one != other:
                assert float(one) == pytest.approx(float(other), rel=2e-3), (ours, elplek)


def test_mutual_impedances() -> None:
    others = _others()
    compared = 0
    for diagram, place in _places(MUTUAL):
        # with mutual impedances the port writes the lines as one circuit, unlike Elplek
        components = list(diagram.components)
        components[place] = without_coupling(components[place])
        diagram = replace(diagram, components=tuple(components))
        export = _Export(diagram, None)  # type: ignore[arg-type]
        export.mutual_lines(place)
        data = _data(export, place)
        label = diagram.components[place].label

        def names(_, terminal, *_rest, export=export, place=place):
            return (0, *export.phase_names(place, terminal - 1))

        write = procedure(
            "WriteATPline", "atp.pas", {"phasenames": Changing(names, 3, 4, 5, 6)}, others
        )
        known = {
            "writeatpline": Changing(lambda *a, w=write, n=label: w.run(*a, lbl=n) and None),
            "getmutuallinepar": procedure("GetMutualLinePar", "elplex.pas", None, others),
        }
        procedure("MutualLineATP", "atp.pas", known, others).run(data)
        _same(export.lists.impedances, data.lines)
        compared += len(data.lines) // 4
    assert compared > 40


def test_synchronous_motors_with_data_out_of_order() -> None:
    file = "shortcir.pas"
    others = _others() | constants(file) | {
        "phaseangle": lambda *_: 0.0, "appendtxtif": lambda *_: "",
        "tpcompset": lambda _: Record(),
    }  # fmt: skip
    readers = ("ReadSMotReact", "ReadSMotqPar")
    known = {name.lower(): procedure(name, file, None, others) for name in readers}
    reference = procedure("GetSMotPar", file, known, others)
    diagram, place = _places("Synch.Motor")[0]
    chosen = random.Random(7)
    count = len(diagram.components[place].parameters)
    for _ in range(2000):
        given = {
            number: chosen.choice((-1.0, 0.0, 0.005, 0.5, 1.0, 1.5, 3.0))
            for number in range(1, count + 1)
        }
        export = _Export(_changed(diagram, place, given), None)  # type: ignore[arg-type]
        component = Component(export, place)
        component.getipset = lambda *_: 0  # type: ignore[attr-defined]
        theirs = Record()
        reference.run(component, False, theirs)
        mine = _motor_parameters(component.component, 50.0)
        fields = ("rs", "xd", "xdd", "xd2d", "xqd", "xq2d", "tdd", "td2d", "tqd", "tq2d")
        assert [getattr(mine, name) for name in fields] == pytest.approx(
            [getattr(theirs, name) for name in fields], rel=1e-6
        ), given
