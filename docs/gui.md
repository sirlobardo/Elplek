# Graphical interface

`pyplek-gui` draws diagrams or opens those of Elplek, calculates them and shows the results at
the components.

![A load flow in the window](images/gui-load-flow.png)

## Install and start

It needs PySide6, which the calculations do not:

```powershell
python -m pip install "pyplek[gui] @ git+https://github.com/sirlobardo/Elplek@python-port"
pyplek-gui network.sld
```

`python -m elplek.gui` does the same. PySide6 has packages for Windows, Linux and macOS. The
window was used on Windows; on Linux only its automatic tests run, and it was not tried on
macOS.

## Studies

| Tool | Key | What it does |
|---|---|---|
| DYN, IEC | | the method for the faults: dynamic or IEC 60909 |
| three-phase, line-to-line, line-to-earth, double line-to-earth | F5 to F8 | calculates that fault |
| Load flow | F9 | calculates the load flow, with tap changers if they are chosen in the panel |
| Clear results | Esc | removes the results and hides the table |

The fault is at the short circuit of the diagram or at the bus that is chosen in the panel. A
dynamic fault starts from the nominal state and has results at 28 times; the panel chooses the
one that is shown. The panel also has Elplek's option to use I2 instead of 3·I2 in the relays, which
starts as the file has it. Another method, place or option calculates the study that is shown
again.

The diagram shows:

- at the fault, the largest phase current;
- at current transformers, the largest phase current, and at a sum current transformer the
  sum of the three, marked with Σ;
- at overcurrent relays, the time in which each module acts: tP, tG and tQ for the phase, the
  earth and the negative sequence current, or t for a simple relay. The second unit of a recloser
  relay follows the first one, and R means that the fault is behind a directional relay.
  The colors are Elplek's: pink, green and blue, and red for the module that acts first of all;
- after a load flow, the voltage between phases of the buses, the active and reactive power of
  feeders, generators, loads, motors and lines, and the current of current transformers.

The table with all the values and their angles opens with the first results. It has a line for
each component or, after a load flow, for each of its terminals, such as `T1 (2)`. A click on
a row finds its component in the diagram. The Messages tab has the warnings of the
calculation, or why the port refuses it.

## Diagram

The wheel zooms at the pointer and Ctrl+0 fits the diagram to the window. The hand moves it, as
do the middle button and a drag with the space bar held. A diagram that is too large to be read
as a whole opens at its short circuit. A click on a component selects it and shows it in the
Properties panel.

Positions, connection points, colors and labels are those of the file. When several labels have the
same position in the file, each one is shown beside its component instead. The symbols are redrawn
after Elplek's, so they differ in style. Components that are not in use are gray.

Labels are placed where the file has them, and results where it has Elplek's own box for them.
A text that would cover the drawing or another text there moves to the nearest free place; this
does not change the file. The times of the relays are the ones that Elplek shows; the texts of
the other results were not compared with its screen.

## Drawing

New (Ctrl+N) starts an empty diagram, whose frequency is in the Study panel. The Components panel
on the left has what can be added:

| To | Do |
|---|---|
| add a component | choose it and click on its place; with Shift the tool stays for the next one |
| draw a wire | click where it begins and at each corner; it ends when it reaches a connection, or with Esc or a double click; Backspace takes a corner back |
| draw a bus | click where it begins and where it ends |
| turn a component | Ctrl+R, before or after adding it |
| move components | drag them, or use the arrow keys; the view follows at its edge |
| make a wire or a bus longer | select it and drag its end |
| select several | drag on the paper around them, Ctrl+click, or Ctrl+A |
| cut, copy and paste | Ctrl+X, Ctrl+C and Ctrl+V, which pastes at the pointer, also in another window |
| delete | Del |

The rules are those of Elplek. Connection points are on a grid, and components are connected where
their points meet, or on a wire or bus. **Two wires that cross are connected.** Wires and buses are
horizontal or vertical. Near a connection the wire goes to it, and what it would be connected to
is green. Moving a component does not take its wires along: select them together. A new component has Elplek's default parameters,
which are not those of a real network, so they must be set before a calculation. Those of a
transmission line are all zero.

A breaker that chooses the parameter group of a relay, or a current transformer that is added by a
summing one, cannot be deleted without it, because the file would then mean something else.

## Changes

The Properties panel has the label of the selected component, whether it is in use, whether a
breaker is closed, and its parameters. Their names are those that they have in Python. Below them is
the meaning of the current one, from the comments in Elplek's source. A double click, or typing on a
line, changes a value; the decimal sign may be a point or a comma, and numbers are kept with six
digits, as in Elplek's files. What is not a number, or a label that the file cannot hold, is
refused.

A change calculates the study that is shown again. Ctrl+Z undoes changes and Ctrl+Y repeats
them, without a limit, until another diagram is opened.

The parameters of current transformers, of combined and distance relays and of mutual impedances
are shown but cannot be changed. Many of them depend on each other or are repeated in the relay's
parameter groups. Elplek's option to use I2 in the relays is kept in the file, as Elplek does,
so it is also a change.

| Tool | Key | What it does |
|---|---|---|
| Save | Ctrl+S | writes the changes to the file |
| Save as | Ctrl+Shift+S | writes the diagram to another file |

Nothing is written before that, and closing the window or opening another diagram asks about
changes that were not saved. A diagram has no edge here, but Elplek does not scroll: what is
outside its window is seen only after moving the diagram with the arrow keys. A diagram that would
be out of sight there, wholly or in part, is moved as a whole in the file, not on the screen. This
assumes a screen of 1920 x 1080 and does not change what is connected. Files are written as Elplek 0.995 does. Before it saves over a file
the interface asks if that changes more than what you did: the file is of another version, has
lines that Elplek does not read or numbers with more than six digits, or another program
changed it meanwhile. The reference diagrams of the repository are the same when they are saved and
read again, except for those digits. Two files that the interface saved were opened in Elplek: one
with a changed parameter, and one with a diagram that had been dragged far away, which appeared
there the same. A diagram drawn here from the beginning has no recorded check in Elplek.

## Not there yet

Combined and distance relays, summing current transformers, mutual impedances and texts among the
new components, other calculations than those above (distance relays, open lines, all
buses, initial states and load scenarios, which the [command line](command-line.md) has), relay
curves and phasors.
