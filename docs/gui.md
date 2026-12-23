# Graphical interface

`pyplek-gui` opens a diagram, calculates it and shows the results at the components. This is
its first stage: it does not change or save diagrams.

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
| 3ph, L-L, L-E, L-L-E | F5 to F8 | calculates that fault |
| Load flow | F9 | calculates the load flow, with tap changers if they are chosen in the panel |
| Clear results | Esc | removes the results |

The fault is at the short circuit of the diagram or at the bus that is chosen in the panel. A
dynamic fault starts from the nominal state and has results at 28 times; the panel chooses the
one that is shown.

The diagram shows:

- at the fault, the largest phase current;
- at current transformers, the largest phase current, and at a sum current transformer the
  sum of the three, marked with Σ;
- at overcurrent relays, the shortest time in which one of their modules acts;
- after a load flow, the voltage between phases of the buses, the active and reactive power of
  feeders, generators, loads, motors and lines, and the current of current transformers.

The Results tab has all the values with their angles, and a click on a row finds its component
in the diagram. The Messages tab has the warnings of the calculation, or why the port refuses
it. The panel gives the `pyplek` command that does the same calculation.

## Diagram

The wheel zooms at the pointer, dragging moves the diagram and Ctrl+0 fits it to the window. A
click on a component shows its parameters, with the names that they have in Python.

Positions, connection points, colors and labels are those of the file. The symbols are redrawn
after Elplek's, so they differ in style: a load is an arrow, a feeder a hatched square, and
relays have letters for their type. Components that are not in use are gray. The results are
placed where the file has Elplek's own box for them; the texts themselves were not compared
with those on Elplek's screen.

## Not there yet

Editing and saving, other calculations than those above (distance relays, open lines, all
buses, initial states and load scenarios, which the [command line](command-line.md) has), relay
curves and phasors.
