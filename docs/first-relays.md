# Your first relays

This page protects the network of [Your first network](first-network.md) with two overcurrent
relays, looks at their curves and checks a time by hand. The finished diagram is
[first-relays.sld](first-relays.sld).

![The two relays with their curves for a fault at B4](images/first-relays.png)

The relay q2 protects the load, and q1 the line and what is behind it. For a fault at the load both
see the same current. Then q2 has to act first, and q1 only if that fails.

## Draw them

Open the diagram of the first network and save it under another name.

1. Click on the wire between B2 and the line TL1 and press Delete. Put a *Current Transformer*, of
   the group *Switching and protection*, in its place. It has to touch the bus and the line; if the
   gap is longer, add a wire. Its arrow points away from the bus, to what the relay protects.
2. Replace the wire between B3 and the load in the same way.
3. Draw a bus B4 where the second current transformer and the load meet, with 13800 as its Vn. The
   faults behind the relay will be there.
4. Choose the *PGQ Overcurrent relay* and click at the end of the arrow at the side of CT1, then at
   that of CT2. The relays are named q1 and q2. A blue line shows that they are connected.

Do not only put the current transformer on top of the wire. The fault is not calculated then, with
the message that CT1 is bridged by another connection.

## Choose the settings

Both current transformers get 300 for *Primary*, 5 for *Secondary* and 0 for *Relays set in*. The
relays are then set in primary amperes, which is easier to follow. A real relay is often set in
secondary ones; [Relays](relays.md#what-a-relay-measures) has the difference.

Only the column P, for the phase currents, is filled in:

| Line | q1 | q2 |
|---|---|---|
| Curve group | 1 | 1 |
| Curve | 1 | 1 |
| Set current | 300 | 240 |
| Factor | 1 | 1 |
| Multiplier B | 0.14 | 0.05 |
| Pickup 1 | 2700 | 0 |
| Delay 1 | 0.05 | 0 |

- **Curve.** Group 1 with curve 1 is the standard inverse one of the IEC.
- **Set current.** The load takes 179 A, and q2 has to carry that for ever: 240 A is a third more.
  q1 has more than q2, so that it is never the more sensitive one.
- **Multiplier B.** q2 is fast, because no relay is behind it. That of q1 follows from q2, as shown
  below.
- **Pickup 1.** The largest fault at B3 has 2158 A. 2700 A is 25 % above that, so the fast stage of
  q1 only acts for faults on the line and leaves those behind B3 to q2.

These numbers are an example. How much is left between two relays, and above the load, depends on
the devices and on the rules of the utility.

## See when they act

Choose *IEC* and B4 at *Place*, and press F5 for a three-phase fault. The times are at the relays
and in the table. F7 is the fault from line to earth.

| Fault | Bus | Current | q2 | q1 | Between them |
|---|---|---|---|---|---|
| three-phase | B4 | 2158 A | 0.156 s | 0.487 s | 0.331 s |
| line to earth | B4 | 1590 A | 0.182 s | 0.578 s | 0.396 s |
| three-phase | B3 | 2158 A | does not act | 0.487 s | |

F10 shows the curves of the relays that are selected; hold Ctrl to select both. The curves do not
cross to the left of 2700 A, and no fault behind B3 has more. To the right of it q1 is the faster
one, as it should be for a fault on its own line.

With DYN the fault has 1968 A, because there is no factor of 1.1, and the relays take 0.163 and
0.511 s. The settings have to be right for the largest and for the smallest current.

## Check it by hand

The standard inverse curve is $t = B \cdot 0.14 / (M^{0.02} - 1)$, with $M$ as the current divided by
the set current. For the three-phase fault at B4:

$$
t_{q2} = 0.05 \cdot \frac{0.14}{(2158 / 240)^{0.02} - 1} = 0.156\ \text{s}
$$

q1 should be at least 0.3 s later, for the time of the breaker, the errors of the relays and some
reserve. This gives its multiplier:

$$
B_{q1} \ge (0.156 + 0.3) \cdot \frac{(2158 / 300)^{0.02} - 1}{0.14} = 0.131
$$

With 0.14 it is

$$
t_{q1} = 0.14 \cdot \frac{0.14}{(2158 / 300)^{0.02} - 1} = 0.487\ \text{s}
$$

## How far the fast stage reaches

A shorter line shows what a fault nearer to B2 would do. At 3.3 km the current is 2704 A and q1 acts
in 0.05 s; at 3.4 km it is 2665 A, and the time is that of the curve. So the fast stage covers about
3.3 of the 5 km. In the terminal the file stays as it is:

```powershell
pyplek relays first-relays.sld --iec --at B4
pyplek relays first-relays.sld --iec --at B3 --set TL1.len=3.3
pyplek relays first-relays.sld --iec --at B3 --set TL1.len=3.4
```

## What is still missing

- **Earth faults.** They have been left to the column P here. The column G measures $3 I_0$, which
  the load does not have, so it can be set far lower than the load current.
- **The transformer.** A relay at 69 kV would be the next one, with a time after q1. The curves can
  be [seen at one voltage](gui.md#relays-at-different-voltages), together with what the
  [transformer withstands](gui.md#transformers-cables-and-motors).
- All the lines of the settings and the other types of relays are in [Relays](relays.md), and what
  to look at [when a relay does not act](relays.md#when-a-relay-does-not-act) too.
