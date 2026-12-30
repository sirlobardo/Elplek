"""What the parameters of the components are, with their units.

The meanings are those of the comments in Elplek's ``imagodef.pas``, and the units those with
which the port calculates. Those without a meaning here are the spare ones, the names and colors
of the withstand curves and a few others that the port does not use.
"""

from __future__ import annotations

Meanings = dict[str, tuple[str, str]]


def _limits() -> Meanings:
    return {f"A{n}": (f"ampacity limit {n}", "A") for n in (1, 2, 3, 4)}


def _withstand() -> Meanings:
    """The three curves of a transformer beside those of the relays."""
    meanings: Meanings = {}
    for n in (1, 2, 3):
        curve = f"withstand curve {n}"
        meanings |= {
            f"in_use_{n}": (f"{curve}: 1 if it is on the graph when the file is opened", ""),
            f"oil_air_{n}": (f"{curve}: 0 for a transformer in oil, 1 for a dry one", ""),
            f"std_user_{n}": (f"{curve}: 0 for the standard one, 1 for own points", ""),
            f"curr_factor_{n}": (f"{curve}: factor of its currents", ""),
            f"time_factor_{n}": (f"{curve}: factor of its times", ""),
        }
    return meanings


_EARTHING: Meanings = {
    "Rg": ("earthing resistance", "Ω"),
    "Xg": ("earthing reactance", "Ω"),
}
_SERIES: Meanings = {"R": ("resistance", "Ω"), "X": ("reactance", "Ω")}
_SHIFT = ("phase shift: 0 for a lag of 30 degrees, n for a lead of n times 30", "")


def _transformer(neutrals: Meanings, *, zero: bool = True, shift: bool = False) -> Meanings:
    meanings: Meanings = {
        "V1": ("primary voltage", "V"),
        "V2": ("secondary voltage", "V"),
        "X": ("leakage reactance, on the primary side", "Ω"),
        "R": ("resistance, on the primary side", "Ω"),
        "Io1": ("primary current at no load", "A"),
    }
    if zero:
        meanings["X0"] = ("zero sequence reactance", "Ω")
        meanings["R0"] = ("zero sequence resistance", "Ω")
    meanings |= neutrals
    meanings["tap"] = ("tap changer: % of V2 or, from 80 % of V1 on, the primary voltage", "")
    if shift:
        meanings["+30?"] = _SHIFT
    return meanings | {
        "VAn": ("nominal apparent power", "VA"),
        "Vs1": ("primary system voltage", "V"),
        "Vs2": ("secondary system voltage", "V"),
        "tmin": ("least ratio of the tap changer, such as 0.85", ""),
        "tmax": ("greatest ratio of the tap changer, such as 1.15", ""),
        "parall": ("number of transformers in parallel", ""),
        "VAnf": ("nominal power with fans", "VA"),
        **_limits(),
        **_withstand(),
    }


def _machine(reactance: str) -> Meanings:
    return {
        "Vn": ("nominal voltage, phase to phase", "V"),
        "Rs": ("stator resistance of a phase", "Ω"),
        reactance: ("synchronous reactance", "Ω"),
        "fi": ("phase angle", "°"),
        "X'": ("transient reactance", "Ω"),
        'X"': ("subtransient reactance", "Ω"),
        "T'": ("transient short-circuit time constant", "s"),
        'T"': ("subtransient short-circuit time constant", "s"),
        "Xq'": ("transient q-axis reactance", "Ω"),
        'Xq"': ("subtransient q-axis reactance", "Ω"),
        "Tq'": ("transient q-axis time constant", "s"),
        'Tq"': ("subtransient q-axis time constant", "s"),
        "VAn": ("nominal apparent power", "VA"),
    }


_INVERSE: Meanings = {"Is": ("starting current", "A"), "k": ("time multiplier", "")}

# The kinds whose parameters can be changed, some of which have none.
MEANINGS: dict[str, Meanings] = {
    "Capacitor": {
        "C": ("capacitance", "F"),
        "Np": ("number in parallel", ""),
        "Ns": ("number in series", ""),
        "V": ("reference voltage", "V"),
        "Q": ("reference power", "VA"),
        **_limits(),
    },
    "bus": {
        "Vn": ("nominal voltage", "V"),
        "puVmin": ("least voltage per unit", ""),
        "puVmax": ("greatest voltage per unit", ""),
    },
    "Voltmeter": {
        "Vn": ("nominal voltage", "V"),
        "puVmax": ("greatest voltage per unit", ""),
        "puVmin": ("least voltage per unit", ""),
    },
    "Transformator": _transformer(
        {
            "Rg1": ("earthing resistance of the primary neutral", "Ω"),
            "Xg1": ("earthing reactance of the primary neutral", "Ω"),
            "Rg2": ("earthing resistance of the secondary neutral", "Ω"),
            "Xg2": ("earthing reactance of the secondary neutral", "Ω"),
        }
    ),
    "Transformator Y D": _transformer(
        {
            "Rg1": ("earthing resistance of the neutral", "Ω"),
            "Xg1": ("earthing reactance of the neutral", "Ω"),
        },
        shift=True,
    ),
    "Transformator D Y": _transformer(
        {
            "Rg2": ("earthing resistance of the neutral", "Ω"),
            "Xg2": ("earthing reactance of the neutral", "Ω"),
        },
        shift=True,
    ),
    "Transformator D D": _transformer({}, zero=False),
    "Three-winding transformer": {
        "V1": ("primary voltage", "V"),
        "V2": ("secondary voltage", "V"),
        "V3": ("tertiary voltage", "V"),
        "X1": ("reactance between windings 1 and 2, on side 1", "Ω"),
        "X3": ("reactance between windings 1 and 3, on side 1", "Ω"),
        "X2": ("reactance between windings 2 and 3, on side 2", "Ω"),
        "R1": ("primary resistance", "Ω"),
        "R2": ("secondary resistance", "Ω"),
        "R3": ("tertiary resistance", "Ω"),
        "VA": ("nominal power of the primary", "VA"),
        "type": ("connection: 1 is Y-Y-Y, 2 is Y-Y-D", ""),
        "phase": ("phase shift of the delta: 0 is -30 degrees, 1 is +30", ""),
        "Vs1": ("primary system voltage", "V"),
        "Vs2": ("secondary system voltage", "V"),
        "Vs3": ("tertiary system voltage", "V"),
        "R1g": ("earthing resistance of the primary neutral", "Ω"),
        "X1g": ("earthing reactance of the primary neutral", "Ω"),
        "R2g": ("earthing resistance of the secondary neutral", "Ω"),
        "X2g": ("earthing reactance of the secondary neutral", "Ω"),
        "R3g": ("earthing resistance of the tertiary neutral", "Ω"),
        "X3g": ("earthing reactance of the tertiary neutral", "Ω"),
        "Z0_12": ("Z0/Z1 between windings 1 and 2", ""),
        "Z0_13": ("Z0/Z1 between windings 1 and 3", ""),
        "Z0_23": ("Z0/Z1 between windings 2 and 3", ""),
        "VAs": ("nominal power of the secondary", "VA"),
        "VAt": ("nominal power of the tertiary", "VA"),
        "VAfp": ("nominal power of the primary with fans", "VA"),
        "VAfs": ("nominal power of the secondary with fans", "VA"),
        "VAft": ("nominal power of the tertiary with fans", "VA"),
        "VApUD": ("own base power for percentages of Z12 and Z13", "VA"),
        "VAsUD": ("own base power for percentages of Z23", "VA"),
        **_limits(),
    },
    "Autotrafo": {
        "V1": ("primary voltage", "V"),
        "V2": ("secondary voltage", "V"),
        "V3": ("tertiary voltage", "V"),
        "D": ("connection of the tertiary: 0 is Y, any other D", ""),
        "X1": ("reactance 1", "Ω"),
        "R1": ("resistance 1", "Ω"),
        "X2": ("reactance 2", "Ω"),
        "R2": ("resistance 2", "Ω"),
        "X3": ("reactance 3", "Ω"),
        "R3": ("resistance 3", "Ω"),
        **_EARTHING,
    },
    "Ideal 1:1 YD transformer": {
        "+30?": _SHIFT,
        "grnd": ("whether the star is earthed: 0 is no, any other yes", ""),
    },
    "Generator": {
        **_machine("X"),
        "X0": ("zero sequence reactance", "Ω"),
        "X2": ("negative sequence reactance", "Ω"),
        "P": ("desired power", "W"),
        "pf": ("power factor", ""),
        "Vs": ("system voltage", "V"),
        "paral": ("number of generators in parallel", ""),
        **_limits(),
    },
    "Synch.Motor": {
        **_machine("Xd"),
        "ef": ("efficiency, from 0 to 1", ""),
        "Load": ("load", "W"),
    },
    "Asynchronous Motor or Generator": {
        "Vn": ("nominal voltage, phase to phase", "V"),
        "Pn": ("nominal power", "W"),
        "sn": ("slip at nominal power, from 0 to 1", ""),
        "pf": ("power factor at nominal power", ""),
        "eff": ("efficiency at nominal power, from 0 to 1", ""),
        "IsIn": ("locked rotor current to nominal current", ""),
        "P": ("actual power, negative for a generator", "W"),
        "m": ("number of pole pairs", ""),
        "Tstrt": ("starting time", "s"),
        "Cdisp": ("1 if the starting curve is on the graph when the file is opened", ""),
    },
    "Load": {
        "VA": ("apparent power at nominal voltage", "VA"),
        "Vn": ("nominal voltage, phase to phase", "V"),
        "pf": ("power factor", ""),
        "m": ("multiplier", ""),
    },
    "Load (current drain)": {
        "VA": ("apparent power", "VA"),
        "cosfii": ("power factor", ""),
        "Ix": ("real part of the current", "A"),
        "Iy": ("imaginary part of the current", "A"),
    },
    "Unsymmetrical load": {
        **{f"R{p}": (f"resistance of phase {p}", "Ω") for p in "abc"},
        **{f"X{p}": (f"reactance of phase {p}", "Ω") for p in "abc"},
        **_EARTHING,
        "Vn": ("nominal voltage", "V"),
        "m": ("number of loads in parallel", ""),
    },
    "Feeder": {
        "Vpp": ("voltage, phase to phase", "V"),
        "R1": ("resistance", "Ω"),
        "X1": ("reactance", "Ω"),
        "fi": ("phase angle", "°"),
        **_EARTHING,
        "R0": ("zero sequence resistance", "Ω"),
        "X0": ("zero sequence reactance", "Ω"),
        "R2": ("negative sequence resistance", "Ω"),
        "X2": ("negative sequence reactance", "Ω"),
    },
    "Transmission line/km": {
        "R": ("resistance", "Ω/km"),
        "S": ("susceptance", "S/km"),
        "X": ("reactance", "Ω/km"),
        "len": ("length", "km"),
        "R0": ("zero sequence resistance", "Ω/km"),
        "X0": ("zero sequence reactance", "Ω/km"),
        "s1": ("length of the first section, from 0 to 1", ""),
        "parall": ("number of lines in parallel", ""),
        **_limits(),
        "curr": ("withstand curve: a current", "A"),
        "time": ("withstand curve: how long the line withstands that current", "s"),
        "min_time": ("withstand curve: least time", "s"),
        "max_time": ("withstand curve: greatest time", "s"),
        "in_use": ("withstand curve: 1 if it is on the graph when the file is opened", ""),
    },
    "Impedance": _SERIES,
    "Isolating impedance": _SERIES,
    "Grounding Impedance": _SERIES,
    "Sequence Impedance": {
        "R1": ("positive sequence resistance", "Ω"),
        "X1": ("positive sequence reactance", "Ω"),
        "R2": ("negative sequence resistance", "Ω"),
        "X2": ("negative sequence reactance", "Ω"),
        "R0": ("zero sequence resistance", "Ω"),
        "X0": ("zero sequence reactance", "Ω"),
    },
    "relay": {"I0": ("activation current", "A"), "t": ("activation time", "s")},
    **{
        f"relay ({name} inverse)": _INVERSE
        for name in ("normal", "very", "extremely", "long time")
    },
}
