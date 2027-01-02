# Elplek
Saved copy of Elplek v. 0.995  (short circuit and load flow, freeware).

This is not an official repository of the program and this account is not affiliated with the original author of Elplek software. The goal of this repository is to preserve a unique freeware program to download and for possible further development of the program as the source code was available to download on the official site after the author had finished its development. If you use any parts of Elplek source code please provide links to the original author:  Ilkka Leikkonen, Kokkola, Finland.

This program is written in Delphi 2 and with minor editions can be compiled in Delphi 3. If you have any ideas how to upgrade the source code to Lazarus or Delphi of recent versions, feel free to share your suggestions here.

Read the preserved original description of the program in the Wiki: https://github.com/Sibiriak/Elplek/wiki

## Python port: pyplek

[![Python tests](https://github.com/sirlobardo/Elplek/actions/workflows/python-tests.yml/badge.svg?branch=python-port)](https://github.com/sirlobardo/Elplek/actions/workflows/python-tests.yml)
[![Documentation](https://github.com/sirlobardo/Elplek/actions/workflows/docs.yml/badge.svg?branch=python-port)](https://github.com/sirlobardo/Elplek/actions/workflows/docs.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
[![License: not settled](https://img.shields.io/badge/license-not%20settled-orange)](LICENSE-STATUS.txt)

pyplek is a Python port of Elplek 0.995's calculations. It reads Elplek's single-line
diagrams (`.sld` files) and gives the results that Elplek gives: load flows, dynamic and IEC 60909 faults, faults at all buses, sequence
impedances, open lines, overcurrent and distance relays, Elplek's calculators and its ATP
and EMTP exports. It is checked calculation by calculation against Elplek itself; it is
not a certified engineering tool. It is alpha. Its graphical interface draws diagrams, calculates
them and shows the results and the curves of the relays, and has installers for Windows, macOS,
Linux and FreeBSD in the [releases](https://github.com/sirlobardo/Elplek/releases) from 0.3.0 on.

![A load flow in the window of pyplek](docs/images/gui-load-flow.png)

The installers need no Python;
[Getting started](https://sirlobardo.github.io/Elplek/getting-started/#install) tells which file is
for which system. With Python, pip installs the commands:

```powershell
python -m pip install "git+https://github.com/sirlobardo/Elplek@python-port"
pyplek load-flow network.sld
pyplek iec network.sld --type 3ph --at B2
pyplek fault network.sld --type le --ct
```

```python
from elplek.sld import read_sld
from elplek.sld_iec60909 import solve_sld_iec_fault

fault = solve_sld_iec_fault(read_sld("network.sld"), "three_phase", fault_at="B2")
print(fault.solution.fault.phase_currents, fault.solution.peak_current)
```

The documentation is in `docs/` and is built with MkDocs (`mkdocs serve`):

- `docs/getting-started.md`, `docs/command-line.md` and `docs/python.md`: how to use it;
- `docs/gui.md`: the graphical interface, `pyplek-gui`;
- `docs/calculations.md`: the models and how each was compared with Elplek;
- `python-port/VALIDATION.md`: what was compared with Elplek, the differences that remain,
  what follows the source only and what the port refuses;
- `python-port/SOURCE_MAP.md`: the Delphi routine behind each rule;
- `python-port/SLD_FORMAT.md`: the diagram file format;
- `CHANGELOG.md`: what changed.

Run the tests with `python -m pip install -e ".[test]"` and `python -m pytest`.

### License

The license of pyplek is not settled. No license granted by Ilkka Leikkonen, the original
author of Elplek, for its source code has been found yet, and the author has not been
reached. The Apache License 2.0 in this repository came with the copy of Elplek that it was
forked from. It must not be taken as a confirmed permission of the author.
