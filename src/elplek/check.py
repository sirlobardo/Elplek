"""The comparisons of the port with Elplek's own results, for ``pyplek check``.

The comparators are the ``compare_*.py`` scripts of ``python-port/reference-cases``:
each one calculates a case with the port and compares it with what Elplek 0.995 wrote
or showed for it, and ends with an error when a difference passes its limit. `check`
runs each one in its own Python process, several at a time, and keeps its status, its
time and the last line it wrote.

The comparators are not part of the installed package: `reference_cases` finds them in
a checkout of the repository.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

PASSED, FAILED = "passed", "failed"


@dataclass(frozen=True)
class CheckResult:
    """One comparator: its status, its time in seconds and the last line it wrote."""

    script: Path
    status: str
    seconds: float
    line: str
    output: str

    @property
    def name(self) -> str:
        return self.script.stem.removeprefix("compare_")


def reference_cases(folder: str | Path | None = None) -> Path:
    """The folder of the comparators: the one given, or that of this checkout."""
    if folder is not None:
        candidates = [Path(folder)]
    else:
        here = Path(__file__).resolve().parents[2]
        candidates = [here / "python-port" / "reference-cases",
                      Path.cwd() / "python-port" / "reference-cases",
                      Path.cwd() / "reference-cases"]  # fmt: skip
    for candidate in candidates:
        if candidate.is_dir() and any(candidate.glob("compare_*.py")):
            return candidate
    raise FileNotFoundError(
        f"no compare_*.py in {candidates[0]}; give the reference-cases folder of a checkout"
    )


def comparators(folder: Path, only: Iterable[str] = ()) -> list[Path]:
    """The comparators of the folder whose names have one of the texts of ``only``."""
    only = [text.lower() for text in only]
    return [
        script
        for script in sorted(folder.glob("compare_*.py"))
        if not only or any(text in script.stem.lower() for text in only)
    ]


def _last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def _run(script: Path, timeout: float) -> CheckResult:
    package = str(Path(__file__).resolve().parents[1])
    environment = dict(os.environ, PYTHONIOENCODING="utf-8")
    environment["PYTHONPATH"] = os.pathsep.join(
        filter(None, (package, environment.get("PYTHONPATH")))
    )
    start = perf_counter()
    try:
        done = subprocess.run(
            [sys.executable, script.name],
            cwd=script.parent,
            env=environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return CheckResult(script, FAILED, perf_counter() - start,
                           f"no result in {timeout:g} s", "")  # fmt: skip
    seconds = perf_counter() - start
    out = done.stdout.decode("utf-8", "replace")
    err = done.stderr.decode("utf-8", "replace")
    if done.returncode != 0:
        return CheckResult(script, FAILED, seconds, _last_line(err) or _last_line(out),
                           out + err)  # fmt: skip
    return CheckResult(script, PASSED, seconds, _last_line(out), out + err)


def check(
    folder: str | Path | None = None,
    only: Iterable[str] = (),
    *,
    jobs: int | None = None,
    timeout: float = 600.0,
) -> list[CheckResult]:
    """Run the comparators, ``jobs`` at a time (as many as processors by default)."""
    scripts = comparators(reference_cases(folder), only)
    jobs = max(1, jobs or os.cpu_count() or 1)
    with ThreadPoolExecutor(jobs) as pool:
        return list(pool.map(lambda script: _run(script, timeout), scripts))


__all__ = [
    "FAILED",
    "PASSED",
    "CheckResult",
    "check",
    "comparators",
    "reference_cases",
]
