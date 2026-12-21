from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest

from elplek.check import FAILED, PASSED, check, comparators, reference_cases
from elplek.cli import main

CASES = Path(__file__).resolve().parents[1] / "python-port" / "reference-cases"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "compare_agrees.py").write_text(
        "import elplek\nprint('first')\nprint('all agree')\n", encoding="utf-8"
    )
    (tmp_path / "compare_differs.py").write_text(
        "print('calculated')\nassert 1 == 2, 'too far'\n", encoding="utf-8"
    )
    (tmp_path / "compare_slow.py").write_text(
        "import time\ntime.sleep(30)\n", encoding="utf-8"
    )
    (tmp_path / "helper.py").write_text("raise SystemExit(1)\n", encoding="utf-8")
    return tmp_path


def test_the_checkouts_comparators_are_found() -> None:
    assert reference_cases() == CASES
    assert len(comparators(CASES)) == len(list(CASES.glob("compare_*.py")))
    assert [s.name for s in comparators(CASES, ["RELAY_GROUPS"])] == [
        "compare_sld_relay_groups.py"
    ]


def test_status_and_last_line(folder: Path) -> None:
    results = {r.name: r for r in check(folder, timeout=2)}
    assert sorted(results) == ["agrees", "differs", "slow"]
    assert (results["agrees"].status, results["agrees"].line) == (PASSED, "all agree")
    assert results["differs"].status == FAILED
    assert results["differs"].line == "AssertionError: too far"
    assert "calculated" in results["differs"].output
    assert results["slow"].status == FAILED and results["slow"].line == "no result in 2 s"


def test_a_folder_without_comparators(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        reference_cases(tmp_path)


def test_command(capsys, folder: Path) -> None:
    status = main(["check", str(CASES), "-k", "relay_groups", "--csv"])
    rows = list(csv.reader(io.StringIO(capsys.readouterr().out)))
    assert status == 0
    assert rows[1][:2] == ["sld_relay_groups", "passed"]
    assert rows[1][3] == "18 readings agree with Elplek"
    status = main(["check", str(folder), "-k", "agrees", "differs", "--verbose"])
    out = capsys.readouterr().out
    assert status == 1
    assert "1 passed, 1 failed" in out and "== differs\ncalculated" in out
