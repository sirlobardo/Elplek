"""Build and try the installer of pyplek for the system where this runs.

    python -m pip install ".[gui]" pyinstaller pillow
    python packaging/build.py

The results are in ``dist``: a setup program for Windows, a disk image for macOS, and a Debian
package and an archive for Linux. For Windows it also needs Inno Setup; ``--folder`` stops
before the installer, with the programs in ``dist/pyplek``.
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD, DIST = ROOT / "build", ROOT / "dist"
DIAGRAM = ROOT / "python-port/reference-cases/sld/relay_coordination.sld"
SYSTEM = platform.system()
EXE = ".exe" if SYSTEM == "Windows" else ""


def run(*command: str | Path) -> None:
    print(">", *command, flush=True)
    subprocess.run([str(word) for word in command], check=True, cwd=ROOT)


def version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    return re.search(r'^version = "(.+)"', text, re.MULTILINE)[1]


def draw_icon() -> None:
    """The drawings of the program, of its files and of the setup program as images."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PIL import Image
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    application = QGuiApplication([])
    BUILD.mkdir(exist_ok=True)
    drawings = {
        "pyplek": "src/elplek/gui/icon.svg",
        "diagram": "packaging/diagram.svg",
        "setup": "packaging/setup.svg",
    }
    for name, drawing in drawings.items():
        image = QImage(1024, 1024, QImage.Format.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        QSvgRenderer(str(ROOT / drawing)).render(painter)
        painter.end()
        image.save(str(BUILD / f"{name}.png"))
    del application
    sizes = [(size, size) for size in (16, 24, 32, 48, 64, 128, 256)]
    for name in drawings:
        Image.open(BUILD / f"{name}.png").save(BUILD / f"{name}.ico", sizes=sizes)


def try_programs(folder: Path) -> None:
    """Whether they calculate and open a diagram where Python is not used."""
    command = [str(folder / f"pyplek{EXE}"), "fault", str(DIAGRAM), "--type", "le", "--ct"]
    own = [sys.executable, "-m", "elplek.cli", *command[1:]]
    environment = {**os.environ, "PYTHONUTF8": "1"}
    found, wanted = (
        subprocess.run(words, check=True, capture_output=True, env=environment, cwd=BUILD).stdout
        for words in (command, own)
    )
    if not found or found != wanted:
        raise SystemExit("The packed command does not calculate what this Python does.")
    shown, installed = (
        subprocess.run([*words, "--version"], check=True, capture_output=True, cwd=BUILD).stdout
        for words in (command[:1], own[:3])
    )
    if shown != installed or not shown.split()[1:]:
        raise SystemExit("The packed command does not tell its version.")
    environment["QT_QPA_PLATFORM"] = "offscreen"
    window = subprocess.Popen(
        [folder / f"pyplek-gui{EXE}", DIAGRAM], stderr=subprocess.PIPE, env=environment, cwd=BUILD
    )
    time.sleep(8)
    ended = window.poll() is not None
    window.kill()
    errors = window.communicate()[1].decode(errors="replace")
    if ended or "Traceback" in errors:
        raise SystemExit(f"The packed window does not stay open.\n{errors}")
    print("The packed programs work.", flush=True)


def windows_installer(name: str) -> None:
    places = [shutil.which("iscc")]
    for variable in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = Path(os.environ.get(variable, ""))
        places += [base / part / "ISCC.exe" for part in ("Inno Setup 6", "Programs/Inno Setup 6")]
    compiler = next((place for place in places if place and Path(place).is_file()), None)
    if compiler is None:
        raise SystemExit("Inno Setup is not installed: https://jrsoftware.org/isinfo.php")
    arm = platform.machine() == "ARM64"  # of this Python, whose programs were packed
    system, allowed = ("windows-arm64", "arm64") if arm else ("windows", "x64compatible")
    run(compiler, "/Qp", f"/DVersion={name}", f"/DSystem={system}", f"/DAllowed={allowed}",
        ROOT / "packaging" / "pyplek.iss")  # fmt: skip


def mac_installer(name: str) -> None:
    image = BUILD / "image"
    shutil.rmtree(image, ignore_errors=True)
    image.mkdir()
    run("ditto", DIST / "pyplek.app", image / "pyplek.app")
    (image / "Applications").symlink_to("/Applications")
    result = DIST / f"pyplek-{name}-macos-{platform.machine()}.dmg"
    run("hdiutil", "create", "-volname", "pyplek", "-srcfolder", image, "-ov",
        "-format", "UDZO", result)  # fmt: skip


def linux_installers(name: str) -> None:
    label = f"pyplek-{name}-linux-{platform.machine()}"
    run("tar", "-C", DIST, "-czf", DIST / f"{label}.tar.gz", "pyplek")
    root = BUILD / "deb"
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(DIST / "pyplek", root / "opt/pyplek", symlinks=True)
    for folder in ("DEBIAN", "usr/bin", "usr/share/applications",
                   "usr/share/icons/hicolor/scalable/apps"):  # fmt: skip
        (root / folder).mkdir(parents=True)
    for program in ("pyplek", "pyplek-gui"):
        (root / "usr/bin" / program).symlink_to(f"/opt/pyplek/{program}")
    drawing = root / "usr/share/icons/hicolor/scalable/apps/pyplek.svg"
    shutil.copyfile(ROOT / "src/elplek/gui/icon.svg", drawing)
    (root / "usr/share/applications/pyplek.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=pyplek\n"
        "Comment=Short circuits, load flows and relays of Elplek diagrams\n"
        "Exec=pyplek-gui %f\nIcon=pyplek\nCategories=Science;Engineering;\n",
        encoding="utf-8",
    )
    machine = subprocess.run(["dpkg", "--print-architecture"], capture_output=True, check=True)
    (root / "DEBIAN/control").write_text(
        f"Package: pyplek\nVersion: {name}\nArchitecture: {machine.stdout.decode().strip()}\n"
        "Maintainer: pyplek <https://github.com/sirlobardo/Elplek/issues>\n"
        "Section: science\nPriority: optional\n"
        "Depends: libc6, libegl1, libgl1, libxkbcommon0, libdbus-1-3, libfontconfig1, "
        "libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-shape0, "
        "libxcb-xinerama0\n"
        "Homepage: https://github.com/sirlobardo/Elplek\n"
        "Description: Python port of Elplek 0.995\n"
        " Calculates short circuits, load flows and relays of Elplek diagrams.\n",
        encoding="utf-8",
    )
    run("dpkg-deb", "--root-owner-group", "--build", root, DIST / f"{label}.deb")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    parser.add_argument("--folder", action="store_true", help="stop before the installer")
    arguments = parser.parse_args()
    draw_icon()
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN",
        "--distpath", DIST, "--workpath", BUILD / "pyinstaller",
        ROOT / "packaging" / "pyplek.spec")  # fmt: skip
    mac = SYSTEM == "Darwin"
    try_programs(DIST / "pyplek.app/Contents/MacOS" if mac else DIST / "pyplek")
    if not arguments.folder:
        make = {"Windows": windows_installer, "Darwin": mac_installer, "Linux": linux_installers}
        make[SYSTEM](version())


if __name__ == "__main__":
    main()
