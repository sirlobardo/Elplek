# pyplek

pyplek is a Python port of the calculations of **Elplek 0.995**, the freeware program for
short circuits and load flows by Ilkka Leikkonen (Kokkola, Finland). It reads Elplek's
single-line diagrams (`.sld` files) and gives the results that Elplek gives, without its
graphical interface.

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
follows that source, and `SOURCE_MAP.md` names the Delphi routine behind each rule. The
Python port is under the Apache License 2.0; credit the original author when you use it.
