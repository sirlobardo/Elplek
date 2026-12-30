"""The page "Components and parameters" says what the program says and does."""

from __future__ import annotations

import os
import re
import warnings
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from elplek import read_sld  # noqa: E402
from elplek.gui.edit import change_parameter  # noqa: E402
from elplek.gui.parameters import MEANINGS  # noqa: E402
from elplek.gui.study import Study, run_study  # noqa: E402

ROOT = Path(__file__).parents[1]
FILES = ROOT / "python-port" / "reference-cases" / "sld"
PAGE = (ROOT / "docs" / "components.md").read_text(encoding="utf-8")
_ROW = re.compile(r"^\| `([^`]+)` \| ([^|]*) \| ([^|]+) \|(?: ([^|]+) \|)?$")
_SHARED = re.compile(r"A[1-4]|(in_use|oil_air|std_user|curr_factor|time_factor)_[123]")
_OTHERS = {  # that have the table of another one
    "Transformator Y D", "Transformator D Y", "Transformator D D", "Voltmeter",
    "relay (very inverse)", "relay (extremely inverse)", "relay (long time inverse)",
    "Load (current drain)",
}  # fmt: skip


def _tables() -> list[dict[str, tuple[str, str, str]]]:
    """The rows of each table of parameters: unit, meaning and where it is used."""
    tables, rows = [], {}
    for line in [*PAGE.splitlines(), ""]:
        if row := _ROW.match(line):
            rows[row[1]] = row[2].strip(), row[3], row[4] or ""
        elif rows and not line.startswith("|"):
            tables.append(rows)
            rows = {}
    return tables


def _table(kind: str) -> dict[str, tuple[str, str, str]]:
    own = [name for name in MEANINGS[kind] if not _SHARED.fullmatch(name)]
    found = [t for t in _tables() if list(t) == own
             and all(t[n][:2] == MEANINGS[kind][n][::-1] for n in own)]  # fmt: skip
    assert len(found) >= 1, f"the table of {kind} is not that of the program"
    return found[0]


@pytest.mark.parametrize("kind", [k for k in MEANINGS if k not in _OTHERS])
def test_the_tables_are_those_of_the_program(kind) -> None:
    assert _table(kind)


@pytest.mark.parametrize("kind", sorted(_OTHERS))
def test_the_others_are_named(kind) -> None:
    assert kind.lower() in PAGE.lower()


def _values(diagram, study) -> list[complex]:
    phasors = run_study(diagram, study).phasors
    places = [None, *(i for i, c in enumerate(diagram.components) if c.in_use)]
    found = []
    for place in places:
        try:
            shown = phasors.at(place)
        except (KeyError, ValueError, IndexError, TypeError):
            continue
        found += [complex(value) for one in shown for value in one.phases]
    return found


@pytest.mark.parametrize(("name", "kind"), [
    ("lf_yd_earthed_fault.sld", "Generator"),
    ("lf_yd_earthed_fault.sld", "Asynchronous Motor or Generator"),
    ("lf_yd_earthed_fault.sld", "Load"),
    ("lf_yd_earthed_fault.sld", "Feeder"),
    ("open_line_load_flow.sld", "Synch.Motor"),
    ("gai_2021_fig6.sld", "Transmission line/km"),
    ("lf_transformer_connections.sld", "Capacitor"),
    ("belyaeva_example6.sld", "Transformator"),
])  # fmt: skip
def test_a_parameter_changes_only_the_studies_that_the_page_names(name, kind) -> None:
    diagram = read_sld(FILES / name)
    place = next(i for i, c in enumerate(diagram.components) if c.kind == kind and c.in_use)
    table = _table(kind)
    compared = 0
    for word, study in (("load flow", Study("load-flow")), ("dynamic", Study("dynamic", "le")),
                        ("IEC", Study("iec", "le"))):  # fmt: skip
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                before = _values(diagram, study)
            except ValueError:
                continue  # this diagram has no such study
            for parameter, (_, _, used) in table.items():
                if word in used.split(", "):
                    continue
                value = float(diagram.components[place][parameter])
                other = change_parameter(diagram, place, parameter, f"{value * 1.05 or 0.5:.6g}")
                largest = max(map(abs, before))
                assert _values(other, study) == pytest.approx(before, rel=1e-6, abs=1e-6 * largest)
                compared += 1
    assert compared
