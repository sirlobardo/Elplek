# Getting started

## Install

There are two ways: an installer, which needs nothing else, or pip, for those who have Python and
want to use pyplek in scripts.

### Installers

An installer has the [window](gui.md) and the commands, and everything that they need, also Python.
Open the [latest release](https://github.com/sirlobardo/Elplek/releases), and under *Assets* choose
the file for your system:

| System | File | |
|---|---|---|
| Windows 10 or later | `pyplek-*-windows-setup.exe` | for one user, without an administrator |
| Windows 11 on ARM | `pyplek-*-windows-arm64-setup.exe` | the same |
| macOS, Apple silicon | `pyplek-*-macos-arm64.dmg` | drag pyplek to Applications; some releases do not have it |
| macOS, Intel | `pyplek-*-macos-x86_64.dmg` | the same |
| Debian, Ubuntu 22.04 or later | `pyplek-*-linux-x86_64.deb` | `sudo apt install ./pyplek-*.deb` |
| other Linux with glibc 2.35 | `pyplek-*-linux-x86_64.tar.gz` | unpack it and start `pyplek/pyplek-gui` |
| FreeBSD 14 | `pyplek-*-freebsd14.pkg` | `pkg install ./pyplek-*.pkg`, as root |
| FreeBSD 15 | `pyplek-*-freebsd15.pkg` | the same |

They are not signed, so Windows and macOS warn before the first start. In Windows choose *More
info* and *Run anyway*; in macOS open *System Settings > Privacy & Security* and choose *Open
Anyway*. The packages for FreeBSD use its own Python, NumPy and PySide6, from the *quarterly*
packages that it has at first, and must be built again when FreeBSD goes to another Python.
In Windows pyplek is then also in the *Open with* menu of `.sld` files, and the program
that opens them does not change.

The command `pyplek` of the [command line](command-line.md) comes with the packages for Debian,
Ubuntu and FreeBSD. In Windows the installer does not add it to the `PATH`; it is in
`%LOCALAPPDATA%\Programs\pyplek`, unless another folder was chosen. To update pyplek, install the
new version in the same way.

### OpenBSD and others

`pyplek-*-py3-none-any.whl` is for every system with Python, NumPy and PySide6. On OpenBSD, where it
was tried with version 7.9:

```sh
doas pkg_add py3-numpy pyside6
python3 -m venv --system-site-packages ~/pyplek
~/pyplek/bin/pip install --no-deps ./pyplek-*.whl
~/pyplek/bin/pyplek-gui network.sld
```

No PySide6 was found among the packages of NetBSD 10.1. The commands of `pyplek` need only NumPy, but
were not tried there.

### With pip

pyplek needs Python 3.10 or later and numpy. It is not on PyPI; install it from the
repository, with the window, which also installs PySide6:

```powershell
python -m pip install "pyplek[gui] @ git+https://github.com/sirlobardo/Elplek@python-port"
```

without it, for the command line and scripts:

```powershell
python -m pip install "git+https://github.com/sirlobardo/Elplek@python-port"
```

or from a checkout, to run the tests and the comparisons with Elplek as well:

```powershell
git clone -b python-port https://github.com/sirlobardo/Elplek
cd Elplek
python -m pip install -e ".[test]"
```

## First calculations

Any diagram saved by Elplek 0.995 can be used. The repository has many under
`python-port/reference-cases/sld/`:

```powershell
pyplek info python-port/reference-cases/sld/relay_coordination.sld
pyplek load-flow python-port/reference-cases/sld/relay_coordination.sld
pyplek iec python-port/reference-cases/sld/relay_coordination.sld --type 3ph --at B2
pyplek fault python-port/reference-cases/sld/relay_coordination.sld --type le --ct
```

`pyplek` is also `python -m elplek`. Each command lists its options with `--help`; see
[Command line](command-line.md) for all of them and [Using it from Python](python.md)
for the same calculations in a script.

To draw a network of your own, see [Drawing](gui.md#drawing) and
[Components and parameters](components.md).

## When pyplek refuses a diagram

Where Elplek would warn and go on with a replaced value, or where its result would depend
on the order of the drawing, pyplek stops with a message and the status 1. The cases are
listed under "Refused on purpose" in [Validation](validation.md#refused-on-purpose).
Elplek's warnings about parameters it replaces are printed to the error stream, as Elplek
shows them in its "Warnings" box.
