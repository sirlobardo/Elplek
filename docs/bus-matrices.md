# Bus matrices

Every calculation of a network starts from its nodes and what is between them. That is the bus
admittance matrix, Ybus, and its inverse is the bus impedance matrix, Zbus. Elplek calculates with
such matrices without showing them. pyplek shows them, for a report, for a check by hand or to
compare with another program.

- In the window: *Study* → *Bus matrices (Ybus and Zbus)*, in the tab *Matrices* below the diagram.
- In the terminal: `pyplek matrices network.sld`.

![Zbus of the first network](images/gui-matrices.png)

## What they are

The currents that are injected at the buses and the voltages of the buses are

$$
I = Y_{bus} \cdot V \qquad V = Z_{bus} \cdot I
$$

- An element of Ybus on the diagonal is the sum of the admittances at that bus. One beside it is
  the admittance between two buses with a minus sign, and 0 if nothing joins them.
- An element of Zbus on the diagonal, $Z_{kk}$, is the impedance that a fault at bus k sees, its
  Thévenin impedance. Another one, $Z_{ik}$, tells how much a current at bus k changes the voltage
  at bus i.
- There is one of each for the positive, negative and zero sequence.

## A fault from Zbus

These are the elements of the [first network](first-network.md) for its bus B2, positive sequence,
in ohm:

| | B1 | B2 | B3 |
|---|---|---|---|
| B1 | 0.48786+j4.7262 | **-0.35954+j0.86435** | -0.32291+j0.8349 |
| B2 | 0.56878+j0.74355 | **0.16821+j1.6767** | 0.20112+j1.5988 |
| B3 | 0.56159+j0.6971 | **0.20112+j1.5988** | 1.7127+j3.3993 |

*Network without a fault* gives 7833 V between phase and earth at B2. The current of a three-phase
fault there is that voltage over the element on the diagonal, whose size is 1.685 Ω:

$$
I_{B2} = \frac{V_{B2}}{Z_{22}} = \frac{7833}{1.685} = 4648\ \text{A}
$$

This is what the DYN fault has at its beginning. The rest of the column gives the voltages during
the fault, with the angles of all values:

$$
V_{B1} = 39756\ \angle -0.18^\circ - Z_{12} \cdot I_{B2} = 35412\ \angle 0.21^\circ\ \text{V}
$$

A fault to earth needs the same element of all three sequences:

$$
I_a = \frac{3 V_{B2}}{Z_{22,1} + Z_{22,2} + Z_{22,0}}
$$

## The whole calculation

pyplek writes these steps for any network, with its values in the equations. Calculate one of the
four faults (F5 to F8) with DYN, open *File* → *Report...* and choose
*Calculation step by step*. It can be saved as PDF, text or a web page. In the terminal:

```powershell
pyplek report first-network.sld --of calculation --type le --at B3
pyplek report first-network.sld --of calculation --type 3ph --at B2 --output calculation.html
```

![The calculation of a line-to-earth fault](images/gui-calculation.png)

- At its end the current is compared with that of the DYN fault at 0 s, which the program calculates
  in another way. Without synchronous machines both are the same. With them they differ, by up to
  1.6 % in the diagrams of the tests, for two reasons. DYN also takes their reactances Xq″ and Xq′,
  and it follows Elplek, which simplifies the effect of synchronous and asynchronous machines on
  each other.
- Ybus is written up to 6 buses. A larger one is in the tab *Matrices*.
- Lines with mutual coupling are in the matrices but have no line in the table of the components.
- A fault between two phases is between a and b. Its symmetrical components are those of phase c, which
  has no fault. So I1 = −I2 without earth, and the three sequence networks are in parallel with it.
- A terminating star is a short circuit for Z1 and Z2, so both are 0 in the table of the components.
  Its Z0 is three times the grounding impedance at its neutral. The tab *Matrices* leaves the star
  out, as Elplek's "Z012" does, and has other values then.

After a fault with IEC 60909 the same report has the steps of that method: the voltage factor c, the
correction factor of each generator and transformer, the impedances before and after it, Z1, Z2 and
Z0 at the fault, and the initial, peak and breaking currents.

```powershell
pyplek report first-network.sld --of iec-calculation --type 3ph --at B2
```

- The method is [that of Elplek](calculations.md#iec-60909-short-circuit-currents), which does not
  follow the text of the standard in everything. The report says so too.
- There is no comparison at its end, because the steps are those of the program itself.
- Autotransformers, coupled lines and ideal transformers are named, but their impedances are not in
  the tables.

## What they contain

- The network is that of the button "Z012": machines with their subtransient reactances, loads with
  their nominal impedance, lines with their capacitance and transformers at their tap. There is no
  voltage factor and no correction of impedances, so the currents of IEC 60909 do not follow from
  these matrices.
- A transformer with a delta and a star turns the voltages, here by 30°. The elements between its
  two sides are turned too, so the matrix does not equal its mirror image there.
- The buses are first, by their names. A node without a bus has the names of what is connected there.
- A transformer has a point inside where its no-load current flows. It is eliminated (Kron
  reduction), and the no-load current is still taken into account.
- "∞", or `inf` in the terminal, is in a part of the network without a way to earth, as is common in
  the zero sequence.
- A feeder without impedance holds its bus at a fixed voltage. Zbus has zeros there. The feeder is
  not in Ybus, because its admittance has no limit, and a line below the matrix tells so.
- What is not in use is left out.

*Per unit* takes the nominal voltages as base voltages, and the base power that is typed beside it.
A click on a row selects the bus in the diagram. *Copy* and *Save CSV...* give each number in two
columns, with its real and its imaginary part.

## In the terminal

```powershell
pyplek matrices first-network.sld --matrix zbus --sequence positive
pyplek matrices first-network.sld --base-mva 100
pyplek matrices first-network.sld --set TL1.len=2.5 --matrix ybus
```

With `--csv` each element has a line of its own, with its row, its column and both parts.
