# The two programs of pyplek in one folder, for PyInstaller; `build.py` runs it.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, copy_metadata

HERE = Path(SPECPATH)
ICON = str(HERE.parent / "build" / "pyplek.png")
data = collect_data_files("elplek") + [
    (str(HERE.parent / "LICENSE"), "licenses/pyplek"),
    (str(HERE.parent / "LICENSE-STATUS.txt"), "licenses/pyplek"),
    (str(HERE / "THIRD_PARTY.md"), "licenses"),
]
for package in ("pyplek", "numpy", "PySide6_Essentials", "shiboken6"):
    data += copy_metadata(package)  # the version of pyplek, and the licenses of the others

parts = {}
for name in ("pyplek_gui", "pyplek_cli"):
    analysis = Analysis([str(HERE / f"{name}.py")], datas=data, excludes=["tkinter", "pytest"])
    window = name == "pyplek_gui"
    parts[name] = analysis, EXE(
        PYZ(analysis.pure), analysis.scripts, exclude_binaries=True,
        name="pyplek-gui" if window else "pyplek", console=not window, icon=ICON, upx=False,
    )  # fmt: skip

folder = COLLECT(
    *(part for analysis, program in parts.values()
      for part in (program, analysis.binaries, analysis.datas)),
    name="pyplek", upx=False,
)  # fmt: skip
if sys.platform == "darwin":
    BUNDLE(folder, name="pyplek.app", icon=ICON, bundle_identifier="io.github.sirlobardo.pyplek",
           info_plist={"NSHighResolutionCapable": True,
                       "CFBundleExecutable": "pyplek-gui"})  # fmt: skip
