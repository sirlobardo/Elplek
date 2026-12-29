# pyplek

pyplek is a Python port of the calculations of **Elplek 0.995**, the freeware program for
short circuits and load flows by Ilkka Leikkonen (Kokkola, Finland). It reads Elplek's
single-line diagrams (`.sld` files) and gives the results that Elplek gives, on the command
line, in Python and in a [window](gui.md).

!!! warning "The license is not settled"
    The license of pyplek is not settled. No license granted by Ilkka Leikkonen, the original
    author of Elplek, for its source code has been found yet, and the author has not been
    reached. The Apache License 2.0 in this repository came with the copy of Elplek that it was
    forked from. It must not be taken as a confirmed permission of the author.

**[Install pyplek](getting-started.md#install)**: there are installers for Windows, macOS, Linux and
FreeBSD, which need no Python, and it can be installed with pip.

```powershell
pyplek iec network.sld --type 3ph --at B2
```

## What it calculates

- Elplek's **load flow**, with tap changers, load scenarios and given generator output
  voltages.
- **Dynamic faults** of all four types, from the nominal state or from a load flow, with
  synchronous and induction machines.
- **IEC 60909** short-circuit currents, Ip and Ib, with Elplek's correction factors,
  power stations included.
- Faults at **all buses**, **sequence impedances**, **open lines** and **unsymmetrical
  loads**.
- **Relays**: overcurrent (simple, combined, directional and user defined) and distance
  relays, and the relay coordination calculator.
- Elplek's **calculators** (shunt capacitor, impedance sum, k0, per unit) and its **ATP
  and EMTP exports**.

## Status: alpha

What pyplek does and does not do today:

- **It does** every calculation listed above on a diagram saved by Elplek 0.995, from the
  [command line](command-line.md) or [from Python](python.md), and writes diagrams as
  Elplek saves them.
- **Its [graphical interface](gui.md)** draws, changes and saves diagrams and has these
  calculations too. The little of Elplek's window that it leaves out is
  [listed](gui.md#what-is-left-out). Diagrams can also be built in code and written with
  `write_sld`.
- **It refuses** some diagrams that Elplek calculates after a warning, see
  [Validation](validation.md#refused-on-purpose).
- **It is still being compared** with Elplek: some rules follow Elplek's source without a
  reading of Elplek yet, see [Validation](validation.md#from-the-source-only).

The version stays below 1.0 while pyplek is tested and corrected, and until then the Python
functions may still change.

## How far it can be trusted

The port is checked calculation by calculation against Elplek itself: Elplek's results
were read from its screen, its reports and its exported files and are kept with the
diagrams in the repository. [Validation](validation.md) sums up what was compared, the
differences that remain, what follows Elplek's source only and what the port refuses.

!!! warning "Not a certified tool"
    pyplek reproduces Elplek. It is not a certified engineering package, and Elplek's own
    simplifications are kept. Check results that matter by other means.

## Credits

Elplek and its Delphi source are the work of Ilkka Leikkonen. The source was published on
the program's site after its development ended; this repository keeps a copy. The port
follows that source, and `SOURCE_MAP.md` names the Delphi routine behind each rule. Credit
the original author when you use it. For the license see the notice at the top of this page.
