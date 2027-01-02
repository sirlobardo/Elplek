# Components and parameters

What each component of a diagram stands for, what its parameters are and what to watch for when
they are typed. How a component is drawn and changed in the window is in
[Graphical interface](gui.md#drawing).

## Before typing values

- **Basic units.** Values are in V, A, W, VA, Ω and F, not in kV, MVA or per cent: 13.8 kV is
  `13800` or `13.8e3`. Only lines are per kilometre. For a nameplate in percent or a study in per
  unit, [choose other units](gui.md#per-unit-and-percent) above the table: the values are converted
  as they are typed.
- **Voltages are between phases**, and powers are those of the three phases together. Impedances
  are those of one phase.
- **New components have placeholder values**, mostly 0 or 1, that fit no real network. Each one has
  to be filled in. The *Messages* tab [tells of many slips](gui.md#what-is-not-connected), but it
  cannot know the right value.
- **A label** lets the command line, the reports and the messages name the component.

The column *Used in* tells which calculation a parameter changes:

| Word | Calculation |
|---|---|
| load flow | the load flow |
| dynamic | the dynamic fault that starts from the nominal state |
| IEC | the IEC 60909 fault |
| tap changers | the load flow with tap changers only |
| curves | the [time-current graph](gui.md#transformers-cables-and-motors) only |
| display | the per-unit voltages that are shown, and their color |

A dynamic fault that starts from a load flow also depends on what that load flow used. The
network without a fault and the open line use the values before a dynamic fault. Zero, negative
and grounding impedances matter only where the fault or the network is not symmetrical.

## Sources

### Feeder

The network behind the point where the diagram begins: a voltage behind an impedance. The load
flow needs one, as its reference.

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `Vpp` | V | voltage, phase to phase | load flow, dynamic, IEC |
| `R1` | Ω | resistance | load flow, dynamic, IEC |
| `X1` | Ω | reactance | load flow, dynamic, IEC |
| `fi` | ° | phase angle | load flow, dynamic |
| `Rg` | Ω | earthing resistance | dynamic, IEC |
| `Xg` | Ω | earthing reactance | dynamic, IEC |
| `R0` | Ω | zero sequence resistance | dynamic, IEC |
| `X0` | Ω | zero sequence reactance | dynamic, IEC |
| `R2` | Ω | negative sequence resistance | dynamic, IEC |
| `X2` | Ω | negative sequence reactance | dynamic, IEC |

- From the short-circuit power $S''_k$ of the utility, $|R_1 + jX_1| = V_{pp}^2 / S''_k$. Type it
  without the voltage factor c, which the IEC 60909 calculation multiplies in by itself.
- In the load flow Vpp is the voltage at the terminals. In the dynamic fault it is the one behind
  the impedance.
- R2 and X2 are usually equal to R1 and X1. R0 and X0 come from the line-to-earth fault current of
  the utility.
- Rg and Xg are at the neutral, and count three times in the zero sequence.
- R1 = X1 = 0 is an infinite bus. A dynamic fault right at it is refused, because its current has no
  limit.

### Generator

A synchronous generator.

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `Vn` | V | nominal voltage, phase to phase | load flow, dynamic, IEC |
| `Rs` | Ω | stator resistance of a phase | load flow, dynamic, IEC |
| `X` | Ω | synchronous reactance | load flow, dynamic |
| `fi` | ° | phase angle | dynamic |
| `X'` | Ω | transient reactance | dynamic |
| `X"` | Ω | subtransient reactance | dynamic, IEC |
| `T'` | s | transient short-circuit time constant | dynamic |
| `T"` | s | subtransient short-circuit time constant | dynamic |
| `Xq'` | Ω | transient q-axis reactance | dynamic |
| `Xq"` | Ω | subtransient q-axis reactance | dynamic |
| `Tq'` | s | transient q-axis time constant | dynamic |
| `Tq"` | s | subtransient q-axis time constant | dynamic |
| `VAn` | VA | nominal apparent power | IEC |
| `X0` | Ω | zero sequence reactance | dynamic, IEC |
| `X2` | Ω | negative sequence reactance | dynamic, IEC |
| `P` | W | desired power | load flow |
| `pf` |  | power factor | IEC |
| `Vs` | V | system voltage | IEC |
| `paral` |  | number of generators in parallel | load flow, dynamic, IEC |

- **P must be above 0** in the load flow, and is that of one unit. With `paral` units the
  power is P times their number. In the other calculations P does nothing.
- **Small generators** may have no right load flow, as in Elplek. Where the generator moves its own
  voltage by less than 1 % of a change of its internal one, or has little current with its nominal
  voltage at the beginning, Elplek takes simpler equations. They may not converge, and with a reactance
  above about 100 Ω the generator can end with 0 MW, which a message tells. A 3 MVA machine at 13.8 kV
  with X = 2 per unit has 127 Ω. Draw a [load](#load) with a negative VA instead: it gives out a
  constant power, but does not hold the voltage.
- In the load flow Vn is the voltage that the generator holds at its terminals. In the dynamic
  fault it is the voltage behind Rs + jX, with the angle `fi`.
- Reactances are in ohm: $x''$ in per cent becomes

    $$
    X'' = \frac{x''}{100} \cdot \frac{V_n^2}{S_n}
    $$

    where $S_n$ is `VAn`.

- They have to fall: $X > X' > X''$ and $X > X_q' > X_q''$, and so do the time constants, $T' > T''$
  and $T_q' > T_q''$. Values out of order are replaced as in Elplek, with a message, but $X \le X'$
  is refused.
- A generator is **not earthed** by itself. Draw a [grounding impedance](#grounding-impedance) at
  its neutral point, or it feeds no earth fault.
- VAn, pf and Vs give the correction factor of IEC 60909. Vs is the voltage of the network, if it is
  not Vn.

## Motors

### Induction motor or generator

In Elplek "Asynchronous Motor or Generator". Its equivalent circuit is found from the data of the
nameplate and the catalogue.

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `Vn` | V | nominal voltage, phase to phase | load flow, dynamic, IEC |
| `Pn` | W | nominal power | load flow, dynamic, IEC |
| `sn` |  | slip at nominal power, from 0 to 1 | load flow, dynamic, IEC |
| `pf` |  | power factor at nominal power | load flow, dynamic, IEC |
| `eff` |  | efficiency at nominal power, from 0 to 1 | load flow, dynamic, IEC |
| `IsIn` |  | locked rotor current to nominal current | load flow, dynamic, IEC |
| `P` | W | actual power, negative for a generator | load flow, dynamic |
| `m` |  | number of pole pairs | IEC |
| `Tstrt` | s | starting time | curves |
| `Cdisp` |  | 1 if the starting curve is on the graph when the file is opened | curves |

- Pn is the mechanical power of the nameplate, in W.
- **P is what the motor gives out now**, in W, not a share of Pn. A negative P makes it a generator.
  IEC 60909 does not look at it: a motor that is in use feeds the fault, whatever its load is.
- `IsIn` is the starting current divided by the nominal one, usually 5 to 7.
- These limits are Elplek's. Elplek takes other values in their place, and pyplek refuses the
  calculation:

    | Parameter | Allowed |
    |---|---|
    | `sn` | above 0.00099 and below 0.125 |
    | `pf` | from 0.4 to below 0.995 |
    | `eff` | from 0.699 to below 1 − sn |
    | `IsIn` | above 1.2 |

- Pole pairs are half the number of poles: a motor of 1750 rpm at 60 Hz has 2.
- It carries no zero sequence.

### Synchronous motor

In Elplek "Synch.Motor". Until the fault it is a constant impedance, which takes the load at the
nominal voltage. After it, it is a machine like the generator.

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `Vn` | V | nominal voltage, phase to phase | load flow, dynamic, IEC |
| `Rs` | Ω | stator resistance of a phase | dynamic, IEC |
| `Xd` | Ω | synchronous reactance | dynamic, IEC |
| `fi` | ° | phase angle | load flow, dynamic |
| `X'` | Ω | transient reactance | dynamic, IEC |
| `X"` | Ω | subtransient reactance | dynamic, IEC |
| `T'` | s | transient short-circuit time constant | dynamic |
| `T"` | s | subtransient short-circuit time constant | dynamic |
| `Xq'` | Ω | transient q-axis reactance | dynamic, IEC |
| `Xq"` | Ω | subtransient q-axis reactance | dynamic, IEC |
| `Tq'` | s | transient q-axis time constant | dynamic |
| `Tq"` | s | subtransient q-axis time constant | dynamic |
| `VAn` | VA | nominal apparent power | IEC |
| `ef` |  | efficiency, from 0 to 1 | load flow, dynamic |
| `Load` | W | load | load flow, dynamic |

- `Load` is at the shaft. The network gives Load / ef.
- With a positive `fi` the motor gives out reactive power, as when it is overexcited, and with a
  negative one it takes it. Beyond ±90° it counts as 0.
- The reactances have to fall as those of a generator, and Rs has to be above 0.
- Its neutral is not earthed.

## Loads

### Load

A symmetrical load in the three phases.

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `VA` | VA | apparent power at nominal voltage | load flow, dynamic |
| `Vn` | V | nominal voltage, phase to phase | dynamic |
| `pf` |  | power factor | load flow, dynamic |
| `m` |  | multiplier | load flow, dynamic |

- The load flow keeps the power, whatever the voltage is, and so does not use Vn. Before a dynamic
  fault the load is a constant impedance, with that power at Vn. IEC 60909 leaves loads out.
- The power is VA × m × the factor *All loads ×* of the [whole diagram](gui.md#the-whole-diagram).
  In a [load scenario](gui.md#load-scenarios) each load has other values.
- The signs in the load flow:

    | VA | pf | The load |
    |---|---|---|
    | positive | positive | takes active and reactive power: an inductive load |
    | negative | negative | takes active power and gives out reactive power: a capacitive load |
    | negative | positive | gives out both |

    The other calculations take the pf as between 0 and 1, and a negative VA as a negative
    impedance. A message tells of it.

- Loads carry no zero sequence.

### Unsymmetrical load

Three impedances in star, one for each phase.

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `Ra` | Ω | resistance of phase a | no fault, open line |
| `Rb` | Ω | resistance of phase b | no fault, open line |
| `Rc` | Ω | resistance of phase c | no fault, open line |
| `Xa` | Ω | reactance of phase a | no fault, open line |
| `Xb` | Ω | reactance of phase b | no fault, open line |
| `Xc` | Ω | reactance of phase c | no fault, open line |
| `Rg` | Ω | earthing resistance | no fault, open line |
| `Xg` | Ω | earthing reactance | no fault, open line |
| `Vn` | V | nominal voltage | nothing |
| `m` |  | number of loads in parallel | no fault, open line |

- Only [*Network without a fault* and *Open line*](gui.md#other-studies) can have it. The load flow
  and the faults refuse the diagram, as Elplek turns those buttons off.
- 1e6 Ω in Rg and Xg, as a new one has, is a star without earth.

### Capacitor

A capacitor bank, between two buses or between a bus and [earth](#connections-and-switches).

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `C` | F | capacitance | load flow, dynamic, IEC |
| `Np` |  | number in parallel | load flow, dynamic, IEC |
| `Ns` |  | number in series | load flow, dynamic, IEC |
| `V` | V | reference voltage | nothing |
| `Q` | VA | reference power | nothing |

- C is that of one unit in a phase, **in farad**: 30 µF is `30e-6`. The bank has
  $C \cdot N_p / N_s$.
- V and Q are only kept in the file. For a bank with a known reactive power,

    $$
    C = \frac{Q}{2 \pi f V^2}
    $$

    with Q of the three phases and V between phases.

- It is the same in all sequences, so one that goes to earth is a star with an earthed neutral.

## Lines and impedances

### Transmission line

An overhead line or a cable, with half of its susceptance at each end.

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `R` | Ω/km | resistance | load flow, dynamic, IEC |
| `S` | S/km | susceptance | load flow, dynamic, IEC |
| `X` | Ω/km | reactance | load flow, dynamic, IEC |
| `len` | km | length | load flow, dynamic, IEC |
| `R0` | Ω/km | zero sequence resistance | dynamic, IEC |
| `X0` | Ω/km | zero sequence reactance | dynamic, IEC |
| `s1` |  | length of the first section, from 0 to 1 | load flow, dynamic, IEC |
| `parall` |  | number of lines in parallel | load flow, dynamic, IEC |
| `curr` | A | withstand curve: a current | curves |
| `time` | s | withstand curve: how long the line withstands that current | curves |
| `min_time` | s | withstand curve: least time | curves |
| `max_time` | s | withstand curve: greatest time | curves |
| `in_use` |  | withstand curve: 1 if it is on the graph when the file is opened | curves |

- A line needs a **length**, and its values **per kilometre**. If only those of the whole line are
  known, use 1 km.
- **Do not forget R0 and X0.** A new line has 0 there, and one that was drawn in Elplek 1 Ω/km.
  Earth faults are then wrong, so a message tells of a line whose R0 is below R or X0 below X. A
  cable may really have a smaller X0.
- `S` is ωC, in siemens per kilometre: 3 µS/km is `3e-6`. A single line enters the IEC 60909 fault
  without it; only the zero sequence current that is shown at its ends has it.
- What is connected at the middle of the symbol, such as a short circuit, is at `s1` of the length
  from the first end.
- With `parall` lines the values are those of one.

### Mutual impedance

Two to eight lines on the same towers or in the same right of way, which are coupled in the zero
sequence. Each has its length, R, X, R0, X0 and S as a line does, and each pair the length of the
coupling and the mutual Rm and Xm of the zero sequence.

- The coupling changes earth faults only.
- Xm has to be smaller than the X0 of the lines allow, or a message tells of it.
- *Middle* is the place of the middle connections of all its lines, from 0 to 1.
- All its lines have [one voltage level](calculations.md#single-line-diagrams) in IEC 60909, also
  where their nominal voltages differ.

### Impedance

A series impedance, such as a reactor. It is the same in the three sequences. One end may be at
earth.

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `R` | Ω | resistance | load flow, dynamic, IEC |
| `X` | Ω | reactance | load flow, dynamic, IEC |

### Sequence impedance

A series impedance with other values in each sequence, for example an equivalent of a part of
the network.

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `R1` | Ω | positive sequence resistance | load flow, dynamic, IEC |
| `X1` | Ω | positive sequence reactance | load flow, dynamic, IEC |
| `R2` | Ω | negative sequence resistance | dynamic, IEC |
| `X2` | Ω | negative sequence reactance | dynamic, IEC |
| `R0` | Ω | zero sequence resistance | dynamic, IEC |
| `X0` | Ω | zero sequence reactance | dynamic, IEC |

### Isolating impedance

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `R` | Ω | resistance | load flow, dynamic, IEC |
| `X` | Ω | reactance | load flow, dynamic, IEC |

The second side has the voltage of the first behind this impedance, but the first side does **not**
carry the current. It is a tool for special studies. No real equipment does this.

### Grounding impedance

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `R` | Ω | resistance | dynamic, IEC |
| `X` | Ω | reactance | dynamic, IEC |

Draw it with its connection point exactly at the neutral point of a generator or of a terminating
star. Type the value of the resistor or reactor itself; that it counts three times in the zero
sequence is taken into account. Transformers have their own parameters for this.

## Transformers

### Two windings

There are four, by the connection of the primary and the secondary: "Transformator" (Y-Y),
"Transformator Y D", "Transformator D Y" and "Transformator D D". This is the Y-Y one:

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `V1` | V | primary voltage | load flow, dynamic, IEC |
| `V2` | V | secondary voltage | load flow, dynamic, IEC |
| `X` | Ω | leakage reactance, on the primary side | load flow, dynamic, IEC |
| `R` | Ω | resistance, on the primary side | load flow, dynamic, IEC |
| `Io1` | A | primary current at no load | load flow, dynamic, IEC |
| `X0` | Ω | zero sequence reactance | dynamic, IEC |
| `R0` | Ω | zero sequence resistance | dynamic, IEC |
| `Rg1` | Ω | earthing resistance of the primary neutral | dynamic, IEC |
| `Xg1` | Ω | earthing reactance of the primary neutral | dynamic, IEC |
| `Rg2` | Ω | earthing resistance of the secondary neutral | dynamic, IEC |
| `Xg2` | Ω | earthing reactance of the secondary neutral | dynamic, IEC |
| `tap` |  | tap changer: % of V2 or, from 80 % of V1 on, the primary voltage | load flow, dynamic |
| `VAn` | VA | nominal apparent power | load flow, dynamic, IEC |
| `Vs1` | V | primary system voltage | IEC |
| `Vs2` | V | secondary system voltage | tap changers, IEC |
| `tmin` |  | least ratio of the tap changer, such as 0.85 | tap changers |
| `tmax` |  | greatest ratio of the tap changer, such as 1.15 | tap changers |
| `parall` |  | number of transformers in parallel | load flow, dynamic, IEC |
| `VAnf` | VA | nominal power with fans | nothing |

The others differ in this:

| Transformer | Neutrals | Zero sequence | Phase shift |
|---|---|---|---|
| Y-Y | `Rg1`, `Xg1`, `Rg2`, `Xg2` | `R0`, `X0` | none |
| Y-D | `Rg1`, `Xg1` | `R0`, `X0` | `+30?` |
| D-Y | `Rg2`, `Xg2` | `R0`, `X0` | `+30?` |
| D-D | none | none | none |

- **X and R are in ohm of the primary**, not in per cent. With $S_n$ for `VAn`, and for 10 MVA, 69
  kV and 8 % as an example:

    $$
    X = \frac{x}{100} \cdot \frac{V_1^2}{S_n}
    = 0.08 \cdot \frac{(69 \times 10^3)^2}{10 \times 10^6} = 38.1\ \Omega
    $$

- **Io1 is in ampere**, not in per cent:

    $$
    I_{o1} = \frac{i_0}{100} \cdot \frac{S_n}{\sqrt{3}\, V_1}
    $$

    It must not be zero. A positive one below 0.4 % of the nominal current counts as 0.4 %.

- **Earthing.** 0 in Rg and Xg is a solidly earthed neutral, and 1e6 one that is not earthed. Look
  at them before any earth fault: a new transformer has 1e6 Ω in all Xg, and Y-D and D-Y have it in
  Rg too. Both must be zero for a solid earth.
- X0 and R0 are of the primary side too. X0 is often equal to X, or somewhat smaller.
- `+30?` turns the secondary: 0 is a lag of 30° (Yd1, Dy1) and 1 a lead of 30° (Yd11, Dy11). Other
  odd numbers are leads of that many times 30°.
- **`tap`** from −20 to 20 raises the secondary voltage by that per cent. A number from 80 % of V1
  on is the primary voltage of the tap instead. IEC 60909 does not use it.
- `tmin` and `tmax` are the range of a tap changer, as factors of V1/V2 between 0.5 and 1.5, and Vs2
  is the voltage that it holds. Without Vs2 it is V2. With both at 1, as in a new transformer, the
  tap cannot move.
- **VAn** gives the correction factor of IEC 60909 and the withstand curve. If it stays at 1, that
  factor comes out as if the transformer had no reactance.
- Vs1 and Vs2 are the nominal voltages of the networks at both sides, if they are not V1 and V2.
  Transformers at the same network have to agree within 0.5 % there.
- With `parall` transformers the values are those of one.

### Three windings

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `V1` | V | primary voltage | load flow, dynamic, IEC |
| `V2` | V | secondary voltage | load flow, dynamic, IEC |
| `V3` | V | tertiary voltage | load flow, dynamic, IEC |
| `X1` | Ω | reactance between windings 1 and 2, on side 1 | load flow, dynamic, IEC |
| `X3` | Ω | reactance between windings 1 and 3, on side 1 | load flow, dynamic, IEC |
| `X2` | Ω | reactance between windings 2 and 3, on side 2 | load flow, dynamic, IEC |
| `R1` | Ω | primary resistance | load flow, dynamic, IEC |
| `R2` | Ω | secondary resistance | load flow, dynamic, IEC |
| `R3` | Ω | tertiary resistance | load flow, dynamic, IEC |
| `VA` | VA | nominal power of the primary | IEC |
| `type` |  | connection: 1 is Y-Y-Y, 2 is Y-Y-D | load flow, dynamic, IEC |
| `phase` |  | phase shift of the delta: 0 is -30 degrees, 1 is +30 | load flow, dynamic, IEC |
| `Vs1` | V | primary system voltage | IEC |
| `Vs2` | V | secondary system voltage | IEC |
| `Vs3` | V | tertiary system voltage | IEC |
| `R1g` | Ω | earthing resistance of the primary neutral | dynamic, IEC |
| `X1g` | Ω | earthing reactance of the primary neutral | dynamic, IEC |
| `R2g` | Ω | earthing resistance of the secondary neutral | dynamic, IEC |
| `X2g` | Ω | earthing reactance of the secondary neutral | dynamic, IEC |
| `R3g` | Ω | earthing resistance of the tertiary neutral | dynamic, IEC |
| `X3g` | Ω | earthing reactance of the tertiary neutral | dynamic, IEC |
| `Z0_12` |  | Z0/Z1 between windings 1 and 2 | dynamic, IEC |
| `Z0_13` |  | Z0/Z1 between windings 1 and 3 | dynamic, IEC |
| `Z0_23` |  | Z0/Z1 between windings 2 and 3 | dynamic, IEC |
| `VAs` | VA | nominal power of the secondary | messages |
| `VAt` | VA | nominal power of the tertiary | messages |
| `VAfp` | VA | nominal power of the primary with fans | nothing |
| `VAfs` | VA | nominal power of the secondary with fans | nothing |
| `VAft` | VA | nominal power of the tertiary with fans | nothing |
| `VApUD` | VA | own base power for percentages of Z12 and Z13 | nothing |
| `VAsUD` | VA | own base power for percentages of Z23 | nothing |

- `type` has to be 1 or 2. A new one has 0, which is refused.
- **X1, X3 and X2 belong to pairs of windings**, as in the test report: 1-2, 1-3 and 2-3. The first
  two are in ohm of side 1, and X2 in ohm of **side 2**. Per cent values of a test report often have
  another base power for each pair: [choose it](gui.md#per-unit-and-percent) above the table.
- A ratio Z0/Z1 of zero counts as 1.
- IEC 60909 uses the power of the primary only.
- The tap changers leave it alone.
- Both stars, or all three, are earthed through their own R and X. For one without earth type 1e6.

### Autotransformer

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `V1` | V | primary voltage | load flow, dynamic, IEC |
| `V2` | V | secondary voltage | load flow, dynamic, IEC |
| `V3` | V | tertiary voltage | load flow, dynamic, IEC |
| `D` |  | connection of the tertiary: 0 is Y, any other D | load flow, dynamic, IEC |
| `X1` | Ω | reactance 1 | load flow, dynamic, IEC |
| `R1` | Ω | resistance 1 | load flow, dynamic, IEC |
| `X2` | Ω | reactance 2 | load flow, dynamic, IEC |
| `R2` | Ω | resistance 2 | load flow, dynamic, IEC |
| `X3` | Ω | reactance 3 | load flow, dynamic, IEC |
| `R3` | Ω | resistance 3 | load flow, dynamic, IEC |
| `Rg` | Ω | earthing resistance | dynamic, IEC |
| `Xg` | Ω | earthing reactance | dynamic, IEC |

- V1 has to be larger than V2.
- 1 is the series winding, 2 the common one and 3 the tertiary. Each impedance is in ohm of its
  own winding, so these are not the values between pairs that a test report gives.
- Rg and Xg are between the common winding and earth. A new one has 1e6 Ω there.
- Elplek's equations for it have peculiarities that pyplek keeps. Read
  [what they are](calculations.md#iec-60909-short-circuit-currents) before relying on it.

### Ideal 1:1 transformer

"Ideal 1:1 YD transformer" only turns the phases by 30° and separates the zero sequences of its two
sides. It has no impedance. With an impedance and another transformer beside it, it can stand for a
connection that has no component of its own.

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `+30?` |  | phase shift: 0 for a lag of 30 degrees, n for a lead of n times 30 | load flow, dynamic, IEC |
| `grnd` |  | whether the star is earthed: 0 is no, any other yes | dynamic, IEC |

## Values that several components have

### Ampacity limits

`A1` to `A4`, in A, of lines, capacitors, generators and transformers. They rise from A1 to A4, and
0 is no limit. They change no result; the diagram [shows which one is exceeded](gui.md#studies).

### Withstand curves of transformers

A transformer with two windings has three, with a number at the end of the names, such as
`oil_air_1`. They change no result, only the
[graph with the curves](gui.md#transformers-cables-and-motors).

| Parameter | Meaning |
|---|---|
| `in_use_` | 1 if it is on the graph when the file is opened |
| `oil_air_` | 0 for a transformer in oil, 1 for a dry one |
| `std_user_` | 0 for the standard one, 1 for own points |
| `curr_factor_` | factor of its currents |
| `time_factor_` | factor of its times |

## Connections and switches

| Component | What it does |
|---|---|
| wire, bus | Connect what touches them, without impedance. Only a bus has parameters. |
| Breaker, breaker-2 | Connect while they are closed. They open only when the user opens them, not when a relay acts. |
| Ground | Earth, for an end of an impedance or of a capacitor. Transformers and feeders have their earthing in their own parameters. |
| Terminating Star | Connects the three phases with each other, with or without a [grounding impedance](#grounding-impedance) at its neutral. |
| Short Circuit | The place of the fault. The type is chosen in the panel. |
| Open line fault | Where the [open line](gui.md#other-studies) opens. In all other calculations it is closed. |
| Text | A text on the diagram. |

A bus and a voltmeter have a nominal voltage of their own. It is used to show the voltage per unit,
and to mark one outside the limits. No calculation takes a voltage from it.

| Parameter | Unit | Meaning | Used in |
|---|---|---|---|
| `Vn` | V | nominal voltage | display |
| `puVmin` |  | least voltage per unit | display |
| `puVmax` |  | greatest voltage per unit | display |

## Measuring and protection

### Current transformers

They measure the current from their first to their second connection, which the arrow shows, and are
the place for relays. They have no impedance and do not saturate. Without any
values they still show the current; the values only matter to the relays.

| Line | Unit | Meaning |
|---|---|---|
| Primary | A | nominal primary current |
| Secondary | A | nominal secondary current |
| Connection |  | 0 is Y, 1 is delta a-b, 2 is delta a-c |
| Ratio |  | transformation ratio, from the currents and the connection |
| Relays set in |  | currents of the relay settings: 0 is primary, 1 secondary, 2 per unit of the nominal secondary current |

| Component | Measures |
|---|---|
| Current Transformer | the three phases |
| Sum Current Transformer | the sum of the three phases, as a core around the whole cable does |
| Summing Current Transformer | its own current and those of [others that it adds](gui.md#values-in-tables) |
| Ground current trafo | the current in the grounding impedance of a generator or of a terminating star |

### Simple relays

A module at a current transformer, with
[these equations](relays.md#simple-overcurrent-relays). Definite time modules ("relay") and at most
one with inverse time can be at the same one. Their currents are primary, secondary or per unit, as
*Relays set in* of the current transformer says.

| Parameter | Unit | Meaning |
|---|---|---|
| `I0` | A | activation current |
| `t` | s | activation time |

The inverse ones are "relay (normal inverse)", "relay (very inverse)", "relay (extremely inverse)"
and "relay (long time inverse)":

| Parameter | Unit | Meaning |
|---|---|---|
| `Is` | A | starting current |
| `k` |  | time multiplier |

### Other relays

"PGQ Overcurrent relay", "Electromechanical relay", "Recloser relay" and "User defined relay" have
modules for the phase, the earth and the negative sequence current, and "Mho distance relay" and
"Polygonal distance relay" have zones. Their settings and equations, and the rules by which all
relays act, are in [Relays](relays.md).

## A component that is refused

"Load (current drain)" comes from old files. Elplek 0.995 does not calculate it any more, and
neither does pyplek.
