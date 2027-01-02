# Changelog

All notable changes to pyplek, the Python port of Elplek 0.995, are recorded here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the
project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Until 1.0 the
Python functions may still change between minor versions.

## [Unreleased]

## [0.3.20] - 2027-01-02

Still alpha. Load flows with small generators, which Elplek leaves without their power or does not
solve, are solved and a message tells it. Dynamic faults that start from such a load flow change with
it. All other results are the same as in 0.3.19.

### Changed

- Load flows that Elplek's simpler equations do not solve are solved with complete ones, and a message
  tells it. Elplek takes a generator with a small current at the beginning for an isolated one. Then the
  load flow may not converge or, with a reactance above about 100 Ω, such as 3 MVA at 13.8 kV, it ended
  with 0 MW there without a word. All other load flows are the same as before.

### Added

- A message where an autotransformer has a wye tertiary. With Elplek's equation its voltage at no load
  is not V3 but a multiple of it, which the message gives, and with a load there more power comes out
  than goes in. The results are the same as before.
- The message that a current transformer leaves out the current of a terminating star on its first side,
  as in Elplek, also in load flows. Only faults gave it.
- The calculation of a fault step by step also for diagrams with a terminating star, which it refused.

### Fixed

- A file that is opened while the window of pyplek is busy for more than ten seconds opens in another
  window. On Linux, macOS and the BSDs the first window could open it too once it was free.
- The calculation of a fault step by step listed the coupled lines of a "Mutual impedance" with an
  impedance between every two of their ends, across the lines too. They are in the matrices only.

## [0.3.19] - 2027-01-01

Still alpha. A current transformer at the middle of a line shows the right current in a load flow, and
messages tell where a result depends on the order of the components in the file. The other results are
the same as in 0.3.18.

### Added

- Messages where the result depends on the order of the components in the file, as in Elplek: how
  different generators on one bus share the reactive power in a load flow, and an IEC 60909 fault on
  the branch to an auxiliary transformer when another generator comes last in the file. The results are
  the same as before.

### Fixed

- The current of a current transformer in a load flow, when it is at the middle of a line and its first
  side is that of the line. The line's current was left out, so it showed 0 A with a load behind it.
  Faults were right.

## [0.3.18] - 2026-12-30

Still alpha. The breaking current of IEC 60909 is corrected for networks with transformers of
different phase shifts in one loop, and its calculation is shown step by step. The other results are
the same as in 0.3.17.

### Added

- The calculation step by step for IEC 60909: the correction factors, the impedances before and after
  them, and the initial, peak and breaking currents. It is in *Report...* after such a fault, and
  `pyplek report --of iec-calculation` writes it.
- A fault to earth at every bus tells at which buses no neutral is earthed, as that at one place does.
  This is in *Messages* and `pyplek all-buses`.

### Changed

- The calculation step by step tells of a second reason for a difference from the dynamic fault: the
  effect of synchronous and asynchronous machines on each other, which Elplek simplifies.

### Fixed

- The breaking current of IEC 60909 in networks with transformers of different phase shifts in one
  loop. It was calculated without the shifts, which is the same in all other networks, and was up to
  2.4 % too small in the diagrams of the tests. Initial and peak currents were right. Four faults now
  agree with Elplek 0.9945.

## [0.3.17] - 2026-12-30

Still alpha. pyplek shows how it calculates: the bus matrices, and a fault step by step with its
equations. One rare dynamic fault to earth is corrected; the other results are the same as in 0.3.16.

### Added

- The bus matrices Ybus and Zbus of the three sequences, in S and ohm or in per unit: *Bus matrices*
  in the *Study* menu, `pyplek matrices` and `elplek.sld_bus_matrices`. Elplek does not show them.
- The calculation of a fault with DYN step by step, with the equations, the values
  in them and the voltages at the buses: *Calculation step by step* in *Report...*, and
  `pyplek report --of calculation`.
- A component that is connected to nothing opens a wire too when it is dragged onto it, as a new one
  does.

### Fixed

- A dynamic fault to earth at the bus of a generator whose Rs, X0 and earthing are all 0 had 1 Ω in
  the zero sequence instead of 0, and gave a much smaller current. The current of that generator
  had no zero sequence. IEC 60909, superposition and faults at other buses were not affected.

## [0.3.16] - 2026-12-30

Still alpha. More slips that give wrong results are told of, a wire opens where a component is put
on it, and the documentation has a first network and its first relays, step by step. The results of
the calculations are the same as in 0.3.15.

### Added

- The documentation has a first network, step by step: drawing it, its data, a load flow, faults and
  a check by hand. A second page protects it with two overcurrent relays.
- *Messages* and `pyplek info` tell of a feeder whose X0 is more than 100 times its positive
  sequence impedance, as when only the three-phase fault of a new one was typed.
- A fault to earth without an earthed neutral is told of, with the transformers and feeders of which
  only Rg or only Xg was left at 1e6 Ω. This is in *Messages*, `pyplek fault` and `pyplek iec`.
- *Messages* and `pyplek info` tell of a wire that goes on below a breaker or current transformer and
  joins its two ends. An open breaker conducted there without a word.
- A component that is put on a wire opens it. The wire went on below the component before, as in
  Elplek, and joined its two ends.

### Fixed

- The page of the components did not say that a new Y-D or D-Y transformer has 1e6 Ω in Rg too, so
  that a zero in Xg alone leaves its neutral without earth.

## [0.3.15] - 2026-12-30

Still alpha. The parameters can be typed in per unit, in percent and by short-circuit data, and the
commands can calculate with other values than those of the file. The documentation has pages about
the components and the relays. The results of the calculations are the same as in 0.3.14.

### Added

- The parameters can be typed and shown in per unit of a base, or in percent of the nominal values
  of transformers and synchronous machines, as in Elplek's windows. The file keeps V, A and ohm, and
  the base, as Elplek does. This was missing in the port and had not been told of.
- Impedances can be typed by other quantities: a feeder by its three-phase and one-phase
  short-circuit currents or powers, or by the ratios of its sequences; feeders and lines by size and
  angle; transformers in percent by Z and X/R, R or the angle, with three windings for each pair.
- The power that the percentages of a transformer belong to can be chosen, also the one with fans.
- A new base can keep the per unit values in place of the ohms, loads are in per unit in the
  scenarios too, and the p.u. calculator opens with the base of the component.
- `--set LABEL.PARAMETER=VALUE`, in every command that reads a diagram, calculates with other values
  without changing the file; `--set TL2.in_use=0` leaves a component out. Elplek has nothing alike.
  Relays and current transformers take the names of their lines: `--set "R1.Set current G=0.5"`.
- `set F1.X1=0.45` in the terminal of the window changes the open diagram, and Ctrl+Z takes it back.
  `impedance-sum`, `k0`, `capacitor` and `per-unit` there also fill in the panel of the calculators.
- `pyplek feeder` gives the impedances of a feeder from its short-circuit currents or powers, and
  `pyplek transformer` those of a transformer from its nameplate in percent, also with three windings.
- The documentation has a page with all the components, what their parameters are, which
  calculation uses them and what to watch for.
- Another page has the relays: their settings, all the equations and constants of their curves, which
  time goes before another, examples of an overcurrent and a distance relay, and what to look at when
  one does not act.
- The equations of the documentation are set as mathematics.
- *Help > Documentation* opens the documentation in the browser.
- *Messages* and `pyplek info` tell of a load whose VA is zero and of a line whose zero-sequence
  impedance is below the positive-sequence one, as when R0 and X0 were not entered. Elplek tells of
  both too.

## [0.3.14] - 2026-12-29

Still alpha. Loads with a negative VA were wrong in faults from the nominal state; now they
agree with Elplek. Results change in diagrams with such loads, and load flows in their last
digits.

### Added

- *Messages* and `pyplek info` tell of a load that supplies active power because its pf is
  negative; a capacitive load has a negative VA too. They also tell of a line with its length in
  metres or an unusual resistance, a transformer with a very large resistance or no-load current, an
  induction motor with its power in kilowatts, and more than 50 units in parallel.
- Faults, the initial state, open lines and the sequence impedances tell of loads with a negative
  VA, as Elplek does: there they are constant impedances.

### Fixed

- Faults from the nominal state, the initial state and the other studies with nominal loads took a
  load with a negative VA as an inductive one. It has the sign of its VA now, which was compared
  with Elplek. This changes the initial state of Elplek's example `elgerd.sld`.
- The load flow has the conductance of 1e-7 S that Elplek puts at each load. Currents change by
  about 1 mA per load at 20 kV and 23 mA at 400 kV, and exports after a load flow agree better.
- The documentation said that Elplek has no capacitive load.

## [0.3.13] - 2026-12-29

Still alpha. pyplek is compared with published results that do not come from Elplek, and tells
of a correction factor that is far from that of IEC 60909. The calculations are those of 0.3.12.

### Added

- *Messages* and `pyplek info` tell of a capacitor of 1 F or more, as when the value is typed in
  microfarads.
- The IEC 60909 studies tell of a three-winding transformer whose factor KT is more than 10 % from
  that of the standard, as with a tertiary of a much smaller rated power. The currents are still
  those of Elplek.
- Three networks of the literature are compared: the test network of IEC TR 60909-4 and the load
  flows of nine buses of Anderson and Fouad and of the IEEE 14-bus system. The first
  shows three rules in which Elplek, and so pyplek, differs from the standard;
  `python-port/VALIDATION.md` describes them.

## [0.3.12] - 2026-12-29

Still alpha. Common slips in a diagram, which gave wrong results without a word, have a message now:
values in the wrong unit, voltages that no network would have, and components that are hidden, loose
or out of use. The calculations are those of 0.3.11.

### Added

- *Messages* and `pyplek info` tell of data that no real component has, as after an error of the
  unit: the reactance of a whole line in place of that per kilometre, a line without a length, and
  the reactances of transformers, synchronous machines, feeders and coupled lines.
- *Messages* names the buses whose voltage without a fault is far from the nominal one, as with a
  load a thousand times too large. If a load flow does not converge, it tells this too.
- *Messages* and `pyplek info` tell of a component exactly on top of another one of its kind, a
  source that supplies nothing and a relay without a current transformer. `pyplek info` also tells
  of components without a source and of open ends.
- If a study needs a short circuit or a source, the ones that are not in use are named.

### Fixed

- The relay coordination, too, tells in *Messages* of components whose ends are joined and of
  voltages far from that of the network.

## [0.3.11] - 2026-12-29

Still alpha. Diagrams in which several components have the same label, as Elplek allows, show the
results of every one of them; before, some were missing without a word. Two frequent slips in a
diagram have a message now. The calculations are those of 0.3.10.

### Added

- *Messages* and `pyplek info` tell of two slips in a diagram that make the results wrong: a line,
  transformer or impedance whose two ends are joined in the drawing, and a nominal voltage more
  than three times as large or as small as that of the network there.

### Fixed

- The ATP and EMTP files of a diagram in which two loads or sources have the same label are written.
  The export stopped with "2 components are labelled".
- Components whose labels repeat, which Elplek allows, all show their results in the window. Their
  notes at the drawing, their phasors and their lines in the table were left out without a word,
  and relays with the same label shared one time. The lists of the relay curves and of the R-X
  diagram tell them apart as "R1" and "R1 [2]".
- `fault --ct`, `iec --ct`, `initial-state`, `open-line` and the files of currents and impedances
  with time also work with labels that repeat, and so does the relay coordination for all
  components except the current transformers and buses that it is asked about. "Calculate 1" took
  the last one of several buses with the same label, and now it says that there are several.

## [0.3.10] - 2026-12-29

Still alpha. The files for ATP and EMTP are corrected further where Elplek's own are wrong: the
capacitance of lines in both, and three-winding transformers and the coupling of parallel lines in
that of ATP. That of EMTP has the last two for the first time. Files with these that were exported
before should be exported again. The new files were compared with the calculations of pyplek, but
not yet opened in ATP or EMTP. The calculations are those of 0.3.9.

### Added

- The EMTP file has three-winding transformers and the lines of a mutual impedance with their
  coupling. Elplek writes nothing for them there, so that its file lacks a part of the network.

### Fixed

- The ATP and EMTP files have the capacitance of the lines. Elplek squares the susceptance, and
  30 uS become 0.00009 uS, so that a line has practically no charging current there. This differs
  from Elplek on purpose.
- The ATP file has the zero sequence impedances of three-winding transformers that the calculations
  have. "Z0/Z1" is given for the pairs of windings, and Elplek takes it for single windings, leaves
  out negative values and forgets the delta. Nothing changes when the three ratios are 1.
- The ATP file has the negative reactance that one winding of a three-winding transformer often has
  in its star, where Elplek writes 0.00001 ohm, and the whole resistance of a delta, where Elplek
  writes a third. A reactance that no transformer can have stays 0.00001 ohm.
- The ATP file has the coupling between the lines of a mutual impedance, which Elplek leaves out.

## [0.3.9] - 2026-12-29

Still alpha. The files for ATP and EMTP are corrected where Elplek's own are wrong: the earthing of
D-Y transformers and the parallel units of two-winding transformers. Files with these that were
exported before give wrong fault currents, and should be exported again. The calculations are those
of 0.3.8.

### Changed

- The report of a load flow no longer calls a voltage outside the limits, such as 20 per unit, when
  the nominal voltage of the bus was never set. It says that Vn is still 1000 V.
- A breaker that is drawn is closed. In Elplek it is open, and a network that was just drawn had no
  voltage until each one was closed.
- A new diagram has the frequency that was chosen last, and not always 50 Hz.
- The labels of relays in two rows near each other stay at their relays: that of an upper one goes
  above it when there is no room below.
- The table and the report of a load flow, and of the network without a fault, have the sum of a
  sum current transformer beside its phase current. Its relays act on the sum, which is zero there.

### Fixed

- The ATP and EMTP files have the right earthing of the secondary of D-Y transformers, with their
  zero sequence impedance. Elplek writes the tap and "+30?" as the earthing in the ATP file and
  none in the EMTP file, so that an earth fault has a wrong current there. These lines now differ
  from Elplek's on purpose.
- The ATP file has all parallel units of two-winding transformers. Elplek writes one, so that a
  fault behind two units has too little current there. This differs from Elplek on purpose as well.
- The EMTP file has the zero sequence and earthing impedances of Y-Y and Y-D transformers divided by
  their parallel units. Elplek divides only R and X, and an earth fault has too little current.

## [0.3.8] - 2026-12-29

Still alpha. It corrects two wrong results: the currents of the relay coordination calculator behind
a "Ground current trafo", and the voltages and currents of parts of a diagram that a dynamic fault
does not reach. The other results are those of 0.3.7.

### Added

- An IEC 60909 fault at every bus tells at which buses of a power station a fault alone has another
  current, because Elplek chooses the correction factors once for all buses. It can be 50 kA
  instead of 32 kA.

### Fixed

- A copy of a summing current transformer with only some of the current transformers that it adds
  gave these the coefficients of each other, and so a wrong sum. Taking one of them out of use did
  the same. Each keeps its own now.
- A copy in another diagram does not name current transformers that are not there any more.
- A diagram that another editor saved as UTF-8 with a byte order mark was read as an old file, and
  could often not be saved.
- A number above the range of Elplek in a file, such as 1e50, is told with its line. It could stop
  the opening with an internal error, as could a relay that is said to be a wire.
- In a dynamic fault, a separate part of the diagram that the fault does not reach showed wrong
  voltages and currents if it had an autotransformer and no path to earth: a current transformer
  could show 706 A instead of 315 A. It has those before the fault now. The fault itself was right.
- A relay equation that divides by zero hid the whole fault in the window. The fault is shown now,
  without the times of the overcurrent relays, and the messages name the relay.
- The relay coordination calculator gave a relay behind a "Ground current trafo" a wrong current:
  112 A instead of 101 A in a line-to-line-to-earth fault, and one in the faults without earth,
  where it has none.
- The command line took `nan` and `inf` as numbers, and wrote currents of "nan A". It refuses them.
  A dynamic fault up to a time such as 1e9 s was calculated without an end; 3600 s is the limit.
- Taking a tool while a component was to be chosen in the diagram, for the relay coordination or a
  calculator, left that button pressed and the wrong cursor. It ends the choosing now.

## [0.3.7] - 2026-12-28

Still alpha. No method of calculation has changed since 0.3.5. It has the changes of 0.3.6 too, which
has no files to download: GitHub had no Mac to build one of its installers.

### Fixed

- A marker of the R-X diagram, or a saved graph, with a character in its name that Elplek's files
  cannot hold, such as Ω or €, was accepted, and the diagram could not be saved any more. It is
  refused at once.
- A damaged copy of unsaved changes could keep the window from opening.
- After a calculation the window could not be lower than 860 pixels, more than the screens of many
  laptops have. The "Study" panel is scrolled when it has no place, and the graphs can be lower.
  On a low screen the phasors and the relay curves are tabs of one place.
- The last line of the results of the calculators could be cut.
- Two examples of the documentation, of the open line fault, did not say which diagram they need.

### Changed

- Faults in diagrams with many hundred components no longer slow down on computers with many
  processors, where sharing the small matrices among them took longer than solving them.
- A version is also published when GitHub has no Mac for its installers, and says that they are
  missing.

## [0.3.6] - 2026-12-28

Still alpha. No method of calculation has changed since 0.3.5. The failures were found by opening,
calculating and editing the diagrams of the project with random changes.

### Fixed

- An IEC 60909 fault on a bus that nothing gives a voltage level, as behind a transformer out of
  use: the window stopped at a division by zero before it showed the results.
- The commands `iec`, `fault` and others ended with a Python traceback on a diagram with an
  unsymmetrical load, or with an open line fault to earth. They tell in one line that it is not
  ported.
- Moving a component in the window could cut its connection to a bus that ends between two places
  of the grid: the new wire ended beside the bus.
- A load multiplier below 1 with more than five digits was used with six in the window and saved
  with five, so that the opened file could give slightly other results.

### Changed

- Large diagrams are drawn faster, with every text at the same place as before: with 1285
  components a change takes 0.3 s instead of 1.7 s, and showing a load flow 1.6 s instead of 9.5 s.

## [0.3.5] - 2026-12-28

Still alpha. No calculation has changed since 0.3.4. The setup program for Windows can be told from
pyplek by its icon, and most of the known differences from Elplek were traced to their causes, most
of them the 32 bits in which Elplek stores its numbers. `python-port/VALIDATION.md` has all of them.

### Changed

- The setup program for Windows has an icon of its own, an arrow into a box. It had that of pyplek,
  so the two looked the same in the taskbar and among the downloads.

### Documentation

- Why Elplek's load flow does not converge in `ex3.sld` and `GPP.sld` is known: a fault drawn on
  the bus of the generators, beside an auxiliary transformer, makes it take them for isolated ones.
  With the fault of `GPP.sld` on another bus Elplek converges, to the currents of pyplek.
- The differences of up to 1.4 A in 8.1 kA in dynamic faults with D-Y transformers after a load flow
  come from Elplek's inductances in 32 bits. pyplek keeps the exact values.
- The differences of IEC 60909 faults with two-winding transformers have the same cause. With
  Elplek's rounding all values of the first comparisons but one agree to the last digit shown.
- The 0.13 A of an induction motor with replaced data have the size of Elplek's rounding too:
  its steps repeated in 32 bits change the current as much, though not to the same digits.
- The 5.5 A that Elplek shows in a phase without a fault, with a Y-Y-D transformer at low
  voltage, come from its rounding: its equations solved in 32 bits give the same currents.
- The earth faults that differ by up to 3 % beside a small wye-wye-delta transformer were wrongly
  explained by rounding alone. When Elplek 0.9945 opens a file, it loses the ratio Z0/Z1 of the
  windings 2-3 in every three-winding transformer after the first one and calculates with 1.
  Rounding is only the last 0.08 %.
- The 0.009 A in 128 A with tap changers, where a transformer follows one at its limit, come from
  Elplek's derivatives in 32 bits. With them at most 0.0013 A are left.
- The impedances of "multi Z" that are 5.5 to 7.5 % smaller in Elplek with a line-to-earth fault
  in `beispiel.sld` come from its 32 bits too, near the end of a short line. With its equations
  solved so, 0.8 to 2.7 % are left, the size of the last bits of its voltages.

## [0.3.4] - 2026-12-28

Still alpha. It corrects dynamic faults with generators and several induction motors. It takes the
place of 0.3.3, which was not published because one of its installers could not be built, and has
all of its changes: the ATP and EMTP exports write synchronous motors, the ATP export also
three-winding transformers and mutual impedances, transformers may have a negative no-load current
in faults, and numbers are rounded as Elplek rounds them. `python-port/VALIDATION.md` has the known
differences.

### Changed

- A version is published also when GitHub has no machine to build the installer for macOS on Intel.
  The page of the release then says that this file is missing.

### Fixed

- Dynamic unsymmetrical and three-phase faults with generators and several induction motors: the
  motors' steady-state fault currents, which the generators' first instant needs, were calculated
  with a motor impedance at the speed of the rotor instead of the frequency of the network. In
  `ex3.sld` the fault current of the line-to-earth fault was 0.16 A from Elplek's and is now
  0.006 A from it.

### Documentation

- The motors' difference in the line-to-earth fault of `beispiel.sld` has an explanation:
  Elplek's single precision. `rounding_sld_beispiel.py` repeats it.

## [0.3.3] - 2026-12-28

Not published; its changes are in 0.3.4. Still alpha. The ATP and EMTP exports write the
components they refused before, and numbers are rounded as Elplek rounds them.
`python-port/VALIDATION.md` has the known differences.

### Added

- The ATP export writes synchronous motors, three-winding transformers and mutual impedances, and
  the EMTP export synchronous motors. Both write a load without voltage or current with its
  nominal impedance. 31 of 85 reference diagrams were refused for these. The files of a new diagram
  with these components are the same as Elplek's, byte for byte. As in Elplek, the coupling
  between the lines of a mutual impedance is not in the ATP file, and the EMTP file has neither
  mutual impedances nor three-winding transformers.

### Changed

- "Separate overlapping components" takes about a third less time, with the same drawings.
- Dynamic faults of a network with generators and motors apart from the fault were compared with
  Elplek and agree.

### Fixed

- IEC 60909 faults and dynamic faults to earth refused a two-winding transformer with a negative
  no-load current. As in Elplek, and as in the port's load flow, it is now taken as its magnitude,
  without the lower limit. Elplek's IEC 60909 currents agree to the last digit.
- Numbers exactly between two others, such as 455.625 with five digits, are rounded up in `.sld`
  files and exports, as Elplek does. They were rounded to the even digit.

## [0.3.2] - 2026-12-27

Still alpha. It corrects the impedance sum, synchronous motors with data out of order, some
relay curves and faults beside a separate part of the network, and it is much faster in large
networks. The cases that were left to compare with Elplek or with its source are done, but
for two that are not possible; `python-port/VALIDATION.md` has them and the known differences.

### Added

- The version of pyplek in the window "About pyplek", and `pyplek --version`.

### Fixed

- A dynamic fault with a generator or motor in a part of the network that is apart from the
  fault, as behind an open breaker, was refused when that part had no path to earth. The
  machines apart from the fault now keep their currents, as in Elplek's `IsFaultFeltHere`.
- A load scenario with wrong values stopped every calculation, also those without it.
- A copied text was not pasted at the pointer.
- With several diagrams open, going to another tab after changing what is shown could give an
  error about the components that were selected before.
- The impedance sum of lines and transformers refused a network with two transformers directly
  in parallel. It now adds them, as long as their ratios and phase shifts are the same.
- A line of length zero that was added first set the reference voltage of the impedance sum.
- The negative sequence of a synchronous motor in a dynamic fault, in the sequence impedances and
  in the initial state took an Xq" out of order as it was, where Elplek replaces it. With Xq" = 0
  for one motor a line-to-line fault current was 0.5 % too large.
- The current for a time on electromechanical, recloser and user defined relay curves could be the
  wrong one of several where the time repeats in the table.

### Changed

- Dynamic faults, relays and distance relays of a large network are about ten times faster, its
  fault at all buses eight times, and the results are written in the window four times faster.
- A calculation that cannot be done names the load, generator or transformer with the wrong
  value. A fault with nothing connected to it is refused in the same words by every method.
- An IEC 60909 fault refuses a synchronous motor with an X" below 0.001 ohm, for which Elplek
  takes another value.
- Unusual data of relays, machines, impedances and distance zones were compared with procedures of
  Elplek's source, which the tests now run themselves.
- Open line faults between generators and with a terminating star were compared with Elplek and
  agree, but for a star at the open line itself, where Elplek's equations are singular.
- The impedance sum of three-winding transformers, parallel lines and loops was compared with
  Elplek and agrees, but for one order of parallel transformers in which Elplek finds 0 V.
- The ampacity limits A1 to A4 that the window shows were compared with Elplek and agree.
- Dynamic faults on coupled lines of 20 and 45 kV beside an earthed line were compared with
  Elplek and agree.
- IEC 60909 faults beside a generator with a three-winding transformer, an autotransformer,
  coupled lines, a capacitor, a sequence impedance or a line on its bus were compared with
  Elplek. Nothing had to be corrected. Earth faults beside one small wye-wye-delta transformer
  differ by up to 3 %, which fits the rounding of Elplek's single precision.

## [0.3.1] - 2026-12-27

Still alpha. It corrects the relay coordination calculator and compares with Elplek the cases
that are common in studies and were left; `python-port/VALIDATION.md` lists the rest.

### Fixed

- The relay coordination calculator took the current of the measuring current transformer with
  the generators' Xq", where Elplek has X" only. With Xq" different from X" it was up to
  0.9 % off in the network where this was found; the position of the fault changed little. The
  graphical interface and the command line use the same calculation.

### Changed

- The project no longer says that pyplek is under the Apache License 2.0: its license is not
  settled, as `LICENSE-STATUS.txt` tells.
- When a motor's data are not enough for a calculation, the message names the motor and the
  data to check.

### Added

- A comparison with Elplek of IEC 60909 faults on the 400 V side of D-Y transformers, with a
  cable and motors. All ten faults agree, and what differs in the fifth digit is shown to come
  from Elplek's single precision.
- A comparison of the curves of transformers, cables, motors and all 128 fuses, and of the
  reading of CSV files, with the numbers and steps in Elplek's source. All digits agree.
- The same comparison of the current for a time of a user defined equation, and of the load
  zones and out-of-step zones of distance relays. They agree.
- A comparison with Elplek of the four fault types from a load flow with D-Y transformers and
  an earthed generator, and of the relay coordination calculator with a fault impedance on the
  same diagram. They agree.

## [0.3.0] - 2026-12-27

Still alpha, and the first version with the graphical interface, which now has what Elplek's
window has, but for what `docs/gui.md` names at its end. It comes with installers. The versions
after it are for corrections, tests and refinement.

### Added

- The graphical interface, `pyplek-gui`: it opens a diagram, shows it,
  calculates its faults and load flow and shows the results at the components. It changes
  parameters, labels, breakers and what is in use, draws new diagrams, moves, turns, copies and
  deletes components, all with undo, and saves the diagram. Relays of all types, current
  transformers, mutual impedances and texts can be added and changed too. F10 shows the
  time-current curves of the relays, at a common voltage, and where they act in a fault; the
  graph can be copied and exported, also as a web page that reads the times. F11 shows
  the currents and voltages of the selected components as phasors, by phase or by sequence. Letters
  choose the component to add. Several diagrams can be open, each in a tab, and the last ones are
  in a menu. A terminal runs the commands of `pyplek` for the diagram that is shown, where their
  faults and load flows appear too. The colors are light or dark, as those of the system or as
  chosen in the View menu. It needs PySide6 (`pip install "pyplek[gui]"`); the calculations still
  need numpy only.
- The R-X diagram of the distance relays, beside their time-current curves: the zones, the
  impedance of the line and those that the relay measures in a fault. The pointer reads the zone
  of any impedance, and the diagram can be copied and exported. Up to five relays can be in it to
  coordinate them, each at the impedance of the lines and transformers that lead to it. In Python
  `sld_distance_characteristics` gives the zones and `sld_distance_paths` those impedances.
- Reports of the results and of the parameters, in the window (*File > Report...*) as PDF, text or a
  web page, and in the terminal as `pyplek report`. Components can be marked to be the only ones
  there; files keep the mark as Elplek's filter (`SldComponent.marked`), and a `¤` at the end
  of a label is no longer read as part of it.
- The results in the diagram find their places together: beside their own component, not nearer to
  another one, and never over each other or a label where there is room.
- Transformers show in the diagram the power that goes into them, as lines do.
- For relays, the window changes what it only kept before: the breakers that choose the settings
  group (`with_relay_conditions`), the load and out-of-step zones of distance relays, points and
  lines of one's own in the R-X diagram (`with_distance_markers`), the relays that are saved to be
  shown together in a graph (`saved_graphs`), and own equations of PGQ relays (`with_equation`).
- Free drawings behind the diagram in the window: rectangles, ellipses, lines, triangles, arrows and
  texts, in the file of the diagram and in Elplek's `.grf` files (`drawings`, `with_drawings`).
- Notes about the diagram, and about relays (`relay_note`, `with_relay_note`), which the box at the
  pointer shows.
- The labels of the diagram can be hidden, all or by the kind of the components.
- Distance relays on both sides of an autotransformer can be in one R-X diagram.
- The readings at the pointer follow it at once in the graphs, which are not drawn again for them.
- The window shows the taps after a load flow with tap changers and the ampacity limits A1 to A4
  that are exceeded (`exceeded_ampacity` in Python), can leave out the impedance correction of
  IEC 60909, and gives small impedances in milliohm.
- Beside the relays, the time-current graph shows what transformers and cables withstand and how
  motors start. A user defined relay can take the curve of a fuse, from Elplek's 128 or from a CSV
  file. In Python these are `sld_equipment_curves`, `fuse_curves` and `read_curve_table`.
- The panel on the right of the window keeps its width when the graphs beside it are closed or the
  program starts again; the diagram takes their place.
- The window has Elplek's relay coordination calculator: the fault at the end of the zone of a relay,
  on a line or between two buses, with the current to set the next relay with.
- The window has Elplek's calculators for the sum of impedances, k0, capacitor banks and per unit
  values, which take lines, transformers and capacitors from the diagram. It calculates the network
  with given terminal voltages too, and writes the files for ATP and EMTP and those of the currents
  and impedances with time.
- *Separate overlapping components* in the window takes apart what a file has drawn on top of each
  other, with everything still connected. A bar offers it when such a file is opened.
  In the terminal it is `pyplek write --separate`, and `pyplek info` counts them. Curves that lie
  on each other are both visible.
- In the window, the diagram can be copied, exported and printed, the table of results copied and
  saved for a spreadsheet, and components found with Ctrl+F. A double click opens or closes a
  breaker, and the right button has a menu. Components can have Elplek's six colors, chosen or by
  their voltage.
- Wires follow a component that is moved in the window: they get longer, shorter or a corner,
  go around what they are not connected to, and stay behind when Alt is held. Relays go along
  with their current transformer. A label is dragged by itself, and changed at its place with
  a double click or F2.
- The window marks what is not connected: loose ends while drawing, and the components without a
  source, which a study leaves out. An error shows the components that it is about, and the
  labels in the messages lead to them.
- The results in the diagram can be those of a phase or a sequence, the power or power factor at
  current transformers, and the voltage of the buses during a fault too, in V or per unit.
  The pointer shows the parameters and the results of a component.
- The window is also in Brazilian Portuguese, if that is the language of the system or the one
  chosen in **View > Language**. Its technical terms are the usual ones of Brazilian texts on
  protection and short circuits, which the documentation lists.
- Several selected components can be changed together in the window: a parameter, whether they are in
  use, and whether breakers are closed. The parameters of a component can be copied to others.
- Wires, transmission lines and breakers can have the other symbols of Elplek, which are also drawn
  now for the diagrams that have them.
- The window shows and changes the title of the diagram and the multiplier of all its loads, and
  lists the open breakers. Files can be dragged into it, and it keeps its size and its place.
- The window calculates a fault at every bus and the load scenarios A, B and C, whose values can be
  changed in the properties of the loads.
- The window shows the zone and the time of the distance relays after a fault, and calculates the
  sequence impedances, the network without a fault and open phases.
- The line of a current transformer reaches the combined and distance relays that lie beside it. The
  place where they get their current is drawn where it is, also for relays that are turned.
- Changes that were not saved can be recovered after the computer went off or the program was
  ended, and a file is on the disk before it takes the place of the old one.
- Installers of the window for Windows, also on ARM, macOS and Linux, which need no Python, packages
  for FreeBSD 14 and 15, and a wheel, which was tried on OpenBSD. In Windows the files of diagrams
  get an icon of their own where pyplek opens them.
- A diagram that is opened from a folder gets a tab in the window that is open already.
- An icon for the program, after that of Elplek.
- `elplek.sld_load_flow_currents.sld_load_flow_current`, the current of a current transformer in
  a load flow.
- `sld_relay_characteristics`, the time-current curves of the overcurrent relays of a diagram,
  and `sld_voltage_levels`, the nominal voltage of each component.

## [0.2.0] - 2026-12-23

Still alpha, without the graphical interface. Most of this version is comparisons with
Elplek of cases that followed only its source before, and the corrections that came out of
them. They were read in Elplek 0.9945, unless an entry says otherwise. What is left without a
reference is in `python-port/VALIDATION.md` and `python-port/SOURCE_MAP.md`.

### Added

- A comparison with Elplek of IEC 60909 faults beside a three-winding transformer whose
  system voltages differ from its rated ones, on all three sides.
- A comparison with Elplek of IEC 60909 faults beside synchronous motors of 120 and
  50 MVA, whose peak currents use 0.05 and 0.07 Xd''.
- A comparison with Elplek of IEC 60909 faults with a synchronous motor on a power
  station's generator bus, which ends that station.
- A comparison with Elplek of IEC 60909 faults beside synchronous motors whose
  transformers have system voltages on the motors' side.
- A comparison with Elplek of IEC 60909 faults with an earthed feeder on the delta side
  of a three-winding transformer.
- A comparison with Elplek 0.995 of IEC 60909 faults with nothing connected to an
  autotransformer's tertiary, and Elplek 0.9945's different values for them.
- A comparison with Elplek of IEC 60909 faults beside a three-winding transformer whose
  primary system voltage of 1000 V sets the low-voltage c of its correction factor, with a
  feeder at 1000 V.
- A comparison with Elplek of IEC 60909 faults on four mutually coupled lines.
- A comparison with Elplek of IEC 60909 faults on mutually coupled lines with negative
  mutual impedances.
- A comparison with Elplek of IEC 60909 faults on mutually coupled lines of different
  voltages. Elplek, and the port with it, calculates all of them with the voltage of the
  first source found.
- `SourceVoltageWarning`: an IEC 60909 fault of a diagram warns when feeders and generators
  of one voltage level differ by more than 1 %. The results are not changed.
- A comparison with Elplek of IEC 60909 faults with a 1:1 ideal transformer on a power
  station's generator bus, and of power stations with the button "ideal transformer" down.
- A comparison with Elplek of IEC 60909 faults with power stations behind Y-Y, D-D and Y-D
  transformers, the last with "+30?" = 5.
- A comparison with Elplek of IEC 60909 faults with parallel transformers and the button
  "ideal transformer" down, D-Y transformers of a power station included.
- A comparison with Elplek of IEC 60909 faults at power stations with several auxiliary
  transformers, and of a fault on such a branch when there are other stations.
- A comparison with Elplek of IEC 60909 faults with the other odd values of "+30?" of Y-D and
  D-Y transformers.
- `SldLoadFlowResult.load_admittances`: the loads as a fault from that load flow has them.
- `mixed_machine_fault_at`: the currents of a `MixedMachineFault` at any times, in Elplek's
  steps.
- A comparison with Elplek of IEC 60909 faults behind breakers and relays on the branches
  from a power station with two generators to its auxiliary transformers.
- A comparison with Elplek of IEC 60909 faults, "Z012" and the faults at all buses with a load
  and a synchronous motor behind an open breaker.
- A comparison with Elplek of distance relays beside open breakers, and of dynamic faults at a
  bus without supply.
- A comparison with Elplek of dynamic faults with two synchronous motors, one of them behind a
  Y-D transformer.
- A comparison with Elplek of dynamic and IEC 60909 faults on eight mutually coupled lines, the
  most Elplek has, with the current of each line.
- A comparison with Elplek of the load flow with isolated generators and loads and with parallel
  tap changers at their limits.
- A comparison with Elplek of IEC 60909 faults on a ring of wires and on crossing wires at a
  power station with auxiliary transformers.
- A comparison with Elplek of dynamic faults with transformers of different phase shifts in one
  loop and a motor alone behind an open breaker.
- A comparison with Elplek of tap changers that leave their limits again.
- A comparison with Elplek of all recloser curves, of relays with a current below the start of
  their curve, and of several `.equ` files.

### Fixed

- Dynamic faults with transformers of different phase shifts in one loop follow the order of the
  file, as Elplek does. Currents after the first instant differed by up to 5.8 %.
- A dynamic fault was refused if a motor was alone behind an open breaker.
- An IEC 60909 fault on a ring of wires at a power station with an auxiliary transformer could
  get the wrong correction factor (76.6 instead of 81.2 kA in the reference case).
- IEC 60909 faults at all buses were refused if one bus has no voltage level, such as one with
  only a motor. That bus now has 0 A, as in Elplek, with a `NoVoltageLevelWarning`.
- The load flow of a diagram with tap changers now has Elplek's 0.001j ohm behind the sources in
  the calculation of the tap derivatives. A tap that follows one at its limit moves by a few
  0.0001 %, and its currents are closer to Elplek's.
- A dynamic fault of a diagram with an induction motor that has no supply, as behind an open
  breaker, stopped with "D/Q voltage changes must be finite". The motor now has no current and
  changes nothing for the others, as in Elplek.
- Dynamic faults at times given with `times=` or `--times` could be far off when the first
  interval was long: 13 % in the fault current of `earth_fault_base.sld` at 0.1 s. The
  calculation now always steps through Elplek's times, whose first steps are of 1 ms. Results
  at Elplek's times, the default, are the same as before.
- Dynamic faults of a diagram with a synchronous motor without supply, earth faults with a
  load or a synchronous motor without supply, and faults from a load flow with such a load
  stopped with an error. They now give the currents of Elplek.
- IEC 60909 faults, sequence impedances and faults at all buses of a diagram with a load or a
  synchronous motor without supply stopped with an error. They now give Elplek's values. A bus
  behind an open breaker has the voltage level of the bus before it, as in Elplek.
- Distance relays after an IEC 60909 fault of a diagram with a relay behind an open breaker
  stopped with an error. Elplek's voltage before the fault also reaches across open breakers,
  which can change the impedance at relays with supply; the port now does the same.
- A dynamic line-to-earth or line-line-earth fault at a bus without supply stopped with
  "Singular zero-sequence network". It now has no current, as in Elplek.
- A distance relay with neither voltage nor current showed zone 1. It now has no zone, as in
  Elplek.

## [0.1.0] - 2026-12-21

The first release, alpha: the calculations without the graphical interface. The port was
developed on the branch `python-port` from 2026-10-24, and everything below is new in it.
What was compared with Elplek is summed up in `python-port/VALIDATION.md`.

### Added

- Reading Elplek's single-line diagrams (`.sld`), and writing them as Elplek 0.995 saves
  them; Elplek's warnings about the parameters it replaces.
- Elplek's load flow, with tap changers, parallel transformers, load scenarios, the load
  multiplier and given generator output voltages; the network without a fault, also with
  unsymmetrical loads.
- Dynamic faults of all four types, from the nominal state or from a load flow, with
  synchronous generators and motors, induction machines, two- and three-winding
  transformers, autotransformers, mutually coupled lines and terminating stars.
- IEC 60909 faults with Elplek's correction factors, power stations and auxiliary
  transformers, low-voltage rules, parallel units and ideal transformers; Ip and Ib.
- Faults at all buses (IEC 60909, superposition and Z012), sequence impedances at a fault,
  and one or two open phases of a line.
- Overcurrent relays (simple, combined, directional, user defined, with Elplek's
  equations and parameter groups), summing current transformers, distance relays and the
  relay coordination calculator.
- Elplek's calculators: shunt capacitor, impedance sum, k0 with its complex calculator,
  and per unit.
- ATP and EMTP exports, also after a load flow, and "Save Currents" and "Save Impedances
  with Time".
- The `pyplek` command (`python -m elplek`) for all of the above, with `bench` to time
  the calculations and `check` to run the comparisons with Elplek.
- Comparisons with Elplek 0.995 kept in `python-port/reference-cases/`, a test suite run
  by GitHub Actions on Python 3.10 and 3.14, and a documentation site built with MkDocs.

### Changed

- The distribution is named `pyplek`, like its command; it was `elplek-python`. The
  Python package is still imported as `elplek`. It is marked alpha: it has no graphical
  interface yet.
- The README is short; the notes on the port moved to the documentation site.

[Unreleased]: https://github.com/sirlobardo/Elplek/compare/v0.3.20...python-port
[0.3.20]: https://github.com/sirlobardo/Elplek/compare/v0.3.19...v0.3.20
[0.3.19]: https://github.com/sirlobardo/Elplek/compare/v0.3.18...v0.3.19
[0.3.18]: https://github.com/sirlobardo/Elplek/compare/v0.3.17...v0.3.18
[0.3.17]: https://github.com/sirlobardo/Elplek/compare/v0.3.16...v0.3.17
[0.3.16]: https://github.com/sirlobardo/Elplek/compare/v0.3.15...v0.3.16
[0.3.15]: https://github.com/sirlobardo/Elplek/compare/v0.3.14...v0.3.15
[0.3.14]: https://github.com/sirlobardo/Elplek/compare/v0.3.13...v0.3.14
[0.3.13]: https://github.com/sirlobardo/Elplek/compare/v0.3.12...v0.3.13
[0.3.12]: https://github.com/sirlobardo/Elplek/compare/v0.3.11...v0.3.12
[0.3.11]: https://github.com/sirlobardo/Elplek/compare/v0.3.10...v0.3.11
[0.3.10]: https://github.com/sirlobardo/Elplek/compare/v0.3.9...v0.3.10
[0.3.9]: https://github.com/sirlobardo/Elplek/compare/v0.3.8...v0.3.9
[0.3.8]: https://github.com/sirlobardo/Elplek/compare/v0.3.7...v0.3.8
[0.3.7]: https://github.com/sirlobardo/Elplek/compare/v0.3.6...v0.3.7
[0.3.6]: https://github.com/sirlobardo/Elplek/compare/v0.3.5...v0.3.6
[0.3.5]: https://github.com/sirlobardo/Elplek/compare/v0.3.4...v0.3.5
[0.3.4]: https://github.com/sirlobardo/Elplek/compare/v0.3.3...v0.3.4
[0.3.3]: https://github.com/sirlobardo/Elplek/compare/v0.3.2...v0.3.3
[0.3.2]: https://github.com/sirlobardo/Elplek/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/sirlobardo/Elplek/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/sirlobardo/Elplek/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/sirlobardo/Elplek/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/sirlobardo/Elplek/releases/tag/v0.1.0
