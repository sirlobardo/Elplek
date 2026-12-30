# Your first network

This page draws a small network in the [window](gui.md), enters the data of its nameplates and
calculates a load flow and faults. At the end a result is checked by hand. The finished diagram is
[first-network.sld](first-network.sld), to compare with yours.

![The finished network with its load flow](images/first-network.png)

A utility feeds a substation of 69 kV. A transformer supplies a load at 13.8 kV over a line of 5 km:

| Component | Data |
|---|---|
| Feeder F1 | 69 kV, three-phase short-circuit power 1000 MVA, X/R = 10 |
| Transformer T1 | 69/13.8 kV, 10 MVA, Z = 8 %, X/R = 15, delta on the side of 69 kV, star solidly earthed |
| Line TL1 | 5 km, R = 0.3, X = 0.4, R0 = 0.5 and X0 = 1.3 Ω/km |
| Load Ld1 | 4 MVA, 13.8 kV, power factor 0.92 |

## Draw it

1. **File > New** starts an empty diagram. Set its frequency in the *Study* panel, here 60 Hz.
2. In the *Components* panel choose the feeder and click near the top of the paper. The label F1 is
   given by itself.
3. Choose the bus and click where it begins and where it ends. Draw three, one below the other: B1,
   B2 and B3.
4. Put the transformer D Y between B1 and B2, the line between B2 and B3, and the load below B3.
5. Choose the wire and connect them: click on one connection, then on the other. What the wire would
   be connected to is green.

The pointer over a button tells its name. Ctrl+Z takes a mistake back, and Ctrl+R turns a component.
The other keys are at [Drawing](gui.md#drawing).

## Enter the data

A new component has values that are not those of any real network. Click on each one and change them
in the *Properties* panel. Numbers may be written as 10e6. Enter them in this order, because some
depend on those before them.

**Feeder F1.** At *Impedances by* choose *Fault and ratios*:

| Vpp | S3ph | X1/R1 | Z2/Z1 | X0/X1 | R0/X0 |
|---|---|---|---|---|---|
| 69000 | 1000e6 | 10 | 1 | 1 | 0.1 |

The utility gave nothing about the zero sequence, so these last two are only assumed. They do not
matter for faults at 13.8 kV, because the delta of the transformer keeps the zero sequence apart.
For an earth fault at 69 kV they do.

**Buses.** Vn is 69000 at B1, and 13800 at B2 and B3.

**Transformer T1.** At *Units* choose *Percent of the nominal values*, and at *Impedances by*
*Z and X/R*:

| V1 | V2 | VAn | Z | X/R | Z0 | X0/R0 |
|---|---|---|---|---|---|---|
| 69000 | 13800 | 10e6 | 8 | 15 | 8 | 15 |

Then the no-load current, the earthing of the star and the voltages of the network on both sides:

| Io1 | Rg2 | Xg2 | Vs1 | Vs2 |
|---|---|---|---|---|
| 0.5 | 0 | 0 | 69000 | 13800 |

**Rg2 and Xg2 are easy to forget.** Both are 1e6 Ω in a new transformer, which is a star without
earth. One of them is enough to leave nearly no current in a line-to-earth fault.

**Line TL1.** Choose *V, A and ohm* at *Units* again. R, X, R0 and X0 are per kilometre:

| len | R | X | R0 | X0 |
|---|---|---|---|---|
| 5 | 0.3 | 0.4 | 0.5 | 1.3 |

**Load Ld1.** VA is 4e6, Vn is 13800 and pf is 0.92.

Save the diagram with Ctrl+S, and look at the *Messages* panel: it tells of values that are unusual
or missing. What the other parameters are is told in [Components and parameters](components.md).

## Load flow

Press F9. The load has 12.89 kV, 93.4 % of 13.8 kV, and takes 179 A. A bus is expected between 95 and
105 % (its `puVmin` and `puVmax`), so this voltage is low. The transformer and the line cause the
drop. To see what a line of half the length would do, change `len` to 2.5: the results follow by
themselves. Ctrl+Z puts the 5 km back.

## Faults

In the *Study* panel choose the bus at *Place*. DYN or IEC chooses the method, F5 is a three-phase
fault and F7 one from line to earth. These are the currents at the fault, for DYN at its beginning:

| Fault | Bus | DYN | IEC 60909 |
|---|---|---|---|
| three-phase | B2 | 4648 A | 5071 A |
| three-phase | B3 | 1968 A | 2158 A |
| line to earth | B2 | 4803 A | 5284 A |
| line to earth | B3 | 1405 A | 1590 A |

- At B2 the fault to earth is the larger one. The zero sequence only sees the transformer there,
  because the delta keeps the impedance of the feeder out.
- At B3 it is the smaller one, because X0 of the line is more than three times its X.
- IEC 60909 gives more because it takes 1.1 times the nominal voltage, for the largest current.

## Check it by hand

The three-phase fault at B2 only has the feeder and the transformer before it. In ohm at 13.8 kV:

$$
Z_{F1} = \frac{V^2}{S_{3ph}} = \frac{(13.8 \times 10^3)^2}{1000 \times 10^6} = 0.190\ \Omega
$$

$$
Z_{T1} = \frac{z}{100} \cdot \frac{V^2}{S_n}
= 0.08 \cdot \frac{(13.8 \times 10^3)^2}{10 \times 10^6} = 1.524\ \Omega
$$

Their angles are nearly the same, so the sizes can be added:

$$
I = \frac{V}{\sqrt{3}\,(Z_{F1} + Z_{T1})}
= \frac{13.8 \times 10^3}{\sqrt{3} \cdot 1.714} = 4649\ \text{A}
$$

pyplek has 4648 A with DYN. For IEC 60909 the voltage is 1.1 times as large, and so is the impedance
of the feeder, whose 1000 MVA include this factor. The impedance of the transformer gets the
correction factor $K_T = 0.95 \cdot 1.1 / (1 + 0.6\, x_T) = 0.997$:

$$
I''_k = \frac{1.1 \cdot 13.8 \times 10^3}{\sqrt{3}\,(1.1 \cdot 0.190 + 0.997 \cdot 1.524)}
= 5070\ \text{A}
$$

Do such a check with your own network too: a wrong unit or a forgotten zero is found at once.

## The same in the terminal

```powershell
pyplek load-flow first-network.sld
pyplek iec first-network.sld --type 3ph --at B2
pyplek fault first-network.sld --type le --at B3 --times 0
pyplek load-flow first-network.sld --set TL1.len=2.5
```

## And then

- [Relays](relays.md) for the protection, and [how their curves are shown](gui.md#relay-curves).
- [Studies](gui.md#studies) for all the calculations of the window and what the results show.
- [Command line](command-line.md) and [Using it from Python](python.md) to repeat calculations.
