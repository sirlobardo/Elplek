"""The text of a release and the files that it must have."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "packaging" / "release_notes.py"
ENDINGS = (
    "windows-setup.exe windows-arm64-setup.exe macos-arm64.dmg macos-x86_64.dmg linux-x86_64.deb "
    "linux-x86_64.tar.gz freebsd14.pkg freebsd15.pkg py3-none-any.whl"
).split()


def _notes(folder: Path, without: str = "") -> subprocess.CompletedProcess:
    for ending in ENDINGS:
        if ending != without:
            (folder / f"pyplek-0.3.4-{ending}").touch()
    command = [sys.executable, str(SCRIPT), "0.3.4", str(folder)]
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=60)


def test_a_release_with_all_files_names_them(tmp_path: Path) -> None:
    done = _notes(tmp_path)
    assert done.returncode == 0
    assert all(f"`pyplek-0.3.4-{ending}`" in done.stdout for ending in ENDINGS)
    assert "is missing: it could not be built" not in done.stdout


def test_only_the_installer_for_macos_on_intel_may_be_missing(tmp_path: Path) -> None:
    done = _notes(tmp_path, "macos-x86_64.dmg")
    assert done.returncode == 0
    assert "macos-x86_64.dmg" not in done.stdout
    assert "The installer for macOS on Intel is missing" in done.stdout


@pytest.mark.parametrize("ending", ["windows-setup.exe", "macos-arm64.dmg", "freebsd14.pkg"])
def test_a_release_needs_the_other_files(tmp_path: Path, ending: str) -> None:
    done = _notes(tmp_path, ending)
    assert done.returncode != 0
    assert done.stdout == ""
