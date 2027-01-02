"""One and two open lines between three generators, without and with a terminating star.

open_line_generators_star.sld was written by the port. G1 is on one side of the open line and
G2, two parallel units, and G3 behind a Y-D transformer are on the other; G3 is not earthed.
The current transformers CO1 and CO2 have nothing but the open line on their first side. Elplek
0.9945 calculated the cases, with the star and its earthing taken out of use or dragged from
bus B to bus C on the screen; the file was not saved.
`exports/open_line_generators_star_reports.txt` has the reports. The port's values were written
down before each reading, and the port was not changed.

In the file the star is on bus B, where the open line ends. Elplek's equations are singular
there: both give the voltage of the bus, and nothing tells their currents apart. It shows
megaamperes, and current in open phases.
"""

from __future__ import annotations

import re
import sys
from cmath import rect
from dataclasses import replace
from math import radians
from pathlib import Path

import pytest

import elplek.sld_load_flow as sld_load_flow
from elplek import solve_sld_load_flow
from elplek.sld import SldDiagram, read_sld
from elplek.sld_open_line import solve_sld_open_line_fault
from elplek.sld_symbols import SLD_PARAMETERS

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"
sys.path.insert(0, str(CASES))
from compare_sld_dynamic_ex3 import flow_current  # noqa: E402

CURRENT_TRANSFORMERS = ["CF", "CG1", "CT", "CO1", "CO2", "CG2", "CY", "CS"]
STAR = "Terminating Star"
NEUTRAL = (400, 232)  # of the star, where its earthing is
TO_BUS_C = 80  # to the right
SHOWN_AS_ZERO = 0.1  # A, ``smalcur`` of ``OutputCurrents``
RELATIVE = 2e-5  # of the largest current of the report
Currents = dict[str, list[complex]]


def _reports() -> dict[str, dict[str, list[str]]]:
    path = CASES / "exports" / "open_line_generators_star_reports.txt"
    parts = re.split(r"^== (.+)\n", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
    result = {}
    for case, text in zip(parts[1::2], parts[2::2], strict=True):
        rows = [row.split() for row in text.splitlines() if re.match(r"C[A-Z]\d? ", row)]
        assert [row[0] for row in rows] == CURRENT_TRANSFORMERS
        assert ("Two open lines" in text) == case.endswith("2 open")
        assert ("Load flow" in text) == case.endswith("load flow")
        result[case] = {label: shown for label, *shown in rows}
    return result


REPORTED = _reports()
SINGULAR = [case for case in REPORTED if case.startswith("star at B")]
LOAD_FLOW = "no star, load flow"
COMPARED = [case for case in REPORTED if case not in (*SINGULAR, LOAD_FLOW)]


def _diagram(star: str) -> SldDiagram:
    diagram = read_sld(CASES / "sld" / "open_line_generators_star.sld")
    components = []
    for component in diagram.components:
        if component.kind == STAR or NEUTRAL in component.points:
            if star == "no star":
                component = replace(component, in_use=False)
            elif star == "star at C":
                component = replace(component, left=component.left + TO_BUS_C)
        components.append(component)
    return replace(diagram, components=tuple(components))


def _currents(diagram: SldDiagram, case: str) -> Currents:
    _, state, *opened = case.split(", ")
    flow = None if state == "nominal" else solve_sld_load_flow(diagram)
    if opened:
        result = solve_sld_open_line_fault(diagram, int(opened[0][0]), load_flow=flow)
        return {label: list(result.currents(label)) for label in CURRENT_TRANSFORMERS}
    return {
        label: [rect(size, radians(angle)) for size, angle in flow_current(diagram, flow, label)]
        for label in CURRENT_TRANSFORMERS
    }


def _agrees(mine: Currents, rows: dict[str, list[str]]) -> bool:
    largest = max(abs(current) for phases in mine.values() for current in phases)
    for label, shown in rows.items():
        parts = [part for current in mine[label] for part in (current.real, current.imag)]
        for value, digits in zip(parts, shown, strict=True):
            half = SHOWN_AS_ZERO if digits == "0" else 10.0 ** -len(digits.partition(".")[2]) / 2
            if abs(value - float(digits)) > half + RELATIVE * largest:
                return False
    return True


@pytest.mark.parametrize("case", COMPARED)
def test_the_currents_are_those_of_elplek(case: str) -> None:
    assert _agrees(_currents(_diagram(case.split(", ")[0]), case), REPORTED[case])


def test_the_load_flow_without_the_conductances_of_elplek(monkeypatch) -> None:
    """The port leaves out what Elplek connects to the ends of a closed "Open line fault".

    ``OpenLineMat`` has 2 uS to earth at the first end and -2 uS at the second one, 0.023 A at
    20 kV. With them all currents agree; without them three differ by up to 0.026 A.
    """
    diagram = _diagram("no star")
    mine = _currents(diagram, LOAD_FLOW)
    assert not _agrees(mine, REPORTED[LOAD_FLOW])
    for label, shown in REPORTED[LOAD_FLOW].items():
        parts = [part for current in mine[label] for part in (current.real, current.imag)]
        assert parts == pytest.approx([float(digits) for digits in shown], abs=0.053)

    closed = sld_load_flow._add_closed_line

    def with_conductances(network, component, terminals) -> None:
        closed(network, component, terminals)
        for end, admittance in zip(terminals, (2e-6, -2e-6), strict=True):
            network.add_shunt(sld_load_flow.Shunt(end, admittance, component.label))

    monkeypatch.setattr(sld_load_flow, "_add_closed_line", with_conductances)
    assert _agrees(_currents(diagram, LOAD_FLOW), REPORTED[LOAD_FLOW])


@pytest.mark.parametrize("case", SINGULAR)
def test_a_star_at_the_end_of_the_open_line(case: str) -> None:
    """What leaves CO1 comes to CO2, and nothing flows in the open phases; not so in Elplek."""
    mine = _currents(_diagram("star at B"), case)
    opened = int(case.split(", ")[-1][0])
    assert mine["CO2"] == pytest.approx([-current for current in mine["CO1"]])
    assert mine["CO2"][3 - opened :] == pytest.approx([0] * opened, abs=1e-6)
    shown = [float(digits) for digits in REPORTED[case]["CO2"]]
    assert abs(complex(*shown[4:])) > 1000


@pytest.mark.parametrize(
    ("label", "name"),
    [("G1", "X2"), ("G2", "X2"), ("G3", "X2"), ("G1", "X0"), ("G2", "X0"), ("G2", "paral")],
)
def test_each_value_of_the_generators_counts(label: str, name: str) -> None:
    """A tenth more, or a third unit, does not agree any more."""
    diagram = _diagram("no star")
    generator = diagram.find(label)
    values = list(generator.parameters)
    place = SLD_PARAMETERS[generator.kind][0].index(name)
    values[place] = 3 if name == "paral" else 1.1 * values[place]
    changed = replace(
        diagram,
        components=tuple(
            replace(c, parameters=tuple(values)) if c is generator else c
            for c in diagram.components
        ),
    )
    case = "no star, nominal, 1 open"
    assert not _agrees(_currents(changed, case), REPORTED[case])
