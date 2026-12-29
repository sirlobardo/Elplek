"""The text of a release, from its part of the changelog: ``release_notes.py 0.3.0``."""

from __future__ import annotations

import re
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = """## Files

| System | File |
|---|---|
| Windows 10 or later | `pyplek-{0}-windows-setup.exe` |
| Windows 11 on ARM | `pyplek-{0}-windows-arm64-setup.exe` |
| macOS, Apple silicon | `pyplek-{0}-macos-arm64.dmg` |
| macOS, Intel | `pyplek-{0}-macos-x86_64.dmg` |
| Debian, Ubuntu 22.04 or later | `pyplek-{0}-linux-x86_64.deb` |
| other Linux with glibc 2.35 | `pyplek-{0}-linux-x86_64.tar.gz` |
| FreeBSD 14 | `pyplek-{0}-freebsd14.pkg` |
| FreeBSD 15 | `pyplek-{0}-freebsd15.pkg` |
| OpenBSD and others with Python | `pyplek-{0}-py3-none-any.whl` |

The files are not signed, so Windows and macOS warn before the first start. The
[guide](https://github.com/sirlobardo/Elplek/blob/v{0}/docs/getting-started.md#installers) tells how to install
each. The window was used on Windows; on the other systems it was only installed and started by
automatic tests.

pyplek reproduces Elplek, the work of Ilkka Leikkonen, and is not a certified engineering tool."""

# GitHub does not always have a machine for these; a release may come without them.
OPTIONAL = {
    "pyplek-{0}-macos-arm64.dmg": "macOS on Apple silicon",
    "pyplek-{0}-macos-x86_64.dmg": "macOS on Intel",
}
MISSING = """The installer for {0} is missing: it could not be built when this version
was published. pyplek runs there with Python, from the file for "others with Python"."""


def files(version: str, missing: Sequence[str] = ()) -> str:
    """The part about the files, without the rows of those of `OPTIONAL` that are ``missing``."""
    rows = [line for line in FILES.split("\n") if not any(name in line for name in missing)]
    told = "".join(f"\n\n{MISSING.format(OPTIONAL[name])}" for name in missing)
    return "\n".join(rows).replace("\n\nThe files", f"{told}\n\nThe files").format(version)


def notes(version: str, missing: Sequence[str] = ()) -> str:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    found = re.search(
        rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[Unreleased\]:)", text, re.M | re.S
    )
    if found is None:
        raise SystemExit(f"The changelog has nothing about {version}")
    intro, heading, changes = found[1].partition("### ")
    status = "## License\n\n" + (ROOT / "LICENSE-STATUS.txt").read_text(encoding="utf-8").strip()
    whole = "\n\n".join(
        (intro.strip(), status, files(version, missing), (heading + changes).strip())
    )
    # a release shows the end of each line, which the changelog has only for its width
    return re.sub(r"(?<=\S)\n[ ]*(?=[^\s|#-])", " ", whole) + "\n"


def names(version: str) -> list[str]:
    return sorted(re.findall(r"`(pyplek-[^`]+)`", FILES.format(version)))


if __name__ == "__main__":
    version, *folder = sys.argv[1:]
    missing: list[str] = []
    if folder:  # whether it has the files that the text names, and no other ones
        there = sorted(file.name for file in Path(folder[0]).iterdir())
        missing = [name for name in OPTIONAL if name.format(version) not in there]
        without = [name.format(version) for name in missing]
        wanted = [name for name in names(version) if name not in without]
        if there != wanted:
            raise SystemExit(f"Wanted {wanted}, but there are {there}")
    sys.stdout.reconfigure(encoding="utf-8")
    print(notes(version, missing), end="")
