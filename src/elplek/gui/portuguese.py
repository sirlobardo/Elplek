"""The texts of the window in Brazilian Portuguese. `elplek.gui.language` tells how to read them."""

from __future__ import annotations

# the kinds of components, whose English names are those of the files
KINDS = {
    "wire": "fio",
    "bus": "barra",
    "Transmission line/km": "Linha de transmissão",
    "Impedance": "Impedância",
    "Sequence Impedance": "Impedância de sequência",
    "Isolating impedance": "Impedância de isolação",
    "Mutual impedance": "Impedância mútua",
    "Capacitor": "Capacitor",
    "Ground": "Terra",
    "Grounding Impedance": "Impedância de aterramento",
    "Terminating Star": "Estrela terminal",
    "Feeder": "Equivalente do sistema",
    "Generator": "Gerador",
    "Synch.Motor": "Motor síncrono",
    "Asynchronous Motor or Generator": "Motor ou gerador de indução",
    "Load": "Carga",
    "Load (current drain)": "Carga (dreno de corrente)",
    "Unsymmetrical load": "Carga desequilibrada",
    "Transformator": "Transformador Y Y",
    "Transformator Y D": "Transformador Y D",
    "Transformator D Y": "Transformador D Y",
    "Transformator D D": "Transformador D D",
    "Three-winding transformer": "Transformador de três enrolamentos",
    "Autotrafo": "Autotransformador",
    "Ideal 1:1 YD transformer": "Transformador ideal 1:1 Y D",
    "Breaker": "Disjuntor",
    "breaker-2": "Disjuntor 2",
    "Current Transformer": "Transformador de corrente",
    "Sum Current Transformer": "Transformador de corrente toroidal",
    "Summing Current Transformer": "Transformador de corrente somador",
    "Ground current trafo": "Transformador de corrente no neutro",
    "relay": "Relé",
    "relay (normal inverse)": "Relé (normalmente inversa)",
    "relay (very inverse)": "Relé (muito inversa)",
    "relay (extremely inverse)": "Relé (extremamente inversa)",
    "relay (long time inverse)": "Relé (inversa de tempo longo)",
    "PGQ Overcurrent relay": "Relé de sobrecorrente PGQ",
    "Electromechanical relay": "Relé eletromecânico",
    "Recloser relay": "Relé de religador",
    "User defined relay": "Relé definido pelo usuário",
    "Mho distance relay": "Relé de distância mho",
    "Polygonal distance relay": "Relé de distância quadrilateral",
    "Voltmeter": "Voltímetro",
    "Short Circuit": "Curto-circuito",
    "Open line fault": "Falta série (abertura de fase)",
    "Text": "Texto",
}

# -- the menus and the buttons; the letter after & is the one of the keyboard
_MENUS = {
    "&Report...": "Re&latório...",
    "&File": "&Arquivo",
    "&Edit": "&Editar",
    "&View": "E&xibir",
    "&Study": "E&studo",
    "&Help": "Aj&uda",
    "&New": "&Novo",
    "&Open...": "&Abrir...",
    "Open &recent": "Abrir recen&tes",
    "&Clear the list": "&Limpar a lista",
    "&Save": "&Salvar",
    "Save &as...": "Salvar &como...",
    "&Export diagram...": "&Exportar o diagrama...",
    "&Print...": "&Imprimir...",
    "Export &data": "Exportar &dados",
    "&ATP input file...": "Arquivo de entrada do &ATP...",
    "&EMTP input file...": "Arquivo de entrada do &EMTP...",
    "&Currents with time...": "&Correntes no tempo...",
    "&Impedances with time...": "&Impedâncias no tempo...",
    "&Close": "&Fechar",
    "&Quit": "Sai&r",
    "&Undo": "&Desfazer",
    "&Redo": "Re&fazer",
    "Undo": "Desfazer",
    "Redo": "Refazer",
    "Cu&t": "Recor&tar",
    "&Copy": "&Copiar",
    "&Paste": "C&olar",
    "&Paste here": "C&olar aqui",
    "Copy as &image": "Copiar como &imagem",
    "Copy para&meters": "Copiar p&arâmetros",
    "Paste pa&rameters": "Colar &parâmetros",
    "&Delete": "&Excluir",
    "&Turn": "&Girar",
    "Re&name": "Re&nomear",
    "Select &all": "Selecionar t&udo",
    "&Find...": "Locali&zar...",
    "&Select": "&Selecionar",
    "&Hand": "&Mão",
    "C&olor": "Co&r",
    "&Symbol": "Sím&bolo",
    "Color by &voltage": "Co&lorir por tensão",
    "Open &breakers": "Dis&juntores abertos",
    "Select &all of them": "Selecionar &todos eles",
    "Zoom &in": "&Ampliar",
    "Zoom &out": "&Reduzir",
    "&Fit to window": "A&justar à janela",
    "Next diagram": "Próximo diagrama",
    "Previous diagram": "Diagrama anterior",
    "&Terminal": "&Terminal",
    "Mark &loose ends": "Marcar &pontas soltas",
    "&Theme": "T&ema",
    "As the &system": "Como no &sistema",
    "&Light": "&Claro",
    "&Dark": "&Escuro",
    "&Language": "&Idioma",
    "As the s&ystem": "Como no s&istema",
    "&English": "&English",
    "&Português": "&Português",
    "&Clear results": "&Limpar os resultados",
    "&Load flow": "&Fluxo de carga",
    "&Sequence impedances at the place": "&Impedâncias de sequência no local",
    "Calculation step by step": "Memorial de cálculo",
    "calculation": "memorial",
    "Calculation of the fault": "Memorial de cálculo do curto-circuito",
    "Values are per phase, and voltages are to earth":
        "Os valores são por fase, e as tensões são em relação à terra",
    "Impedances of the components": "Impedâncias dos componentes",
    "nothing gives the faulted bus a system voltage":
        "nada define a tensão do sistema na barra do curto-circuito",
    "Voltage at the fault": "Tensão no local do curto-circuito",
    "Un is the system voltage of the place, and c its voltage factor. All other sources are 0, "
    "and there is no load flow":
        "Un é a tensão do sistema no local, e c é o fator de tensão dela. Todas as outras fontes "
        "são 0, e não há fluxo de carga",
    "Correction factors": "Fatores de correção",
    "Of generators and synchronous motors, with their subtransient reactance x":
        "Dos geradores e motores síncronos, com a reatância subtransitória x",
    "Of transformers, with their short-circuit reactance x":
        "Dos transformadores, com a reatância de curto-circuito x",
    "Of power stations, for the generators and the unit transformer. Here x is the difference "
    "between their reactances, and r the ratio of the system voltage to that of the rated "
    "voltages":
        "Das unidades geradoras, para os geradores e o transformador elevador. Aqui x é a "
        "diferença entre as reatâncias deles, e r é a relação entre a tensão do sistema e a que "
        "resulta das tensões nominais",
    "Of a unit transformer, for a fault at the auxiliary transformer":
        "Do transformador elevador, para um curto-circuito no transformador auxiliar",
    "Of a unit transformer, for a fault at its generators":
        "Do transformador elevador, para um curto-circuito nos geradores dele",
    "Un/Ur or r": "Un/Ur ou r",
    "Z1 without factor": "Z1 sem o fator",
    "Sources and machines, between their bus and earth. The factor of a feeder is c of its "
    "nominal voltage. Induction motors have the impedance of their starting current":
        "Fontes e máquinas, entre a barra e a terra. O fator de um alimentador é o c da tensão "
        "nominal dele. Os motores de indução têm a impedância da corrente de partida",
    "Also in the network, but with more than one impedance and so not in the tables":
        "Também estão na rede, mas têm mais de uma impedância e por isso não estão nas tabelas",
    "The elements on the diagonal of the inverse of the bus admittance matrix":
        "Os elementos da diagonal da inversa da matriz admitância de barra",
    "No neutral is earthed here. The impedance comes from the small conductances to earth that "
    "the calculation adds":
        "Aqui nenhum neutro é aterrado. A impedância vem das pequenas condutâncias para a terra "
        "que o cálculo acrescenta",
    "Initial current": "Corrente inicial",
    "The size of Ia": "O módulo de Ia",
    "Peak current": "Corrente de pico",
    "The positive sequence impedance at the fault in the same network at 20 Hz. Generators and "
    "synchronous motors have a larger resistance in it":
        "A impedância de sequência positiva no local do curto-circuito, na mesma rede em 20 Hz. "
        "Nela, geradores e motores síncronos têm uma resistência maior",
    "Breaking current": "Corrente de interrupção",
    "The breaking current of an unbalanced fault is the initial one":
        "A corrente de interrupção de um curto-circuito desequilibrado é a inicial",
    "There is no machine whose current decays": "Não há máquina cuja corrente diminua",
    "For 0.1 s, with the initial current I of each machine and its rated current Ir. It is 1 if I "
    "is not above twice Ir":
        "Para 0,1 s, com a corrente inicial I de cada máquina e a corrente nominal Ir. Vale 1 se I "
        "não passa de duas vezes Ir",
    "Of induction motors, between 0 and 1. P/p is the power in MW per pair of poles. Other "
    "machines have 1":
        "Dos motores de indução, entre 0 e 1. P/p é a potência em MW por par de polos. As outras "
        "máquinas têm 1",
    "The current of each machine is turned back by the phase shift of the transformers up to "
    "the fault":
        "A corrente de cada máquina já está sem a defasagem dos transformadores até o local do "
        "curto-circuito",
    "The calculation is Elplek's one of IEC 60909. It does not follow the text of the standard "
    "in everything":
        "O cálculo é o da IEC 60909 como o Elplek o faz. Ele não segue o texto da norma em tudo",
    "Without the correction factors of the impedances":
        "Sem os fatores de correção das impedâncias",
    "Sources, loads, machines and terminating stars, between their bus and earth. Machines "
    "have their subtransient reactance":
        "Fontes, cargas, máquinas e estrelas terminais, entre a barra e a terra. As máquinas têm a "
        "reatância subtransitória",
    "Lines, transformers and other components between two buses. A transformer has the "
    "impedance at the first side while the second one is short-circuited":
        "Linhas, transformadores e outros componentes entre duas barras. O transformador tem "
        "a impedância vista do primeiro lado com o segundo em curto-circuito",
    "Impedances of the network at the fault": "Impedâncias da rede no local do curto-circuito",
    "The admittances of the components give the bus admittance matrix of each sequence, "
    "and its inverse is the bus impedance matrix. The impedance at the fault is on its "
    "diagonal":
        "As admitâncias dos componentes formam a matriz admitância de barra de cada "
        "sequência, e a inversa dela é a matriz impedância de barra. A impedância no local do"
        " curto-circuito está na diagonal",
    "The column of Zbus for a fault at {}": "Coluna da Zbus para um curto-circuito em {}",
    "Voltage before the fault": "Tensão pré-falta",
    "Before the fault, phase {}": "Pré-falta, fase {}",
    "The fault is between the phases a and b. Phase c has no fault, and the symmetrical "
    "components are those of it. In the equations a turns a value by 120°":
        "O curto-circuito é entre as fases a e b. A fase c não está em falta, e as componentes "
        "simétricas são referidas a ela. Nas equações, a gira um valor em 120°",
    "The positive and the negative sequence network are in parallel":
        "Os circuitos de sequência positiva e negativa ficam em paralelo",
    "The three sequence networks are in parallel. Zp is that of the negative and the zero "
    "sequence together":
        "Os três circuitos de sequência ficam em paralelo. Zp é a impedância das sequências "
        "negativa e zero juntas",
    "The zero sequence has no way to earth. Its impedance is infinite, and the currents are "
    "those of a fault without earth":
        "A sequência zero não tem caminho para a terra. A impedância dela é infinita, e as "
        "correntes são as de um curto-circuito bifásico",
    "The current to earth": "Corrente para a terra",
    "Between phase {} and earth at {}, in the network without a fault":
        "Entre a fase {} e a terra em {}, na rede sem falta",
    "The three phases are alike, so there is only the positive sequence":
        "As três fases são iguais, por isso só existe a sequência positiva",
    "The zero sequence has no way to earth. Its impedance is infinite, and no current "
    "flows":
        "A sequência zero não tem caminho para a terra. A impedância dela é infinita, e não "
        "circula corrente",
    "The three sequence networks are in series":
        "Os três circuitos de sequência ficam em série",
    "Voltages during the fault": "Tensões durante a falta",
    "At bus i for a fault at bus k. V is the voltage before the fault, and Z an element "
    "of the column of Zbus above":
        "Na barra i para um curto-circuito na barra k. V é a tensão pré-falta, e Z um "
        "elemento da coluna da Zbus acima",
    "The phases follow from the sequences, with a = 1 ∠ 120°":
        "As fases resultam das sequências, com a = 1 ∠ 120°",
    "Check": "Conferência",
    "This calculation": "Este cálculo",
    "Dynamic fault at 0 s": "Curto-circuito dinâmico em 0 s",
    "The dynamic fault of the program is calculated in another way":
        "O curto-circuito dinâmico do programa é calculado de outra forma",
    "The difference is {} %": "A diferença é de {} %",
    "The dynamic fault also has the reactances Xq″ of synchronous machines, which are not in "
    "the matrices":
        "O curto-circuito dinâmico também usa as reatâncias Xq″ das máquinas síncronas, que não "
        "estão nas matrizes",
    "It also has the effect of synchronous and asynchronous machines on each other in the "
    "simplified way of Elplek":
        "Ele também calcula o efeito das máquinas síncronas e assíncronas umas sobre as outras da "
        "forma simplificada do Elplek",
    "the calculation is shown for a fault at one place":
        "o memorial existe para um curto-circuito em um só local",
    "Bus &matrices (Ybus and Zbus)": "&Matrizes de barra (Ybus e Zbus)",
    "Matrices": "Matrizes",
    "Bus impedance matrix (Zbus)": "Matriz impedância de barra (Zbus)",
    "Bus admittance matrix (Ybus)": "Matriz admitância de barra (Ybus)",
    "ohm and S": "ohm e S",
    "The matrix was copied": "A matriz foi copiada",
    "The network has {} buses. The command pyplek matrices writes matrices of this size":
        "A rede tem {} barras. O comando pyplek matrices escreve matrizes deste tamanho",
    "The source at {} has no impedance and is not in this matrix":
        "A fonte em {} não tem impedância e não está nesta matriz",
    "no transformer, generator or feeder gives {} a base voltage":
        "nenhum transformador, gerador ou alimentador dá uma tensão base a {}",
    "The base power must be above 0": "A potência base deve ser maior que 0",
    "∞: this part of the network has no way to earth":
        "∞: esta parte da rede não tem caminho para a terra",
    "&Sequence impedances here": "Impedâncias de se&quência aqui",
    "&Network without a fault": "&Regime permanente, sem curto-circuito",
    "&Open line": "A&bertura de fase",
    "Relay &coordination": "&Coordenação dos relés",
    "Calc&ulators": "Calcula&doras",
    "&Impedance sum": "&Soma de impedâncias",
    "&k0 of a line": "&k0 de uma linha",
    "&Capacitor bank": "&Banco de capacitores",
    "&Per unit": "&Por unidade",
    "Open phase &c": "Abrir a fase &c",
    "Open phases &b and c": "Abrir as fases &b e c",
    "Next &phase or sequence": "Próxima fa&se ou sequência",
    "Next &quantity at current transformers": "Próxima &grandeza nos TCs",
    "Next &voltage at buses": "Próxima &tensão nas barras",
    "&Keyboard shortcuts": "&Atalhos do teclado",
    "&Documentation": "&Documentação (em inglês)",
    "No browser opened. The documentation is at {}":
        "Nenhum navegador abriu. A documentação está em {}",
    "&About": "&Sobre",
    "&Copy the selected lines": "&Copiar as linhas selecionadas",
    "Copy the &whole table": "Copiar a &tabela inteira",
    "&Save as CSV...": "&Salvar como CSV...",
    "&Open the breaker": "Abrir o dis&juntor",
    "&Close the breaker": "&Fechar o disjuntor",
    "&Open the breakers": "Abrir os dis&juntores",
    "&Close the breakers": "&Fechar os disjuntores",
    "Fault here: the bus needs a label of its own":
        "Curto-circuito aqui: a barra precisa de um rótulo só dela",
    "&Fault here ({})": "Curto-circuito a&qui ({})",
    "P&roperties": "Propriedade&s",
    "&In use": "Em &uso",
    "Select &all {} of this kind": "Selecionar todos os {} &deste tipo",
    "Select &only": "Selecionar &somente",
    "Add {k}": "Incluir {k}",
    "Copy": "Copiar",
    "Export...": "Exportar...",
    "Save CSV...": "Salvar CSV...",
    "All": "Todas",
    "None": "Nenhuma",
    "Stop": "Parar",
    "Clear": "Limpar",
}

_CALCULATORS = {
    "Calculators": "Calculadoras",
    "Impedance sum": "Impedâncias",
    "k0": "k0",
    "Capacitors": "Capacitores",
    "Result": "Resultado",
    "p.u.": "p.u.",
    "Line": "Linha",
    "Referred to the voltage of": "Referida à tensão de",
    "Lines and transformers in series as one impedance. Begin at the source: the sum is referred "
    "to the voltage of the first one.":
        "Linhas e transformadores em série como uma única impedância. Comece pela fonte: a soma "
        "é referida à tensão do primeiro.",
    "Add from the diagram": "Escolher no diagrama",
    "Done": "Pronto",
    "Click them one after another. A second click takes one out again":
        "Clique neles um após o outro. Um segundo clique retira da soma",
    "Put the sum into a line": "Passar a soma para uma linha",
    "Click the line that shall have the length and the impedances of all of them":
        "Clique na linha que vai receber o comprimento e as impedâncias de todas elas",
    "Start again": "Recomeçar",
    "A point on the way": "Um ponto no caminho",
    "From 0, at the first line, to 1": "De 0, na primeira linha, até 1",
    "Fraction": "Fração",
    "Of": "De",
    "Show that line": "Mostrar essa linha",
    "The parameter s1 of a line is the place of a fault that is connected to it":
        "O parâmetro s1 de uma linha é a posição de um curto-circuito ligado a ela",
    "Take it out of the sum": "Retirar da soma",
    "Windings 1-2": "Enrolamentos 1-2",
    "Windings 1-3": "Enrolamentos 1-3",
    "Windings 2-3": "Enrolamentos 2-3",
    "Without Z0": "Sem Z0",
    "With its Z0": "Com o seu Z0",
    "the length": "comprimento",
    "the susceptance": "susceptância",
    "Susceptance": "Susceptância",
    "Length": "Comprimento",
    "Z1 up to there": "Z1 até ali",
    "Z0 up to there": "Z0 até ali",
    "Length up to there": "Comprimento até ali",
    "Only transmission lines and transformers have a place in the sum":
        "Só linhas de transmissão e transformadores entram na soma",
    "It needs a label that no other component has":
        "Ele precisa de um rótulo que nenhum outro componente tenha",
    "The fraction is from 0 to 1": "A fração vai de 0 a 1",
    "Only a sum of lines with a length can be put into a line":
        "Só a soma de linhas com comprimento pode ser passada para uma linha",
    "{} has no connection to {}": "{} não tem ligação com {}",
    "Click the lines and transformers one after another":
        "Clique nas linhas e nos transformadores, um após o outro",
    "Click the line that shall have the sum": "Clique na linha que vai receber a soma",
    "Click a transmission line in the diagram": "Clique em uma linha de transmissão no diagrama",
    "Click a capacitor in the diagram": "Clique em um capacitor no diagrama",
    "{} was added to the sum": "{} entrou na soma",
    "{} was taken out of the sum": "{} saiu da soma",
    "This is not a capacitor. Click another one":
        "Isto não é um capacitor. Clique em outro componente",
    "This is not a transmission line. Click another one":
        "Isto não é uma linha de transmissão. Clique em outro componente",
    "This line is a part of the sum. Click another one":
        "Esta linha faz parte da soma. Clique em outra",
    "{} has the sum now. Ctrl+Z takes it back": "{} recebeu a soma. Ctrl+Z desfaz",
    "{} has the sum now, but it counts as {} in parallel":
        "{} recebeu a soma, mas conta como {} em paralelo",
    "the sum of impedances": "soma de impedâncias",
    "The zero-sequence compensation factor of a line, for its distance relays.":
        "O fator de compensação de sequência zero de uma linha, para os relés de distância.",
    "Take from a line": "Usar uma linha do diagrama",
    "Written as": "Escrita",
    "R + jX": "R + jX",
    "Magnitude and angle": "Módulo e ângulo",
    "Elplek's k0 calculator is one of complex numbers too":
        "A calculadora de k0 do Elplek também é uma de números complexos",
    "Nothing can be divided by zero": "Não é possível dividir por zero",
    "The values of {}, per km": "Os valores de {}, por km",
    "The currents, voltages and power of a shunt capacitor bank.":
        "As correntes, as tensões e a potência de um banco de capacitores em derivação.",
    "Take from a capacitor": "Usar um capacitor do diagrama",
    "One unit": "Uma unidade",
    "The bank": "O banco",
    "Nominal voltage (V)": "Tensão nominal (V)",
    "Reactive power (var)": "Potência reativa (var)",
    "Delta": "Delta",
    "Wye": "Estrela",
    "Double wye, unearthed": "Dupla estrela não aterrada",
    "Double wye, earthed": "Dupla estrela aterrada",
    "Line voltage (V)": "Tensão de linha (V)",
    "Units in parallel": "Unidades em paralelo",
    "Groups in series": "Grupos em série",
    "Steps": "Estágios",
    "Faulted units": "Unidades com defeito",
    "In one group of one branch": "Em um grupo de um ramo",
    "Capacitance of a unit": "Capacitância de uma unidade",
    "Nominal current of a unit": "Corrente nominal de uma unidade",
    "Voltage across a unit": "Tensão em uma unidade",
    "Current of a branch": "Corrente de um ramo",
    "Capacitance of a branch": "Capacitância de um ramo",
    "Reactance of a branch": "Reatância de um ramo",
    "Line current of a step": "Corrente de linha de um estágio",
    "Reactive power of a step": "Potência reativa de um estágio",
    "Line current of the bank": "Corrente de linha do banco",
    "Reactive power of the bank": "Potência reativa do banco",
    "Current between the neutrals": "Corrente entre os neutros",
    "Voltage across the units left": "Tensão nas unidades restantes",
    "the voltages, the power and the numbers must be above 0":
        "as tensões, a potência e as quantidades precisam ser maiores que 0",
    "faulted must be from 0 to the number of capacitors in parallel":
        "as unidades com defeito vão de 0 até o número de unidades em paralelo",
    "Impedances in percent of a base, in ohm.": "Impedâncias em porcentagem de uma base, em ohm.",
    "Base voltage (kV)": "Tensão base (kV)",
    "Units": "Unidades",
    "V, A and ohm": "V, A e ohm",
    "Percent of the nominal values": "% dos nominais",
    "The diagram always keeps V, A and ohm. Values that are typed in per unit or in percent are "
    "converted": "O diagrama sempre guarda V, A e ohm. Os valores digitados em pu ou em "
    "porcentagem são convertidos",
    "R, X and S are those of the whole line.": "R, X e S são os da linha inteira.",
    "X2 is on side 2: its base voltage is V2.": "X2 está no lado 2: a tensão base dela é V2.",
    "Percent of the nominal voltages and powers. Enter those first.":
        "Porcentagem das tensões e potências nominais. Preencha essas primeiro.",
    "Percent of the nominal voltage and power of each one. Enter those first.":
        "Porcentagem da tensão e da potência nominais de cada um. Preencha essas primeiro.",
    "Enter {} and {} first: the percentages belong to them.":
        "Preencha primeiro {} e {}: as porcentagens se referem a eles.",
    "Base:": "Base:",
    "Enter {} and {} before the percentages.": "Preencha {} e {} antes das porcentagens.",
    "Without the factor c of IEC 60909. Enter the voltage first, then the three-phase values, "
    "which make Z2 equal to Z1, and then those of one phase.": "Sem o fator c da IEC 60909. "
    "Preencha primeiro a tensão, depois os valores trifásicos, que igualam Z2 a Z1, e por fim os "
    "monofásicos.",
    "The other sequences follow the positive one.":
        "As outras sequências acompanham a positiva.",
    "A new base keeps the values in pu": "Nova base mantém os valores em pu",
    "The values in V, A and ohm change then, and with them the results":
        "Os valores em V, A e ohm mudam, e com eles os resultados",
    "Calculator...": "Calculadora...",
    "Open the p.u. calculator with this base": "Abrir a calculadora p.u. com esta base",
    "Base power": "Potência base",
    "base power": "potência base",
    "Smaller VA of pair": "Menor VA do par",
    "Smaller VAf of pair": "Menor VAf do par",
    "VA, all at V1": "VA, tudo em V1",
    "VAs, all at V2": "VAs, tudo em V2",
    "VAt, all at V3": "VAt, tudo em V3",
    "VApUD and VAsUD": "VApUD e VAsUD",
    "Impedances by": "Impedâncias por",
    "R and X": "R e X",
    "Size and angle": "Módulo e ângulo",
    "Short circuit": "Curto-circuito",
    "Fault and ratios": "Curto e relações",
    "Z and X/R": "Z e X/R",
    "Z and R": "Z e R",
    "Z and angle": "Z e ângulo",
    "impedance; {} stays when it changes": "impedância; {} fica quando ela muda",
    "positive sequence impedance; the angle stays when it changes":
        "impedância de sequência positiva; o ângulo fica quando ela muda",
    "negative sequence impedance; the angle stays when it changes":
        "impedância de sequência negativa; o ângulo fica quando ela muda",
    "earthing impedance; the angle stays when it changes":
        "impedância de aterramento; o ângulo fica quando ela muda",
    "impedance; the angle stays when it changes":
        "impedância; o ângulo fica quando ela muda",
    "zero sequence impedance; the angle stays when it changes":
        "impedância de sequência zero; o ângulo fica quando ela muda",
    "zero sequence impedance; {} stays when it changes":
        "impedância de sequência zero; {} fica quando ela muda",
    "impedance between windings {} and {}, on side {}; the angle stays when it changes":
        "impedância entre os enrolamentos {} e {}, no lado {}; o ângulo fica quando ela muda",
    "impedance between windings {} and {}, on side {}; {} stays when it changes":
        "impedância entre os enrolamentos {} e {}, no lado {}; {} fica quando ela muda",
    "zero sequence impedance between windings {} and {}, on side {}":
        "impedância de sequência zero entre os enrolamentos {} e {}, no lado {}",
    "reactance to resistance; {} stays": "reatância sobre resistência; {} fica",
    "resistance; {} stays": "resistência; {} fica",
    "angle of the impedance; {} stays": "ângulo da impedância; {} fica",
    "voltage, phase to phase; the short-circuit current stays":
        "tensão entre fases; a corrente de curto-circuito fica",
    "three-phase short-circuit current, Vpp/(√3 Z1)":
        "corrente de curto-circuito trifásico, Vpp/(√3 Z1)",
    "three-phase short-circuit power, √3 Vpp I3ph":
        "potência de curto-circuito trifásico, √3 Vpp I3ph",
    "angle of the three-phase short-circuit current":
        "ângulo da corrente de curto-circuito trifásico",
    "one-phase short-circuit current, √3 Vpp/(Z1 + Z2 + Z0 + 3 Zg)":
        "corrente de curto-circuito monofásico, √3 Vpp/(Z1 + Z2 + Z0 + 3 Zg)",
    "one-phase short-circuit power, √3 Vpp I1ph":
        "potência de curto-circuito monofásico, √3 Vpp I1ph",
    "angle of the one-phase short-circuit current":
        "ângulo da corrente de curto-circuito monofásico",
    "positive sequence reactance to resistance":
        "reatância sobre resistência de sequência positiva",
    "zero sequence reactance to resistance; I1ph stays":
        "reatância sobre resistência de sequência zero; I1ph fica",
    "negative to positive sequence impedance":
        "impedância de sequência negativa sobre a positiva",
    "zero to positive sequence reactance": "reatância de sequência zero sobre a positiva",
    "zero sequence resistance to reactance":
        "resistência sobre reatância de sequência zero",
    "The value must not be negative": "O valor não pode ser negativo",
    "The value must be above 0": "O valor precisa ser maior que 0",
    "The impedance must not be smaller than its resistance":
        "A impedância não pode ser menor que a resistência dela",
    "The resistance must not be larger than its impedance":
        "A resistência não pode ser maior que a impedância dela",
    "Enter the size of the impedance first": "Preencha primeiro o módulo da impedância",
    "Enter the voltage Vpp first": "Preencha primeiro a tensão Vpp",
    "Enter the one-phase current first": "Preencha primeiro a corrente monofásica",
    "The ratio of X to R must be above 0": "A relação entre X e R precisa ser maior que 0",
    "The angle must be from -90 to 90 degrees": "O ângulo precisa estar entre -90 e 90 graus",
    "The angle of the current must be from -90 to 0 degrees":
        "O ângulo da corrente precisa estar entre -90 e 0 graus",
    "The zero sequence impedance would be negative":
        "A impedância de sequência zero ficaria negativa",
    "The zero sequence impedance would be negative: with these three-phase values and this "
    "earthing the one-phase current is at most {} A, {} VA":
        "A impedância de sequência zero ficaria negativa: com estes valores trifásicos e este "
        "aterramento, a corrente monofásica é no máximo {} A, {} VA",
    "Base power (MVA)": "Potência base (MVA)",
    "the bases must be above 0": "as bases precisam ser maiores que 0",
    "the impedances must be at least 0 %": "as impedâncias não podem ser negativas",
    "Given terminal voltages": "Tensões dadas nos terminais",
    "Given terminal voltages with tap changers":
        "Tensões dadas nos terminais, com comutadores de tap",
    "Generators and feeders keep the voltage at their terminals, and loads and motors are constant "
    "impedances: no power is kept":
        "Geradores e equivalentes do sistema mantêm a tensão nos seus terminais, e cargas e "
        "motores são impedâncias constantes: nenhuma potência é mantida",
    "Calculate a dynamic fault first: F3, and then F5 to F8":
        "Calcule antes um curto-circuito dinâmico: F3 e depois F5 a F8",
    "The diagram has no current transformer": "O diagrama não tem transformador de corrente",
    "The diagram has no distance relay": "O diagrama não tem relé de distância",
    "Export data": "Exportar dados",
    "Elplek's ATP export writes at most 16 line sections":
        "A exportação do Elplek para o ATP escreve no máximo 16 trechos de linha",
    "Elplek's EMTP export writes at most 16 lines":
        "A exportação do Elplek para o EMTP escreve no máximo 16 linhas",
    "the fraction is not reached": "a fração não é alcançada",
    "ideal transformers in parallel have different ratios or phase shifts":
        "transformadores ideais em paralelo têm relações ou defasagens diferentes",
    "Elplek's calculation requires at least one slack (feeder) bus":
        "O cálculo do Elplek precisa de pelo menos uma barra de referência (equivalente do "
        "sistema)",
    "The file was not written": "O arquivo não foi escrito",
    "ATP input file (*.atp)": "Arquivo de entrada do ATP (*.atp)",
    "EMTP input file (*.dat)": "Arquivo de entrada do EMTP (*.dat)",
    "Text file (*.txt)": "Arquivo de texto (*.txt)",
}

# -- the panels, their fields and what the pointer tells about them
_PANELS = {
    "Connections": "Conexões",
    "Sources and loads": "Fontes e cargas",
    "Transformers": "Transformadores",
    "Switching and protection": "Manobra e proteção",
    "Faults": "Faltas",
    "Notes": "Notas",
    "Components": "Componentes",
    "Study": "Estudo",
    "Properties": "Propriedades",
    "Panel": "Painel",
    "Output": "Resultados e mensagens",
    "Results": "Resultados",
    "Messages": "Mensagens",
    "Messages ({})": "Mensagens ({})",
    "Terminal": "Terminal",
    "Relay curves": "Coordenograma",
    "Phasors": "Fasores",
    "Component": "Componente",
    "{k} ({~})": "{k} ({~})",
    "{}, pressed {} times": "{}, pressionada {} vezes",
    "Hide (see the View menu)": "Ocultar (volta pelo menu Exibir)",
    "Short circuit": "Curto-circuito",
    "Place": "Local",
    "Time": "Tempo",
    "Use I2 (not 3·I2) in relays": "Usar I2 (não 3·I2) nos relés",
    "Load flow": "Fluxo de carga",
    "With tap changers": "Com comutadores de tap",
    "Results in the diagram": "Resultados no diagrama",
    "Phase": "Fase",
    "CTs": "TCs",
    "Buses": "Barras",
    "Current transformers": "Transformadores de corrente",
    "Of the currents and the voltages. The worst phase has the largest current or the lowest "
    "voltage. ({} takes the next one)":
        "Das correntes e das tensões. A pior fase tem a maior corrente ou a menor tensão. "
        "({} passa para a próxima)",
    "At the current transformers. IEC 60909 has currents only. ({} takes the next one)":
        "Nos transformadores de corrente. A IEC 60909 só tem correntes. ({} passa para a próxima)",
    "The voltage, chosen for faults and for the load flow separately. Per unit is of the nominal "
    "voltage Vn of the bus. ({} takes the next one)":
        "A tensão, escolhida em separado para curtos-circuitos e para o fluxo de carga. Por "
        "unidade é em "
        "relação à tensão nominal Vn da barra. ({} passa para a próxima)",
    "Worst phase": "Pior fase",
    "Phase a": "Fase a",
    "Phase b": "Fase b",
    "Phase c": "Fase c",
    "Positive sequence": "Sequência positiva",
    "Negative sequence": "Sequência negativa",
    "Zero sequence": "Sequência zero",
    "Current": "Corrente",
    "Power": "Potência",
    "Power factor": "Fator de potência",
    "Nothing": "Nada",
    "Between phases": "Entre fases",
    "Phase to earth": "Fase-terra",
    "Per unit": "Por unidade",
    "Diagram": "Diagrama",
    "Title": "Título",
    "No title": "Sem título",
    "Frequency": "Frequência",
    "All loads ×": "Cargas ×",
    "Multiplies the power of all the loads, in the load flow and before a dynamic fault":
        "Multiplica a potência de todas as cargas, no fluxo de carga e antes de um "
        "curto-circuito dinâmico",
    "Loads": "Cargas",
    "Own values": "Valores próprios",
    "Own": "Próprios",
    "Scenario {}": "Cenário {}",
    "The values of the loads in the load flow and before a dynamic fault. Those of a scenario are "
    "in the properties of each load":
        "Os valores das cargas no fluxo de carga e antes de um curto-circuito dinâmico. Os de um "
        "cenário estão nas propriedades de cada carga",
    "Use the own values in 1 load": "Usar os próprios em 1 carga",
    "Use the own values in {} loads": "Usar os próprios em {} cargas",
    "Without values in a scenario, Elplek takes 1 VA at 1 V: almost no load in the load flow, and "
    "less than 1 ohm before a dynamic fault":
        "Sem valores em um cenário, o Elplek usa 1 VA em 1 V: quase nenhuma carga no fluxo de "
        "carga, e menos de 1 ohm antes de um curto-circuito dinâmico",
    "load values of scenario {}": "valores das cargas do cenário {}",
    "Every bus": "Todas as barras",
    "Where the fault is. At every bus, one after another, each bus shows its current":
        "Onde está o curto-circuito. Em todas as barras, uma por vez, cada barra mostra a sua "
        "corrente",
    "Parameter": "Parâmetro",
    "Value": "Valor",
    "Unit": "Unidade",
    "Label": "Rótulo",
    "In use": "Em uso",
    "Include in the report": "Incluir no relatório",
    "A report can have all the components or only those that are marked here. The file "
    "keeps the marks, as Elplek's filter":
        "Um relatório pode ter todos os componentes ou só os marcados aqui. O arquivo guarda as "
        "marcas, como o filtro do Elplek",
    "IEC impedance correction": "Correção de impedância da IEC",
    "The factors of IEC 60909 for generators, transformers and power stations. Without "
    "them the impedances are those of the diagram":
        "Os fatores da IEC 60909 para geradores, transformadores e unidades geradoras. Sem eles "
        "as impedâncias são as do diagrama",
    "Closed": "Fechado",
    "Breakers closed": "Disjuntores fechados",
    "Select a component": "Selecione um componente",
    "{} components": "{} componentes",
    "{}: {~}": "{}: {~}",
    "{} is not used by pyplek.": "{} não é usado pelo pyplek.",
    "Copy the whole table, for a spreadsheet": "Copiar a tabela inteira, para uma planilha",
    "Save the table for a spreadsheet": "Salvar a tabela para uma planilha",
    "Terminal for the commands of pyplek": "Terminal para os comandos do pyplek",
    "Time-current curves of the relays": "Coordenograma: as curvas tempo-corrente dos relés",
    "Phasors of the currents and voltages": "Fasores das correntes e tensões",
    "Select and move components; drag the paper around several":
        "Selecionar e mover componentes; arraste o papel em volta de vários",
    "Move the diagram, as the middle button or the space bar do":
        "Mover o diagrama, como fazem o botão do meio e a barra de espaço",
    "Dynamic short circuits": "Curtos-circuitos dinâmicos",
    "IEC 60909 short circuits": "Curtos-circuitos pela IEC 60909",
    "Which breakers are open": "Quais disjuntores estão abertos",
    "1 open breaker": "1 disjuntor aberto",
    "{} open breakers": "{} disjuntores abertos",
    "loads × {}    ": "cargas × {}    ",
    "{} components    {} Hz": "{} componentes    {} Hz",
    "Short circuit of the diagram": "Curto-circuito do diagrama",
    "At {}": "Em {}",
    "Bus {}": "Barra {}",
    "Close (Ctrl+W)": "Fechar (Ctrl+W)",
    "Not saved yet": "Ainda não foi salvo",
    "untitled.sld": "sem título.sld",
    "Find a component": "Localizar um componente",
    "Previous (Shift+Enter)": "Anterior (Shift+Enter)",
    "Next (Enter)": "Próximo (Enter)",
    "Close (Esc)": "Fechar (Esc)",
    "none": "nenhum",
    "{} of {}": "{} de {}",
    "varies": "varia",
}

# -- the other symbols and the colors
_SYMBOLS = {
    "Solid": "Contínuo",
    "Dashed": "Tracejado",
    "Dotted": "Pontilhado",
    "Overhead line": "Linha aérea",
    "Cable": "Cabo",
    "With a cross": "Com um X",
    "Square": "Quadrado",
    "Withdrawable": "Extraível",
    "Without a cross": "Sem X",
    "Arc": "Arco",
    "Filled": "Cheio",
    "Switch in a box": "Chave em uma caixa",
    "Motor switch": "Chave motorizada",
    "Bridged contacts": "Contatos em ponte",
    "Fuse": "Fusível",
    "Lamp": "Lâmpada",
    "One quarter": "Um quarto",
    "Two quarters": "Dois quartos",
    "Two quarters and a mark": "Dois quartos e uma marca",
    "Diagonal": "Diagonal",
    "Filled middle": "Meio cheio",
    "Converter": "Conversor",
    "Two squares": "Dois quadrados",
    "Two squares, withdrawable": "Dois quadrados, extraível",
    "Two circles": "Dois círculos",
    "Crossed box": "Caixa com X",
    "Circles in a box": "Círculos em uma caixa",
    "Recloser": "Religador",
    "Black": "Preto",
    "Blue": "Azul",
    "Green": "Verde",
    "Red": "Vermelho",
    "Light blue": "Azul-claro",
    "Violet": "Violeta",
    "black": "preto",
    "blue": "azul",
    "green": "verde",
    "red": "vermelho",
    "light blue": "azul-claro",
    "violet": "violeta",
    "{} to {}": "{} a {}",
}

# -- the list of keys
_KEYS = {
    "Keyboard shortcuts": "Atalhos do teclado",
    "Studies and view": "Estudos e exibição",
    "Add to the diagram": "Incluir no diagrama",
    "change the label": "mudar o rótulo",
    "dynamic or IEC 60909 faults": "curtos-circuitos dinâmicos ou pela IEC 60909",
    "load flow": "fluxo de carga",
    "relay curves": "coordenograma",
    "phasors": "fasores",
    "terminal": "terminal",
    "next phase, next quantity, next bus voltage":
        "próxima fase, próxima grandeza, próxima tensão nas barras",
    "leave the tool, clear the results": "sair da ferramenta, limpar os resultados",
    "zoom in, zoom out, fit": "ampliar, reduzir, ajustar",
    "select, hand": "selecionar, mão",
    "Space": "Espaço",
    "hand while it is held": "mão enquanto estiver pressionada",
    "next diagram, close it": "próximo diagrama, fechar",
    "turn": "girar",
    "find a component": "localizar um componente",
    "export the diagram, print it": "exportar o diagrama, imprimir",
    "copy the diagram as an image": "copiar o diagrama como imagem",
    "copy the parameters, paste them into others": "copiar os parâmetros, colar em outros",
    "Arrows": "Setas",
    "move what is selected": "mover o que está selecionado",
    "Double click": "Clique duplo",
    "open or close a breaker, change a label, or go to the properties":
        "abrir ou fechar um disjuntor, mudar um rótulo ou ir às propriedades",
    "impedances": "impedâncias",
    "earthing": "aterramento",
    "motors": "motores",
    "loads": "cargas",
    "transformers": "transformadores",
    "breakers": "disjuntores",
    "current transformers": "transformadores de corrente",
    "overcurrent relays": "relés de sobrecorrente",
    "combined relays": "relés combinados",
    "distance relays": "relés de distância",
    "faults": "faltas",
    "{~} ({})": "{~} ({})",
    "A number tells how many kinds a letter has: press it again for the next one.<br>The letters "
    "work when the diagram has the focus.":
        "Um número diz quantos tipos a letra tem: pressione de novo para o próximo.<br>As letras "
        "funcionam quando o diagrama está em foco.",
    "About pyplek": "Sobre o pyplek",
    "pyplek {}\n\nA Python port of Elplek 0.995.\n\nThis interface draws diagrams, calculates "
    "them and shows the results. Files are changed only when you save.":
        "pyplek {}\n\nUma versão do Elplek 0.995 em Python.\n\nEsta interface desenha diagramas, "
        "faz os cálculos e mostra os resultados. Os arquivos só mudam quando você salva.",
}

# -- what the window tells and asks
_TOLD = {
    "Open a diagram to begin": "Abra um diagrama para começar",
    "Choose a component on the left and click where it goes":
        "Escolha um componente à esquerda e clique onde ele deve ficar",
    "Click where the wire begins and at each corner; it ends at a connection or with Esc, and "
    "Backspace takes a corner back":
        "Clique onde o fio começa e em cada canto; ele termina em uma conexão ou com Esc, e "
        "Backspace desfaz um canto",
    "Click where the bus begins and where it ends; Esc leaves":
        "Clique onde a barra começa e onde ela termina; Esc sai",
    "Click to add {k}; Ctrl+R turns it, Shift adds several, Esc cancels":
        "Clique para incluir {k}; Ctrl+R gira, Shift inclui vários, Esc cancela",
    "Click to add {k}; Ctrl+R turns it, Shift adds several, Esc cancels, {} takes the next kind":
        "Clique para incluir {k}; Ctrl+R gira, Shift inclui vários, Esc cancela, {} passa para o "
        "próximo tipo",
    "{} is open already": "{} já está aberto",
    "The diagram cannot be opened": "Não foi possível abrir o diagrama",
    "The file has no components.": "O arquivo não tem componentes.",
    "Open diagrams": "Abrir diagramas",
    "Elplek diagrams (*.sld)": "Diagramas do Elplek (*.sld)",
    "All files (*)": "Todos os arquivos (*)",
    "Save the diagram as": "Salvar o diagrama como",
    "Saved {}": "Salvo em {}",
    "Saved {}, moved in the file to where Elplek shows it":
        "Salvo em {}, deslocado no arquivo para onde o Elplek o mostra",
    "The diagram was not saved": "O diagrama não foi salvo",
    "Save the changes?": "Salvar as mudanças?",
    "{} has changes that were not saved.": "{} tem mudanças que não foram salvas.",
    "Save over the file?": "Salvar por cima do arquivo?",
    "Save as... keeps this file.": "Salvar como... mantém este arquivo.",
    "Another program changed the file, and that change will be lost.":
        "Outro programa mudou o arquivo, e essa mudança será perdida.",
    "The file will be of version {}, not {}.": "O arquivo ficará na versão {}, e não {}.",
    "Lines that Elplek does not read will be left out: {}.":
        "As linhas que o Elplek não lê ficarão de fora: {}.",
    "Numbers will be rounded to six digits, as Elplek does.":
        "Os números serão arredondados para seis dígitos, como faz o Elplek.",
    "No copy of the changes could be kept: {~}":
        "Não foi possível guardar uma cópia das mudanças: {~}",
    "Recover the changes?": "Recuperar as mudanças?",
    "pyplek did not end well. These diagrams had changes that were not saved:":
        "O pyplek não terminou bem. Estes diagramas tinham mudanças que não foram salvas:",
    "Recovered ones open with their changes. The files stay as they are until you save.":
        "Os recuperados abrem com as mudanças. Os arquivos ficam como estão até você salvar.",
    "Recover": "Recuperar",
    "Discard the changes": "Descartar as mudanças",
    "Ask next time": "Perguntar na próxima vez",
    "The language changes": "O idioma muda",
    "The window has this language when pyplek is started again.":
        "A janela terá este idioma quando o pyplek for iniciado de novo.",
    "Select the one component to copy the parameters of":
        "Selecione só o componente cujos parâmetros quer copiar",
    "A {k} has no parameters to copy": "Este tipo não tem parâmetros para copiar: {k}",
    "Copied the parameters of {k} {}: select others of this kind and paste them with Ctrl+Alt+V":
        "Parâmetros de {k} {} copiados: selecione outros deste tipo e cole com Ctrl+Alt+V",
    "Copy the parameters of a component first (Ctrl+Alt+C)":
        "Copie antes os parâmetros de um componente (Ctrl+Alt+C)",
    "The parameters of {} are now those of {~}": "Os parâmetros de {} agora são os de {~}",
    "1 component": "1 componente",
    "{} copied": "Copiados: {}",
    "There are no copied components": "Não há componentes copiados",
    "A connection could not follow: connect it again, or undo the move.":
        "Uma conexão não pôde acompanhar: ligue de novo ou desfaça o movimento.",
    "{} connections could not follow: connect it again, or undo the move.":
        "{} conexões não puderam acompanhar: ligue de novo ou desfaça o movimento.",
    "The {~} was copied as an image": "O {~} foi copiado como imagem",
    "Export the {~}": "Exportar o {~}",
    "The {~} was not saved": "O {~} não foi salvo",
    "The {~} can be saved as {}, not as {}.": "O {~} pode ser salvo como {}, e não como {}.",
    "The image could not be written.": "Não foi possível gravar a imagem.",
    "The file could not be written.": "Não foi possível gravar o arquivo.",
    "graph": "gráfico",
    "diagram": "diagrama",
    "Image (*.png)": "Imagem (*.png)",
    "Vector drawing (*.svg)": "Desenho vetorial (*.svg)",
    "PDF document (*.pdf)": "Documento PDF (*.pdf)",
    "Interactive web page (*.html)": "Página interativa (*.html)",
    "Diagram of pyplek": "Diagrama do pyplek",
    "The diagram is empty": "O diagrama está vazio",
    "Print the diagram": "Imprimir o diagrama",
    "No line of the table is selected": "Nenhuma linha da tabela está selecionada",
    "{} lines of the table were copied": "Linhas da tabela copiadas: {}",
    "Save the table": "Salvar a tabela",
    "Table (*.csv)": "Tabela (*.csv)",
    "The table was not saved": "A tabela não foi salva",
    "{} angle (°)": "{} ângulo (°)",
    # what Undo and Redo are about
    "adding": "inclusão",
    "adding a {k}": "inclusão de {k}",
    "pasting": "colagem",
    "moving": "movimento",
    "moving a label": "movimento do rótulo",
    "stretching": "mudança do comprimento",
    "deleting": "exclusão",
    "turning": "giro",
    "symbol": "troca do símbolo",
    "color": "troca da cor",
    "colors by voltage": "cores por tensão",
    "frequency": "mudança da frequência",
    "title": "mudança do título",
    "load multiplier": "mudança do multiplicador das cargas",
    "I2 or 3·I2 in relays": "I2 ou 3·I2 nos relés",
    "parameters of {k}": "parâmetros de {k}",
    "label": "rótulo",
    "use": "uso",
    "report mark": "marca do relatório",
    "position": "posição",
    "{~} of {k} {}": "{~} de {k} {}",
    "{~} of {} components": "{~} de {} componentes",
}

# -- the studies and their results
_REPORTS = {
    "Report": "Relatório",
    "Report of results": "Relatório de resultados",
    "Report of parameters": "Relatório de parâmetros",
    "Results": "Resultados",
    "results": "resultados",
    "Parameters": "Parâmetros",
    "All components": "Todos os componentes",
    "Only the {} marked ones": "Só os {} marcados",
    "To choose components, select them in the diagram and check \"Include in the "
    "report\" in Properties":
        "Para escolher componentes, selecione-os no diagrama e marque \"Incluir no relatório\" "
        "em Propriedades",
    "All groups of settings of the relays": "Todos os grupos de ajustes dos relés",
    "What each parameter is": "O que é cada parâmetro",
    "Also parameters that are zero": "Também os parâmetros iguais a zero",
    "Parameters that are zero are left out": "Os parâmetros iguais a zero não aparecem",
    "Comments": "Comentários",
    "Comments, written below the title": "Comentários, escritos abaixo do título",
    "Copy the text": "Copiar o texto",
    "The text was copied": "O texto foi copiado",
    "Print...": "Imprimir...",
    "Save...": "Salvar...",
    "Save the report": "Salvar o relatório",
    "The report was not saved": "O relatório não foi salvo",
    "Text (*.txt)": "Texto (*.txt)",
    "Web page (*.html)": "Página da web (*.html)",
    "A report can be saved as {}, not as {}":
        "Um relatório pode ser salvo como {}, não como {}",
    "File": "Arquivo",
    "Date": "Data",
    "Calculation": "Cálculo",
    "At the symbol in the diagram": "No símbolo do diagrama",
    "Place of the fault": "Local do curto-circuito",
    "Open breakers": "Disjuntores abertos",
    "None": "Nenhum",
    "Current of the fault": "Corrente de curto-circuito",
    "Fault currents": "Correntes de curto-circuito",
    "Currents of the current transformers": "Correntes nos transformadores de corrente",
    "Activation times of the relays": "Tempos de atuação dos relés",
    "Distance relays": "Relés de distância",
    "Voltages of the buses": "Tensões nas barras",
    "Symmetrical components of the currents": "Componentes simétricas das correntes",
    "Symmetrical components of the voltages": "Componentes simétricas das tensões",
    "Positive (1), negative (2) and zero (0) sequence":
        "Sequência positiva (1), negativa (2) e zero (0)",
    "Per unit": "Por unidade",
    "Limits": "Limites",
    "Limit": "Limite",
    "outside the limits": "fora dos limites",
    "Vn is still 1000 V": "Vn ainda é 1000 V",
    "Kind": "Tipo",
    "Number": "Quantidade",
    "State": "Estado",
    "Open": "Aberto",
    "not in use": "fora de uso",
    "Meaning": "Significado",
    "Group {}, in use": "Grupo {}, em uso",
    "Group {}": "Grupo {}",
    "Groups without settings: {}": "Grupos sem ajustes: {}",
    "{}, without impedance correction": "{~}, sem correção de impedância",
}

_STUDIES = {
    "Three-phase": "Trifásico",
    "Line-to-line": "Bifásico",
    "Line-to-earth": "Fase-terra",
    "Double line-to-earth": "Bifásico-terra",
    "Three-phase fault": "Curto-circuito trifásico",
    "Line-to-line fault": "Curto-circuito bifásico",
    "Line-to-earth fault": "Curto-circuito fase-terra",
    "Double line-to-earth fault": "Curto-circuito bifásico-terra",
    "three-phase fault": "curto-circuito trifásico",
    "line-to-line fault": "curto-circuito bifásico",
    "line-to-earth fault": "curto-circuito fase-terra",
    "double line-to-earth fault": "curto-circuito bifásico-terra",
    "{~}, dynamic": "{~}, dinâmico",
    "{~}, superposition": "{~}, superposição",
    "{~}, scenario {}": "{~}, cenário {}",
    "{~} at every bus": "{~} em todas as barras",
    "Sequence impedances": "Impedâncias de sequência",
    "This result has no phasors.": "Este resultado não tem fasores.",
    "Relay coordination": "Coordenação dos relés",
    "Relay coordination, {~}": "Coordenação dos relés, {~}",
    "The fault moves away from the first relay until this one is just about to act. The second "
    "relay is set with the current that it has then.":
        "O curto-circuito se afasta do primeiro relé até o limite em que este ainda atua. A "
        "corrente que o segundo relé tem nesse ponto serve para ajustá-lo.",
    "Relay that is set already (downstream)": "Relé já ajustado (a jusante)",
    "Relay to be set (upstream)": "Relé a ajustar (a montante)",
    "Relay": "Relé",
    "Setting (A)": "Ajuste (A)",
    "Type": "Tipo",
    "Compare": "Comparar",
    "From": "De",
    "To": "Até",
    "Avoid": "Evitar",
    "No bus": "Nenhuma barra",
    "Choose": "Escolha",
    "Calculate": "Calcular",
    "Between two buses": "Entre duas barras",
    "Largest phase": "Maior fase",
    "3 × zero sequence": "3 × sequência zero",
    "Increase the fault impedance": "Aumentar a impedância de falta",
    "Curves of both relays": "Curvas dos dois relés",
    "The current transformer of the relay near the fault":
        "O transformador de corrente do relé perto do curto-circuito",
    "The current transformer of the relay nearer to the source":
        "O transformador de corrente do relé mais perto da fonte",
    "The primary current at which it acts. The list has those of its settings.":
        "A corrente primária em que ele atua. A lista tem as dos seus ajustes.",
    "The current that is compared with the setting": "A corrente que é comparada com o ajuste",
    "The line where the fault may be": "A linha em que o curto-circuito pode estar",
    "The bus on the side of the relay that is set": "A barra do lado do relé já ajustado",
    "The bus at the far end": "A barra na outra ponta",
    "Buses that the way does not touch, if there are several ways":
        "Barras em que o caminho não toca, se houver vários caminhos",
    "Press here and click it in the diagram": "Aperte aqui e clique nele no diagrama",
    "{} was chosen": "{} foi escolhido",
    "Se&parate overlapping components": "Separar o &que está sobreposto",
    "separating components": "separação de componentes",
    "No components are on top of each other": "Não há componentes sobrepostos",
    "The components were separated. Ctrl+Z takes it back":
        "Os componentes foram separados. Ctrl+Z desfaz",
    "Some of them cannot be separated with their wires. Move them with the mouse":
        "Alguns não podem ser separados junto com os fios. Mova-os com o mouse",
    "Some components are drawn on top of each other.":
        "Há componentes desenhados um sobre o outro.",
    "Separate": "Separar",
    "Not now": "Agora não",
    "Close": "Fechar",
    "Make room between them. Ctrl+Z takes it back": "Abre espaço entre eles. Ctrl+Z desfaz",
    "Leave the diagram as it is. The Edit menu has it too":
        "Deixa o diagrama como está. O comando também está no menu Editar",
    "Click it in the diagram": "Clique nele no diagrama",
    "This is not one of the list. Click another one": "Este não está na lista. Clique em outro",
    "Choose both relays first.": "Escolha primeiro os dois relés.",
    "Choose both buses first.": "Escolha primeiro as duas barras.",
    "Choose the line where the fault is.": "Escolha a linha do curto-circuito.",
    "Choose two different buses.": "Escolha duas barras diferentes.",
    "Choose two different current transformers.":
        "Escolha dois transformadores de corrente diferentes.",
    "Give the setting of the relay that is set already, in primary amperes.":
        "Informe o ajuste do relé já ajustado, em ampères primários.",
    "No current transformer in use has the label {} for itself.":
        "Nenhum transformador de corrente em uso tem só para si o rótulo {}.",
    "The diagram has no transmission line in use.":
        "O diagrama não tem linha de transmissão em uso.",
    "{}, line {}": "{}, linha {}",
    "Fault at {} % of {~}, from {}": "Curto-circuito a {} % de {~}, a partir de {}",
    "Fault at {} % of {~}": "Curto-circuito a {} % de {~}",
    "Fault at the end, with an impedance of {}":
        "Curto-circuito no fim, com impedância de falta de {}",
    "{} has a current of {}": "{} tem corrente de {}",
    "{} still acts with a very large fault impedance.":
        "{} ainda atua com uma impedância de falta muito grande.",
    "One of the current transformers is between the buses.":
        "Um dos transformadores de corrente está entre as barras.",
    "The current at the relay is not quite the setting: use this with care.":
        "A corrente no relé não chegou bem ao ajuste: use com cuidado.",
    "{} acts for a fault anywhere there, also at the far end. Try the next line, or increase "
    "the fault impedance.":
        "{} atua para um curto-circuito em qualquer ponto ali, até na outra ponta. Tente a linha "
        "seguinte ou aumente a impedância de falta.",
    "{} does not act for any fault there: its setting is too large.":
        "{} não atua para nenhum curto-circuito ali: o ajuste dele é alto demais.",
    "The current of {} increases while that of {} decreases, so they cannot be coordinated in "
    "this way.":
        "A corrente de {} aumenta enquanto a de {} diminui, e assim eles não podem ser "
        "coordenados deste modo.",
    "The search takes the voltage before the fault in a simple way, as Elplek does. The full "
    "calculation in the diagram gives {} and {}.":
        "A busca toma a tensão antes do curto-circuito de um modo simples, como o Elplek. O "
        "cálculo completo, no diagrama, dá {} e {}.",
    "The largest current of {} is {}": "A maior corrente de {} é {}",
    "There are several ways between the buses. Choose buses to avoid.":
        "Há vários caminhos entre as barras. Escolha barras a evitar.",
    "No lines alone lead from one bus to the other. Choose buses that do.":
        "Nenhum caminho só de linhas liga uma barra à outra. Escolha barras que tenham um.",
    "Network without a fault": "Regime permanente, sem curto-circuito",
    "Phase c open": "Abertura da fase c",
    "Phases b and c open": "Abertura das fases b e c",
    "Zone": "Zona",
    "zone {}": "zona {}",
    "outside the zones": "fora das zonas",
    "Without the distance relays: {~}": "Sem os relés de distância: {~}",
    "Without the overcurrent relays: {~}": "Sem os relés de sobrecorrente: {~}",
    "The sequence impedances have no phasors.": "As impedâncias de sequência não têm fasores.",
    "the diagram has no bus with a source": "o diagrama não tem barra com fonte",
    "the diagram has {} open line faults instead of one":
        "o diagrama precisa ter uma falta série (abertura de fase) em uso, e tem {}",
    "both ends of the open line fault are on the same bus":
        "as duas pontas da falta série estão na mesma barra",
    "{} is not at a bus of the network": "{} não está em uma barra da rede",
    "(no label)": "(sem rótulo)",
    "Without values in scenario {}, where Elplek takes 1 VA at 1 V: {}":
        "Sem valores no cenário {}, em que o Elplek usa 1 VA em 1 V: {}",
    "A fault at every bus has no phasors. Choose one place in the Study panel.":
        "Um curto-circuito em todas as barras não tem fasores. Escolha um local no painel Estudo.",
    "{~}, IEC 60909": "{~}, IEC 60909",
    "Load flow with tap changers": "Fluxo de carga com comutadores de tap",
    "Fault": "Curto-circuito",
    "Sum": "Soma",
    "Peak ip": "Pico ip",
    "Breaking Ib": "Interrupção Ib",
    "Acts": "Atua",
    " (not in use)": " (fora de uso)",
    "and {} more in Properties": "e mais {} em Propriedades",
    "Not calculated: {~}": "Não calculado: {~}",
    "The diagram has no short circuit in use and no bus with a label.":
        "O diagrama não tem curto-circuito em uso nem barra com rótulo.",
    "Choose the place of the fault in the Study panel.":
        "Escolha o local do curto-circuito no painel Estudo.",
    "Calculate a fault (F5 to F8) or the load flow (F9).":
        "Calcule um curto-circuito (F5 a F8) ou o fluxo de carga (F9).",
    "Click a bus, a current transformer or another component in the diagram.":
        "Clique em uma barra, em um transformador de corrente ou em outro componente do diagrama.",
    "No feeder or generator is connected to {}":
        "Nenhum equivalente do sistema ou gerador está ligado a {}",
    "a {k}": "{k}",
    " and ": " e ",
    "{} more": "mais {}",
    "{}: exactly on top of another component of the same kind, and both count":
        "{}: exatamente em cima de outro componente do mesmo tipo, e os dois contam",
    "No other equipment is connected to {}": "Nenhum outro equipamento está ligado a {}",
    "No current transformer is at the place of {}":
        "Não há transformador de corrente no lugar de {}",
    "The diagram has no short circuit in use: draw one, or choose a bus":
        "O diagrama não tem curto-circuito em uso: desenhe um ou escolha uma barra",
    "Not in use: {}": "Fora de uso: {}",
    "Both ends of {} are at the same point of the network: a wire, a bus or a closed breaker "
    "joins them":
        "As duas pontas de {} estão no mesmo ponto da rede: um fio, uma barra ou um disjuntor "
        "fechado liga uma à outra",
    "The voltage {} of {} is {} V, but the network has {} V there":
        "A tensão {} de {} é {} V, mas a rede tem {} V nesse ponto",
    "The length of {} is {} km": "O comprimento de {} é {} km",
    "The reactance of {} is {} Ω/km, more than any real line has: is it that of the whole line?":
        "A reatância de {} é {} Ω/km, mais do que uma linha real tem: não é a da linha inteira?",
    "The reactance of {} is {} Ω/km, less than any real line has":
        "A reatância de {} é {} Ω/km, menos do que uma linha real tem",
    "The susceptance of {} is {} S/km, more than any real line has":
        "A susceptância de {} é {} S/km, mais do que uma linha real tem",
    "The power VA of {} is zero": "A potência VA de {} é zero",
    "The zero-sequence impedance of {} is below the positive-sequence one: "
    "check R0 and X0, which the earth faults use":
        "A impedância de sequência zero de {} é menor que a de sequência positiva: "
        "confira R0 e X0, usados nos curtos-circuitos à terra",
    "{} supplies active power, as its pf is negative: a capacitive load has a negative VA too":
        "{} fornece potência ativa, pois o pf é negativo: "
        "numa carga capacitiva o VA também é negativo",
    "The length of {} is {} km: is it in metres?":
        "O comprimento de {} é {} km: ele está em metros?",
    "The resistance of {} is {} Ω/km, more than any real line has: is it that of the whole line?":
        "A resistência de {} é {} Ω/km, mais do que uma linha real tem: é a da linha inteira?",
    "The resistance R of {} is {} % of its nominal impedance: check R, V1 and VAn":
        "A resistência R de {} é {} % da impedância nominal: confira R, V1 e VAn",
    "The no-load current of {} is {} % of its nominal current: Io1 is in amperes":
        "A corrente a vazio de {} é {} % da corrente nominal: Io1 é em ampères",
    "The nominal power of {} is {} MW: Pn is in watts":
        "A potência nominal de {} é {} MW: Pn é em watts",
    "The nominal power of {} is only {} W at {} V: is it in kilowatts?":
        "A potência nominal de {} é só {} W em {} V: ela está em quilowatts?",
    "{} stands for {} in parallel: check {}":
        "{} representa {} unidades em paralelo: confira {}",
    "The capacitance of {} is {} F: is it in microfarads?":
        "A capacitância de {} é {} F: ela está em microfarads?",
    "The reactance {} of {} is {} % of its nominal impedance: check {}, {} and {}":
        "A reatância {} de {} é {} % da impedância nominal: confira {}, {} e {}",
    "The mutual reactance of lines {} and {} of {} is larger than their own X0 allow":
        "A reatância mútua das linhas {} e {} de {} é maior do que as X0 delas permitem",
    "line {} of {}": "linha {} de {}",
    "The reactance X1 of {} is negative": "A reatância X1 de {} é negativa",
    "The zero-sequence reactance X0 of {} is {} times its positive-sequence impedance: "
    "check R0 and X0, which the earth faults use":
        "A reatância de sequência zero X0 de {} é {} vezes a impedância de sequência positiva: "
        "confira R0 e X0, usados nos curtos-circuitos à terra",
    "A wire goes on below {} and joins both ends: delete it there":
        "Um fio continua por baixo de {} e une as duas pontas: apague-o ali",
    "The fault has less than 1 A to earth: no neutral is earthed in its part of the network":
        "O curto-circuito tem menos de 1 A para a terra: nenhum neutro está aterrado nessa parte "
        "da rede",
    "A fault to earth has less than 1 A at {}: no neutral is earthed in that part of the network":
        "Um curto-circuito para a terra tem menos de 1 A em {}: nenhum neutro está aterrado nessa "
        "parte da rede",
    "The neutral of {} is not earthed: {} is {} Ω, although {} is {} Ω":
        "O neutro de {} não está aterrado: {} é {} Ω, embora {} seja {} Ω",
    "The short-circuit current of {} is {} kA: check Vpp, R1 and X1":
        "A corrente de curto-circuito de {} é {} kA: confira Vpp, R1 e X1",
    "Without a fault, far from the nominal voltage at {}: "
    "check the loads, sources and impedances":
        "Sem curto-circuito, tensão longe da nominal em {}: "
        "confira as cargas, as fontes e as impedâncias",
    "{} more values are unusual": "Mais {} valores fora do comum",
    "The fault is at a part of the diagram that is not connected to a source":
        "O curto-circuito está em uma parte do diagrama que não está ligada a uma fonte",
    "The equations of the network have no solution": "As equações da rede não têm solução",
    "One end is not connected: see the orange rings in the diagram":
        "Uma ponta não está ligada: veja os anéis laranja no diagrama",
    "{} ends are not connected: see the orange rings in the diagram":
        "{} pontas não estão ligadas: veja os anéis laranja no diagrama",
}

# -- the graphs and the terminal
_GRAPHS = {
    "Primary current (A)": "Corrente primária (A)",
    "Time (s)": "Tempo (s)",
    "and {} more": "e mais {}",
    "Click a relay, a transformer or a motor in the diagram, or check curves in the list. "
    "Ctrl+click adds others.":
        "Clique em um relé, transformador ou motor no diagrama, ou marque curvas na lista. "
        "Ctrl+clique acrescenta outros.",
    "starting curve of {}": "curva de partida de {}",
    "withstand curve of {}": "curva de suportabilidade de {}",
    "Fuse curve...": "Curva de fusível...",
    "Group by breakers...": "Grupo pelos disjuntores...",
    "Let open and closed breakers choose the group of settings of the relay":
        "Deixar que disjuntores abertos e fechados escolham o grupo de ajustes do relé",
    "groups of {}": "grupos de {}",
    "Groups of settings of {}": "Grupos de ajustes de {}",
    "The breakers choose the group": "Os disjuntores escolhem o grupo",
    "The first group whose conditions are met is in use, and group 1 if none is.":
        "É usado o primeiro grupo cujas condições são atendidas, e o grupo 1 se nenhum for.",
    "No breaker of the diagram has a label. Give it one to choose it here.":
        "Nenhum disjuntor do diagrama tem rótulo. Dê um rótulo a ele para escolhê-lo aqui.",
    "closed": "fechado",
    "open": "aberto",
    "(none)": "(nenhum)",
    "and": "e",
    "or": "ou",
    "Counts": "Considerar",
    "A condition that does not count stays in the file":
        "Uma condição que não é considerada continua no arquivo",
    "Whether the two conditions above and the two below are both needed":
        "Se as duas condições de cima e as duas de baixo são necessárias juntas",
    "met now": "atendida agora",
    "not met now": "não atendida agora",
    "Group {}": "Grupo {}",
    "With the breakers as they are now: group {}":
        "Com os disjuntores como estão agora: grupo {}",
    "The group is the one that is chosen in the properties":
        "O grupo é o escolhido nas propriedades",
    "{~} has no identifier of its own in the file":
        "{~} não tem um identificador próprio no arquivo",
    "Give the relay the time-current curve of a fuse, from a list or a file":
        "Dar ao relé a curva tempo-corrente de um fusível, de uma lista ou de um arquivo",
    "Fuse curve for {}": "Curva de fusível para {}",
    "fuse curve of {}": "curva de fusível de {}",
    "A. B. Chance K": "A. B. Chance K",
    "Slow-fast": "Slow-fast",
    "K": "K",
    "Standard": "Padrão",
    "Minimum melting": "Mínimo de fusão",
    "Total clearing": "Total de interrupção",
    "minimum melting": "mínimo de fusão",
    "total clearing": "total de interrupção",
    "Nominal current": "Corrente nominal",
    "Column of the relay": "Coluna do relé",
    "Own equation...": "Equação própria...",
    "Give a curve of the relay an equation of your own":
        "Dar a uma curva do relé uma equação sua",
    "Equation": "Equação",
    "own equation of the curve": "equação própria da curva",
    "Equation for {}": "Equação de {}",
    "equation of {}": "equação de {}",
    "P is the phase, G the earth and Q the negative sequence current":
        "P é a corrente de fase, G a de terra e Q a de sequência negativa",
    "A name for the equation": "Um nome para a equação",
    "The time in seconds. Signs: + - * / ^ and parentheses. Functions: ABS, ATAN, COS, "
    "EXP, LN, ROUND, SIN, SQR, SQRT, TRUNC and MOD.":
        "O tempo em segundos. Sinais: + - * / ^ e parênteses. Funções: ABS, ATAN, COS, "
        "EXP, LN, ROUND, SIN, SQR, SQRT, TRUNC e MOD.",
    "What it is": "O que é",
    "Number": "Número",
    "Current I/Is": "Múltiplo da corrente I/Is",
    "Multiplier B of the relay": "Multiplicador B do relé",
    "Adder C of the relay": "Tempo adicional C do relé",
    "New equation": "Nova equação",
    "Read an equation file of Elplek (*.equ)": "Ler um arquivo de equação do Elplek (*.equ)",
    "Save to a file...": "Salvar em arquivo...",
    "Write an equation file of Elplek (*.equ), to use it in other diagrams":
        "Gravar um arquivo de equação do Elplek (*.equ), para usar em outros diagramas",
    "Open an equation": "Abrir uma equação",
    "Save the equation": "Salvar a equação",
    "Equations (*.equ)": "Equações (*.equ)",
    "{~} has no equation": "{~} não tem uma equação",
    "with B = {} and C = {}": "com B = {} e C = {}",
    "The equation has no value: {~}": "A equação não tem valor: {~}",
    "This replaces the equation {~} of the diagram.": "Isto substitui a equação {~} do diagrama.",
    "This replaces the equation {~}, also in {~}.":
        "Isto substitui a equação {~}, também em {~}.",
    "{~} is an equation of Elplek; another one needs a new name":
        "{~} é uma equação do Elplek; outra precisa de um nome novo",
    "The value of {~} is not a number": "O valor de {~} não é um número",
    "The name of an equation needs a letter": "O nome de uma equação precisa de uma letra",
    "The equation is empty": "A equação está vazia",
    "An equation cannot have {~}": "Uma equação não pode ter {~}",
    "An equation has at most {} names": "Uma equação tem no máximo {} nomes",
    "One of the names must be the current I/Is":
        "Um dos nomes precisa ser o múltiplo da corrente I/Is",
    "{~} cannot have an equation": "{~} não pode ter uma equação",
    "The equation has characters that Elplek's file cannot hold":
        "A equação tem caracteres que o arquivo do Elplek não aceita",
    "an exponent is too large": "um expoente é grande demais",
    "a logarithm of a number that is not positive":
        "um logaritmo de um número que não é positivo",
    "a square root of a negative number": "uma raiz quadrada de um número negativo",
    "a number is too large for an integer": "um número é grande demais para um inteiro",
    "an angle is too large": "um ângulo é grande demais",
    "cannot read {~}": "não é possível ler {~}",
    "{~} is not a number": "{~} não é um número",
    "too many levels": "níveis demais",
    "{~} is missing": "falta {~}",
    "an operator is missing before {~}": "falta um operador antes de {~}",
    "a division by zero": "uma divisão por zero",
    "a remainder of a division by zero": "o resto de uma divisão por zero",
    "a power of a number that is not positive": "uma potência de um número que não é positivo",
    "{~} is not known": "{~} não é conhecido",
    "the value is too large": "o valor é grande demais",
    "P is the phase, G the earth and Q the negative sequence current; each has two "
    "curves, for example for both times of a fuse":
        "P é a corrente de fase, G a de terra e Q a de sequência negativa; cada uma tem duas "
        "curvas, por exemplo para os dois tempos de um fusível",
    "From a file...": "De um arquivo...",
    "A table in CSV format, with the captions Current and Time for each curve":
        "Uma tabela em formato CSV, com os títulos Current e Time em cada curva",
    "Fuse curves": "Curvas de fusíveis",
    "Tables (*.csv *.txt);;All files (*)": "Tabelas (*.csv *.txt);;Todos os arquivos (*)",
    "Use": "Usar",
    "Cancel": "Cancelar",
    "The voltage that the currents are referred to, to compare relays at different ones":
        "A tensão a que as correntes são referidas, para comparar relés em tensões diferentes",
    "Currents at": "Correntes em",
    "Copy the graph as an image, for a document or a message":
        "Copiar o gráfico como imagem, para um documento ou uma mensagem",
    "Save the graph as PNG, SVG or PDF, or as a web page that reads the times":
        "Salvar o gráfico como PNG, SVG ou PDF, ou como uma página que lê os tempos",
    "No overcurrent relay of the diagram is at a current transformer.":
        "Nenhum relé de sobrecorrente do diagrama está em um transformador de corrente.",
    "No curve is set in {}.": "Nenhuma curva está ajustada em {}.",
    "Own voltage": "Tensão própria",
    " at {}": " em {}",
    ", each at its own voltage": ", cada uma na sua tensão",
    "{}, at {}": "{}, em {}",
    "Currents of {}": "Correntes de {}",
    "Voltages of {}": "Tensões de {}",
    "Move the pointer over the graph to read the times. Click a name to hide or show its curve.":
        "Passe o cursor sobre o gráfico para ler os tempos. Clique em um nome para ocultar ou "
        "mostrar a curva.",
    "Currents": "Correntes",
    "Voltages": "Tensões",
    "All zero": "Tudo zero",
    "Phases a, b, c": "Fases a, b, c",
    "Sequences 1, 2, 0": "Sequências 1, 2, 0",
    "The phases, or the positive, negative and zero sequences":
        "As fases, ou as sequências positiva, negativa e zero",
    "Voltages between phases": "Tensões entre fases",
    "Copy the diagram as an image, for a document or a message":
        "Copiar o diagrama como imagem, para um documento ou uma mensagem",
    "Save the diagram as PNG, SVG or PDF": "Salvar o diagrama como PNG, SVG ou PDF",
    "R-X diagram": "Diagrama R-X",
    "The zones of the distance relays and what they measure":
        "As zonas dos relés de distância e o que eles medem",
    "The distance relay, which a click in the diagram chooses too":
        "O relé de distância, que um clique no diagrama também escolhe",
    "Phase element (21)": "Unidade de fase (21)",
    "Ground element (21N)": "Unidade de terra (21N)",
    "The settings and impedances for faults between phases or to ground. "
    "Automatic takes those of the calculated fault.":
        "Os ajustes e as impedâncias para faltas entre fases ou à terra. "
        "Automático usa os do curto-circuito calculado.",
    "Other relays": "Outros relés",
    "Relays to show with this one, each at the impedance that leads to it. "
    "Ctrl+click in the diagram chooses them too.":
        "Relés para mostrar com este, cada um na impedância que leva até ele. "
        "Ctrl+clique no diagrama também os escolhe.",
    "No line or transformer leads from {} to {}.":
        "Nenhuma linha ou transformador leva de {} a {}.",
    "Only the first {} relays are shown.": "Só os primeiros {} relés são mostrados.",
    "Zones": "Zonas",
    "Show all": "Mostrar tudo",
    "Show all zones again. The wheel zooms, and dragging moves the diagram.":
        "Mostrar de novo todas as zonas. A roda do mouse aproxima e afasta, e arrastar move o "
        "diagrama.",
    "The diagram has no distance relay in use.": "O diagrama não tem relé de distância em uso.",
    "No zone is set in {}.": "Nenhuma zona está ajustada em {}.",
    "Out of step": "Perda de sincronismo",
    "settings group {}": "grupo de ajustes {}",
    "Phasor": "Fasor",
    "Size (rms)": "Módulo (eficaz)",
    "Angle": "Ângulo",
    "{} — only the first {} of the selection": "{} — só os primeiros {} da seleção",
    """\
Commands of pyplek for the open diagram, with the changes that are not saved. For example:
  info                    what the diagram has
  fault --type le --ct    a line-to-earth fault with the current transformers
  load-flow --csv
  set F1.X1=0.45          change the open diagram; Ctrl+Z takes it back
The window shows the faults and the load flow too.
help lists all of them, and fault --help the options of one.
""": """\
Comandos do pyplek para o diagrama aberto, com as mudanças que não foram salvas. Por exemplo:
  info                    o que o diagrama tem
  fault --type le --ct    um curto-circuito fase-terra com os transformadores de corrente
  load-flow --csv
  set F1.X1=0.45          muda o diagrama aberto; Ctrl+Z desfaz
A janela também mostra os curtos-circuitos e o fluxo de carga.
help lista todos, e fault --help as opções de um. As respostas dos comandos são em inglês.
""",
    "Open a diagram first, or name a file after the command.":
        "Abra um diagrama antes ou escreva o nome de um arquivo depois do comando.",
    "Stopped.": "Interrompido.",
    "The diagram does not show this one, because of {}.":
        "O diagrama não mostra este cálculo, por causa de {}.",
    "The command could not start: {}": "Não foi possível iniciar o comando: {}",
    "The diagram in the window has changed since then: no results there.":
        "O diagrama na janela mudou desde então: não há resultados nele.",
    "change parameters of the open diagram": "muda parâmetros do diagrama aberto",
    """\
set LABEL.PARAMETER=VALUE ... changes the open diagram, and Ctrl+Z takes it back. For example:
  set F1.X1=0.45 T1.Rg1=10
  set TL2.in_use=0        leave the line TL2 out of the calculations
  set "Line 1.len=12"     a label with a space needs quotation marks
""": """\
set RÓTULO.PARÂMETRO=VALOR ... muda o diagrama aberto, e Ctrl+Z desfaz. Por exemplo:
  set F1.X1=0.45 T1.Rg1=10
  set TL2.in_use=0        tira a linha TL2 dos cálculos
  set "Linha 1.len=12"    um rótulo com espaço precisa de aspas
""",
    "Open a diagram first.": "Abra um diagrama antes.",
    "{} = {} (it was {})": "{} = {} (era {})",
    "values from the terminal": "valores do terminal",
    "The calculators do not show this one, because of --set.":
        "As calculadoras não mostram este cálculo, por causa de --set.",
    "The calculators cannot show this one.": "As calculadoras não podem mostrar este cálculo.",
    "{}: write it as LABEL.PARAMETER=VALUE, such as F1.X1=0.45":
        "{}: escreva como RÓTULO.PARÂMETRO=VALOR, por exemplo F1.X1=0.45",
    "{}: {} components are labelled {}": "{}: {} componentes têm o rótulo {}",
    "{}: in_use is 1 or 0": "{}: in_use é 1 ou 0",
    "{}: {} ({k}) has no {}, but {}": "{}: {} ({k}) não tem {}, mas {}",
}

# -- the parameters of the components
_PARAMETERS = {
    "ampacity limit {}": "limite de corrente {}",
    "earthing resistance": "resistência de aterramento",
    "earthing reactance": "reatância de aterramento",
    "resistance": "resistência",
    "reactance": "reatância",
    "phase shift: 0 for a lag of 30 degrees, n for a lead of n times 30":
        "defasagem: 0 para atraso de 30 graus, n para avanço de n vezes 30",
    "primary voltage": "tensão primária",
    "secondary voltage": "tensão secundária",
    "tertiary voltage": "tensão terciária",
    "leakage reactance, on the primary side": "reatância de dispersão, no lado primário",
    "resistance, on the primary side": "resistência, no lado primário",
    "primary current at no load": "corrente primária a vazio",
    "zero sequence reactance": "reatância de sequência zero",
    "zero sequence resistance": "resistência de sequência zero",
    "tap changer: % of V2 or, from 80 % of V1 on, the primary voltage":
        "comutador de tap: % de V2 ou, a partir de 80 % de V1, a tensão primária",
    "nominal apparent power": "potência aparente nominal",
    "primary system voltage": "tensão do sistema no primário",
    "secondary system voltage": "tensão do sistema no secundário",
    "tertiary system voltage": "tensão do sistema no terciário",
    "least ratio of the tap changer, such as 0.85": "menor relação do comutador, como 0.85",
    "greatest ratio of the tap changer, such as 1.15": "maior relação do comutador, como 1.15",
    "number of transformers in parallel": "número de transformadores em paralelo",
    "nominal power with fans": "potência nominal com ventilação forçada",
    "nominal voltage, phase to phase": "tensão nominal, entre fases",
    "stator resistance of a phase": "resistência do estator, por fase",
    "synchronous reactance": "reatância síncrona",
    "phase angle": "ângulo de fase",
    "transient reactance": "reatância transitória",
    "subtransient reactance": "reatância subtransitória",
    "transient short-circuit time constant": "constante de tempo transitória de curto-circuito",
    "subtransient short-circuit time constant":
        "constante de tempo subtransitória de curto-circuito",
    "transient q-axis reactance": "reatância transitória do eixo q",
    "subtransient q-axis reactance": "reatância subtransitória do eixo q",
    "transient q-axis time constant": "constante de tempo transitória do eixo q",
    "subtransient q-axis time constant": "constante de tempo subtransitória do eixo q",
    "starting current": "corrente de partida",
    "time multiplier": "multiplicador de tempo",
    "capacitance": "capacitância",
    "number in parallel": "número em paralelo",
    "number in series": "número em série",
    "reference voltage": "tensão de referência",
    "reference power": "potência de referência",
    "nominal voltage": "tensão nominal",
    "least voltage per unit": "menor tensão por unidade",
    "greatest voltage per unit": "maior tensão por unidade",
    "earthing resistance of the neutral": "resistência de aterramento do neutro",
    "earthing reactance of the neutral": "reatância de aterramento do neutro",
    "earthing resistance of the primary neutral": "resistência de aterramento do neutro primário",
    "earthing reactance of the primary neutral": "reatância de aterramento do neutro primário",
    "earthing resistance of the secondary neutral":
        "resistência de aterramento do neutro secundário",
    "earthing reactance of the secondary neutral": "reatância de aterramento do neutro secundário",
    "earthing resistance of the tertiary neutral":
        "resistência de aterramento do neutro terciário",
    "earthing reactance of the tertiary neutral": "reatância de aterramento do neutro terciário",
    "reactance between windings {} and {}, on side {}":
        "reatância entre os enrolamentos {} e {}, no lado {}",
    "primary resistance": "resistência primária",
    "secondary resistance": "resistência secundária",
    "tertiary resistance": "resistência terciária",
    "nominal power of the primary": "potência nominal do primário",
    "nominal power of the secondary": "potência nominal do secundário",
    "nominal power of the tertiary": "potência nominal do terciário",
    "nominal power of the primary with fans": "potência nominal do primário com ventilação",
    "nominal power of the secondary with fans": "potência nominal do secundário com ventilação",
    "nominal power of the tertiary with fans": "potência nominal do terciário com ventilação",
    "own base power for percentages of {} and {}":
        "potência base própria para as porcentagens de {} e {}",
    "own base power for percentages of {}": "potência base própria para as porcentagens de {}",
    "connection: 1 is Y-Y-Y, 2 is Y-Y-D": "ligação: 1 é Y-Y-Y, 2 é Y-Y-D",
    "phase shift of the delta: 0 is -30 degrees, 1 is +30":
        "defasagem do delta: 0 é -30 graus, 1 é +30",
    "Z0/Z1 between windings {} and {}": "Z0/Z1 entre os enrolamentos {} e {}",
    "connection of the tertiary: 0 is Y, any other D":
        "ligação do terciário: 0 é Y, qualquer outro é D",
    "reactance {}": "reatância {}",
    "resistance {}": "resistência {}",
    "whether the star is earthed: 0 is no, any other yes":
        "se a estrela é aterrada: 0 é não, qualquer outro é sim",
    "negative sequence reactance": "reatância de sequência negativa",
    "negative sequence resistance": "resistência de sequência negativa",
    "positive sequence reactance": "reatância de sequência positiva",
    "positive sequence resistance": "resistência de sequência positiva",
    "desired power": "potência desejada",
    "power factor": "fator de potência",
    "system voltage": "tensão do sistema",
    "number of generators in parallel": "número de geradores em paralelo",
    "efficiency, from 0 to 1": "rendimento, de 0 a 1",
    "load": "carga",
    "nominal power": "potência nominal",
    "slip at nominal power, from 0 to 1": "escorregamento na potência nominal, de 0 a 1",
    "power factor at nominal power": "fator de potência na potência nominal",
    "efficiency at nominal power, from 0 to 1": "rendimento na potência nominal, de 0 a 1",
    "locked rotor current to nominal current":
        "relação entre a corrente de rotor bloqueado e a nominal",
    "actual power, negative for a generator": "potência real, negativa para um gerador",
    "number of pole pairs": "número de pares de polos",
    "starting time": "tempo de partida",
    "1 if the starting curve is on the graph when the file is opened":
        "1 se a curva de partida está no gráfico quando o arquivo é aberto",
    "withstand curve {}: 1 if it is on the graph when the file is opened":
        "curva de suportabilidade {}: 1 se está no gráfico quando o arquivo é aberto",
    "withstand curve {}: 0 for a transformer in oil, 1 for a dry one":
        "curva de suportabilidade {}: 0 para transformador a óleo, 1 para um a seco",
    "withstand curve {}: 0 for the standard one, 1 for own points":
        "curva de suportabilidade {}: 0 para a da norma, 1 para pontos próprios",
    "withstand curve {}: factor of its currents":
        "curva de suportabilidade {}: fator das correntes",
    "withstand curve {}: factor of its times": "curva de suportabilidade {}: fator dos tempos",
    "withstand curve {}: a multiple of the nominal current and a time in seconds, and so on, "
    "with spaces between them":
        "curva de suportabilidade {}: um múltiplo da corrente nominal e um tempo em segundos, "
        "e assim por diante, com espaços entre eles",
    "withstand curve: a current": "curva de suportabilidade: uma corrente",
    "withstand curve: how long the line withstands that current":
        "curva de suportabilidade: por quanto tempo a linha suporta essa corrente",
    "withstand curve: least time": "curva de suportabilidade: menor tempo",
    "withstand curve: greatest time": "curva de suportabilidade: maior tempo",
    "withstand curve: 1 if it is on the graph when the file is opened":
        "curva de suportabilidade: 1 se está no gráfico quando o arquivo é aberto",
    "fuse that the points are of": "fusível a que os pontos pertencem",
    "apparent power at nominal voltage": "potência aparente na tensão nominal",
    "apparent power": "potência aparente",
    "multiplier": "multiplicador",
    "real part of the current": "parte real da corrente",
    "imaginary part of the current": "parte imaginária da corrente",
    "resistance of phase {}": "resistência da fase {}",
    "reactance of phase {}": "reatância da fase {}",
    "number of loads in parallel": "número de cargas em paralelo",
    "voltage, phase to phase": "tensão, entre fases",
    "susceptance": "susceptância",
    "length": "comprimento",
    "length of the first section, from 0 to 1": "comprimento do primeiro trecho, de 0 a 1",
    "number of lines in parallel": "número de linhas em paralelo",
    "activation current": "corrente de atuação",
    "activation time": "tempo de atuação",
}

# -- the settings of current transformers, relays, mutual impedances and texts
_SETTINGS = {
    "Curve": "Curva",
    "number of the curve": "número da curva",
    "Set current": "Corrente de ajuste",
    "set current of the curve, as the current transformer gives it":
        "corrente de ajuste da curva, como o transformador de corrente a fornece",
    "Factor": "Fator",
    "pickup as a multiple of the set current; above 3 it limits the time":
        "pickup como múltiplo da corrente de ajuste; acima de 3 ele limita o tempo",
    "Multiplier B": "Multiplicador B",
    "time multiplier of the curve, none without it: t = B·t + C":
        "multiplicador de tempo da curva, que não existe sem ele: t = B·t + C",
    "Adder C": "Tempo adicional C",
    "time that is added to that of the curve: t = B·t + C":
        "tempo que se soma ao da curva: t = B·t + C",
    "Least time": "Tempo mínimo",
    "smallest response time of the curve": "menor tempo de resposta da curva",
    "Pickup {}": "Pickup {}",
    "Delay {}": "Temporização {}",
    "current of the first definite time, 0 for none":
        "corrente do primeiro tempo definido, 0 para nenhum",
    "current of the second definite time, 0 for none":
        "corrente do segundo tempo definido, 0 para nenhum",
    "current of the third definite time, 0 for none":
        "corrente do terceiro tempo definido, 0 para nenhum",
    "current of the fourth definite time, 0 for none":
        "corrente do quarto tempo definido, 0 para nenhum",
    "first definite time": "primeiro tempo definido",
    "second definite time": "segundo tempo definido",
    "third definite time": "terceiro tempo definido",
    "fourth definite time": "quarto tempo definido",
    "Drawn up to": "Desenhada até",
    "primary current where the curve ends on the graph; Elplek draws no curve for 0, and here it "
    "is not limited then":
        "corrente primária onde a curva termina no gráfico; com 0 o Elplek não desenha a curva, e "
        "aqui ela fica sem limite",
    "Directional": "Direcional",
    "whether the direction counts: 0 is no, any other yes":
        "se a direção conta: 0 é não, qualquer outro é sim",
    "|Z line|": "|Z linha|",
    "φ line": "φ linha",
    "impedance of the line, for the direction": "impedância da linha, para a direção",
    "angle of the impedance of the line, for the direction":
        "ângulo da impedância da linha, para a direção",
    "group of settings in use, from 1 to 6; another one brings its own settings":
        "grupo de ajustes em uso, de 1 a 6; outro número traz os ajustes dele",
    "whether the breakers choose the group: 0 is no, any other yes":
        "se os disjuntores escolhem o grupo: 0 é não, qualquer outro é sim",
    "Primary": "Primário",
    "nominal primary current": "corrente primária nominal",
    "Secondary": "Secundário",
    "nominal secondary current": "corrente secundária nominal",
    "Connection": "Ligação",
    "0 is Y, 1 is delta a-b, 2 is delta a-c": "0 é Y, 1 é delta a-b, 2 é delta a-c",
    "Ratio": "Relação",
    "transformation ratio, from the currents and the connection":
        "relação de transformação, dada pelas correntes e pela ligação",
    "Relays set in": "Relés ajustados em",
    "currents of the relay settings: 0 is primary, 1 secondary, 2 per unit of the nominal "
    "secondary current":
        "correntes dos ajustes dos relés: 0 é primária, 1 secundária, 2 por unidade da corrente "
        "secundária nominal",
    "Adds": "Soma",
    "labels of the current transformers that it adds to its own current, up to ten, with a comma "
    "between them":
        "rótulos dos transformadores de corrente que ele soma à própria corrente, até dez, "
        "separados por vírgula",
    "Sum of": "Soma de",
    "what it adds: 0 is primary currents, any other secondary":
        "o que ele soma: 0 é corrente primária, qualquer outro é secundária",
    "size of the coefficient of the current of {}": "módulo do coeficiente da corrente de {}",
    "angle of the coefficient of the current of {}": "ângulo do coeficiente da corrente de {}",
    "Curve group": "Grupo de curvas",
    "number of the group of curves": "número do grupo de curvas",
    "Points": "Pontos",
    "points of the curve: a multiple of the set current and a time in seconds, and so on, with "
    "spaces between them; the currents rise and the times fall":
        "pontos da curva: um múltiplo da corrente de ajuste e um tempo em segundos, e assim por "
        "diante, separados por espaços; as correntes sobem e os tempos descem",
    "Settings group": "Grupo de ajustes",
    "Automatic": "Automático",
    "size of the factor of the earth current": "módulo do fator de compensação de sequência zero",
    "K0 angle": "Ângulo de K0",
    "angle of the factor of the earth current": "ângulo do fator de compensação de sequência zero",
    "Z angle": "Ângulo de Z",
    "angle of the diameter of the circles": "ângulo de torque máximo, o do diâmetro dos círculos",
    "angle {} of the polygon": "ângulo {} do polígono",
    "resistance on the left side to that on the right":
        "relação entre a resistência do lado esquerdo e a do direito",
    "{~}, faults between phases": "{~}, faltas entre fases",
    "{~}, faults to ground": "{~}, faltas à terra",
    "{~}, faults between phases; a negative one looks backwards":
        "{~}, faltas entre fases; negativo olha para trás",
    "{~}, faults to ground; a negative one looks backwards":
        "{~}, faltas à terra; negativo olha para trás",
    "diameter of the circle of zone {}": "diâmetro do círculo da zona {}",
    "resistance of zone {}": "alcance resistivo da zona {}",
    "reactance of zone {}": "alcance de reatância da zona {}",
    "time of zone {}": "temporização da zona {}",
    "impedance of the line": "impedância da linha",
    "angle of the impedance of the line": "ângulo da impedância da linha",
    "Forward load zone": "Área de carga direta",
    "Reverse load zone": "Área de carga reversa",
    "where the impedance of the load is in the R-X diagram. It has no effect on the relay, and "
    "is drawn when its power and its angles are given":
        "onde fica a impedância da carga no diagrama R-X. Não influi na atuação do relé, e é "
        "desenhada quando a potência e os ângulos são dados",
    "Name": "Nome",
    "name of the zone in the R-X diagram": "nome da área no diagrama R-X",
    "Largest load": "Carga máxima",
    "largest apparent power; the zone begins at the impedance that it has at the nominal voltage":
        "maior potência aparente; a área começa na impedância que ela tem na tensão nominal",
    "Angle +": "Ângulo +",
    "Angle -": "Ângulo -",
    "first angle of the load, from {} to {}": "primeiro ângulo da carga, de {} a {}",
    "second angle of the load, from {} to {}": "segundo ângulo da carga, de {} a {}",
    "Out-of-step zone {}": "Perda de sincronismo {}",
    "rectangle for power swings in the R-X diagram, tilted like the impedance of the line. It has "
    "no effect on the relay, and is drawn when its four sides and the angle of the line are given":
        "retângulo para oscilações de potência no diagrama R-X, inclinado como a impedância da "
        "linha. Não influi na atuação do relé, e é desenhado quando os quatro lados e o ângulo "
        "da linha são dados",
    "X top": "X superior",
    "X bottom": "X inferior",
    "R right": "R direito",
    "R left": "R esquerdo",
    "where the upper side crosses the X axis": "onde o lado de cima cruza o eixo X",
    "where the lower side crosses the X axis": "onde o lado de baixo cruza o eixo X",
    "where the right side crosses the R axis": "onde o lado direito cruza o eixo R",
    "where the left side crosses the R axis": "onde o lado esquerdo cruza o eixo R",
    "The breakers choose group {} now. Below are the settings of another group.":
        "Os disjuntores escolhem agora o grupo {}. Abaixo estão os ajustes de outro grupo.",
    "Show group {}": "Mostrar o grupo {}",
    "Markers": "Marcadores",
    "Saved graphs": "Gráficos salvos",
    "Relays to show together again, which are saved with the diagram":
        "Relés para mostrar juntos de novo, salvos com o diagrama",
    "Save this graph": "Salvar este gráfico",
    "Save this graph...": "Salvar este gráfico...",
    "The relays that are shown are kept in the diagram under this name, "
    "to show them together again.":
        "Os relés mostrados ficam guardados no diagrama com este nome, "
        "para mostrá-los juntos de novo.",
    "Replace": "Substituir",
    "{~} (1 relay is no longer in the diagram)": "{~} (1 relé não está mais no diagrama)",
    "{~} ({} relays are no longer in the diagram)": "{~} ({} relés não estão mais no diagrama)",
    "saving a graph": "salvar um gráfico",
    "removing a graph": "remover um gráfico",
    "A graph needs a name": "Um gráfico precisa de um nome",
    "The name of a graph cannot begin with {~}": "O nome de um gráfico não pode começar com {~}",
    "No relay is shown": "Nenhum relé está sendo mostrado",
    "{~} is not at a current transformer": "{~} não está em um transformador de corrente",
    "Elplek has at most {} relays in a graph": "O Elplek tem no máximo {} relés em um gráfico",
    "No line or transformer leads from {~} to {~}":
        "Nenhuma linha ou transformador leva de {~} a {~}",
    "Points and lines of your own in the diagram. A right click in it adds one there.":
        "Pontos e linhas seus no diagrama. Um clique direito nele adiciona um ali.",
    "Add a point...": "Adicionar um ponto...",
    "Add a line...": "Adicionar uma linha...",
    "(no name)": "(sem nome)",
    "Change {}...": "Alterar {}...",
    "Remove {}": "Remover {}",
    "Point here (R = {}, X = {} Ω)...": "Ponto aqui (R = {}, X = {} Ω)...",
    "Vertical line here (R = {} Ω)...": "Linha vertical aqui (R = {} Ω)...",
    "Horizontal line here (X = {} Ω)...": "Linha horizontal aqui (X = {} Ω)...",
    "add marker": "adicionar marcador",
    "change marker": "alterar marcador",
    "remove marker": "remover marcador",
    "New point": "Novo ponto",
    "New line": "Nova linha",
    "Change the point": "Alterar o ponto",
    "Change the line": "Alterar a linha",
    "No name": "Sem nome",
    "Angle (°)": "Ângulo (°)",
    "Symbol": "Símbolo",
    "Vertical, at a resistance": "Vertical, em uma resistência",
    "Horizontal, at a reactance": "Horizontal, em uma reatância",
    "Color": "Cor",
    "Thickness": "Espessura",
    "Phase and ground": "Fase e terra",
    "Shown with": "Mostrar com",
    "Add": "Adicionar",
    "Remove": "Remover",
    "From {} (Ω)": "De {} (Ω)",
    "To {} (Ω)": "Até {} (Ω)",
    "The name of a marker cannot have \\ or ;": "O nome de um marcador não pode ter \\ nem ;",
    "The line has no length": "A linha não tem comprimento",
    "The name of a zone cannot have this character": "O nome da área não pode ter este caractere",
    "Options": "Opções",
    "a sum, in which 1 turns the zones around": "uma soma, em que 1 inverte as zonas",
    "Lines": "Linhas",
    "number of lines, from 2 to 8": "número de linhas, de 2 a 8",
    "Middle": "Meio",
    "place of the middle of the lines, from 0 to 1": "posição do meio das linhas, de 0 a 1",
    "{} length": "{} comprimento",
    "{~} of line {}": "{~} da linha {}",
    "{~} between lines {} and {}": "{~} entre as linhas {} e {}",
    "length of the coupling": "comprimento do acoplamento",
    "mutual zero sequence resistance": "resistência mútua de sequência zero",
    "mutual zero sequence reactance": "reatância mútua de sequência zero",
    "Line {}": "Linha {}",
    "line {} of the text": "linha {} do texto",
}

# -- why something cannot be changed
_REFUSED = {
    "The file has no line with the captions Current and Time":
        "O arquivo não tem uma linha com os títulos Current e Time",
    "The file has no curve with two points or more":
        "O arquivo não tem nenhuma curva com dois pontos ou mais",
    "The times of the curve {} do not fall as its currents rise":
        "Os tempos da curva {} não diminuem quando as correntes aumentam",
    "'{}' is not a number": "'{}' não é um número",
    "'{}' is not a number that Elplek can keep": "'{}' não é um número que o Elplek possa guardar",
    "The {~} is a whole number from {} to {}": "Aqui cabe um número inteiro de {1} a {2}: {0~}",
    "connection": "ligação",
    "kind of current": "tipo de corrente",
    "group": "grupo",
    "number of lines": "número de linhas",
    "The ratio follows from the currents and the connection":
        "A relação é calculada pelas correntes e pela ligação",
    "The current must be positive": "A corrente precisa ser positiva",
    "No current transformer has the label {}": "Nenhum transformador de corrente tem o rótulo {}",
    "More than one has the label {}": "Mais de um tem o rótulo {}",
    "It adds up to {} current transformers": "Ele soma até {} transformadores de corrente",
    "A current transformer of an old file has no identifier":
        "Um transformador de corrente de um arquivo antigo não tem identificador",
    "The identifier of a current transformer is too short for Elplek":
        "O identificador de um transformador de corrente é curto demais para o Elplek",
    "A curve has pairs of a current and a time, up to {}":
        "Uma curva tem pares de corrente e tempo, até {}",
    "The currents and times of a curve must be positive":
        "As correntes e os tempos de uma curva precisam ser positivos",
    "The currents of a curve must rise and its times fall":
        "Em uma curva as correntes precisam subir e os tempos descer",
    "A relay of an old file has no groups of settings":
        "Um relé de um arquivo antigo não tem grupos de ajustes",
    "The parameters are those of a {k}, and none is selected":
        "Nenhum componente deste tipo está selecionado: {k}",
    "The mutual impedances do not have the same number of lines":
        "As impedâncias mútuas não têm o mesmo número de linhas",
    "{} is used by the settings of a relay": "{} é usado pelos ajustes de um relé",
    "{} is added by {}": "{} é somado por {}",
    "A {k} cannot be turned": "Este tipo não pode ser girado: {k}",
    "A bus is not longer than {}": "Uma barra não passa de {}",
    "Wires and buses are horizontal or vertical": "Fios e barras são horizontais ou verticais",
    "The diagram has characters that Elplek's file cannot hold":
        "O diagrama tem caracteres que não cabem no arquivo do Elplek",
    "The diagram would not be the same when it is read again":
        "O diagrama não ficaria igual ao ser lido de novo",
    "Elplek's file format cannot hold this title":
        "Este título não cabe no formato de arquivo do Elplek",
    "The title is one line": "O título tem uma linha só",
    "Elplek's file format cannot hold this text":
        "Este texto não cabe no formato de arquivo do Elplek",
    "A {k} cannot be opened": "Este tipo não pode ser aberto: {k}",
    "No transformer, generator or feeder gives a voltage":
        "Nenhum transformador, gerador ou equivalente do sistema dá uma tensão",
    # a file that cannot be read
    "line {}: {~}": "linha {}: {~}",
    "'{}' is not a component of Elplek 0.995": "'{}' não é um componente do Elplek 0.995",
    "a {} is not a {}": "um componente {} não é um {}",
    "the reference voltage and power are needed":
        "faltam a tensão e a potência de referência",
    "at least {} numbers are needed": "são necessários pelo menos {} números",
    "{} parameters are needed, not {}": "são necessários {} parâmetros, e não {}",
    "the version is needed": "falta a versão",
    "the file ends after line {}, where more is needed":
        "o arquivo termina depois da linha {}, onde falta mais",
    "the old symbol {} is not ported": "o símbolo antigo {} não foi portado",
    "{}: relays of files before 0.9612": "{}: relés de arquivos anteriores à versão 0.9612",
}

# -- the warnings and the errors of the calculations; a label stays before the colon
_CALCULATIONS = {
    "{} : X, X', or X\" not correct, default values used !":
        "{}: X, X' ou X\" incorretos, foram usados valores padrão",
    "{}:  Xq' or Xq\" not correct": "{}: Xq' ou Xq\" incorretos",
    "{}:  d-axis time constants not correct": "{}: constantes de tempo do eixo d incorretas",
    "{}:  q-axis time constants not correct": "{}: constantes de tempo do eixo q incorretas",
    "{}:  Tq' or Tq\" not correct": "{}: Tq' ou Tq\" incorretos",
    "{} : cannot solve parameters of equiv.circuit. Default values used. Change eff, IsIn, or ...":
        "{}: os parâmetros do circuito equivalente não têm solução, foram usados valores padrão. "
        "Mude eff, IsIn ou outros",
    "{} : R0 or X0 > 0, while R1 or X1 = 0. Set R1 or X1 to > 0":
        "{}: R0 ou X0 > 0, mas R1 ou X1 = 0. Use R1 ou X1 > 0",
    "3w Transformer {}: X{} >= {}": "Transformador de três enrolamentos {}: X{} >= {}",
    "{}: Small magnetization current. Default used. See parameter Hint":
        "{}: corrente de magnetização pequena, foi usado o valor padrão",
    "{}: the factor KT of {} is {} % smaller than in IEC 60909, because Elplek calculates it "
    "with VA and V1":
        "{}: o fator KT de {} é {} % menor que o da IEC 60909, porque o Elplek o calcula com VA e V1",
    "{}: the factor KT of {} is {} % larger than in IEC 60909, because Elplek calculates it "
    "with VA and V1":
        "{}: o fator KT de {} é {} % maior que o da IEC 60909, porque o Elplek o calcula com VA e V1",
    "{} : directionality not in use": "{}: a direcionalidade não está em uso",
    "generator {} has no positive power P": "o gerador {} não tem potência P positiva",
    "feeder {}: the voltage Vpp must be above 0":
        "equivalente do sistema {}: a tensão Vpp precisa ser maior que 0",
    "generator {}: the voltage Vn must be above 0":
        "gerador {}: a tensão Vn precisa ser maior que 0",
    "generator {}: Rs or X must be above 0": "gerador {}: Rs ou X precisa ser maior que 0",
    "load {}: the voltage Vn must be above 0": "carga {}: a tensão Vn precisa ser maior que 0",
    "load {}: the power factor pf must be between -1 and 1":
        "carga {}: o fator de potência pf precisa estar entre -1 e 1",
    "load {}: scenario {} needs a voltage above 0 and a power factor between -1 and 1":
        "carga {}: o cenário {} precisa de uma tensão maior que 0 "
        "e de um fator de potência entre -1 e 1",
    "transformer {}: the voltage V1 must be above 0":
        "transformador {}: a tensão V1 precisa ser maior que 0",
    "transformer {}: the voltage V2 must be above 0":
        "transformador {}: a tensão V2 precisa ser maior que 0",
    "the resistance of a transformer is above its no-load impedance":
        "a resistência de um transformador é maior que a impedância em vazio dele",
    "feeder {} is on the bus of another feeder":
        "o equivalente do sistema {} está na barra de outro equivalente do sistema",
    "transformer {}: {} is not a phase shift of a wye-delta transformer":
        "transformador {}: {} não é uma defasagem de um transformador estrela-delta",
    "{}: the tap {} leaves no voltage": "{}: o tap {} não deixa tensão",
    "{}: the no-load current is zero": "{}: a corrente a vazio é zero",
    "{}: the resistance is too large for the no-load current":
        "{}: a resistência é grande demais para a corrente a vazio",
    "{}: the reactance is too large for the no-load current":
        "{}: a reatância é grande demais para a corrente a vazio",
    "{k} {}: {~}": "{k} {}: {~}",
    "unknown type {}": "tipo desconhecido {}",
    "there must be two to eight lines": "são necessárias de duas a oito linhas",
    "{k} {} has two terminals on one bus": "{k} {} tem dois terminais na mesma barra",
    "two terminating stars are on one bus": "duas estrelas terminais estão na mesma barra",
    "another component is at the neutral of a terminating star":
        "outro componente está no neutro de uma estrela terminal",
    "the load flow needs a feeder": "o fluxo de carga precisa de um equivalente do sistema",
    "the load flow needs a generator or a load":
        "o fluxo de carga precisa de um gerador ou de uma carga",
    "{k} {}: the export needs V1 and V2 above 0":
        "{k} {}: a exportação precisa de V1 e V2 acima de 0",
    "load {}: its multiplier is 0": "carga {}: o multiplicador é 0",
    "{k} {} is not ported": "{k} {} não foi portado",
    "{} has an earthed terminal": "{} tem um terminal aterrado",
    "{k} {} has an earthed terminal": "{k} {} tem um terminal aterrado",
    "Elplek load flow did not converge in {} iterations":
        "O fluxo de carga não convergiu em {} iterações",
    "Elplek load-flow equations are singular": "As equações do fluxo de carga são singulares",
    "The network has a floating part (singular matrix)":
        "A rede tem uma parte solta (matriz singular)",
    "Feeder impedance must be nonzero": "A impedância do equivalente do sistema não pode ser zero",
    "Load nominal voltage must be finite and positive":
        "A tensão nominal da carga precisa ser positiva",
    "Load power factor must be between -1 and 1":
        "O fator de potência da carga precisa estar entre -1 e 1",
    "Generator voltage magnitude must be finite and positive":
        "A tensão do gerador precisa ser positiva",
    "Generator impedance must be finite and nonzero":
        "A impedância do gerador não pode ser zero",
    "The generator voltage equations are singular":
        "As equações das tensões dos geradores são singulares",
    "Tap changer target voltage must be finite and positive":
        "A tensão desejada do comutador de tap precisa ser positiva",
    "The tap-derivative network is singular": "A rede das derivadas do tap é singular",
    "The tap derivative matrix is singular": "A matriz das derivadas do tap é singular",
    "generator {}: Elplek takes X\" <= 0 as 0, which the port's machine model does not":
        "gerador {}: o Elplek toma X\" <= 0 como 0, o que o modelo de máquina do pyplek não faz",
    "generator {}: Elplek replaces X <= X' by 1.5 X', which the port does not":
        "gerador {}: o Elplek troca X <= X' por 1.5 X', o que o pyplek não faz",
    "motor {}: Elplek replaces Xd <= X' by 1.5 X', which the port does not":
        "motor {}: o Elplek troca Xd <= X' por 1.5 X', o que o pyplek não faz",
    "motor {}: Elplek replaces Rs <= 0 by 1e-4 ohm, which the port does not":
        "motor {}: o Elplek troca Rs <= 0 por 1e-4 ohm, o que o pyplek não faz",
    "the fault needs a feeder or a generator":
        "o curto-circuito precisa de um equivalente do sistema ou de um gerador",
    "the diagram needs a feeder or a generator":
        "o diagrama precisa de um equivalente do sistema ou de um gerador",
    "nothing in use is connected to the fault": "nada em uso está ligado ao curto-circuito",
    "the fault is at a terminating star, which is a short circuit itself":
        "o curto-circuito está em uma estrela terminal, que já é um curto-circuito",
    "two feeders without impedance on one bus are not ported":
        "dois equivalentes do sistema sem impedância na mesma barra não foram portados",
    "transformer {} has both sides on one bus":
        "o transformador {} tem os dois lados na mesma barra",
    "a part of the diagram has no connection to a source or to earth":
        "uma parte do diagrama não está ligada a uma fonte nem à terra",
    "{} shows a current without that of the terminating star on its first side, as in Elplek":
        "{} mostra uma corrente sem a da estrela terminal do primeiro lado, como no Elplek",
    "{} shows the secondary current of the autotransformer on its first side reversed, as in "
    "Elplek":
        "{} mostra invertida a corrente secundária do autotransformador do primeiro lado, como no "
        "Elplek",
    "{}: at no load the wye tertiary has {} times V3, as in Elplek, and with a load the powers of "
    "the three sides do not add up":
        "{}: em vazio, o terciário em estrela tem {} vezes V3, como no Elplek, e, com carga, as "
        "potências dos três lados não fecham",
    "{} has two ends on the bus of {}": "{} tem duas pontas na barra de {}",
    "{} is bridged by another connection": "{} está em ponte com outra ligação",
    "the diagram has {} faults in use, not one":
        "o diagrama tem {} curtos-circuitos em uso, e não um",
    "the diagram has {} short circuits in use, not one":
        "o diagrama tem {} curtos-circuitos em uso, e não um",
    "{} components are labelled '{}'": "componentes com o rótulo '{1}': {0}",
    "Unknown fault bus id: {}": "Barra do curto-circuito desconhecida: {}",
    "At least one feeder, generator or motor is required":
        "É necessário pelo menos um equivalente do sistema, gerador ou motor",
    "the fault is at a feeder without impedance: its current has no limit":
        "o curto-circuito está em um equivalente do sistema sem impedância: a corrente não tem "
        "limite",
    "the impedance at the fault has no reactance: kappa needs R/X":
        "a impedância no local do curto-circuito não tem reatância: kappa precisa de R/X",
    "The two buses must be different": "As duas barras precisam ser diferentes",
    "The three buses must be different": "As três barras precisam ser diferentes",
    "The secondary voltage must be below the primary voltage":
        "A tensão secundária precisa ser menor que a primária",
    "A line must connect two different buses": "Uma linha precisa ligar duas barras diferentes",
    "A sequence impedance must connect two different buses":
        "Uma impedância de sequência precisa ligar duas barras diferentes",
    "Line impedances must be finite, non-negative and not zero":
        "As impedâncias da linha não podem ser negativas nem zero",
    "The coupled lines have a singular impedance matrix":
        "As linhas acopladas têm uma matriz de impedâncias singular",
    "Singular {}-sequence network": "Rede de sequência singular ({})",
    "Singular {}-sequence fault network": "Rede do curto-circuito singular na sequência {}",
    "Singular positive-sequence prefault network":
        "A rede de sequência positiva antes do curto-circuito é singular",
    "the no-load current is zero": "a corrente a vazio é zero",
    "the reactance of a transformer is above twice its no-load reactance":
        "a reatância de um transformador é maior que o dobro da sua reatância a vazio",
    "Elplek does not accept the efficiency {}": "o Elplek não aceita o rendimento {}",
    "Elplek does not accept the power factor {}": "o Elplek não aceita o fator de potência {}",
    "Elplek does not accept a starting current of 1.2 In or less":
        "o Elplek não aceita uma corrente de partida de 1.2 In ou menos",
    "nothing gives node {} a system voltage": "nada dá uma tensão de sistema ao nó {}",
    "{} is connected to more than one bus": "{} está ligado a mais de uma barra",
    "the fault is not at a bus": "o curto-circuito não está em uma barra",
    "{k} {} with an end at earth is not ported": "{k} {} com uma ponta na terra não foi portado",
    "transformers {} and {} give the same bus the system voltages {} V and {} V":
        "os transformadores {} e {} dão à mesma barra as tensões de sistema {} V e {} V",
    "nothing gives the faulted bus a system voltage; like Elplek, the calculation uses 0 V, which "
    "gives no current":
        "nada dá uma tensão de sistema à barra do curto-circuito; como o Elplek, o cálculo usa "
        "0 V, o que "
        "não dá corrente",
    "{} ({} V) and {} ({} V) are on one voltage level; like Elplek, the calculation uses {} V for "
    "all of it":
        "{} ({} V) e {} ({} V) estão no mesmo nível de tensão; como o Elplek, o cálculo usa {} V "
        "para todo ele",
    "{}: this generator comes last in the file and is not at the power station with the fault; "
    "because of that, like Elplek, the calculation does not take the fault as one on the branch "
    "to an auxiliary transformer":
        "{}: este gerador é o último do arquivo e não está na usina do curto-circuito; por isso, "
        "como o Elplek, o cálculo não considera que o curto-circuito está no ramal de um "
        "transformador auxiliar",
    "{}: how these generators on one bus share the reactive power depends on their order in the "
    "file, as in Elplek; their sum hardly does":
        "{}: a divisão da potência reativa entre estes geradores na mesma barra depende da ordem "
        "deles no arquivo, como no Elplek; a soma quase não muda",
    "Elplek's equations leave {} without the desired power: this load flow was solved with "
    "complete ones, and Elplek shows other values":
        "As equações do Elplek deixam {} sem a potência pedida: este fluxo de carga foi resolvido "
        "com as equações completas, e o Elplek mostra outros valores",
    "Elplek's equations do not converge here: this load flow was solved with complete ones, and "
    "Elplek shows no solution":
        "As equações do Elplek não convergem aqui: este fluxo de carga foi resolvido com as "
        "equações completas, e o Elplek não mostra solução",
    "the load flow leaves {} without the desired power, like Elplek, and complete equations have "
    "no solution":
        "o fluxo de carga deixa {} sem a potência pedida, como o Elplek, e as equações completas "
        "não têm solução",
    "a fault alone at {} has another current, by up to {} %: like Elplek, the calculation takes "
    "the factors of a power station once for all buses":
        "um curto-circuito calculado sozinho em {} tem outra corrente, com diferença de até {} %: "
        "como o Elplek, o cálculo escolhe os fatores de correção da usina uma só vez para todas "
        "as barras",
    "{}: a load with a negative VA is a constant impedance here, not a constant power, and "
    "Elplek warns against its use in this calculation":
        "{}: uma carga com VA negativo é aqui uma impedância constante, não uma potência "
        "constante, e o Elplek adverte contra o seu uso neste cálculo",
    "Elplek leaves out the terminating star in IEC 60909 faults":
        "O Elplek deixa de fora a estrela terminal nos curtos-circuitos pela IEC 60909",
    "Elplek's currents of the unsymmetrical loads are wrong, because a transformer between them "
    "turns the phases":
        "As correntes das cargas desequilibradas no Elplek estão erradas, porque um transformador "
        "entre elas gira as fases",
    "{} has more than one inverse time relay": "{} tem mais de um relé de tempo inverso",
    "{} has an unknown group of curves": "{} tem um grupo de curvas desconhecido",
    "{} has a curve with a point that is not positive":
        "{} tem uma curva com um ponto que não é positivo",
    "{}: a delta behind a sum current transformer":
        "{}: um delta depois de um transformador de corrente toroidal",
    "{} is directional and not at a bus of the network: it measures zero voltage, as in Elplek":
        "{} é direcional e não está em uma barra da rede: ele mede tensão zero, como no Elplek",
    "{}: Elplek stops at {~}": "{}: o Elplek para em {~}",
    "a remainder of a division by zero": "um resto de uma divisão por zero",
    "{} is not at a bus of the network": "{} não está em uma barra da rede",
    "{} adds too many current transformers": "{} soma transformadores de corrente demais",
    "{}: {} is not a number": "{}: {} não é um número",
    "Motor voltage and power magnitudes must be positive":
        "A tensão e a potência do motor precisam ser positivas",
    "nominal_slip must be between 0.00099 and 0.125":
        "o escorregamento nominal precisa estar entre 0.00099 e 0.125",
    "nominal_power_factor must be in [0.4, 0.995)":
        "o fator de potência nominal precisa ser de 0.4 até menos de 0.995",
    "efficiency must be in [0.699, 1 - nominal_slip)":
        "o rendimento precisa ser de 0.699 até menos de 1 menos o escorregamento nominal",
    "locked_rotor_current_ratio must exceed 1.2":
        "a relação da corrente de rotor bloqueado precisa ser maior que 1.2",
    "Motor nameplate values give an invalid equivalent":
        "Os dados de placa do motor dão um circuito equivalente inválido",
    "Could not bracket the locked-rotor reactance":
        "Não foi possível calcular a reatância de rotor bloqueado",
    "Invalid magnetizing reactance in motor equivalent":
        "Reatância de magnetização inválida no equivalente do motor",
    "No physical load resistance for the requested motor power":
        "Não há resistência de carga possível para a potência pedida do motor",
    "No physical generator slip for the requested output power":
        "Não há escorregamento possível para a potência pedida do gerador",
    "Negative resistance in the machine dV/dI, taken as zero":
        "Resistência negativa no dV/dI da máquina, tomada como zero",
    "Capacitive machine dV/dI": "O dV/dI da máquina é capacitivo",
    "{}-axis reactances and time constants must be positive":
        "As reatâncias e as constantes de tempo do eixo {} precisam ser positivas",
    "{}-axis reactances must satisfy X > X' > X''":
        "As reatâncias do eixo {} precisam obedecer a X > X' > X''",
    "{}-axis time constants must satisfy T' > T''":
        "As constantes de tempo do eixo {} precisam obedecer a T' > T''",
    "Rotor/network coupling did not converge in {} iterations":
        "O acoplamento entre o rotor e a rede não convergiu em {} iterações",
    "Coefficient matrix is singular; the network may be disconnected or its equations may be "
    "redundant":
        "A matriz é singular; a rede pode estar desligada ou ter equações repetidas",
}

TEXTS = {
    **_MENUS, **_CALCULATORS, **_PANELS,
    **_SYMBOLS, **_KEYS, **_TOLD, **_REPORTS, **_STUDIES, **_GRAPHS, **_PARAMETERS,
    **_SETTINGS, **_REFUSED, **_CALCULATIONS,
    # drawings, notes and labels
    "Drawings": "Formas",
    "Dra&wings": "Formas li&vres",
    "Add a drawing": "Adicionar uma forma",
    "Rectangle": "Retângulo",
    "Ellipse": "Elipse",
    "Triangle": "Triângulo",
    "Arrow": "Seta",
    "Fill": "Preenchimento",
    "No fill": "Sem preenchimento",
    "Other color...": "Outra cor...",
    "Other color": "Outra cor",
    "Gray": "Cinza",
    "Yellow": "Amarelo",
    "Lime": "Verde-limão",
    "Cyan": "Ciano",
    "Magenta": "Magenta",
    "Width {}": "Espessura {}",
    "B": "N",
    "I": "I",
    "Bold": "Negrito",
    "Italic": "Itálico",
    "Direction": "Direção",
    "Up": "Para cima",
    "Right": "Para a direita",
    "Down": "Para baixo",
    "Left": "Para a esquerda",
    "Select a drawing to change it, or choose one to add":
        "Selecione uma forma para alterá-la ou escolha uma para adicionar",
    "These are of what is selected": "Abaixo está a aparência do que está selecionado",
    "These are of the next drawing": "Abaixo está a aparência da próxima forma",
    "Labels in the diagram": "Rótulos no diagrama",
    "Only of the components in the report": "Só dos componentes incluídos no relatório",
    "Hide all": "Ocultar tudo",
    "Show the labels of": "Mostrar os rótulos de",
    "Notes about the diagram": "Notas sobre o diagrama",
    "Write anything here. It is saved in the file of the diagram":
        "Escreva aqui o que quiser. O texto é salvo no arquivo do diagrama",
    "Elplek's file format cannot hold these characters: {}":
        "O formato de arquivo do Elplek não aceita estes caracteres: {}",
    "Notes about {}": "Notas sobre {}",
    "They are shown when the mouse rests on the relay":
        "Elas aparecem quando o mouse para em cima do relé",
    "Click where the text goes; Esc cancels": "Clique onde o texto deve ficar; Esc cancela",
    "Drag from one corner to the other; Shift adds several, Esc cancels":
        "Arraste de um canto ao outro; com Shift adiciona várias, Esc cancela",
    "Bring to &front": "Trazer para a &frente",
    "Send to &back": "Enviar para &trás",
    "&Open drawings...": "&Abrir formas...",
    "&Save drawings...": "&Salvar formas...",
    "Show la&bels": "&Mostrar rótulos",
    "Labels by &kind...": "Rót&ulos por tipo...",
    "Show dra&wings": "Mostrar f&ormas",
    "Some labels are hidden": "Há rótulos ocultos",
    "Choose the labels that are shown": "Escolher os rótulos que aparecem",
    "adding a drawing": "adição de uma forma",
    "changing a drawing": "alteração de uma forma",
    "adding drawings": "adição de formas",
    "bringing to the front": "envio para a frente",
    "sending to the back": "envio para trás",
    "Open drawings": "Abrir formas",
    "The drawings were not opened": "As formas não foram abertas",
    "There are no drawings in this file": "Não há formas neste arquivo",
    "Save the drawings": "Salvar as formas",
    "The drawings were not saved": "As formas não foram salvas",
    "notes": "notas",
    "notes about {}": "notas sobre {}",
    "Edit the &text": "Editar o &texto",
    "Notes •": "Notas •",
    "Notes...": "Notas...",
    "Write notes about the relay": "Escrever notas sobre o relé",
    "Elplek drawings (*.grf)": "Formas do Elplek (*.grf)",
    "A {k} has no notes": "{k} não tem notas",
}  # fmt: skip
