# Command line

The `pyplek` command (`python -m elplek`) calculates an Elplek diagram (`.sld` file):

```powershell
pyplek info network.sld
pyplek fault network.sld --type le --ct              # dynamic fault, also the CTs
pyplek fault network.sld --old-state load-flow       # "use old initial state"
pyplek iec network.sld --type 3ph --at B2            # IEC 60909 fault on a bus
pyplek load-flow network.sld --tap-changers
pyplek relays network.sld --type ll                  # when the overcurrent relays act
pyplek distance network.sld --type le                # impedances and zones of distance relays
pyplek export network.sld --atp network.atp
pyplek initial-state network.sld                     # the network without a fault
pyplek z012 network.sld                              # sequence impedances at the fault
pyplek all-buses network.sld --method superposition  # "Short Circuit all buses"
pyplek open-line network.sld --phases 2              # two open phases at the "Open line fault"
pyplek coordination network.sld --reference CT7 --measurement CT8 --setting 100 --multi-z
# "calculate 1" of the relay coordination calculator, a fault between two buses
pyplek coordination network.sld --reference CT9 --measurement CT6 --setting 16000 --between B2 B8
pyplek impedance-sum network.sld TL1 TL2
pyplek k0 network.sld TL1
pyplek complex div 0.1+0.4j 2@30                     # the k0 window's complex calculator
pyplek report network.sld --of load-flow --tap-changers   # Elplek's report of the results
pyplek report network.sld --of parameters --output data.html
pyplek write network.sld copy.sld                    # as Elplek 0.995 saves it
pyplek write network.sld tidy.sld --separate         # no components on top of each other
pyplek capacitor --reactive-power 300000             # shunt capacitor calculator
pyplek per-unit --base-kv 20 --base-mva 100 --first 8
pyplek bench diagrams/ --calc fault,iec --repeat 10   # time the calculations
pyplek check                                         # compare the port with Elplek
```

`pyplek report` writes the [reports of the window](gui.md#reports) on the screen or, with
`--output`, into a `.txt` or `.html` file; PDF needs the window. `--marked` takes only the
components that are marked for the reports.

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
