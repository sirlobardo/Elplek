# Validation against Elplek

This page sums up how far the port has been checked against Elplek itself. The details,
the numbers and the reasons are in `SOURCE_MAP.md`, under the heading named in each row;
this page only gathers them. The port is not a certified engineering tool.

## How the comparisons were made

- Elplek 0.995 (or 0.9945) ran on Windows. Its values were read from the boxes on its
  screen, from its report window or from the files it exported, and saved under
  `reference-cases/` with the diagram that produced them.
- Most diagrams were written by the port, so that every parameter is known; some are
  Elplek's own examples or calculations published by others.
- In the recent comparisons the port's values were written down before Elplek was read,
  and the port was not changed afterwards unless the page says so.
- A value agrees when it is within half a unit of the last digit that Elplek shows, plus a
  small relative margin where Elplek computes in single precision. Each comparison states
  its own limit.
- Many comparisons were also checked against mutations: undoing one rule of the port at a
  time must make the comparison or the tests fail.
- The comparisons are kept as `reference-cases/compare_*.py` (65 scripts) and as tests in
  `tests/` (run by `pytest` locally and in GitHub Actions).

## What was compared

| Area | Compared with Elplek | `SOURCE_MAP.md` heading |
|---|---|---|
| Load flow | feeder, generators (also in parallel and on the feeder's bus), constant-power loads, a free bus, the load multiplier and scenarios, tap changers (also parallel ones, at their limits, and released from them), isolated generators and loads, given output voltages, "unconnected" generators | Current Python load-flow path |
| Load flow from a diagram | the transformer connections, "+30?" = 1, 3, 5, 7, 9 and 11, lines in parallel, capacitor banks | Load flow from a diagram |
| Dynamic faults | synchronous generators, induction motors and generators, synchronous motors (also two, and behind a transformer), Y-D and D-Y transformers (also of different shifts in one loop), mutually coupled lines (up to eight), open lines and line faults, motors and loads without supply, all four fault types, from the nominal state and from a load flow | Dynamic synchronous-generator path, Dynamic asynchronous-machine path, Dynamic fault from a load flow, Dynamic faults from a diagram |
| IEC 60909 faults | feeders (also at 1000 V), generators, induction and synchronous motors, lines (also meshed between a feeder and a generator), two- and three-winding transformers ("+30?" = 0 and all odd values of Y-D and D-Y; also with system voltages, and a Vs1 of 1000 V that sets the low-voltage c of KT), autotransformers, the low-voltage rules, parallel units, power stations (two generators on one station, a station away from a fault, stations with Y-Y, D-D and D-Y transformers), auxiliary transformers (up to three, behind breakers or a relay, and with several stations), mutually coupled lines (up to eight, also with negative mutual impedances, and of different voltages, which Elplek calculates with one of them), ideal transformers (also at a power station and in parallel), impedances and capacitors, terminating stars, open lines; Ip and Ib | IEC 60909 path and its subsections, IEC 60909 faults from a diagram |
| All buses | IEC 60909 at all buses with Zf; superposition and Z012 at all buses; a bus without supply | IEC 60909 faults at all buses, Superposition and Z012 at all buses |
| Sequence impedances | Z1, Z2, Z0 of a diagram | Sequence impedances of a diagram |
| Unsymmetrical loads | phases, neutral voltage, with an induction motor and a generator | Unsymmetrical loads |
| Open line faults | one and two open lines ("Yv=i"), with current transformers beside them | Open line faults |
| Relays | simple, combined, directional, user defined and distance relays, user defined equations, parameter groups, summing current transformers, relays after an IEC 60909 fault | the relay headings |
| Calculators | shunt capacitor, impedance sum, relay coordination, per unit | Calculators of the menu "Advanced" |
| Exports | ATP and EMTP files (also after a load flow), "Save Currents with Time" | ATP export, EMTP export, Save Currents with Time |
| Warnings | every warning text of the port was seen on Elplek's screen | Warnings about parameters |
| File format | diagrams that Elplek saved are written back as the same text, but for the version line and settings that their versions do not write | Writing diagrams |
| Elplek's examples | `autotrafo`, `beispiel`, `distDemo`, `ex3`, `GPP` and others | The diagrams that come with Elplek |
| Published calculations | Belyaeva's example 6; Gai, Bodunov et al. 2021, fig. 6 | Published calculations |
| Published, not with Elplek | the test network of IEC TR 60909-4; the load flows of the nine buses of Anderson and Fouad and of the IEEE 14-bus system | Networks of the literature |

### Where Elplek and IEC 60909 differ

The port gives Elplek's results, and Elplek has other rules than the standard in three places. The
test network of IEC TR 60909-4 shows them (`tests/test_published_networks.py`):

- **Three-winding transformers whose windings have different rated powers.** Elplek calculates all
  three factors KT with the primary power, and that of X23 with the voltage of side 1. The
  standard takes the smaller rated power of each pair of windings. With a tertiary of 50 of 350 MVA the
  fault on its bus is 14 % larger in Elplek and here; on the other buses the three-phase
  current changes by less than 0.01 %. The IEC 60909 studies tell of every such factor that is more
  than 10 % from that of the standard.
- **Power stations without an on-load tap changer.** Elplek has the factor KS for all of them; the
  standard has KSO, with the range pG of the generator's voltage. With 7.5 % the fault on
  the generator's bus is 3.4 % smaller in Elplek and here, and on the nearest high-voltage bus
  0.3 %.
- **Ip near induction motors.** Elplek keeps their 50 Hz reactance in the 20 Hz network. Ip is 1.5 %
  smaller on the bus of the motors and 0.9 % larger on the next one.

With the rules of the standard in their place, the initial currents of three-phase and
line-to-line faults at all ten buses, and Ip at the eight buses for which it is published, agree
within 0.05 %.

## Known differences

These are the differences from Elplek that remain beyond the stated limits. The port keeps
its result in each of them.

| Case | Difference | Explanation |
|---|---|---|
| IEC 60909, Y-Y-D three-winding at low voltage | Elplek shows 5.528 A in an unfaulted phase, the port 0 A | Elplek's single precision: the delta bus has only 1 Mohm to earth; its equations in 32 bits give 5.526 A, in some orders of the components |
| IEC 60909, line-to-line-to-earth on a 1:1 ideal transformer with Z0 = 0 | Elplek 2.4468E5 A, the port 423790 A | Elplek's 1e-10 pivot in single precision, shown by an emulation |
| Dynamic line-to-earth fault of `beispiel.sld` | motors 0.10 to 0.25 A higher in Elplek at the first instant | Elplek's single precision: an emulation of its matrix gives errors of 0.1 to 0.4 A there and 0.01 A in the other faults (`rounding_sld_beispiel.py`) |
| Dynamic fault after a load flow in a hand-made Y-D network | a motor differs by 0.9 A and 1.2 A after the first instant | the phase shift left in that network |
| load flow with a small generator | by its source Elplek does not converge or leaves it without power; the port solves it with complete equations and tells it | `SolveLoadFlow` takes simpler equations for a generator with a small current at the beginning or little effect on its voltage |
| `ex3.sld` and `GPP.sld` load flow | Elplek does not converge; the port finds a solution | a fault drawn on the bus of a power station with an auxiliary transformer makes Elplek take its generators for isolated ones (`FindCompOfNode`); with that the port does not converge either. With the fault of `GPP.sld` on another bus Elplek converges to the port's currents |
| Polygonal distance relay, a reversed zone with alpha of 90 degrees | Elplek's third corner is up to some ohms higher or lower | Elplek multiplies the rounding of R to 32 bits by the tangent of 90 degrees, 2.3e7; the port has the exact corner |
| Polygonal distance relay with a delta of 0, as a new one has | Elplek draws a part of each zone to the left of the reactance axis, the port none | Elplek itself does not use that part: it draws with beta for a delta of 0 (`GetDrawParam`) and calculates with a vertical line (`BothImpedanceZones`). The port draws the zone in which the relay acts |
| Polygonal distance relay, alpha outside 10 to 170 degrees, delta outside -10 to 100 | Elplek draws another polygon | the same: it limits these angles when it draws, not when it calculates |
| `distDemo.sld`, relay zm3 | 7.46E4 and 7.47E4 ohm against 74627 ohm | rounding: 8 mA are the difference of two currents of 39 A, one of them from voltages in single precision |
| Dynamic faults from a load flow with D-Y transformers (`lf_delta_wye_earthed_generator.sld`) | up to 1.2e-4 of the largest current in the row beyond the last digit (1.4 A in 8.1 kA) | Elplek's single precision in the inductances, which changes the leakage reactances by 5.2e-5 and -4.1e-5, and its D-Y equations, below: an emulation of both leaves 3.7e-5 |
| Dynamic faults, primary current of a D-Y transformer (`iec_negative_no_load_current.sld`) | 0.4 % (0.36 A in 96 A) with 30 ohm and a no-load current of 1 A at 13.8 kV; usually much less | Elplek leaves the resistance out of one of the two winding equations, and has a third of it there for D-D; with its equations the three-phase currents agree |
| Relay coordination, "multi Z" with a line-to-earth fault in `beispiel.sld` | the impedance 5.5 to 7.5 % smaller in Elplek | Elplek's single precision near an end of that line: its zero sequence equations solved in 32 bits give \|kf\| = 36.04 ohm, Elplek's 36.03 against the port's 37.83, and leave 0.8 to 2.7 % (`tests/test_relay_zero_sequence_single_precision.py`) |
| Relay coordination, three-phase fault | Elplek's positions depend on where TL1's middle point was before the calculation | Elplek adds the solution saved before the fault, solved with the old middle point; started from that point it agrees |
| "Save Impedances with Time" from 0.332 s on | up to 0.16 % and 0.1 degree | rounding: the 0.3 A of the relay come from the voltages of a line of 0.067 ohm in single precision, in steps of 0.23 mA; the differences are 2.4 steps at most |
| Replaced machine data, Asm1 | up to 2.2e-5 of the current (0.13 A) | fits Elplek's single precision: these data have almost no leakage reactance, and its steps repeated in 32 bits change the current by 1.8e-5 to 2.6e-5. Elplek's digits come out only with data changed by some last places (`tests/test_asm1_single_precision.py`) |
| Load flow with tap changers, a tap that follows one at its limit (`lf_parallel_tap_limits.sld`) | up to 0.009 A in 128 A beyond the last digit | Elplek's single precision in the tap derivatives: with its equations solved in 32 bits at most 0.0013 A are left (`tests/test_tap_derivatives_single_precision.py`) |
| IEC 60909, synchronous motors behind Y-D transformers (`iec_large_synchronous_motor.sld`, `iec_synchronous_motor_ends_station.sld`, `iec_synchronous_motor_system_voltages.sld`), and a generator behind an ideal one (`iec_ideal_transformer_ends_station.sld`) | current transformers up to 7.4e-5 of the largest current in the row beyond the last digit (0.2 A; 1.5 A in 97 kA with the ideal one), one Ip 8.4 A in 99.4 kA, one Ib 0.7 A in 76 kA | Elplek's single precision in the inductances: with them rounded as in `Trafoimp` 1.7e-6 is left at most (`tests/test_iec_transformer_single_precision.py`) |
| IEC 60909, D-Y transformers to 400 V (`iec_low_voltage_side.sld`) | up to 3.4e-5 of the largest current in the row beyond the last digit (0.9 A in an Ib of 30 kA) | Elplek's single precision in the inductances, shown by an emulation that leaves 1.1e-5 |
| IEC 60909, an autotransformer's tertiary with nothing connected (`iec_autotransformer_open_tertiary_d.sld`, `..._y.sld`; also with loads there, `distance_voltage_before.sld`) | Elplek 0.9945 33.4 kA for a three-phase fault where the port has 30.9 kA | Elplek 0.995 agrees with the port; 0.9945's values fit an autotransformer of two windings whose common winding is 0.01 + j0.01 ohm, as in the old model that the 0.995 source has commented out; why 0.9945 uses it was not found |
| IEC 60909, earth faults beside a wye-wye-delta transformer of 10.5/6.3/3.15 kV (`iec_station_neighbours.sld`) | up to 3 % (8780 A in Elplek, 8708 A in the port) | Elplek 0.9945 loses Z0/Z1(2-3) of every three-winding transformer after the first one when it opens a file, and calculates with 1 where the file has 0.9; the way the file is written does not matter. With 1 in the port 0.08 % are left, which its equations in 32 bits reproduce (`tests/test_iec_station_neighbours_single_precision.py`) |
| Impedance sum from T3, one of two transformers directly in parallel (`impedance_sum_loops.sld`) | Elplek adds 2.586 + j50.989 ohm, the port 147.87 + j320.64 ohm | Elplek finds 0 V with currents of 1e14 A in the ideal transformers, so it refers nothing; from the line below them it agrees |
| Open line fault with a terminating star at the same bus (`open_line_generators_star.sld`) | Elplek up to 2.4E6 A and 1088 A in an open phase, the port 3562 A and 0 A | Elplek's equations are singular there: the star and the open line both give the voltage of the bus |
| Load flow with a closed "Open line fault" (`open_line_generators_star.sld`) | the current through it 0.025 A larger in Elplek (40.32 A) | Elplek has 2 uS and -2 uS to earth at its ends, which the port leaves out there |

## From the source only

The port follows Elplek's source in these cases, but no Elplek reference was read. They were
gathered on 2026-12-27 from the headings of `SOURCE_MAP.md` and from the diagrams of the
comparisons. The order is a judgement of how often a case is met in a study and how much a
mistake would change there, not a measurement. Nothing here is known to be wrong. The case that
was first, IEC 60909 faults on the low-voltage side of D-Y transformers, was compared on the
same day and agrees (`tests/test_sld_iec_low_voltage_side.py`).

The curves of transformers, cables, motors and fuses are no longer in the list. Elplek draws them
and shows none of their numbers, so its screen would tell them to a pixel only. Their numbers
were compared with its source instead: the tables are read from `elpleksource.zip`, and its
drawing procedures are repeated line by line in the test, apart from the port. All digits
agree (`tests/test_curves_against_elplek_source.py`). The running program was not compared, and
neither was the place of the curves on its screen.

The same was done, in the same test, with the current for a time of a user defined equation
(`CalculateCurrent`) and with the load zones and out-of-step zones of distance relays, which
Elplek only draws. They agree too.

### First: common in studies

Nothing is left here. The last two cases were compared on 2026-12-27
(`tests/test_sld_delta_wye_earthed_generator.py`):

- Unbalanced dynamic faults from a load flow with D-Y transformers and a solidly earthed
  generator agree.
- The relay coordination calculator with a fault impedance agrees in all four fault types,
  after the correction of an error of the port that this comparison found: with Xq" different
  from X" in a generator, the measured current was up to 0.9 % off. Elplek has fields to type
  the impedance, but it hides them, so "multi Z", which looks for the impedance, was compared.

### Second: less common networks

Nine cases were compared on 2026-12-27. Open line faults between generators, and with a
terminating star behind a line, agree (`tests/test_sld_open_line_generators.py`); "Known
differences" has the star at the open line itself. The impedance sum of three-winding transformers,
parallel lines and loops agrees, after the port learned to take transformers directly in
parallel (`tests/test_impedance_sum_loops.py`); "Known differences" has one order in which
Elplek does not. The ampacity limits A1 to A4 that a current exceeds
agree (`tests/test_sld_ampacity_elplek.py`). Dynamic faults on coupled lines of different voltages,
beside an earthed line and with the symbol in its other directions agree
(`tests/test_sld_coupled_lines_two_voltages.py`). In IEC 60909
(`tests/test_sld_iec_station_neighbours.py`) the rules of three others agree: components that
end a power station, a line at the generator's voltage, and the option "3w trafo impedances
checked". "Known differences" has the earth faults beside one transformer. Distance relays beside
ideal Y-D transformers and autotransformers, and behind an open breaker with a source of their
own, agree (`tests/test_sld_distance_voltage_before.py`), with the autotransformer of Elplek
0.9945 in the port (see "Known differences"). The coordination lists of relays agree in both
directions: Elplek reads those of the port, and the port reads and writes again those of Elplek
(`tests/test_sld_saved_graphs.py`). Nothing of this list is left.

### Last: unusual data

These were compared with Elplek's source, not with the running program.
`tests/pascal_source.py` translates procedures of `elpleksource.zip` to Python by itself, with
their numbers of 32 bits, and `tests/test_unusual_data_against_elplek_source.py` runs them beside
the port on many random and unusual numbers:

- the curves of combined relays with times that repeat in a table: electromechanical ones,
  reclosers and user defined ones. The port was wrong here and is corrected;
- definite time modules with equal currents;
- the corners of polygonal zones with a delta above 90 degrees or sides that do not meet the bottom
  line, and which impedances are inside. "Known differences" has one case;
- the polygons and circles that Elplek draws for the zones, against those of the R-X diagram. They
  are the same but for the two cases of "Known differences";
- generators and synchronous motors with data out of order. The negative sequence of a
  synchronous motor was wrong in dynamic faults and is corrected;
- impedances and lines that are negative, zero or capacitive, at 50 and 20 Hz, also to earth.

By reading only: a relay acts at a current equal to I0 in both (`ActivationTime`), and a current
transformer sums what the components at its first side give out (`TComp.SumCurr`), an
autotransformer with the wrong sign (`AutoTrafoRes`). That sign was compared with Elplek before
(`autotrafo.sld`); `tests/test_sld_autotrafo.py` has the sum with a load beside it. Nothing of
this list is left.

### Not possible here

- The k0 calculator: `k0calcpr.exe` is not in the Elplek installation used.
- A file that Elplek 0.995 itself saved, without using its "Save as" on a diagram.

## Refused on purpose

The port raises an error instead of giving a result that Elplek gives after a warning,
or that depends on the order of the drawing. The main ones:

- an earth fault where ideal transformers with solidly earthed neutrals are in parallel, whose
  zero-sequence currents are undetermined;
- a "+30?" that the transformer's connection cannot have (even clock numbers in a wye-delta, or a part of 30 degrees);
- current drains (disabled in Elplek 0.995);
- unsymmetrical loads in the load flow, dynamic and IEC 60909 faults, as in Elplek, which
  turns those buttons off;
- two feeders on one bus, and two zero-impedance feeders on one bus;
- transformers of one voltage level that differ by more than 0.5 %;
- machine data that Elplek replaces silently (slip, efficiency, power factor,
  locked-rotor current) and data that the machine model cannot take;
- a fault at the bus of a terminating star, and two stars on one bus;
- in the ATP and EMTP exports: more than 16 line sections, for which Elplek writes empty
  lines;
- two inverse relays at one current transformer, and a delta at a summing current
  transformer.
