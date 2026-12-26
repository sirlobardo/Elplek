from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest

from elplek.bench import CALCULATIONS, benchmark, diagram_paths
from elplek.cli import main

SLD = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases" / "sld"
RELAYS = SLD / "relay_coordination.sld"


def test_every_calculation_is_timed() -> None:
    results = benchmark([RELAYS], repeat=2, warmup=0)
    assert [r.calculation for r in results] == ["read", *CALCULATIONS]
    for result in results:
        assert len(result.times) == 2 and not result.error
        assert 0 < result.fastest <= result.median <= result.slowest


def test_a_refused_calculation_gives_the_reason() -> None:
    results = benchmark([SLD / "lf_two_loads.sld"], ["fault", "load-flow"], repeat=1, warmup=0)
    by_name = {r.calculation: r for r in results}
    assert by_name["fault"].times == ()
    assert "short circuit" in by_name["fault"].error
    assert by_name["load-flow"].times and not by_name["load-flow"].error


def test_folders_give_their_diagrams() -> None:
    paths = diagram_paths([SLD, RELAYS])
    assert paths[-1] == RELAYS
    assert len(paths) == 1 + len(list(SLD.glob("*.sld")))


@pytest.mark.parametrize(
    ("arguments", "message"),
    [(dict(calculations=["nothing"]), "unknown calculation"), (dict(repeat=0), "repeat")],
)
def test_wrong_arguments(arguments, message) -> None:
    with pytest.raises(ValueError, match=message):
        benchmark([RELAYS], **arguments)


def test_command(capsys) -> None:
    status = main(["bench", str(RELAYS), "--calc", "iec,z012", "--repeat", "2", "--csv"])
    rows = list(csv.reader(io.StringIO(capsys.readouterr().out)))
    assert status == 0
    assert rows[0][:4] == ["file", "calculation", "runs", "median (ms)"]
    assert [row[1] for row in rows[1:]] == ["read", "iec", "z012"]
    assert all(row[2] == "2" and float(row[3]) > 0 for row in rows[1:])
