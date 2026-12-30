# Command line

The `pyplek` command (`python -m elplek`) calculates an Elplek diagram (`.sld` file):

```powershell
pyplek info network.sld
pyplek fault network.sld --type le --ct              # dynamic fault, also the CTs
pyplek fault network.sld --old-state load-flow       # "use old initial state"
pyplek iec network.sld --type 3ph --at B2            # IEC 60909 fault on a bus
pyplek load-flow network.sld --tap-changers
pyplek fault network.sld --type le --set F1.X1=0.45  # with another value, only this time
pyplek relays network.sld --type ll                  # when the overcurrent relays act
pyplek distance network.sld --type le                # impedances and zones of distance relays
pyplek export network.sld --atp network.atp
pyplek initial-state network.sld                     # the network without a fault
pyplek z012 network.sld                              # sequence impedances at the fault
pyplek matrices network.sld --matrix zbus            # bus matrices Ybus and Zbus
pyplek all-buses network.sld --method superposition  # "Short Circuit all buses"
pyplek open-line network.sld --phases 2              # two open phases at the "Open line fault"
pyplek coordination network.sld --reference CT7 --measurement CT8 --setting 100 --multi-z
# "calculate 1" of the relay coordination calculator, a fault between two buses
pyplek coordination network.sld --reference CT9 --measurement CT6 --setting 16000 --between B2 B8
pyplek impedance-sum network.sld TL1 TL2
pyplek k0 network.sld TL1
pyplek complex div 0.1+0.4j 2@30                     # the k0 window's complex calculator
pyplek report network.sld --of load-flow --tap-changers   # Elplek's report of the results
pyplek report network.sld --of calculation --type le --at B2   # a fault step by step
pyplek report network.sld --of iec-calculation --at B2   # the same with IEC 60909
pyplek report network.sld --of parameters --output data.html
pyplek write network.sld copy.sld                    # as Elplek 0.995 saves it
pyplek write network.sld tidy.sld --separate         # no components on top of each other
pyplek capacitor --reactive-power 300000             # shunt capacitor calculator
pyplek per-unit --base-kv 20 --base-mva 100 --first 8
pyplek feeder --voltage 13800 --power 500e6 --x-r 10       # impedances of a short circuit
pyplek transformer --voltage 13800 --power 1e6 --z 5 --x-r 6    # impedances of a nameplate
pyplek bench diagrams/ --calc fault,iec --repeat 10   # time the calculations
pyplek check                                         # compare the port with Elplek
```

Every command that reads a diagram takes `--set LABEL.PARAMETER=VALUE`, as often as needed. It
calculates with these values, and the file stays as it is:

```powershell
pyplek fault network.sld --type le --set F1.X1=0.45 --set T1.Rg1=10
pyplek load-flow network.sld --set TL2.in_use=0        # without the line TL2
pyplek write network.sld changed.sld --set F1.X1=0.45  # to keep them
```

- [Components and parameters](components.md) has the names and units, and a wrong name gets the list
  of those that the component has. Capital and small letters differ. Values are in V, A, VA and Ω.
- The [settings of relays](relays.md#the-settings) and current transformers have the names of their
  lines, with the module where there are several: `--set "R1.Set current G=0.5"`,
  `--set "R1.Pickup 1 P=100"` or `--set CT1.Primary=400`.
- `in_use=0` leaves a component out of the calculation, and `in_use=1` takes it in. For a line this
  is not the parameter of the same name, which only belongs to the graph of the curves.
- A component without a label, or whose label another one has too, cannot be changed so.
- A label with spaces needs quotes: `--set "Line 1.len=12"`.

With `--csv` a script can make a table, here in PowerShell for some earthing resistances:

```powershell
foreach ($r in 0, 5, 10, 20) { pyplek fault network.sld --type le --set "T1.Rg1=$r" --csv }
```

`pyplek report` writes the [reports of the window](gui.md#reports) on the screen or, with
`--output`, into a `.txt` or `.html` file; PDF needs the window. `--marked` takes only the
components that are marked for the reports.

`pyplek feeder` gives R1, X1, R2, X2, R0 and X0 of a feeder in ohm from its short circuit, and also
in per unit with `--base-mva`. The three-phase fault is a current or a power with X1/R1. For the
zero sequence add the one-phase fault with X0/R0, and `--rg` and `--xg` if the neutral is earthed
through an impedance:

```powershell
pyplek feeder --voltage 13800 --power 500e6 --x-r 10 --power-1ph 400e6 --x0-r0 5 --base-mva 100
```

What the data mean and which are impossible is told at
[A feeder by its short circuit](gui.md#a-feeder-by-its-short-circuit).

`pyplek transformer` gives the parameters of a transformer in ohm from Z in percent with X/R (`--x-r`)
or the resistance in percent (`--r`). Give one voltage, V1, for two windings. For three windings
give three voltages, and three values for the rest, for the pairs 1-2, 1-3 and 2-3; each pair can
have its own power:

```powershell
pyplek transformer --voltage 138e3,34.5e3,13.8e3 --power 30e6,20e6,20e6 --z 10,16,6 --r 0.6,0.7,0.5
```

The names of the results are those of the [parameters](components.md) in the diagram.

`pyplek bench` reads each diagram, and each `.sld` file of a folder, and runs each
calculation (`load-flow`, `initial-state`, `fault`, `iec`, `z012`, `all-buses`, `relays`,
`distance`) once untimed and then `--repeat` times in the same process; it shows the
median, fastest and slowest time of each, or why the port refused the diagram for it.

`pyplek check` runs the comparators of `python-port/reference-cases`, which compare the
port with what Elplek 0.995 wrote or showed, each in its own process and several at a
time; `-k relay earth` takes only those whose names have one of the texts, and
`--verbose` shows the whole output of those that fail. It ends with status 1 when one
fails. It needs a checkout of the repository, since the comparators are not installed.

Fault types are `3ph`, `ll` (a-b), `le` (a to earth) and `lle` (a-b to earth).
`--csv` writes real and imaginary parts as CSV; otherwise magnitudes and angles in
degrees. Warnings, Elplek's warnings about replaced parameters among them, go to the
error stream, and a diagram that the port refuses ends the
command with status 1. `pyplek <command> --help` lists the options.
