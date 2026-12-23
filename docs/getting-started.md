# Getting started

## Install

pyplek needs Python 3.10 or later and numpy. It is not on PyPI; install it from the
repository:

```powershell
python -m pip install "git+https://github.com/sirlobardo/Elplek@python-port"
```

With the [graphical interface](gui.md), which also installs PySide6:

```powershell
python -m pip install "pyplek[gui] @ git+https://github.com/sirlobardo/Elplek@python-port"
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

## When pyplek refuses a diagram

Where Elplek would warn and go on with a replaced value, or where its result would depend
on the order of the drawing, pyplek stops with a message and the status 1. The cases are
listed under "Refused on purpose" in [Validation](validation.md#refused-on-purpose).
Elplek's warnings about parameters it replaces are printed to the error stream, as Elplek
shows them in its "Warnings" box.
