"""The examples of the documentation run as they are written."""

from __future__ import annotations

import re
import shlex
import shutil
from pathlib import Path

import pytest

from elplek.cli import main

ROOT = Path(__file__).parents[1]
CASE = ROOT / "python-port" / "reference-cases" / "sld" / "relay_coordination.sld"
OPEN_LINE = CASE.with_name("open_line_load_flow.sld")
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]


def _examples(page: Path, language: str) -> list[str]:
    text = page.read_text(encoding="utf-8")
    return re.findall(rf"^```{language}[^\n]*\n(.*?)^```", text, re.DOTALL | re.MULTILINE)


COMMANDS = sorted({
    line.partition("  #")[0].strip()
    for page in PAGES for block in _examples(page, "powershell")
    for line in block.splitlines() if line.startswith("pyplek ")
})  # fmt: skip


@pytest.fixture
def network(tmp_path, monkeypatch) -> None:
    """A folder that is as the examples want it."""
    shutil.copy(CASE, tmp_path / "network.sld")
    for name in ("first-network.sld", "first-relays.sld"):
        shutil.copy(ROOT / "docs" / name, tmp_path)
    (tmp_path / "diagrams").mkdir()
    shutil.copy(CASE, tmp_path / "diagrams")
    place = tmp_path / CASE.relative_to(ROOT).parent
    shutil.copytree(CASE.parent, place, ignore=shutil.ignore_patterns("*.html"))
    monkeypatch.chdir(tmp_path)


@pytest.mark.parametrize("command", COMMANDS)
def test_a_command_of_the_documentation(network, capsys, command: str) -> None:
    if "open-line" in command:
        shutil.copy(OPEN_LINE, "network.sld")
    status = main(shlex.split(command)[1:])
    told = capsys.readouterr()
    assert not status, told.err
    if made := re.search(r"--atp (\S+)|--output (\S+)|write \S+ (\S+)", command):
        assert Path(next(filter(None, made.groups()))).stat().st_size > 1000
    else:
        assert told.out.strip()


@pytest.mark.parametrize(
    "page", [page for page in PAGES if _examples(page, "python")], ids=lambda page: page.stem
)
def test_the_python_of_a_page(network, page: Path) -> None:
    names: dict[str, object] = {}  # an example goes on with what the ones before it have
    for example in _examples(page, "python"):
        exec(compile(example, page.name, "exec"), names)
