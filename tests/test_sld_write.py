from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

import pytest

from elplek.delphi_format import eng_format, general, remove_spaces
from elplek.sld import parse_sld
from elplek.sld_write import format_sld, write_sld

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "elplek_0995.zip"
REFERENCE_SLD = ROOT / "python-port" / "reference-cases" / "sld"
# Diagrams of Elplek's archive that Elplek saved in versions 0.9878 to 0.9934. autotrafo.sld
# (0.994) is not one: its autotransformer has 8 parameters, and 12 in 0.995.
SAVED_BY_ELPLEK = ("distDemo", "ex3", "faultest", "open")
OLDER = ("beispiel", "elgerd", "GPP", "netdrw", "autotrafo")


def _archive(name: str) -> str:
    with ZipFile(ARCHIVE) as archive:
        return archive.read(f"ELPLEK/{name}.sld").decode("latin-1")


@pytest.mark.parametrize("name", SAVED_BY_ELPLEK)
def test_writes_as_elplek(name: str) -> None:
    """The text is the file that Elplek wrote, but for the version and the 3 I2 setting,
    which Elplek 0.995 always writes after the frequency."""
    original = _archive(name)
    written = format_sld(parse_sld(original))
    lines = original.split("\r\n")
    lines[1] = "version 0.995"
    if "\xa7" not in lines:
        at = lines.index("#") + 2
        lines[at:at] = ["\xa7", "0"]
    assert written == "\r\n".join(lines)


@pytest.mark.parametrize(
    "path",
    [*sorted(REFERENCE_SLD.glob("*.sld")), *OLDER],
    ids=lambda path: getattr(path, "stem", path),
)
def test_reads_back(path: Path | str, tmp_path: Path) -> None:
    """What is written reads back as the same diagram, and is written again the same."""
    text = path.read_text("latin-1") if isinstance(path, Path) else _archive(path)
    diagram = parse_sld(text)
    write_sld(diagram, tmp_path / "written.sld")
    back = parse_sld((tmp_path / "written.sld").read_bytes().decode("latin-1"))
    assert format_sld(back) == format_sld(diagram)
    assert back.version == 0.995
    assert [c.label for c in back.components] == [c.label for c in diagram.components]


def test_older_files() -> None:
    """A load of beispiel.sld (0.977) gets the scenarios of a new load, and a busbar the
    defaults of its parameters, which the reader gives."""
    diagram = parse_sld(_archive("beispiel"))
    back = parse_sld(format_sld(diagram))
    load = back.find("Ld1")
    assert load.sections == ("1 1 1 1",) * 3
    assert len(back.scenarios) == 4
    assert all(len(c.descriptions) == 12 for c in back.components)
    for before, after in zip(diagram.components, back.components, strict=True):
        assert after.parameters == before.parameters


def test_delphi_formats() -> None:
    assert [general(v, 6) for v in (0, 1234567, 999999.6, 0.00005, 0.000001234, -2.5)] == [
        "0", "1.23457E6", "1E6", "0.00005", "1.234E-6", "-2.5",
    ]  # fmt: skip
    assert remove_spaces(15.211111111111114) == "15.2111"
    assert [eng_format(v) for v in (1, 0.5, 2500, 3e-4, 2.5e7, 1e-7)] == [
        "1", "0.5", "2.5e3", "300e-6", "25e6", "1E-7",
    ]  # fmt: skip
