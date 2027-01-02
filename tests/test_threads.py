"""The program solves its networks with one thread; another program keeps its own choice."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from elplek._threads import is_program


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        (["python", "-m", "elplek", "iec", "a.sld"], True),
        (["python", "-X", "utf8", "-m", "elplek.gui"], True),
        (["/usr/bin/python3", "/home/one/.local/bin/pyplek-gui"], True),
        (["/opt/pyplek/pyplek", "info", "a.sld"], True),
        (["pyplek-gui.exe"], True),
        (["python", "study.py", "pyplek"], False),
        (["python", "-m", "pytest", "-m", "elplek"], False),
        (["python", "-c", "import elplek"], False),
        (["python", "-m"], False),
        ([], False),
    ],
)
def test_what_is_the_program(arguments: list[str], expected: bool) -> None:
    assert is_program(arguments) is expected


@pytest.mark.parametrize(("chosen", "expected"), [(None, "1"), ("3", "3")])
def test_the_number_is_there_before_numpy(chosen: str | None, expected: str) -> None:
    script = (
        "import sys, os; sys.orig_argv = ['pyplek']; import elplek;"
        "print(os.environ['OPENBLAS_NUM_THREADS'])"
    )
    environment = {k: v for k, v in os.environ.items() if k != "OPENBLAS_NUM_THREADS"}
    if chosen:
        environment["OPENBLAS_NUM_THREADS"] = chosen
    done = subprocess.run(
        [sys.executable, "-c", script], env=environment, capture_output=True, text=True, check=True
    )
    assert done.stdout.strip() == expected


def test_a_library_changes_nothing() -> None:
    script = "import os, elplek; print(os.environ.get('OPENBLAS_NUM_THREADS'))"
    environment = {k: v for k, v in os.environ.items() if k != "OPENBLAS_NUM_THREADS"}
    done = subprocess.run(
        [sys.executable, "-c", script], env=environment, capture_output=True, text=True, check=True
    )
    assert done.stdout.strip() == "None"
