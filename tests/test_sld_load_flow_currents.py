"""The currents of current transformers in a load flow, against the files Elplek exported."""

from __future__ import annotations

import re
import warnings
from cmath import rect
from dataclasses import replace
from math import radians
from pathlib import Path
from zipfile import ZipFile

import pytest

from elplek import parse_sld, read_sld, solve_sld_load_flow
from elplek.sld_load_flow_currents import sld_load_flow_current

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "python-port" / "reference-cases"


@pytest.mark.parametrize(
    ("name", "count"), [("ex3", 51), ("beispiel", 16), ("GPP", 14), ("autotrafo", 2)]
)
def test_the_currents_are_those_of_elplek(name: str, count: int) -> None:
    export = CASES / "exports" / f"dynamic_{name.lower()}_output_voltages.txt"
    with ZipFile(ROOT / "elplek_0995.zip") as archive:
        diagram = parse_sld(archive.read(f"ELPLEK/{name}.sld").decode("latin-1"))
    result = solve_sld_load_flow(diagram, calculation="output_voltages")
    rows = re.findall(
        r"^(\S+) +([\d.E+-]+) +(-?[\d.]+) ", export.read_text(encoding="latin-1"), re.MULTILINE
    )
    assert len(rows) == count
    for label, size, angle in rows:
        expected = rect(float(size), radians(float(angle)))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # the reversed current of an autotransformer
            current = sld_load_flow_current(result, label)
        assert abs(current - expected) <= max(2e-3 * abs(expected), 1e-3), label


def test_other_components_measure_nothing() -> None:
    result = solve_sld_load_flow(read_sld(CASES / "sld" / "relay_coordination.sld"))
    with pytest.raises(KeyError):
        sld_load_flow_current(result, "T1")


@pytest.mark.parametrize(("symbol", "sign"), [("CurrTrafo_r_img", 1), ("CurrTrafo_l_img", -1)])
def test_the_middle_of_a_line_gives_out_current(symbol, sign) -> None:
    """A load at the middle of a line, with a current transformer in place of the wire to it."""
    diagram = read_sld(CASES / "sld" / "lf_transformer_connections.sld")
    others = read_sld(CASES / "sld" / "relay_coordination.sld").components
    transformer = next(c for c in others if c.kind == "Current Transformer")
    place = next(i for i, c in enumerate(diagram.components) if c.label == "Ld3") - 1
    assert diagram.components[place].kind == "wire"
    components = list(diagram.components)
    components[place] = replace(
        transformer, symbol=symbol, label="CTM", left=560, top=188, width=32, height=20
    )
    result = solve_sld_load_flow(replace(diagram, components=tuple(components)))
    (load,) = result["Ld3"].currents
    assert abs(load) > 28
    assert sld_load_flow_current(result, "CTM") == pytest.approx(sign * load, abs=2e-3)
