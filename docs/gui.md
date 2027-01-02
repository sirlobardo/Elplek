# Graphical interface

`pyplek-gui` draws diagrams or opens those of Elplek, calculates them and shows the results at
the components.

![A load flow in the window](images/gui-load-flow.png)

## Start

[Getting started](getting-started.md#install) tells how to install it. Then start *pyplek* from the
menu of the system, or in a terminal, with or without a diagram:

```powershell
pyplek-gui network.sld
```

`python -m elplek.gui` does the same if it was installed with pip.

The window was used on Windows. On the other systems nobody has used it yet: its automatic tests
run on Linux, and the installers are installed and started on each system, on BSD without a screen.

## Several diagrams

Each diagram has a tab above the drawing, and *Open* takes several files at once. A file that is
opened from a folder, or with `pyplek-gui file.sld`, gets a tab in the window that is open already;
`pyplek-gui --new-window` opens another one. *Open* begins in the
folder that was used last, also after the program was closed, and
**File > Open recent** has the last ten diagrams. Files with the extension `.sld` can also be
dragged from a folder into the window. A tab keeps its
own changes, results, selection, curves and part of the diagram that is shown, and a `*` tells that
it has changes that are not saved.

- Ctrl+Tab and Ctrl+Shift+Tab go to the next and the previous one, and tabs can be dragged.
- Ctrl+W or the ✕ of a tab closes it. It asks first when there are changes to save, and so does
  the window for each of its diagrams.
- Components can be copied from one diagram and pasted in another.
- The studies, *Undo* and the terminal work with the diagram that is shown.

![Three diagrams](images/gui-tabs.png)

The window has the size, the place and the panels that it had when it was closed. The results, the
curves and the phasors come back only when they are asked for.
The panel on the right keeps its width until the line beside it is dragged; the diagram takes the
place of a panel that is closed.

## When the program does not end well

Two seconds after a change pyplek keeps a copy of the diagram, also of a new one without a file, in
a folder of its own. When the computer goes off or the program is ended, the next start tells which
diagrams had changes that were not saved and offers to recover them. They open with a `*`, and
their files stay as they are until you save. *Undo* does not go back to before the recovery.

The copy is removed when the diagram is saved or closed. The copies are in
`%LOCALAPPDATA%\pyplek\recovery` in Windows, `~/.local/share/pyplek/recovery` in Linux and
`~/Library/Application Support/pyplek/recovery` in macOS.

## Light and dark

The window has the light or dark colors of the system, also when they change. **View > Theme**
chooses one of them, and the choice is kept for the next time. What is copied or exported is
always light, as for paper.

![The dark colors](images/gui-dark.png)

## Language

The window is in English or in Brazilian Portuguese: in Portuguese if that is the first language of
the system, and otherwise in English. **View > Language** chooses one of them, which the window has
when it is started again.

What is in a diagram stays as it is, and so do the symbols of the parameters, such as `Vn` and `X"`,
the decimal point, the letters that choose a component and the files. The commands of the terminal
answer in English. A few messages about calculations that the window does not normally reach are in
English too.

The texts are in `elplek.gui.portuguese`, with the English ones as their keys.

### Portuguese terms

The technical terms were compared with 20 texts in Brazilian Portuguese on short circuits,
protection, machines and transformers, and the most usual ones were taken, unless they also mean
something else. The numbers are those of the texts that have each term:

| Term of the window | Texts | Others that were found |
|---|---|---|
| *pickup* | 7 | *corrente de partida* 5, which is also the starting current of a motor |
| *corrente de ajuste* | 6 | *corrente ajustada* 0 |
| *temporização* | 10 | *atraso* 6, *retardo* 2 |
| *tempo de atuação* | 10 | *tempo de operação* 6 |
| *multiplicador de tempo* | 3 | *dial de tempo* 1 |
| *normalmente inversa* | 3 | *normal inversa* 3, less often in them; *inversa padrão* 1 |
| *coordenograma* | 5 | *curva tempo-corrente* 1 |
| *curva de suportabilidade*, of a transformer or cable | 2 | *curva térmica* 1, *curva de dano* 0 |
| *curva de partida*, of a motor | 3 | |
| *quadrilateral* | 4 | *poligonal* 0 |
| *diagrama R-X* | 4 | *plano R-X* 3 |
| *unidade de fase*, *unidade de terra* | 2, 3 | *elemento de fase* 3, *de terra* 2 |
| *impedância da linha* | 6 | |
| *perda de sincronismo* | 1 | *oscilação de potência* 3, which is not always one |
| *fator de compensação de sequência zero* | 3 | *residual* 1, *de terra* 1 |
| *alcance resistivo*, *alcance de reatância* | 4, 1 | |
| *ângulo de torque máximo* | 1 | |
| *curto-circuito trifásico*, *bifásico*, *fase-terra* | 12 | *falta*, as usual, but also of an open phase |
| *falta série* | 2 | *abertura série* 1, *abertura de fase* 1 |
| *motor de indução* | 7 | *motor assíncrono* 1 |
| *equivalente do sistema* | 6 | *alimentador* 7, mostly of a circuit that leaves a substation |
| *toroidal*, of a current transformer | 3 | *TC de sequência zero* 1 |
| *a vazio*, of a transformer or motor | 7 | *em vazio* 3 |
| *delta* | 13 | *triângulo* 5 |
| *fluxo de carga* | 8 | *fluxo de potência* 7 |
| *regime permanente*, of the network without a fault | 13 | *pré-falta* 8, of the state just before one |
| *impedância de sequência* | 8 | |
| *rotor bloqueado* | 4 | *rotor travado* 3 |
| *impedância constante*, of a load | 5 | |
| *tensão nos terminais* | 5 | *tensão terminal* 1 |
| *tensão base*, *potência base* | 3, 3 | *de base* 1 |

*Dupla estrela* and the current between its neutrals are the words of a
[work of the UFMG](https://repositorio.ufmg.br/bitstream/1843/BUOS-8D8GDH/1/89m.pdf) on the
protection of capacitor banks. The two times of a fuse, *mínimo de fusão* and *total de
interrupção*, are the words of an
[article of the SBSE](https://sba.org.br/open_journal_systems/index.php/sbse/article/download/2237/2050).
No text has a name for the adder of a curve (*tempo adicional*), for a group of settings (*grupo de
ajustes*), for a current transformer at a neutral or for Elplek's own components, such as the
terminating star: those are translations.

Some of the texts, which can be read on the Internet:

- [Mendes, UFU, 2018](https://repositorio.ufu.br/bitstream/123456789/23697/4/ProjetoProte%c3%a7%c3%a3oSobrecorrente.pdf),
  [Toyoshima, USP, 2012](https://bdta.abcd.usp.br/bitstreams/8503d8d2-0862-49c2-815e-e9b022c44cfa),
  [Pereira, UNESP, 2023](https://repositorio.unesp.br/bitstreams/3abcaf6a-e370-4342-945e-d46ee052d839/download),
  [Coelho, UFSC, 2025](https://repositorio.ufsc.br/bitstream/123456789/267623/1/TCC_Natan_assinado_assinado.pdf)
  and a [work of the UFRJ](https://pantheon.ufrj.br/bitstream/11422/7438/1/monopoli10001264.pdf) on
  overcurrent relays
- [Reis, UFMG, 2015](https://repositorio.ufmg.br//bitstreams/9cf2016f-6bc1-4d21-81f7-65b52b3e2221/download),
  [Costa, UFCG, 2016](https://dspace.sti.ufcg.edu.br/jspui/bitstream/riufcg/580/3/CEC%c3%8dLIA%20ALVES%20BURITI%20DA%20COSTA%20%e2%80%93%20DISSERTA%c3%87%c3%83O%20%28PPGEE%29%202016.pdf),
  [Silva, UFC, 2024](https://repositorio.ufc.br/bitstream/riufc/79160/3/2024_tcc_icfsilva.pdf) and
  [Calero, Guzmán and Benmouyal, SEL](https://selinc.com/api/download/6377/?lang=pt) on distance
  relays
- [Grigoletto, UNIFEI, 2013](https://repositorio.unifei.edu.br/jspui/bitstream/123456789/791/1/dissertacao_grigoletto_2013.pdf),
  [Dias, UNIFEI, 2016](https://repositorio.unifei.edu.br/jspui/bitstream/123456789/530/1/dissertacao_dias_2016.pdf),
  [Carvalho Filho, UFJF, 2014](https://repositorio.ufjf.br/jspui/bitstream/ufjf/698/1/marciodecarvalhofilho.pdf)
  and [Ruback, UFJF, 2016](https://repositorio.ufjf.br/jspui/bitstream/ufjf/3657/1/rodolfooliveiraruback.pdf)
  on short circuits, the first two with IEC 60909
- [Medeiros, UNIFEI, 2015](https://repositorio.unifei.edu.br/jspui/bitstream/123456789/171/1/dissertacao_medeiros_2015.pdf)
  and [Muniz, UFES, 2006](https://sappg.ufes.br/tese_drupal//tese_614_dissert_pablo.pdf) on motors,
  [Novais, UFU, 2019](https://repositorio.ufu.br/bitstream/123456789/26574/7/ModelagemTransformadoresPotencia.pdf)
  and [Kitano, UnB, 2019](https://repositorio.unb.br/bitstream/10482/38338/1/2019_FernandaTakahashiKitano.pdf)
  on transformers, and
  [Mardegan, 2010](https://www.osetoreletrico.com.br/wp-content/uploads/2010/08/Ed54_fasc_protecao_seletividade_capVII.pdf)
  on earth faults

## Studies

| Tool | Key | What it does |
|---|---|---|
| DYN, IEC | F3, F4 | the method for the faults: dynamic or IEC 60909 |
| three-phase, line-to-line, line-to-earth, double line-to-earth | F5 to F8 | calculates that fault |
| Load flow | F9 | calculates the load flow, with tap changers if they are chosen in the panel |
| Relay curves | F10 | shows or hides the [curves of the relays](#relay-curves) |
| Phasors | F11 | shows or hides the [phasors](#phasors) |
| Terminal | F12 | shows or hides the [terminal](#terminal) |
| Clear results | Esc | removes the results and hides the table |

The fault is at the short circuit of the diagram or at the bus that is chosen in the panel. A
dynamic fault starts from the nominal state and has results at 28 times; the panel chooses the
one that is shown. The panel also has Elplek's option to use I2 instead of 3·I2 in the relays, which
starts as the file has it, and *IEC impedance correction*: without it, IEC 60909 uses the
impedances of generators and transformers as they are in the diagram. Another method, place or option calculates the study that is shown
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
  feeders, generators, loads, motors, lines and transformers, and the current of current
  transformers.
  Those of a line or a transformer go in at its first terminal; Elplek has them in its table only;
- after a load flow with tap changers, the tap at the transformers: the factor of V1/V2, as in
  Elplek. The table has also the change of the secondary voltage in percent;
- without a short circuit, in red, the ampacity limit that a line, transformer, generator or
  capacitor exceeds, such as `I > A2`. The limits A1 to A4 are in its properties, in rising order,
  and zero is no limit. They are compared with the largest phase current at the first terminal,
  divided by the number of parallel ones.

Impedances below 0.1 Ω are in mΩ.

*Results in the diagram*, in the *Study* panel, chooses what is shown, as three buttons of Elplek
do, without another calculation:

- **Phase** (Ctrl+H takes the next one): the worst phase, which has the largest current or the
  lowest voltage, phase a, b or c, or the positive, negative or zero sequence. The texts then begin
  with what they are, such as Ia, I2 or Ubc.
- **CTs** (Ctrl+I): the current, the power of the three phases or the power factor at the current
  transformers, or nothing. A sum current transformer has no power, and IEC 60909 has only
  currents.
- **Buses** (Ctrl+U): the voltage of buses and voltmeters between phases, to earth or per unit, or
  nothing. It is chosen for faults and for the load flow separately; a fault starts without it. Per
  unit is of the nominal voltage Vn of the bus, which is 1000 V until it is changed, and a value
  outside puVmin and puVmax is red. A sequence is always that of the voltages to earth; Elplek
  can also show those between phases, whose zero sequence is always zero.

After an IEC 60909 fault the voltages are those that Elplek gives to distance relays. The powers and
per-unit voltages follow Elplek's source; they were not compared with its screen.

When the pointer rests on a component, its parameters appear and, after a calculation, its
currents, the voltages between phases and the times of a relay. Parameters that are zero are
left out.

The table with all the values and their angles opens with the first results. It has a line for
each component or, after a load flow, for each of its terminals, such as `T1 (2)`. After a
fault the buses with a label have their voltages to earth there. A click on
a row finds its component in the diagram. The Messages tab has the warnings of the
calculation, or why the port refuses it.

### Every bus

*Every bus*, the last one in the list of places, calculates the fault at each bus in turn, as
Elplek's "Short Circuit all buses". Each bus shows the largest current of a fault there, and the
table has the currents of its phases.

- With DYN it is Elplek's method "Superpos", whose currents are those at the beginning of a dynamic
  fault, except for small differences. With IEC it is that of IEC 60909, which gives only their
  sizes.
- Elplek chooses the correction factors of IEC 60909 for a power station once for all buses. At a
  bus between its generators and the unit transformer, a fault alone can so have another current,
  usually by some percent, but 50 kA instead of 32 kA in one of the reference diagrams. From 1 % on
  the messages name such buses; calculate the fault at each of them alone.
- A short circuit that is drawn apart from the buses is one more place.
- There are no phasors, relay times or currents at current transformers: for these, choose one
  place.

### Load scenarios

Elplek has three scenarios, A, B and C, in which each load has other values. *Loads* in the panel
chooses one of them for the load flow and for the state before a dynamic fault; IEC 60909 has no
loads. The list also has the descriptions of the file, if there are any. The file does not keep
which one is chosen.

With a scenario, the properties of a load have a second column with its values there. A load to
which none were given has 1 VA at 1 V, as in Elplek. That is almost no load in the load flow, but
less than 1 Ω before a dynamic fault. A message names these loads, and a button under the list
gives them their own values to start with.

### Relay coordination

*Study → Relay coordination* opens a panel for two overcurrent relays: one that is set already, near
the fault (downstream), and one nearer to the source (upstream), which has to act later than it. The
fault moves away along a line until the first relay is just about to act. The current that the second
one has then is what it is set with.

1. Choose the relay that is set, from the list or with ◎ and a click in the diagram. Its primary
   current is filled in where its curve has one; that of a simple relay has to be typed.
2. Choose the relay to be set.
3. Choose the type of the fault and its place: a line, or *Between two buses*, where the line is
   found too. If several ways lead from one bus to the other, choose the buses to avoid. For the
   unsymmetrical faults one also chooses which current is compared.
4. Press *Calculate*.

The panel then has the place of the fault, in per cent of the line, and the currents of both relays.
The diagram, the table, the phasors and the curves show all the rest of that fault. *Curves of both
relays* shows when each of them acts. The time between them is for the user to choose. The short
circuit of the diagram is not moved: it does not need to be at a line, as it does in Elplek.

If the first relay acts for every fault up to the far end, *Increase the fault impedance* looks for
the impedance with which it is just about to act there; this is Elplek's "multi Z". As in Elplek, the
search takes the voltage before the fault in proportion to its place on the line. Where the full
calculation in the diagram gives other values, the panel has them too. The old initial state is only
in the `coordination` command.

### Distance relays

A fault also shows what the "Mho" and the polygonal distance relays do: the zone that the
impedance is in and its time, or that it is outside the zones. A relay without current shows
nothing. The table has the three impedances in primary ohm: those to earth (Za, Zb and Zc) after a
line-to-earth fault and those between phases (Zab, Zbc and Zca) after the others, as Elplek shows
them. The zone is that of the chosen time, and changes when the impedance does. The time of the
relay that acts before all the others is red, whether it is a distance or an overcurrent relay.
F10 shows the zones and the impedances in the [R-X diagram](#r-x-diagram).

### Calculators

*Study > Calculators* opens a panel beside the diagram with four of Elplek's calculators. They
calculate while one types, and their results can be selected and copied.

![The sum of impedances](images/gui-calculators.png)

- *Impedance sum* adds lines and transformers that are in series. Press *Add from the diagram* and
  click them one after another, from the source on; a second click takes one out again. The ones of
  the sum have a blue frame. With a transformer among them, everything is referred to the voltage of
  the first one, as with Elplek's "Lines and Transformers"; a list chooses the windings of a
  three-winding transformer and whether a wye-delta transformer counts with its Z0, and ∞ stands for
  Elplek's 1e6 ohm. *Put the sum into a line* writes the length and the impedances per km into the
  line that is clicked next. *A point on the way* finds the line where a part of the sum is reached,
  and the parameter s1 to connect a fault there.
- *k0* is $\dfrac{Z_0 - Z_1}{3 Z_1}$, of a line of the diagram or of other values, which can be written with
  magnitude and angle too. The list *Result* has the other operations with both numbers. Elplek's
  calculator calls them A and B.
- *Capacitors* has a shunt capacitor bank. In an unearthed double wye some units of a group can be
  faulted, which gives a current between the neutrals.
- *p.u.* converts two impedances in percent to ohm, and combines them.

### Other studies

These are in the *Study* menu, and use the chosen loads:

- *Sequence impedances at the place* is Elplek's button "Z012": Z1, Z2 and Z0 of the network at the
  place of the fault. The table has Z1 and Z2 with the subtransient reactances (X″) and with the
  transient ones (X′), and Z1 with the synchronous ones (Xd). At *Every bus* each bus shows the size
  of its Z1. It is also in the menu of a bus.
- *Bus matrices (Ybus and Zbus)* shows the matrices of the network, see [Bus matrices](bus-matrices.md).
- *Network without a fault* is Elplek's button "Yv=i": the steady state with the given voltages of
  feeders and generators, and with loads as constant impedances. A load flow instead keeps the
  power of the loads.
- *Open line* opens phase c, or b and c, at the component "Open line fault", which has to be in the
  diagram once. It is also in the menu of that component. Relays are not checked, as in Elplek.

The phasors, the current transformers and the voltages of the buses are shown as with the other
studies. There are no phasors for the sequence impedances.

*Given terminal voltages*, in the panel below the load flow, is Elplek's "Solve net with given
generator OUTPUT voltage": generators and feeders have their voltage at the terminals, and loads
and motors are constant impedances. F9 calculates it, also with tap changers.

## Relay curves

F10 shows the time-current characteristics of the overcurrent relays, on logarithmic axes, beside
the diagram. They are those of the relays or current transformers that are selected; Ctrl+click
selects several, and the list on the right shows or hides each one.

![The curves of four relays after a fault](images/gui-relay-curves.png)

- Each relay has a color. The line is solid for the phase, dashed for the earth and dotted for the
  negative sequence current.
- The currents are primary ones, whatever the relay is set in.
- The pointer reads the times of all the curves at a current, the shortest first, and how much
  later each one is than the one before it.
- After a fault a thin line is the current that the relay measures as time goes on, and a dot is
  where it acts. The time there is the same as in the diagram.
- A change of a setting moves the curve at once.
- *Copy* puts the graph on the clipboard as an image, and *Export...* saves it as PNG, SVG or PDF.
  It has a legend there, and always the same size.
- *Export...* with the type *Interactive web page* saves one HTML file that opens in any browser,
  without the internet or pyplek. The pointer reads the times there as in the window, and a click
  on a name hides or shows its curve.

Where curves of two relays lie on each other, the lower one is wider, so that both colors are seen.

### Relays at different voltages

![Two relays at both sides of a transformer, at 65 kV](images/gui-relay-coordination.png)

To compare relays at both sides of a transformer, the currents of all curves are referred to one
voltage, with the ratio of the voltages. If the relays of the diagram are at several voltages, the
box *Currents at* has them. It follows the first relay that is shown until another voltage is
chosen there. *Own voltage* leaves each curve at the voltage of its relay, and then the curves
cannot be compared.

The voltage of a relay is that of the transformer winding that it is connected to or, without a
transformer, that of a feeder or generator. This is what Elplek does with *Transform Current Param
with Voltage*, but this part comes from its source and was not compared with its screen. The ratio
is right for a three-phase fault. In an unsymmetrical fault the phase currents at the two sides of
a delta-star transformer have another ratio, so read the times there from the dots, which use the
current that each relay measures.

### Transformers, cables and motors

A relay has to act before the equipment is damaged, but not while a motor starts. For that the graph
can have the curves of the equipment too: click a transformer, a line or a motor, or Ctrl+click it
after the relay, or check it in the list, where it comes after the relays.

![The curves of a relay and of the motor that it protects](images/gui-equipment-curves.png)

- **Transformers** with two windings have a withstand curve, with dashes and dots: how long they
  bear a multiple of the nominal current. It needs the nominal power and voltage only. Above 500 kVA
  there is a thinner second line for faults that happen often, which depends on the impedance;
  the relay should stay to the left of it then.
- **Lines and cables** have one with constant I²t. It needs a current in `curr` and how long
  the line bears that in `time`. It goes from `min_time` to `max_time`. A line with the values of a
  new one, 100 A or 1 A for 1 s, has none.
- **Induction motors** have a starting curve, with two dots between the dashes: the starting current
  during the starting time, and then the nominal current. The relay should stay to the right of it.

In the properties a transformer can be dry instead of in oil (`oil_air_1`), and the currents and
times can have factors. It can also have own points: with `std_user_1` at 1 the line `points_1`
takes them as multiples of the nominal current and times in seconds. There are three such curves;
the second and third are in the list if `in_use_2` and `in_use_3` are 1. The curves that Elplek has
on its graph are checked when a file is opened. Checking them here does not change the file.

These curves are calculated as Elplek's source does it, but no file with them was compared with
Elplek's screen. Elplek shows one transformer, one line and one motor at a time, here there can be
several, with the colors of the graph instead of those of the file. The standard curves are
simplified; for a real transformer or cable use those of its manufacturer.

### Fuses

A fuse is a *User defined relay* at a current transformer. Select that relay and click
*Fuse curve...* in the properties:

![The window for the curve of a fuse](images/gui-fuse.png)

- The fuses are the 128 curves of Elplek, by type, nominal current and, for some, the minimum
  melting or the total clearing time. *From a file...* reads others from a table in CSV format, as
  manufacturers give them: a line with *Current* and *Time* for each curve, and the names in the line
  above.
- The curve goes to one column of the relay, P1 at first. The relay is set so that the curve is in
  primary amperes, whatever the ratio of the current transformer is, without definite times or
  direction. In Elplek these settings are made by hand. Undo takes all of it back at once.
- For both times of a fuse, use P1 for one and P2 for the other.

The fuse is written in the file as Elplek does, and the properties show its name. In eight of
Elplek's curves two neighboring points are in the wrong order, where the curve is nearly vertical;
their values are sorted here. As in Elplek, a curve of a user that ends below 0.011 s is
moved up until it ends there, which is 0.001 s for some of the fuses.

### What the curves are

Their equations, and which time goes before another, are in [Relays](relays.md). The curve ends at the relay's *Drawn up to*, if it is not 0. Elplek's settings that hide a
curve or give its color and thickness are not used. The curves are calculated with the functions that
give the times of the relays, which were compared with Elplek; the graph itself was not.

From Python, `elplek.sld_relay_characteristics.sld_relay_characteristics` gives the points of the
relays, `elplek.sld_equipment_curves.sld_equipment_curves` those of the equipment and
`elplek.fuse_curves.fuse_curves` the fuses.

### R-X diagram

The second tab of the curves has the zones of a distance relay, circles or polygons, with
resistance and reactance in primary ohm. A click on a distance relay in the diagram shows its
zones, and the box on the left has the relays too.

![The zones of a distance relay and the impedances after a fault](images/gui-r-x-diagram.png)

- Each zone has its number and its time on its line. The boxes *Zones* hide some of them.
- The thick black line is the impedance of the protected line, from the settings of the relay.
- After a fault, a circle, a square and a triangle are the impedances of the three phases, and the
  table below has their values. The zone that they activate is filled. They move when another time
  is chosen. An arrow at the border is an impedance that is farther away; without current there is
  none.
- *Automatic* takes the settings and impedances to ground (21N) after a line-to-earth fault and
  those between phases (21) after the others, as Elplek does. The other two always show one of them.
- The pointer reads an impedance and the zone that it would be in, which is Elplek's activation test.
- The wheel zooms at the pointer, dragging moves the diagram, and *Show all* or a double click
  shows all of it again.
- *Copy* and *Export...* give the part that is seen, with the values below it.
- If breakers choose another group of settings than that of the properties, the title has its number.
- A polygonal relay with a delta of 0, which a new one has, does not act to the left of the
  reactance axis. Elplek draws a part of the zone there, but does not use it either; here it is not
  drawn. For a part on that side give delta a value, such as 90 minus beta.

The load zones and the out-of-step zones of a file are dashed lines. As in Elplek, they have no
effect on the relay. They cannot be changed in the window yet, and Elplek's markers are not there.

#### Several distance relays

![Three distance relays at the impedances between them](images/gui-r-x-coordination.png)

Ctrl+click adds other distance relays to the one that is shown, up to five, and so does the menu
*Other relays*. Each one has a color, and its zones begin at the impedance of the lines and
transformers that lead to it, which are the black line with their names. So one sees how far a zone
reaches into those of the next relay, and which of them is faster.

The relay that was there first is at the origin. pyplek does by itself what Elplek leaves to clicks:

- It takes the way with the least impedance through lines, impedances and transformers.
  An autotransformer has the impedance that its equations in the calculations give, with nothing at
  the third terminal; Elplek cannot add one.
- Impedances at another voltage are referred to that of the first relay, with the nominal ratios of
  the transformers. Elplek adds the ohms as they are, so that its graph is another there. The table
  below has what each relay measures at its own voltage.
- A relay that looks the other way, by the arrow of its current transformer, is turned around. In
  Elplek this is a button.

In a three-phase fault, the marks of all the relays are then at one place. They are apart if a source
or a load is between the relays, or after a line-to-earth fault, because each relay has its own k0.

A right click in the diagram puts a point or a vertical or horizontal line of your own there, with a
name, a symbol or a color, and for one function of the relay or for both. A double click on one
changes it, and *Markers* has them all. They are in the file as Elplek writes them, which reads
those of pyplek and the other way round.

*Saved graphs* keeps the relays that are shown under a name, in the diagram, and shows them together
again. The time-current graph has the same menu, for its relays. These are Elplek's *Save Relay List*
and *Save/Recall/Delete*, and the lists of its files are there too. The curves of transformers, cables
and motors are not in such a list and stay as they are. When a relay is deleted, it goes out of the
lists. Elplek adds the lines of a list only in the forward direction and at most six of them, so
that a graph with relays behind the first one is another there.

The zones decide as those that were compared with Elplek; the graph itself was not compared.
From Python, `elplek.sld_distance_relays.sld_distance_characteristics` gives the zones, and
`elplek.sld_distance_coordination.sld_distance_paths` where the other relays are.

## Diagram

The wheel zooms at the pointer, Ctrl++ and Ctrl+- zoom too, and Ctrl+0 fits the diagram to the window. The hand moves it, as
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

### Labels that are shown

*View > Show labels* hides all labels and shows them again. *View > Labels by kind...* chooses the
kinds of components that have theirs, or only the components that are in the
[report](#reports). Texts are a kind too, which hides the texts themselves. *View > Show drawings*
is for the [free drawings](#free-drawings). The images and prints are as the diagram on the screen.

The status bar tells when some labels are hidden, and a click there opens the choice. It is for all
open diagrams, changes no file, and is not kept when the program ends, as in Elplek.

## Drawing

New (Ctrl+N) starts an empty diagram, whose frequency is in the Study panel. The Components panel
on the left has what can be added:

| To | Do |
|---|---|
| add a component | choose it and click on its place; with Shift the tool stays for the next one |
| draw a wire | click where it begins and at each corner; it ends when it reaches a connection, or with Esc or a double click; Backspace takes a corner back |
| draw a bus | click where it begins and where it ends |
| turn a component | Ctrl+R, before or after adding it |
| move components | drag them, or use the arrow keys; their wires follow, and the view does at its edge |
| move components without their wires | hold Alt |
| move a label | click on its component, or on the label, and drag the label; a text that would cover something goes to the nearest free place, which is shown while dragging |
| change a label | double click on it, or F2; Enter takes the new one, Esc leaves the old one |
| make a wire or a bus longer | select it and drag its end |
| select several | drag on the paper around them, Ctrl+click, or Ctrl+A |
| cut, copy and paste | Ctrl+X, Ctrl+C and Ctrl+V, which pastes at the pointer, also in another window |
| delete | Del |

With the diagram in focus, which a click on it gives, letters choose what to add. One that has
several kinds goes to the next each time it is pressed. F1 shows all the keys, and *Help > Documentation* opens these pages
in the browser.

| Key | Adds |
|---|---|
| W, B, L | wire, bus, transmission line |
| I | impedances: impedance, sequence, isolating, mutual |
| K | capacitor |
| E | earthing: ground, grounding impedance, terminating star |
| F, G | feeder, generator |
| M | motors: asynchronous, synchronous |
| D | loads: load, unsymmetrical load |
| T | transformers: Y Y, Y D, D Y, D D, three-winding, autotransformer, ideal |
| S | breakers |
| C | current transformers: one for the phases, for the sum, summing, ground |
| R | simple overcurrent relays: definite time, normal, very, extremely, long time inverse |
| P | combined relays: PGQ, electromechanical, recloser, user defined |
| Z | distance relays: mho, polygonal |
| U | voltmeter |
| X | faults: short circuit, open line |
| N | text |
| V, H | nothing: they select and take the hand |

The rules are those of Elplek. Connection points are on a grid, and components are connected where
their points meet, or on a wire or bus. **Two wires that cross are connected.** Wires and buses are
horizontal or vertical. Near a connection the wire goes to it, and what it would be connected to
is green. A combined or distance relay gets its current where the arrow of a current transformer
or the right side of a simple relay ends: click there to add it. A short line at the relay is at
this place, and is blue when the relay is connected there. Its other connection is for
the voltage, which only distance and directional relays need.

The wires follow a component that is moved: they get longer, shorter or a corner, and a wire is
added between components that touched each other. What was connected stays connected. A wire
goes around what it is not connected to, because crossing it would connect it. The relays of a
current transformer and the earthing at a neutral go along. A wire between two others moves
to the side only. While dragging, the wires are shown as they will be. If there is no
free way, the wire stays where it was and the window says so. With Alt held, only the
component moves, as in Elplek.

A component that is put on a wire opens it: the wire ends at its two sides, and Ctrl+Z takes back
both. The wire has to reach from one side to the other, with nothing else connected in between. In
Elplek it goes on below the component and joins its ends. The same happens when a component that is
connected to nothing is dragged onto a wire, but not with Alt held. One that is connected, or is
turned, does not open it; [a message](#what-is-not-connected) tells of the wire then.

A new component has Elplek's default parameters,
which are not those of a real network, so they must be set before a calculation. Those of a
transmission line are all zero, and so are the settings of a relay, which then does not act. Only
the coupling of a mutual impedance is another one than Elplek's, 0.5 and not 1 Ω/km, with which
the lines cannot be calculated.

A breaker that chooses the settings group of a relay, or a current transformer that is added by a
summing one, cannot be deleted without it, because the file would then mean something else.

### Components on top of each other

In some files components are drawn on top of each other, as Elplek shows them too. A bar above
the diagram says so when such a file is opened. *Separate* makes room between them, and so does
**Edit > Separate overlapping components** at any time. *Not now* closes the bar, which does not come
back for this file until the program is started again. Nothing is moved without asking.

Everything stays connected as it was, each relay keeps its current transformer, and no wire
goes around one. Ctrl+Z takes it back, and the file changes only when it is saved. What belongs on
another component stays there, such as a short circuit or what earths a neutral. If the wires have no
way for some components, they stay too, and the status bar says so.

### Free drawings

The *Drawings* tab on the left has rectangles, ellipses, lines, triangles, arrows and texts. They
are behind the components and change no result.

| To | Do |
|---|---|
| draw one | choose it and drag from one corner to the other; a click gives it a usual size, and with Shift the tool stays for the next one |
| write a text | choose the T, click on its place and type; Enter begins another line, a click elsewhere takes the text and Esc does not |
| change a text | double click on it |
| change the size | select it and drag one of its handles |
| change how it looks | select it and choose the colors, the width of the line, the direction or the font in the tab; with nothing selected these are for the next one |
| put it in front of or behind another one | the menu of the right button, or *Edit > Drawings* |

Drawings are moved, copied, pasted and deleted as components are, also together with them, and undo
takes every change back. While another tab than *Drawings* is open, a click inside a filled one goes
through it to what is there; a click at its line selects it.

The file of the diagram has them as Elplek does. *Edit > Drawings* also opens and saves Elplek's
files with only drawings (`.grf`). Elplek 0.9945 shows the drawings and diagram notes of a file that
pyplek wrote as they are here. No file with drawings that Elplek itself wrote was available. In the dark colors a drawing is shown
lighter or darker than its own color, which the file and the documents have.

### Notes

The *Notes* tab on the right has a text about the whole diagram. A dot at its name tells that there
is one. Relays that Elplek has notes for, which are the distance, PGQ, electromechanical, recloser
and user defined ones, have a *Notes...* button in their properties, and the box at the pointer
shows them. Notes are saved in the file, which can hold only the characters of Western European
languages; the window says so when there is another one.

## What is not connected

An orange ring marks a terminal that touches nothing, and the end of a wire that leads nowhere, while
the diagram is drawn. It goes when something is connected there. An open end can be meant,
as the tertiary of a transformer: *View > Mark loose ends* hides the rings.

A calculation leaves out the components that no feeder or generator is connected to. They have an
orange frame then, and the status bar and *Messages* name them. Those behind an open breaker are
not mentioned.

If a study cannot be calculated, the status bar tells why, and the components that the reason is
about have a red frame. When the equations of the network have no solution, the calculation does not
know the reason; the window then shows what is not connected, which is the usual one. If a short
circuit or a source is missing, those that are not in use are named. In
*Messages* a click on the label of a component goes to it.

*Messages* also names slips with which a study still has results, but wrong ones:

- a component exactly on top of another one of its kind, as after pasting twice: one is seen, and
  both count;
- a feeder or generator without any other equipment, although the diagram has more;
- a relay that is at no current transformer, and so measures nothing;
- a line, transformer or impedance whose two ends are joined by a wire, a bus or a closed breaker;
- a breaker or current transformer with a wire that goes on below it, as after moving it there. An
  open breaker then opens nothing;
- a nominal voltage more than three times as large or as small as that of the network there,
  such as 230 V in place of 230 kV. The network has the voltage of its transformers or, without
  one, that of its feeder or generator. IEC 60909 does not use the voltages of loads, and so it
  says nothing about them;
- a line without a length, or with a reactance below 0.01 or above 1.5 Ω/km or a susceptance above
  0.001 S/km. The usual reason is the reactance of the whole line in place of that per kilometre. A
  line of 1 km may have the values of the whole line, and nothing is said about these;
- a reactance of a transformer with two or three windings, or X" of a synchronous machine, below
  0.5 % or above 150 % of the nominal impedance, if the nominal power is given;
- a load with a negative pf, which supplies active power. Elplek has no other sign for a
  capacitive load: it is entered with VA and pf negative. This holds for the load flow; faults
  from the nominal state take such a load as a capacitor of its whole VA, without active power.
  Nothing is said here about a negative VA alone, which stands for power that is supplied; the
  studies in which such a load is only an impedance tell of it, as Elplek does;
- a load whose VA is zero;
- a line longer than 1000 km, as with a length in metres, or of more than 30 Ω/km;
- a line whose R0 is below R or X0 below X, as when they were not entered. A cable may have a
  smaller X0;
- a transformer whose resistance is above 30 % of its nominal impedance or whose no-load current is
  above 50 % of the nominal one, as when Io1 is typed in per cent;
- an induction motor above 100 MW, or below 10 kW from 1 kV on, as with a power in kilowatts;
- more than 50 transformers, lines, generators or capacitors in parallel;
- a capacitor of 1 F or more, as when the value is typed in microfarads;
- a feeder with a negative reactance, or with a short-circuit current below 50 A or above 1000 kA.
  One without any impedance is an infinite bus, and one of 100 V or less may be in per unit;
- a feeder whose X0 is more than 100 times its positive sequence impedance, as when only the
  three-phase fault of a new one was typed. Faults to earth are then far too small. Nothing is said
  if X0, Rg or Xg is 1e6 Ω or more, which stands for a feeder without earth;
- in a mutual impedance the same values of each line, and a mutual reactance larger than the zero
  sequence reactances of the two lines allow;
- a voltage without a fault below 70 % or above 130 % of the nominal one at a bus or voltmeter, in a
  load flow, in the network without a fault and before a dynamic fault. The usual reason is a load
  or an impedance a thousand times too large. If a load flow does not converge, the voltages of the
  network without a fault are told in its place;
- a fault to earth of less than 1 A, because no neutral is earthed in that part of the network. This
  is right for an isolated network. A transformer or feeder there of which only one of Rg and Xg is
  1e6 Ω is named: for an earthed neutral none of them may be. For the
  fault at every bus, the buses with so small a current are named.

The data of autotransformers are not looked at, because they have no nominal power. IEC 60909 has no
voltages without a fault.

These are pyplek's own; Elplek has no such warnings. `pyplek info` prints those that need no
calculation, the components without a source and the number of open ends. `pyplek fault` and
`pyplek iec` tell of a fault to earth without an earthed neutral, and so does `pyplek all-buses`
without a fault impedance.

## Finding a component

Ctrl+F opens a field at the corner of the diagram. While a label is typed there, the first
component with that text is selected and brought into the view. Enter and Shift+Enter go to the next
and to the previous one, and Esc closes the field. If no label has the text, the kinds of
the components are searched, so that `generator` finds the generators.

## The mouse at a component

- **A double click** opens or closes a breaker, which calculates the study that is shown again. At
  another component it goes to the properties, and at a label or a text it begins to change it.
- **The right button** has a menu: open or close a breaker, a fault at a bus or at the short circuit
  with the method that is chosen, whether the component is in use, its properties, and cut, copy,
  paste, turn and delete. On the paper it has paste, find, and what is in
  [Documents](#documents). While something is drawn it ends that, as Esc does.

## Colors

A color marks a part of the network, as a rule one voltage, and changes no result. *Color*, in the
menu of the right button and in the Edit menu, gives the selected components one of Elplek's six.
The file keeps it, but Elplek cannot show another color at every kind of component.

**Edit > Color by voltage** colors the whole diagram in place of the colors that it had: the highest
voltage green, and then blue, violet, red and light blue. The status bar tells which is which. The
voltage of a component is the nominal one of the transformer winding that it is connected to
or, without a transformer, of its generator or feeder; voltages with steps of about 5 % or less
between them, such as 5.2, 5.5 and 5.8 kV, are one level. Transformers, relays and parts without a voltage are black, and so are further levels.
Undo brings the old colors back. What is drawn afterwards is black until it is chosen again.

## Documents

| Tool | Key | What it does |
|---|---|---|
| Copy as image | Ctrl+Shift+C | copies the whole diagram for a document or a message |
| Export diagram | Ctrl+E | saves it as PNG, SVG or PDF |
| Print | Ctrl+P | shows the sheet, with a button to print it |

They have the results that are shown, in light colors and without the grid and the selection. The
diagram is fitted to one sheet, and below it are the name of the file, the study and the date.

### Reports

*File > Report...* (Ctrl+Shift+R) shows Elplek's two reports and the calculation of a fault, as they will be on paper:

![The report of a line-to-earth fault](images/gui-report.png)

- **Results**, of the study that is shown: the title, the date, the open breakers and the place of
  the fault, and tables with the current of the fault, the current transformers, the relays in the
  order in which they act, the distance relays, the voltages, the other components by kind and, if
  the fault is not balanced, the symmetrical components. After a load flow they have the powers, the
  taps, the limits that are exceeded and the voltages per unit, which are marked outside the limits
  of the bus. A bus whose nominal voltage is still the 1000 V of a new one, in a network of another
  voltage, has that remark instead. A dynamic fault has the results of one time, which can be
  chosen.
- **Calculation step by step**, after a fault with DYN or IEC 60909 at one place. With DYN: the impedances
  of the components, the bus matrices, the voltage before the fault, the equations with their values,
  the current, and the voltages of the buses. With IEC 60909: the correction factors and the initial,
  peak and breaking currents. See
  [Bus matrices](bus-matrices.md#the-whole-calculation).
- **Parameters**: how many components of each kind there are, and their data. Relays have all their
  groups of settings, or only the one in use. What each parameter is and those that are zero can be
  added; how withstand curves are drawn is then in it too.

A comment can be written below the title. *Save...* writes PDF, text or a web page, and *Copy the
text* puts it on the clipboard.

A report has all the components, or only those with *Include in the report* in their properties.
The mark can be given to several selected components at once. It is Elplek's filter for reports: the
file has it as a `¤` at the end of the label, which is not shown here. The current of the
fault is always in the report.

### Tables and data

*Copy* and *Save CSV...*, beside the table of results, are for spreadsheets. Each value is a number
in a cell of its own, in A, V, W or var, with the unit in the header and the angle in the next
column; they have the four digits that are shown. The decimal sign is that of the system, and a CSV
file has semicolons where that is a comma, as Excel expects. Ctrl+C in the table copies the
selected lines.

*File > Export data* writes the text files of Elplek:

- the input files for ATP and EMTP, with the initial state for the chosen loads. They are those of
  Elplek but for these errors that are corrected: the capacitance of lines, which Elplek writes
  as practically nothing, the earthing of the secondary of D-Y transformers,
  and the parallel units of transformers, of which Elplek writes one in the ATP file and forgets the
  zero sequence and earthing impedances in the EMTP file, and of three-winding transformers
  the zero sequence, a negative reactance of one winding and the resistance of a delta.
  A negative reactance can make a calculation in time unstable when saturation is added to the
  file. The ATP file also has the coupling between the lines of a mutual impedance, which Elplek
  leaves out, and the EMTP file has these lines and three-winding transformers, for which Elplek
  writes nothing there. The files were compared with Elplek's own and, where they differ from
  them, solved again and compared with pyplek's fault currents, but nobody has opened them in ATP
  or EMTP yet;
- the currents of the current transformers, and what the distance relays measure, at each time of
  the dynamic fault that is shown. Elplek has no impedances after a three-phase fault for a relay
  at a sum current transformer.

## Changes

The Properties panel has the label of the selected component, whether it is in use, whether a
breaker is closed, and its parameters. Their names are those that they have in Python;
[Components and parameters](components.md) explains them. Below them is
the meaning of the current one, from the comments in Elplek's source. A double click, or typing on a
line, changes a value; the decimal sign may be a point or a comma, and numbers are kept with six
digits, as in Elplek's files. What is not a number, or a label that the file cannot hold, is
refused.

A change calculates the study that is shown again. Ctrl+Z undoes changes and Ctrl+Y repeats
them, without a limit, until another diagram is opened.

### Per unit and percent

*Units*, above the parameters, chooses how they are shown and typed. The diagram and its file
always keep V, A and Ω, so the choice never changes a result.

- **Percent of the nominal values** is for nameplates, of transformers and synchronous machines. The
  base is V1 and VAn of a transformer and Vn and VAn of a machine: enter those first, because the
  ohms stay when they change and the percentages do not. A reactance of 0.15 per unit of the machine
  is 15 %.
- **Per unit** is of a base voltage in kV and a base power in MVA, which every component has for
  itself and the file keeps. A new base changes the values that are shown, not the component. With
  *A new base keeps the values in pu* it is the other way round: V, A and Ω change, and so do the
  results. The base voltage is that of the side where the parameter is: V1 for the impedances of a
  transformer. *Calculator...* opens the p.u. calculator with this base.

*Impedances by* chooses the quantities to type for a transformer in percent, a line and a feeder. The
parameters follow, and only they are kept in the file.

- **Z and X/R**, **Z and R** and **Z and angle** are for transformers in percent. For a nameplate with
  Z = 8 % and X/R = 20, type 8 at Z and then 20 at X/R. Changing one of the two keeps the other.
- With **three windings** there is such a Z for each pair, as in a test report: Z12, Z13 and Z23, with
  their X/R, resistance or angle and their zero sequence impedance. The resistances of the pairs
  become those of the single windings, one of which may be negative.
- **Size and angle** is for lines, per kilometre, and for feeders.
- **Short circuit** is for a feeder of which the utility gave the fault currents or powers.
- **Fault and ratios** is for a feeder of which the three-phase fault and the ratios Z2/Z1, X0/X1 and
  R0/X0 are known. The ratios stay when the fault changes.

*Base power*, in percent, is the power that the percentages belong to. With two windings it is VAn or
VAnf, the one with fans. With three it can be one power for all pairs, the smaller one of each pair,
or powers of your own at VApUD (for 1-2 and 1-3) and VAsUD (for 2-3). The ohms stay when it changes:
choose it before you type percentages.

#### A feeder by its short circuit

Enter the voltage, then the three-phase current or power and X1/R1, then the earthing, and at the end
the one-phase current or power and X0/R0. With 13.8 kV, 500 MVA and X/R = 10 for three phases and
400 MVA and X0/R0 = 5 for one phase, the current I3ph is 20.9 kA.

- $S_{3ph} = \sqrt{3}\, V_{pp}\, I_{3ph}$ and $S_{1ph} = \sqrt{3}\, V_{pp}\, I_{1ph}$.
- The voltage is the one of the feeder and there is no factor c of IEC 60909. If the utility
  calculated the fault with $c \cdot U_n$, enter the current divided by c.
- The three-phase values make Z2 equal to Z1. They, the voltage and the earthing keep the one-phase
  current, as long as a zero sequence impedance exists for it.
- Without one-phase data use *Fault and ratios*. Here R0 and X0 would keep the one-phase current that
  a new feeder has by chance, and an earth fault would then be far too small. *Messages*
  [tells of it](#what-is-not-connected).
- A one-phase current that would need a negative zero sequence impedance is refused, and the message
  has the largest one that is possible.

#### What is not converted

What cannot be converted keeps its unit, which the last column shows: an angle, a time, an impedance
while the nominal power is 0. Besides:

- R, X and S of a line are in per unit those of the whole line, and need its length.
- C of a capacitor is in per unit its reactance.
- R1, R2 and R3 of three windings are those of single windings and stay in Ω in percent.
- X2 of three windings is on side 2, and its base voltage is always V2.
- The power factor and the multiplier of a load are plain numbers, also in a
  [scenario](#load-scenarios).

Several selected components can be changed together, each with its own base: 8 at Z gives all the
transformers 8 % of their own nominal values.

### The whole diagram

The tab *Study* has what belongs to the whole diagram, which the file keeps and Ctrl+Z undoes too:

- **Title.** It is also shown at the tab of the diagram and on what is printed.
- **Frequency**, 50 or 60 Hz. The next new diagram has the one that was chosen last.
- **All loads ×**, Elplek's global load scaling factor. It multiplies the power of all the loads, in the
  load flow and in the state before a dynamic fault. When it is not 1 the status bar tells it.

A breaker that is drawn is closed, while in Elplek it is open. When breakers are open the status
bar tells how many. A click there has their list, also in *Edit > Open
breakers*: each one leads to its place in the diagram, and *Select all of them* selects
them, for example to close them together with *Breakers closed*.

### Several components

When several components are selected, the panel says how many there are of each kind, and a click
on a kind selects only those. *In use* is for all of them, and *Breakers closed* for the breakers.
If a single kind has parameters, as wires have none, the table is there too: what is typed is given
to all of them, and *varies* stands where they differ now. It is one change for Ctrl+Z.

- **Select all of this kind**, in the menu of the right button, selects the others in the
  diagram, and **Select only** leaves one kind of a mixed selection.
- **Copy parameters** (Ctrl+Alt+C) and **Paste parameters** (Ctrl+Alt+V) give the parameters of a
  component to others of its kind, also in another tab. They keep their label, color, symbol
  and whether they are in use. Summing current transformers and texts do not have this.

### Symbols

*Symbol*, in the same menu and in the Edit menu, has the other drawings that Elplek has for some
components. They change no result, and the file keeps them:

- wires are solid, dashed or dotted;
- a transmission line is an overhead line or a cable;
- a breaker has five symbols, of which the arc is drawn only while it is closed, as in Elplek;
- the second breaker, `breaker-2`, has eighteen, such as a switch, a fuse or a recloser. The names in
  the menu are ours, because Elplek shows only the pictures.

### Values in tables

Some components have more than one value in a line, or values that belong together. What the
settings of the relays mean is in [Relays](relays.md).

- **Current transformers.** The ratio follows from the two currents and the connection, as in
  Elplek, and cannot be typed.
- **Summing current transformers.** *Adds* has the labels of the current transformers that it
  adds, with commas between them. Each one then has lines for the size and the angle of its
  coefficient.
- **Combined relays.** There is a column for each module: P, G and Q, or two of each for recloser
  and user defined relays. A user defined relay has the points of its curve in one cell: a multiple
  of the set current, a time, the next multiple and so on, with spaces between them.
- **Groups of settings.** What is typed goes to the group in use. Another number in *Settings
  group* brings the settings of that group, and those of the old one are kept in it. The
  groups of a new relay are empty.
- **Group by breakers.** The button *Group by breakers...* has, for each of the six groups, the
  breakers that must be open or closed. The first group whose conditions hold is taken, and the first
  one of all if none does. The window tells which one that is with the breakers as they are.
  In automatic mode the calculations use this group; when Properties shows another one, a line there
  says so and changes to it.
- **Load and out-of-step zones.** They are the last rows of a distance relay and are only drawn in the
  R-X diagram; they do not decide anything. Their colors are kept but not shown.
- **Own equations.** *Own equation...* gives a module of a PGQ relay an equation for its time. The
  names in the text come into a table, where each one is a number, the current I/Is, or the
  multiplier or the adder of the relay, and the times at 2, 5 and 10 times the set current are shown
  at once. The text has the rules of Elplek's equations: `TM*A/(M^P-1)+K`. An equation
  is saved with the diagram, can be read from and written to an `.equ` file, and a changed one
  changes all relays that have it. The relays have the number of the equation in Elplek's list,
  so that Elplek finds the right one only if its folder has no `.equ` files besides its own
  `InverseEPAC.equ`.
- **Mutual impedances.** *Lines* is the number of lines, from 2 to 8. The parameters of each line
  begin with its number, and those between two lines with both, such as `1-2 Xm`.
- **Texts.** They have three lines.

These changes follow Elplek's source. The colors of curves are not shown, which are only for
Elplek's graphs.

Elplek's option to use I2 in the relays is kept in the file, as Elplek does, so it is also a
change.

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
there the same. A
diagram drawn here from the beginning, with a relay of each combined and distance type, a summing
current transformer, a mutual impedance and a text, was also opened. For a three-phase dynamic
fault Elplek 0.9945 shows the same four activation times and the same impedances at the distance
relays. The current of the summing current transformer was not read there.

## Phasors

![The phasors of a current transformer in a line-to-earth fault](images/gui-phasors.png)

F11 shows the currents and the voltages of a component as phasors, after a fault or a load flow.
They are below the relay curves, or in a tab beside them on a screen lower than 940 pixels.

- Click a component in the diagram: a bus has its voltages, a current transformer its currents and
  the voltages there, and a relay those of its current transformer. Transformers, lines,
  machines and loads have theirs too, with a number for each terminal, such as T1 (2).
- With Ctrl and a click more components are added, up to five in each circle. The colors are the
  phases and the kinds of line the components.
- Without a selection it is the current into the fault, and the voltages at its place.
- The box has the phases or the positive, negative and zero sequences (1, 2 and 0). I2 and I0 are
  shown as they are, not three times.
- *Voltages between phases* has Uab, Ubc and Uca in place of the voltages to earth.
- In a dynamic fault the phasors are those of the time that is chosen in the panel.
- *Copy* and *Export...* give the diagram with its values, as PNG, SVG or PDF.

The values are rms and of the primary side. Feeders and generators give out current, loads
and motors take it, and components with several terminals take it at the first and give it out at
the others. The currents of current transformers in a load flow were compared with 83 that
Elplek exported from four of its diagrams. The voltages of an IEC 60909 fault are calculated as
for the distance relays. The diagram itself comes from Elplek's source and was not compared with
its screen. Elplek also shows the secondary currents and the currents within delta windings,
which are not there yet.

## Terminal

F12 shows a line for the commands of [`pyplek`](command-line.md), without the name of the
program and without the diagram, which is the open one:

```text
info
fault --type le --ct
iec --type 3ph --at B2
export --atp network.atp
```

![The terminal](images/gui-terminal.png)

- `fault`, `relays`, `distance`, `iec`, `load-flow`, `all-buses`, `initial-state`, `open-line`,
  `coordination` and `z012` also show their study in the window, as its buttons
  do: at the components, in the table and in the curves and phasors. `--at` can name a component
  that is not a bus. With an option that the window has not, such as `--old-state`, only the
  terminal has the results, and it says so.
- `impedance-sum`, `k0`, `capacitor` and `per-unit` also open their page of the
  [calculators](#calculators), with the same values.
- Changes that are not saved count: the command gets a copy of the diagram with them.
- A command that names an `.sld` file uses that one.
- Files are read and written in the folder of the diagram, or in the home folder without one.
- `help` lists the commands, and `fault --help` the options of one.
- The up and down arrows bring back what was entered, and *Stop* ends a long command.

`set` changes the open diagram, and only this terminal has it:

```text
set F1.X1=0.45 T1.Rg1=10
set TL2.in_use=0
```

All the values of a line are one change, which Ctrl+Z takes back, and if one of them is wrong
nothing changes. The components are selected then, so the properties have the new values. `set` is
written like [`--set`](command-line.md), which is for a single calculation and leaves the diagram as
it is. Names, units and labels are as told there.

It runs only these commands, not those of the system.

## What is left out

- Some options of the commands, which the [terminal](#terminal) has.
- Elplek's window with the whole diagram in small: *Fit to window* shows it.
- Elplek's test button that makes all transformers ideal; `--ideal-transformers` does it in the
  terminal.
