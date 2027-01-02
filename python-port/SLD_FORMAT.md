# Elplek's `.sld` files

This describes the files that Elplek 0.995 writes and reads, for
`src/elplek/sld.py`. It comes from `SaveDiagram` and `ReadDiagram`
(`Skemproc.pas`), `TComp.WriteComp` and `ReadAndRestoreComp`
(`Skemadef.pas`), and the component definitions in `Imagopas.dfm`. What is said
here to come from the source only has not been tried in the running program.

## Lines

A file is text with one byte per character and CR LF line ends. The reader uses
Latin-1, which keeps every byte. The first character of a line is a flag that
says what the line, or the next one, is:

| Flag | Byte | Meaning | Data |
|---|---|---|---|
| `?` | 3F | information | next line: `version 0.9932` |
| `)` | 29 | load multiplier | next line |
| `£` | A3 | description of a load scenario, four times: none, A, B, C | next line |
| `;` | 3B | component | next lines, see below |
| `!` | 21 | title | next line |
| `#` | 23 | frequency; 60 is 60 Hz and everything else 50 Hz | next line |
| `§` | A7 | relays use 3 I2 (0) or I2 (1) | next line |
| `%` | 25 | line of the note block | same line |
| `}` | 7D | coordination list of relays, `}}` starts one | same line |
| `¤` | A4 | list of Mho distance relays | same line |
| | 80 | list of polygonal distance relays | same line |
| `]` | 5D | conditions for the parameter groups of relays | same line |
| `^` | 5E | drawing element | same line |
| `½` | BD | equation of a PQ relay | same line |

The `½` lines come after the components. `½½` begins an equation; the others are the lines
of an `.equ` file, a number of a kind of data and then the data on the next line: 13 the
name, 14 the text, 12 `name;value` of a name, 15 `caption;place` of the relay's current,
multiplier or adder, and other numbers the drawing. Elplek leaves out the last `½` line of
the file and an equation whose name and text it already has.

Elplek skips a line without a flag; the `2` that ends a component is one.
The reader gives the other skipped lines in `ignored_lines`. It keeps the lines
from `}` on as they are, in `other_lines`.

According to the source, Elplek writes the `§` setting but does not read it
back: `ReadDiagram` compares the line with the flag, not the next one, with
`0`. A file that has the flag would always select I2. This concerns relays
only. `three_times_negative` is what the file says.

## Components

```text
;
feeder_d_img_m                                     drawing, with its direction
320 108 26 20 1                                    left, top, width, height, color
10                                                 number of parameters
20000  0.04  0.4  0  0  0  0.16  1.6  0.04  0.4    parameters
F1;;;;;;;;;;;;                                     label and 12 descriptions
320 124                                            position of the label
Feeder;2007 6 21 22 5 51 890 1                     status; identifier
1  1  0  0                                         Vref, Pref, extra parameter, not in use
2                                                  end
```

- Components with an additional image have its relative position after the
  color.
- Without parameters there is no parameter line. A parameter line longer than
  70 characters goes on in the next line after a `\`, which may also fall
  inside a number.
- Numbers have six significant digits. Old files, or a Windows that uses it,
  have a decimal comma. A parameter that starts with `T` is a text, with `¤`
  for its spaces.
- A label `.` is an empty one, and old files have `nolabel`; both belong to
  components without a label, such as wires.
- A "Summing Current Transformer" has the identifiers of the current transformers that it
  adds in its sixth description, with a `$` after each. Elplek ignores their order when it
  reads the file; see `src/elplek/sld_summing.py`.
- The status repeats the component type, with these exceptions: a closed
  `Breaker` has `wire`, an open `breaker-2` has `open`, and a wire that is not
  in use has `nowire`. Old files have no identifier.
- Lines that start with `&` after the status are comments.
- Old files have two or three numbers after the status; such a component is in
  use.

Some types have more lines before the `2`:

| Type | Lines | Version |
|---|---|---|
| Load | 3, the scenarios A, B, C | after 0.9843 |
| Y-Y transformer | 3, user defined damage curves | after 0.9700 |
| Mho and polygonal distance relay | 6 parameter groups | after 0.9616 |
| PGQ overcurrent and electromechanical relay | 6 parameter groups; 6 descriptions from 0.9614 | after 0.9612 |
| Recloser and user defined relay | 6 parameter groups and 6 descriptions; 36 curves for the latter | after 0.9614 |
| User defined, recloser, PGQ relay | information up to `end of info` | after 0.9740, 0.9742, 0.9904 |

The information has up to 36 lines, six for each group of settings and two for each module,
`...` for an empty one. For a PGQ module with an equation they are its name and text.

`src/elplek/sld_symbols.py` has the drawings, parameter names and defaults.

### Older versions

Parameters that the file does not give keep the defaults of a new component.
Elplek also converts:

- before 0.9692, the resistance and the open-circuit current of two-winding
  transformers change places;
- before 0.9696, the ratio Z0/Z1 of Y-Y, Y-D and D-Y transformers becomes X0
  and R0 (1 is used when it is not positive), and the parameters after it move
  by one place;
- before 0.9671, the negative-sequence impedance of a feeder is the positive
  one;
- a load of a file without scenarios (up to 0.9843) has `1 1 1 1` in all three, as a
  new load does: 1 VA at 1 V;
- before 0.9868, a "Mho" distance relay gets zeros for a fifth zone, as the
  parameters 8, 12, 16 and 20 of the old numbering;
- a polygonal distance relay gets zeros for gamma (5) before 0.9851, for R-/R+
  and a fifth zone (6, 15, 16, 21, 30, 31 and 36) before 0.9869, and for delta
  (6) before 0.9871.

- before 0.9612, the combined overcurrent relays get zeros for two more definite
  times: 12 at place 31 of a PGQ or electromechanical relay, and 24 at place 73
  of a recloser or user defined one;
- before 0.9711, a PGQ or electromechanical relay gets three zeros at place 13
  and six at place 19, for the time adder and the least time.

The zeros for overcurrent relays were not compared with Elplek; they are in
`TCompSet.ReadAndRestoreComp` (`Skemadef.pas`).

## Connections

The file does not say what is connected to what. Elplek finds it from the
drawing at every calculation (`DetermineNodes`, `nodes.pas`), and so does
`connect_sld`:

1. Each drawing has connection points, relative to its corner. Components are
   moved to a grid of 16 pixels when they are read. Wires and buses have a
   variable length.
2. Wires, buses, closed breakers, relays and current transformers connect
   their two ends. Wires and buses also connect along their length, so two that
   cross are connected. The others, and the `wireb` bridges, connect only at
   their ends.
3. Points at the same place, or on the same group of wires, are one node.
   Ground is node 0.
4. A transmission line gets a third node when a component point or the end of a
   wire is at its middle.

The nodes are numbered in the order of the components, the grounded ones first
(`GroundFirst`, `Skemadef.pas`) and the short circuits last (`FaultLast`, moved
backwards one by one to the end). A short circuit at the middle of a line
therefore gives that middle node a number after all others. The numbers are those
of the node names in Elplek's ATP export.

The points of a component begin with its terminals, primary before secondary.
The next ones are internal nodes. A grounding impedance or a ground current
transformer is connected by lying on the neutral point of the component.

A mutual impedance (`mutual8`) has five points for each of its lines, in this order:
the upstream end, the downstream end, the middle and two internal nodes for currents.
Their number comes from the first parameter, not from the symbol (`GetNnod`). The
lines are 32 apart, below each other in the symbols to the right and left and beside
each other in those that go down and up. The old symbol `mutual_a` is refused.

A component that is not in use has no nodes.

## Checks

- All 26 diagrams in `reference-cases/sld/` and the 9 sample files of Elplek
  0.995, from version 0.66 to 0.994, are read without an unknown line, except
  for the one below.
- `reference-cases/compare_sld_fault_position.py`: Elplek's result files give the
  position of the fault in words, which it derives from the nodes. The text is
  the same for the 19 exports that have it. This checks the nodes at the fault.
- The whole network of `beispiel.sld` (ten lines, five transformers, three
  motors, two sources) has the same connections and data as the case in
  `calpos_beispiel_load_flow.py`, which was transcribed earlier and agrees with
  Elplek's load flow.
- `reference-cases/compare_sld_load_flow.py` runs the load flow of 13 diagrams
  with the file as the only input and compares it with Elplek, see
  `SOURCE_MAP.md`.
- `reference-cases/compare_sld_iec60909_fault.py` does the same for IEC 60909
  faults on `lf_yd_earthed_fault.sld` and on copies of it changed in the script.
- `reference-cases/compare_sld_dynamic_fault.py` does the same for dynamic faults
  on 18 of the diagrams, and `reference-cases/compare_sld_dynamic_line_fault.py`
  and `reference-cases/compare_sld_dynamic_connection_fault.py` on copies of `lf_yd_earthed_fault.sld` changed in the script.

The check of `beispiel.sld` found two errors in the transcription. X1 and R0 of
the lines had changed places; with them in order the voltage angles agree within 0.04
degrees, where one was 1.4 degrees off. And the 1 that had been taken for
"+30?" of the Y-D transformers is `VAn`; "+30?" is 0, which is the shift the
case already used.

Four diagrams with a Y-D transformer (`asm_yd_coupled_fault.sld`,
`asm_yd_two_machine_fault.sld`, `lf_yd_earthed_fault.sld`,
`sync_yd_generator_fault.sld`) have three lines `0` that belong to a Y-Y
transformer; by the source Elplek skips them. `asm_motor_fault.sld` had a `\r`
in place of the `\` that continues a line, which made CTM unreadable; it was
corrected.

Conversions of files before 0.9696, open breakers, `breaker-2`, components not
in use and the middle node of lines follow the source and have no reference
from Elplek.
