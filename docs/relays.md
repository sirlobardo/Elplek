# Relays

How the relays of a diagram are set, which equations their curves have and when they act. Drawing
them, their graphs and the windows for them are in [Graphical interface](gui.md#relay-curves), and
the current transformers in [Components and parameters](components.md#current-transformers).

These are Elplek's rules. They are made to coordinate settings, not to imitate the devices of a
manufacturer:

- No relay opens a breaker. All the times are those of a fault that stays.
- An overcurrent relay does not add up the current of the time before. In a dynamic fault it acts
  where the current, as it decays, meets the curve.
- A relay needs values: a new one has only zeros and never acts.

## What a relay measures

The overcurrent relays are set in the current that their current transformer gives. Its line *Relays
set in* tells which one that is:

| Relays set in | A setting of 450 A primary at 400/5 A is typed as |
|---|---|
| 0, primary | 450 |
| 1, secondary | 5.625 |
| 2, per unit of the nominal secondary current | 1.125 |

With a delta connection the relay gets the difference of two phase currents if it is set in
secondary or per unit current. In a three-phase fault that is $\sqrt{3}$ times as much as with Y, so
multiply the settings by $\sqrt{3}$ too: 9.74 in place of 5.625. In primary current the connection
does not matter.

The combined relays have modules for three quantities:

| Module | Dynamic fault | IEC 60909 fault |
|---|---|---|
| P | the largest of the three phase currents | the same |
| G | $I_a + I_b + I_c$, which is $3 I_0$; nothing behind a delta | the same |
| Q | $3 I_2$, three times the negative sequence current | $I_2$, only once |

A file can have an option of Elplek with which Q is $I_2$ in a dynamic fault too; behind a delta it
is always $3 I_2$. A module Q that is set for one of the two methods is therefore wrong for the
other.

At a *Sum Current Transformer* use P, which is the sum of the phases there. After an IEC 60909 fault
G is three times that sum.

**Distance relays always measure in primary volts, amperes and ohms**, whatever the current
transformer is set to. If the settings are in secondary ohm, multiply them by the ratio of the
voltage transformer and divide them by that of the current transformer.

## Simple overcurrent relays

They look at the largest phase current. A "relay" has a definite time: it acts after `t` when the
current is at least `I0`. The four others have an inverse time, with $I_s$ and
$k$ from the lines `Is` and `k`:

$$
t = k \cdot \frac{\beta}{M^\alpha - 1}, \qquad M = \frac{I}{I_s}
$$

| Relay | $\alpha$ | $\beta$ |
|---|---|---|
| relay (normal inverse) | 0.02 | 0.14 |
| relay (very inverse) | 1 | 13.5 |
| relay (extremely inverse) | 2 | 80 |
| relay (long time inverse) | 1 | 120 |

Several of them can be side by side at one current transformer: any number with a definite time and
one with an inverse time. They act as one relay, by the rules below. More than one inverse time is
refused.

## Combined overcurrent relays

One component has several modules, each with an inverse time and up to four definite times. Each
module acts for itself.

| Relay | Modules | Inverse time |
|---|---|---|
| PGQ Overcurrent relay | P, G, Q | an equation from 11 groups, or your own |
| Electromechanical relay | P, G, Q | tables of relays with a disk |
| Recloser relay | P1, P2, G1, G2, Q1, Q2 | tables of recloser curves |
| User defined relay | P1, P2, G1, G2, Q1, Q2 | points that you type, or a [fuse](gui.md#fuses) |

### The settings

| Line | Unit | Meaning |
|---|---|---|
| `Curve group` |  | number of the group of curves; PGQ and electromechanical relays only |
| `Curve` |  | number of the curve in the group; user defined relays have `Points` instead |
| `Set current` | as the relays are set in | Is, to which the curve belongs; without it there is no inverse time |
| `Factor` |  | the curve begins at this multiple of the set current; see below |
| `Multiplier B` |  | time multiplier or time dial; without it there is no inverse time |
| `Adder C` | s | time that is added to that of the curve |
| `Least time` | s | the inverse time is never shorter than this |
| `Pickup 1` to `Pickup 4` | as the relays are set in | current of a definite time |
| `Delay 1` to `Delay 4` | s | its time |
| `Drawn up to` | A | primary current where the curve ends on the graph; it has no effect on the times |
| `Directional` |  | 1 if the module acts only for faults in front of it |
| \|Z line\| | Ω | impedance of the line, for the direction |
| `φ line` | ° | angle of that impedance |
| `Settings group` |  | which of the six [groups of settings](gui.md#values-in-tables) is in use |
| `Automatic` |  | 1 if the positions of breakers choose the group |

`Points` has pairs of a multiple of the set current and a time in seconds, with spaces between them,
such as `1.5 20 3 4 10 0.5`. The currents rise and the times fall. Between two points, as in the
tables of the other relays, the curve is a straight line on logarithmic axes.

The **factor** depends on the relay:

- PGQ and recloser relays: from 1 to 3 the curve begins at that multiple of the set current. Below 1
  it counts as 1. **Above 3 it is a time**: the inverse time is never longer than that many seconds.
  In a dynamic fault the current must still reach the factor times the set current, as if it were a
  multiple too. Elplek's manual says 5 for this limit, but its program has 3.
- Electromechanical relays: the curve begins at the factor or at the first current of the table,
  whichever is larger.
- User defined relays: the curve begins at its first point. A factor above 1 raises that.

### Which time counts

For each module, or for the simple relays of a current transformer together:

1. The definite times are examined first, from the largest pickup down. The first whose current is
   reached gives the time, even if another one would be faster. So a larger pickup should have a
   shorter delay.
2. Only if none acts, the inverse time counts. It is therefore cut off at the smallest pickup.
3. A pickup or a delay of 0 switches that definite time off. For an instantaneous one, type the time
   that the relay needs, such as 0.05 s, and not 0.
4. In a dynamic fault the delays must be shorter than the last calculated instant, or the relay is
   refused.

After an IEC 60909 fault the current is the initial one and does not change.

### Filling in a PGQ relay

A feeder with a largest load of 300 A and current transformers of 400/5 A, set in secondary current:

| Line | P | Why |
|---|---|---|
| Curve group, Curve | 1, 1 | IEC standard inverse |
| Set current | 4.5 | 360 A primary, 1.2 times the load; $360 \cdot 5 / 400$ |
| Factor | 1 | the curve begins at the set current |
| Multiplier B | 0.2 | the time dial, from the coordination |
| Pickup 1 | 100 | 8000 A primary, above the largest fault at the next relay |
| Delay 1 | 0.05 | the relay's own time |

At 3600 A primary, M is 10 and

$$
t = 0.2 \cdot \frac{0.14}{10^{0.02} - 1} = 0.594\ \text{s}
$$

At 9000 A it is 0.05 s. The [graph](gui.md#relay-curves) shows both, and the
[coordination](gui.md#relay-coordination) finds a set current. For the column G, use a set current
below the smallest earth fault and above the unbalance of the load. Columns that stay at 0 do not
act.

### Equations of the PGQ relay

$M = I / I_s$ is the current divided by the set current, $B$ the multiplier and $C$ the adder.

**Groups 1, 2, 3, 7, 9 and 10:**

$$
t = B \cdot \left( \frac{a}{M^p - c} + b \right) + C
$$

| Group | Curve | Name | $a$ | $b$ | $c$ | $p$ |
|---|---|---|---|---|---|---|
| 1 | 1 | standard inverse | 0.14 | 0 | 1 | 0.02 |
| 1 | 2 | very inverse | 13.5 | 0 | 1 | 1 |
| 1 | 3 | extremely inverse | 80 | 0 | 1 | 2 |
| 1 | 4 | long-time inverse | 120 | 0 | 1 | 1 |
| 1 | 5 | short-time inverse | 0.05 | 0 | 1 | 0.04 |
| 1 | 6 | inverse | 9.4 | 0 | 1 | 0.7 |
| 2 | 1 | moderately inverse | 0.0104 | 0.0226 | 1 | 0.02 |
| 2 | 2 | inverse | 5.95 | 0.18 | 1 | 2 |
| 2 | 3 | very inverse | 3.88 | 0.0963 | 1 | 2 |
| 2 | 4 | extremely inverse | 5.67 | 0.0352 | 1 | 2 |
| 2 | 5 | short-time inverse | 0.00342 | 0.00262 | 1 | 0.02 |
| 3 | 1 | extremely inverse | 6.407 | 0.025 | 1 | 2 |
| 3 | 2 | very inverse | 2.855 | 0.0712 | 1 | 2 |
| 3 | 3 | inverse | 0.0086 | 0.0185 | 1 | 0.02 |
| 3 | 4 | short-time inverse | 0.00172 | 0.0037 | 1 | 0.02 |
| 3 | 5 | short-time extremely inverse | 1.281 | 0.005 | 1 | 2 |
| 3 | 6 | long-time extremely inverse | 64.07 | 0.25 | 1 | 2 |
| 3 | 7 | long-time very inverse | 28.55 | 0.712 | 1 | 2 |
| 3 | 8 | long-time inverse | 0.086 | 0.185 | 1 | 0.02 |
| 3 | 9 | recloser curve #8 | 4.211 | 0.013 | 0.35 | 1.8 |
| 7 | 1 | moderately inverse | 0.0515 | 0.114 | 1 | 0.02 |
| 7 | 2 | very inverse | 19.61 | 0.491 | 1 | 2 |
| 7 | 3 | extremely inverse | 28.2 | 0.1217 | 1 | 2 |
| 7 | 4 | inverse | 0.0086 | 0.0185 | 1 | 0.02 |
| 7 | 5 | long-time inverse | 0.086 | 0.185 | 1 | 0.02 |
| 7 | 6 | long-time very inverse | 28.55 | 0.712 | 1 | 2 |
| 7 | 7 | long-time extremely inverse | 64.07 | 0.25 | 1 | 2 |
| 10 | 1 | inverse | 8.9341 | 0.17966 | 1 | 2.0938 |
| 10 | 2 | short inverse | 0.2663 | 0.03393 | 1 | 1.2969 |
| 10 | 3 | long inverse | 5.6143 | 2.18592 | 1 | 1 |
| 10 | 4 | definite inverse | 0.4797 | 0.21359 | 1 | 1.5625 |
| 10 | 5 | moderately inverse | 0.0103 | 0.0228 | 1 | 0.02 |
| 10 | 6 | very inverse | 3.922 | 0.0982 | 1 | 2 |
| 10 | 7 | extremely inverse | 5.64 | 0.0243 | 1 | 2 |

Group 1 is IEC, 2 is IEEE C37.112, 3 is ABB, and 7 and 10 are variants of IEEE C37.112. Group 9,
Noja ANSI, has the curves of group 3. In group 3 the multiplier goes from 0.5 up and is converted:
in the equation it is $(14 B - 5) / 9$ in place of $B$. A smaller one counts as 0.5 and is not
converted, so that the times become longer again.

**Groups 4, ANSI, and 5, IAC:**

$$
t = B \cdot \left( a + \frac{b}{M - c} + \frac{d}{(M - c)^2} + \frac{e}{(M - c)^3} \right) + C
$$

| Group | Curve | Name | $a$ | $b$ | $c$ | $d$ | $e$ |
|---|---|---|---|---|---|---|---|
| 4 | 1 | extremely inverse | 0.0399 | 0.2294 | 0.5 | 3.0094 | 0.7222 |
| 4 | 2 | very inverse | 0.0615 | 0.7989 | 0.34 | −0.284 | 4.0505 |
| 4 | 3 | normally inverse | 0.0274 | 2.2614 | 0.3 | −4.1899 | 9.1272 |
| 4 | 4 | moderately inverse | 0.1735 | 0.6791 | 0.8 | −0.08 | 0.1271 |
| 5 | 1 | extremely inverse | 0.004 | 0.6379 | 0.62 | 1.7872 | 0.2461 |
| 5 | 2 | very inverse | 0.09 | 0.7955 | 0.1 | −1.2885 | 7.9586 |
| 5 | 3 | inverse | 0.2078 | 0.863 | 0.8 | −0.418 | 0.1947 |
| 5 | 4 | short inverse | 0.0428 | 0.0609 | 0.62 | −0.001 | 0.0221 |

**Group 6, MIC**, with other numbers above four times the set current:

$$
t = B \cdot \left( \frac{a}{M^p - 1} + b \right) + C
$$

| Group | Curve | Name | $a$, $M \le 4$ | $b$ | $p$ | $a$, $M > 4$ | $b$ | $p$ |
|---|---|---|---|---|---|---|---|---|
| 6 | 1 | BS142 inverse | 0.14 | 0 | 0.02 | 0.14 | 0 | 0.02 |
| 6 | 2 | inverse | 0.005934 | 0.418944 | 0.001 | 0.006881 | −0.252552 | 0.001 |
| 6 | 3 | very inverse | 52.95384 | 0.923352 | 2.11176 | 28.44709 | 1.007587 | 1.70216 |
| 6 | 4 | extremely inverse | 58.13214 | 0.166533 | 2.1346 | 58.13214 | 0.166533 | 2.1346 |

**Group 8, Basler:**

$$
t = B \cdot \left( \frac{a}{M^p - 1} + b \right) + C + 0.028
$$

| Group | Curve | Name | $a$ | $b$ | $p$ |
|---|---|---|---|---|---|
| 8 | 1 | short inverse | 0.2663 | 0.03393 | 1.2969 |
| 8 | 2 | long inverse | 5.6143 | 2.18592 | 1 |
| 8 | 3 | definite time | 0.4794 | 0.21359 | 1.5625 |
| 8 | 4 | moderately inverse | 0.3022 | 0.1284 | 0.5 |
| 8 | 5 | inverse | 8.9341 | 0.17966 | 2.0938 |
| 8 | 6 | very inverse | 5.4678 | 0.10814 | 2.0469 |
| 8 | 7 | extremely inverse | 7.7624 | 0.02758 | 2.0938 |
| 8 | 8 | BS142 very inverse | 1.4636 | 0 | 1.0469 |
| 8 | 9 | BS142 extremely inverse | 8.2506 | 0 | 2.0469 |

**Group 11, motor protection of General Electric**, has one curve, the standard overload:

$$
t = B \cdot \frac{2.2116623}{0.02530337\,(M - 1)^2 + 0.05054758\,(M - 1)}
$$

Above 8 times the set current the time stays the same, and C has no effect.

**Group 12** has [your own equations](gui.md#values-in-tables).

A multiplier that is too small for a group counts as the smallest one: 0.01 in groups 1, 4, 5, 7, 9
and 10, 0.05 in group 6 and 0.5 in group 2. A number of a curve that a group does not have counts as
its first or last one.

### Curves of the electromechanical relay

| Curve group | Relays | Curve 1, 2, 3 ... | Multiplier B |
|---|---|---|---|
| 1 | General Electric | IAC11, IAC51, IAC53, IAC77, IFC51, IFC53, IFC77, SFC153 | 0.5 to 10, in steps of 0.5 |
| 2 | Mitsubishi | CO9M | 0.5 to 10, in steps of 0.5 |
| 3 | Westinghouse | CO2W, CO6W, CO7W, CO8W, CO9W, CO11W | 0.5 to 11, in steps of 0.5 |
| 4 | English Electric | CDG11, CDG12, CDG13, CDG14 | 0.1 to 1, in steps of 0.05 |

The multiplier is the time dial. There is a table for each step, so another number is rounded to a
step. The adder is added, and the time is not multiplied by anything else. The tables begin at 1.5
times the set current, at 1.1 times for SFC153 and at 2 times for the CDG relays. Below that the
relay does not act, and some tables begin higher.

### Curves of the recloser relay

| Curve | Name |
|---|---|
| 1 to 7 | TCC101 to TCC107 |
| 8 to 19 | TCC111 to TCC122 |
| 20 to 31 | TCC131 to TCC142 |
| 32 to 33 | TCC151 to TCC152 |
| 34 to 38 | TCC161 to TCC165 |
| 39 to 41 | TCC200 to TCC202 |
| 42 | TCC010 |

The time is multiplied by B, and C is added. The curves go from 1 to 200 times the set current. The
two modules of a quantity are for the fast and the slow curve.

### Directional modules

A module with *Directional* at 1 acts only for a fault in front of it, which is where the arrow of
its current transformer points. For a fault behind it the diagram shows R in place of the time. Its
other connection has to be at a bus, for the voltage. After an IEC 60909 fault the direction is not
examined and the module acts.

- In a **three-phase fault** the positive sequence power decides, turned by `φ line`. |Z line| does
  not matter.
- In the **other faults** the negative sequence impedance $V_2 / I_2$ decides, turned by `φ line`: the
  fault is in front if it is below half of `|Z line|`.

The voltage is always the primary one, but the current is the one that the relay gets. So the
impedance of the line, in primary ohm, has to be multiplied by the ratio if the relays are set in
secondary current, and by the nominal primary current if they are set in per unit. At 400/5 A a line
of 8 Ω is 640 Ω there. Nothing corrects the 30 degrees of a delta connection, so use Y. At a *Sum
Current Transformer* there is no negative sequence current, and unsymmetrical faults are always
behind.

## Distance relays

Both types measure three impedances to ground and three between phases:

$$
Z_a = \frac{V_a}{I_a + K_0\,(I_a + I_b + I_c)}, \qquad Z_{ab} = \frac{V_a - V_b}{I_a - I_b}
$$

and so on for the other phases.

After a line-to-earth fault the first ones count, with the settings that end in N. After all the
others the second ones count, also after a line-to-line-to-earth fault. The smallest zone that has
one of the three impedances inside gives the time. If the zones are not in the usual order, their
size decides and not their number.

### Settings of both types

| Line | Unit | Meaning |
|---|---|---|
| `K0`, `K0 angle` | , ° | $K_0 = \dfrac{Z_0 - Z_1}{3 Z_1}$ of the line; the [k0 calculator](gui.md#calculators) gives it |
| `t1` to `t5` | s | times of the zones, faults between phases |
| `t1N` to `t5N` | s | times of the zones, faults to ground |
| \|Z line\|, `φ line` | Ω, ° | impedance of the protected line, for the graph and for a polygon that is turned by γ |
| `Options` |  | 1 turns all zones around, 0 does not |
| `Settings group` |  | which of the six [groups of settings](gui.md#values-in-tables) is in use |

A zone of 0 is not in use. A negative one looks backwards. The load zones and out-of-step zones in
the last lines are only [drawn](gui.md#r-x-diagram).

### Mho distance relay

A zone is a circle through the origin.

| Line | Unit | Meaning |
|---|---|---|
| `Z angle` | ° | angle of the diameter of all the circles, usually that of the line |
| `Z1` to `Z5` | Ω | diameters, faults between phases |
| `Z1N` to `Z5N` | Ω | diameters, faults to ground |

The diameter is how far the zone reaches at this angle. At another angle $\varphi$ it reaches only
$Z \cos(\varphi - \varphi_Z)$, where $\varphi_Z$ is the *Z angle*, so a fault with resistance can be
outside.

### Polygonal distance relay

A zone is a polygon with these sides:

| Line | Unit | Meaning |
|---|---|---|
| `R1` to `R5`, `R1N` to `R5N` | Ω | where the right side crosses the R axis |
| `X1` to `X5`, `X1N` to `X5N` | Ω | how high the top is |
| `α` | ° | angle of the right and the left side to the R axis, usually that of the line |
| `β` | ° | how far the bottom line slopes down to the right of the origin |
| `γ` | ° | tilt of the top; positive raises its right end. It turns where the top meets the line of `φ line`, or of α if that is 0; an angle of 90° or more there leaves no tilt |
| `δ` | ° | angle between the X axis and the bottom line on the left side |
| `R-/R+` |  | the left side crosses the R axis at $-\dfrac{R_-}{R_+} \cdot R$; 0 counts as 1 |

Both R and X are needed for a zone. **δ is 0 in a new relay**, and it does not act to the left of
the X axis then. Elplek's manual says that 0 stands for $90^\circ - \beta$, which is only so in its
drawing.

### Filling in a distance relay

A line of 20 km with R = 0.1, X = 0.4, R0 = 0.3 and X0 = 1.2 Ω/km has

$$
Z_1 = 2 + j8 = 8.25\ \Omega\ \angle\ 76^\circ, \qquad Z_0 = 6 + j24\ \Omega, \qquad
K_0 = 0.667\ \angle\ 0^\circ
$$

The first zone covers 80 % of it without delay, and the
second one 120 % after 0.4 s:

| Mho | Value | Polygonal | Value |
|---|---|---|---|
| K0, K0 angle | 0.667, 0 | K0, K0 angle | 0.667, 0 |
| Z angle | 76 | α, β, γ, δ | 76, 15, 0, 25 |
| Z1, Z1N | 6.6 | R-/R+ | 1 |
| Z2, Z2N | 9.9 | X1, X1N | 6.4 |
| t1, t1N | 0.05 | X2, X2N | 9.6 |
| t2, t2N | 0.4 | R1, R1N, R2, R2N | 5, 8, 6, 10 |
| \|Z line\|, φ line | 8.25, 76 | t1, t1N, t2, t2N | 0.05, 0.05, 0.4, 0.4 |
| | | \|Z line\|, φ line | 8.25, 76 |

A fault in the middle of the line is at $1 + j4\ \Omega$ and in zone 1 of both, and one at 90 % of
it, at $1.8 + j7.2\ \Omega$, is in zone 2. With a resistance of 4 Ω in the middle of the line the
impedance is $5 + j4\ \Omega$: the polygon has it in zone 1, and the circle only in zone 2. How
large R may be depends on the load, whose impedance $V^2 / S$ has to stay outside. The numbers are
an example and not a recommendation for a real line.

If a voltage is nearly zero, as in a fault right at the relay, its impedance has no direction. The
command `pyplek distance` has the two ways of Elplek to decide it then, with `--zero-voltage`.

## When a relay does not act

| What to look at | Why |
|---|---|
| The connection | The relay has to be at the arrow end of a current transformer. *Messages* names the ones that are not. |
| *Relays set in* | A setting in primary amperes is far too high for a relay that gets secondary ones. |
| *Multiplier B* | Without it there is no inverse time, even with a set current. |
| *Delay* | A definite time with 0 s is switched off. |
| *Factor* | Above 3 it is a longest time in seconds, and in a dynamic fault a high pickup too. |
| *Directional* | An R in the diagram is a fault behind the relay. The arrow of the current transformer is its direction. |
| *Settings group* | In automatic mode the breakers may have chosen another group than the one that is shown. |
| The zones | Settings in secondary ohm are not what a distance relay here compares with. |

What was compared with Elplek is in [Validation](validation.md), and the functions for Python are in
[Calculations](calculations.md).
