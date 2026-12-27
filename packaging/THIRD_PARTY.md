# Software that comes with an installed pyplek

The license of pyplek is not settled. No license granted by Ilkka Leikkonen, the original
author of Elplek, for its source code has been found yet, and the author has not been
reached. The Apache License 2.0 in this repository came with the copy of Elplek that it was
forked from. It must not be taken as a confirmed permission of the author. See `pyplek/LICENSE`.

The installed program also has:

| Software | License | Source |
|---|---|---|
| Python | Python Software Foundation License | <https://www.python.org/> |
| Qt and PySide6 (Qt for Python) | GNU Lesser General Public License, version 3 | <https://code.qt.io/> |
| NumPy | BSD 3-Clause License, and those of the libraries in it | <https://numpy.org/> |
| PyInstaller, the part that starts the program | GNU General Public License, version 2, with an exception that allows programs of any license | <https://pyinstaller.org/> |

Qt and PySide6 are used without changes and as separate libraries in the folder of the program,
where they can be replaced by other versions. The licenses of the packages are in the
`*.dist-info` folders, and that of Qt is at <https://doc.qt.io/qt-6/lgpl.html>.
