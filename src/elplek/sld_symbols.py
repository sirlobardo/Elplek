"""Elplek 0.995's component definitions, needed to read ``.sld`` files.

Generated from the hint texts, sizes and tags of the images in Elplek's main
form (``Imagopas.dfm``) and the parameters that ``MoreTrafoParam``,
``MoreGenerParam`` and ``MoreCapParam`` (``Skemproc.pas``) append. Parameter
names follow the form; for transmission lines and three-winding transformers,
whose hint only gives a count, they follow the index constants in
``imagodef.pas``. Relays and current transformers have numbered parameters.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SldSymbol:
    """One drawing of a component: its type, size and connection points."""

    kind: str
    width: int
    height: int
    stretch_horizontal: bool
    stretch_vertical: bool
    has_label: bool
    snap: tuple[int, int]
    points: tuple[tuple[int, int], ...]


# Parameter names and default values of each component type. Text parameters
# have a string default. Elplek gives ``Vn`` and ``m`` only to the downward drawing
# of the unsymmetrical load.
SLD_PARAMETERS: dict[str, tuple[tuple[str, ...], tuple[float | str, ...]]] = {
    "Capacitor": (
        (
            "C", "Np", "Ns", "V", "Q", "A1", "A2", "A3", "A4",
        ),
        (
            0.001, 1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0,
        ),
    ),
    "Ground": ((), ()),
    "wire": ((), ()),
    "bus": (
        (
            "Vn", "puVmin", "puVmax",
        ),
        (
            1000.0, 0.95, 1.05,
        ),
    ),
    "Transformator": (
        (
            "V1", "V2", "X", "R", "Io1", "X0", "R0", "Rg1", "Xg1", "Rg2", "Xg2", "tap", "fx",
            "VAn", "Vs1", "Vs2", "tmin", "tmax", "parall", "A1", "A2", "A3", "A4", "in_use_1",
            "oil_air_1", "std_user_1", "curr_factor_1", "time_factor_1", "name_1", "color_1",
            "thickness_1", "spare_1", "nameV_1", "nameT_1", "in_use_2", "oil_air_2",
            "std_user_2", "curr_factor_2", "time_factor_2", "name_2", "color_2", "thickness_2",
            "spare_2", "nameV_2", "nameT_2", "in_use_3", "oil_air_3", "std_user_3",
            "curr_factor_3", "time_factor_3", "name_3", "color_3", "thickness_3", "spare_3",
            "nameV_3", "nameT_3", "VAnf", "bPflag",
        ),
        (
            10.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.0, 1000000.0, 0.0, 1000000.0, 0.0, 0.0, 1.0,
            0.0, 0.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, "", 1.0, 1.0,
            1.0, -1.0, -1.0, 0.0, 0.0, 0.0, 1.0, 1.0, "", 1.0, 1.0, 1.0, -1.0, -1.0, 0.0, 0.0,
            0.0, 1.0, 1.0, "", 1.0, 1.0, 1.0, -1.0, -1.0, 1.0, 0.0,
        ),
    ),
    "Generator": (
        (
            "Vn", "Rs", "X", "fi", "X'", "X\"", "T'", "T\"", "X0", "X2", "Xq'", "Xq\"", "Tq'",
            "Tq\"", "P", "VAn", "pf", "Vs", "paral", "A1", "A2", "A3", "A4", "spare_0",
            "spare_1", "spare_2", "spare_3", "spare_4", "spare_5", "spare_6", "spare_7",
            "spare_8", "spare_9", "spare_a", "spare_b", "spare_c", "spare_d", "spare_e",
            "spare_f",
        ),
        (
            1.0, 0.01, 1.0, 0.0, 0.2, 0.1, 0.25, 0.1, 0.05, 0.1, 0.2, 0.1, 0.2, 0.1, 0.0, 1.0,
            0.8, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
            0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
        ),
    ),
    "Synch.Motor": (
        (
            "Vn", "Rs", "Xd", "fi", "X'", "X\"", "T'", "T\"", "ef", "Load", "Xq'", "Xq\"",
            "Tq'", "Tq\"", "VAn",
        ),
        (
            1.0, 0.01, 1.0, 0.0, 0.5, 0.1, 0.25, 0.1, 1.0, 1.0, 0.2, 0.1, 0.2, 0.1, 1.0,
        ),
    ),
    "Load": (
        (
            "VA", "Vn", "pf", "m",
        ),
        (
            1.0, 1.0, 1.0, 1.0,
        ),
    ),
    "Breaker": ((), ()),
    "Feeder": (
        (
            "Vpp", "R1", "X1", "fi", "Rg", "Xg", "R0", "X0", "R2", "X2",
        ),
        (
            1.0, 0.1, 0.1, 0.0, 0.0, 0.0, 0.1, 0.1, 0.1, 0.1,
        ),
    ),
    "Impedance": (
        (
            "R", "X",
        ),
        (
            1.0, 1.0,
        ),
    ),
    "Transmission line/km": (
        (
            "R", "S", "X", "len", "R0", "X0", "s1", "A1", "A2", "A3", "A4", "curr", "time",
            "min_time", "max_time", "name", "color", "thickness", "volt", "in_use", "p21",
            "nameI", "nameT", "parall",
        ),
        (
            0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
            0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
        ),
    ),
    "Short Circuit": ((), ()),
    "Current Transformer": (
        tuple(f"p{i}" for i in range(1, 34)),
        (0.0,) * 33,
    ),
    "relay": (
        (
            "I0", "t",
        ),
        (
            0.0, 0.1,
        ),
    ),
    "relay (normal inverse)": (
        (
            "Is", "k",
        ),
        (
            0.0, 0.1,
        ),
    ),
    "relay (very inverse)": (
        (
            "Is", "k",
        ),
        (
            0.0, 0.1,
        ),
    ),
    "relay (extremely inverse)": (
        (
            "Is", "k",
        ),
        (
            0.0, 0.1,
        ),
    ),
    "relay (long time inverse)": (
        (
            "Is", "k",
        ),
        (
            0.0, 0.1,
        ),
    ),
    "Transformator Y D": (
        (
            "V1", "V2", "X", "R", "Io1", "X0", "R0", "Rg1", "Xg1", "tap", "+30?", "VAn", "Vs1",
            "Vs2", "tmin", "tmax", "parall", "d1", "d2", "A1", "A2", "A3", "A4", "in_use_1",
            "oil_air_1", "std_user_1", "curr_factor_1", "time_factor_1", "name_1", "color_1",
            "thickness_1", "spare_1", "nameV_1", "nameT_1", "in_use_2", "oil_air_2",
            "std_user_2", "curr_factor_2", "time_factor_2", "name_2", "color_2", "thickness_2",
            "spare_2", "nameV_2", "nameT_2", "in_use_3", "oil_air_3", "std_user_3",
            "curr_factor_3", "time_factor_3", "name_3", "color_3", "thickness_3", "spare_3",
            "nameV_3", "nameT_3", "VAnf", "bPflag",
        ),
        (
            10.0, 1.0, 1.0, 0.1, 1.0, 1.0, 1.0, 1000000.0, 1000000.0, 0.0, 0.0, 1.0, 0.0, 0.0,
            1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, "", 1.0, 1.0,
            1.0, -1.0, -1.0, 0.0, 0.0, 0.0, 1.0, 1.0, "", 1.0, 1.0, 1.0, -1.0, -1.0, 0.0, 0.0,
            0.0, 1.0, 1.0, "", 1.0, 1.0, 1.0, -1.0, -1.0, 1.0, 0.0,
        ),
    ),
    "Transformator D Y": (
        (
            "V1", "V2", "X", "R", "Io1", "X0", "R0", "Rg2", "Xg2", "tap", "+30?", "VAn", "Vs1",
            "Vs2", "tmin", "tmax", "parall", "d1", "d2", "A1", "A2", "A3", "A4", "in_use_1",
            "oil_air_1", "std_user_1", "curr_factor_1", "time_factor_1", "name_1", "color_1",
            "thickness_1", "spare_1", "nameV_1", "nameT_1", "in_use_2", "oil_air_2",
            "std_user_2", "curr_factor_2", "time_factor_2", "name_2", "color_2", "thickness_2",
            "spare_2", "nameV_2", "nameT_2", "in_use_3", "oil_air_3", "std_user_3",
            "curr_factor_3", "time_factor_3", "name_3", "color_3", "thickness_3", "spare_3",
            "nameV_3", "nameT_3", "VAnf", "bPflag",
        ),
        (
            10.0, 1.0, 1.0, 0.1, 1.0, 1.0, 1.0, 1000000.0, 1000000.0, 0.0, 0.0, 1.0, 0.0, 0.0,
            1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, "", 1.0, 1.0,
            1.0, -1.0, -1.0, 0.0, 0.0, 0.0, 1.0, 1.0, "", 1.0, 1.0, 1.0, -1.0, -1.0, 0.0, 0.0,
            0.0, 1.0, 1.0, "", 1.0, 1.0, 1.0, -1.0, -1.0, 1.0, 0.0,
        ),
    ),
    "Transformator D D": (
        (
            "V1", "V2", "X", "R", "Io1", "gx", "tap", "fx", "VAn", "Vs1", "Vs2", "tmin",
            "tmax", "parall", "d1", "d2", "d3", "d4", "d5", "A1", "A2", "A3", "A4", "in_use_1",
            "oil_air_1", "std_user_1", "curr_factor_1", "time_factor_1", "name_1", "color_1",
            "thickness_1", "spare_1", "nameV_1", "nameT_1", "in_use_2", "oil_air_2",
            "std_user_2", "curr_factor_2", "time_factor_2", "name_2", "color_2", "thickness_2",
            "spare_2", "nameV_2", "nameT_2", "in_use_3", "oil_air_3", "std_user_3",
            "curr_factor_3", "time_factor_3", "name_3", "color_3", "thickness_3", "spare_3",
            "nameV_3", "nameT_3", "VAnf", "bPflag",
        ),
        (
            10.0, 1.0, 1.0, 0.1, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 1.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, "", 1.0, 1.0, 1.0,
            -1.0, -1.0, 0.0, 0.0, 0.0, 1.0, 1.0, "", 1.0, 1.0, 1.0, -1.0, -1.0, 0.0, 0.0, 0.0,
            1.0, 1.0, "", 1.0, 1.0, 1.0, -1.0, -1.0, 1.0, 0.0,
        ),
    ),
    "Sum Current Transformer": (
        tuple(f"p{i}" for i in range(1, 34)),
        (0.0,) * 33,
    ),
    "Grounding Impedance": (
        (
            "R", "X",
        ),
        (
            0.0, 1.0,
        ),
    ),
    "Load (current drain)": (
        (
            "Ix", "Iy", "VA", "cosfii",
        ),
        (
            1.0, 0.0, 1.0, 1.0,
        ),
    ),
    "Asynchronous Motor or Generator": (
        (
            "Vn", "Pn", "sn", "pf", "eff", "IsIn", "P", "m", "Tstrt", "Cdisp",
        ),
        (
            1.0, 1.0, 0.05, 0.95, 0.9, 5.0, 1.0, 1.0, 1.0, 0.0,
        ),
    ),
    "Terminating Star": ((), ()),
    "Mho distance relay": (
        tuple(f"p{i}" for i in range(1, 66)),
        (0.0,) * 65,
    ),
    "Isolating impedance": (
        (
            "R", "X",
        ),
        (
            1.0, 1.0,
        ),
    ),
    "Three-winding transformer": (
        (
            "V1", "V2", "V3", "X1", "X3", "X2", "R1", "R2", "R3", "VA", "type", "phase", "Vs1",
            "Vs2", "Vs3", "R1g", "X1g", "R2g", "X2g", "R3g", "X3g", "Z0_12", "Z0_13", "Z0_23",
            "VAs", "VAt", "VAfp", "VAfs", "VAft", "bpf", "VApUD", "VAsUD", "VAtUD", "A1", "A2",
            "A3", "A4", "p38",
        ),
        (
            0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
            0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
            0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
        ),
    ),
    "PGQ Overcurrent relay": (
        tuple(f"p{i}" for i in range(1, 90)),
        (0.0,) * 89,
    ),
    "Text": ((), ()),
    "Polygonal distance relay": (
        tuple(f"p{i}" for i in range(1, 78)),
        (0.0,) * 77,
    ),
    "Electromechanical relay": (
        tuple(f"p{i}" for i in range(1, 90)),
        (0.0,) * 89,
    ),
    "Recloser relay": (
        tuple(f"p{i}" for i in range(1, 175)),
        (0.0,) * 174,
    ),
    "User defined relay": (
        tuple(f"p{i}" for i in range(1, 1621)),
        (0.0,) * 1620,
    ),
    "Voltmeter": (
        (
            "Vn", "puVmax", "puVmin",
        ),
        (
            1000.0, 1.05, 0.95,
        ),
    ),
    "Summing Current Transformer": (
        tuple(f"p{i}" for i in range(1, 58)),
        (0.0,) * 57,
    ),
    "breaker-2": ((), ()),
    "Unsymmetrical load": (
        (
            "Ra", "Xa", "Rb", "Xb", "Rc", "Xc", "Rg", "Xg", "Vn", "m",
        ),
        (
            1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1000000.0, 1000000.0, 1.0, 1.0,
        ),
    ),
    "Open line fault": ((), ()),
    "Sequence Impedance": (
        (
            "R1", "X1", "R2", "X2", "R0", "X0",
        ),
        (
            1.0, 1.0, 1.0, 1.0, 1.0, 1.0,
        ),
    ),
    "Ideal 1:1 YD transformer": (
        (
            "d1", "d2", "+30?", "grnd", "d5",
        ),
        (
            0.0, 0.0, 0.0, 0.0, 0.0,
        ),
    ),
    "Mutual impedance": (
        tuple(f"p{i}" for i in range(1, 161)),
        (0.0,) * 160,
    ),
    "Ground current trafo": ((), ()),
    "Autotrafo": (
        (
            "V1", "V2", "X1", "R1", "Rg", "Xg", "V3", "D", "X2", "R2", "X3", "R3",
        ),
        (
            10.0, 5.0, 5.0, 1.0, 0.0, 1000000.0, 1.0, 1.0, 1.0, 0.0, 1.0, 0.0,
        ),
    ),
}

SLD_SYMBOLS: dict[str, SldSymbol] = {
    "Cap_r_img": SldSymbol(
        "Capacitor", 32, 16, False, False, True, (0, -8),
        (
            (0, 16), (32, 16),
        ),
    ),
    "Cap_d_img": SldSymbol(
        "Capacitor", 16, 32, False, False, True, (-8, 0),
        (
            (16, 0), (16, 32),
        ),
    ),
    "ground_a_img": SldSymbol(
        "Ground", 20, 24, False, False, False, (-6, 0),
        (
            (16, 0),
        ),
    ),
    "wireh_a_img": SldSymbol(
        "wire", 32, 8, True, False, False, (0, 0),
        (
            (0, 4), (32, 4),
        ),
    ),
    "wirev_a_img": SldSymbol(
        "wire", 8, 32, False, True, False, (0, 0),
        (
            (4, 0), (4, 32),
        ),
    ),
    "busv_a_img": SldSymbol(
        "bus", 8, 32, False, True, True, (0, 0),
        (
            (4, 0), (4, 32),
        ),
    ),
    "bush_a_img": SldSymbol(
        "bus", 32, 8, True, False, True, (0, 0),
        (
            (0, 4), (32, 4),
        ),
    ),
    "trafoyy_d_img": SldSymbol(
        "Transformator", 18, 32, False, False, True, (-7, 0),
        (
            (16, 0), (16, 32), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "Gener_u_img": SldSymbol(
        "Generator", 26, 32, False, False, True, (0, 0),
        (
            (16, 0), (8, 8), (0, 24),
        ),
    ),
    "Moto_d_img": SldSymbol(
        "Synch.Motor", 22, 27, False, False, True, (-5, 0),
        (
            (16, 0), (8, 8), (12, 12),
        ),
    ),
    "Load_d_img": SldSymbol(
        "Load", 28, 24, False, False, True, (0, 0),
        (
            (16, 0), (12, 12), (8, 8),
        ),
    ),
    "Switch_d_img": SldSymbol(
        "Breaker", 16, 32, False, False, True, (-8, 0),
        (
            (16, 0), (16, 32),
        ),
    ),
    "feeder_d_img": SldSymbol(
        "Feeder", 26, 20, False, False, True, (-3, -12),
        (
            (16, 32), (8, 8), (12, 12),
        ),
    ),
    "imped_r_img": SldSymbol(
        "Impedance", 32, 16, False, False, True, (0, -8),
        (
            (0, 16), (32, 16),
        ),
    ),
    "imped_d_img": SldSymbol(
        "Impedance", 16, 32, False, False, True, (-8, 0),
        (
            (16, 0), (16, 32),
        ),
    ),
    "Switch_l_img": SldSymbol(
        "Breaker", 32, 16, False, False, True, (0, -8),
        (
            (0, 16), (32, 16),
        ),
    ),
    "Trline_r_img": SldSymbol(
        "Transmission line/km", 32, 16, False, False, True, (0, -8),
        (
            (0, 16), (32, 16),
        ),
    ),
    "Trline_d_img": SldSymbol(
        "Transmission line/km", 16, 32, False, False, True, (-8, 0),
        (
            (16, 0), (16, 32),
        ),
    ),
    "Short_d_img": SldSymbol(
        "Short Circuit", 28, 26, False, False, False, (-4, 0),
        (
            (16, 0), (8, 9),
        ),
    ),
    "CurrTrafo_d_img": SldSymbol(
        "Current Transformer", 20, 32, False, False, True, (-12, 0),
        (
            (16, 0), (16, 32), (32, 16),
        ),
    ),
    "Relay_a_img": SldSymbol(
        "relay", 16, 32, False, False, True, (0, 0),
        (
            (0, 16), (16, 16),
        ),
    ),
    "Relay_inv_a_img": SldSymbol(
        "relay (normal inverse)", 16, 32, False, False, True, (0, 0),
        (
            (0, 16), (16, 16),
        ),
    ),
    "Relay_vinv_a_img": SldSymbol(
        "relay (very inverse)", 16, 32, False, False, True, (0, 0),
        (
            (0, 16), (16, 16),
        ),
    ),
    "Relay_einv_a_img": SldSymbol(
        "relay (extremely inverse)", 16, 32, False, False, True, (0, 0),
        (
            (0, 16), (16, 16),
        ),
    ),
    "Relay_Ltinv_a_img": SldSymbol(
        "relay (long time inverse)", 16, 32, False, False, True, (0, 0),
        (
            (0, 16), (16, 16),
        ),
    ),
    "Relay2_a_img": SldSymbol(
        "relay", 16, 32, False, False, True, (0, 0),
        (
            (0, 16), (16, 16),
        ),
    ),
    "Gener_d_img": SldSymbol(
        "Generator", 26, 32, False, False, True, (0, 0),
        (
            (16, 32), (8, 8), (0, 24),
        ),
    ),
    "CurrTrafo_u_img": SldSymbol(
        "Current Transformer", 20, 32, False, False, True, (-12, 0),
        (
            (16, 32), (16, 0), (32, 16),
        ),
    ),
    "TrafoYD_d_img": SldSymbol(
        "Transformator Y D", 18, 32, False, False, True, (-7, 0),
        (
            (16, 0), (16, 32), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "TrafoDY_d_img": SldSymbol(
        "Transformator D Y", 18, 32, False, False, True, (-7, 0),
        (
            (16, 0), (16, 32), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "TrafoDD_d_img": SldSymbol(
        "Transformator D D", 18, 32, False, False, True, (-7, 0),
        (
            (16, 0), (16, 32), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "sumtrafo_d_img": SldSymbol(
        "Sum Current Transformer", 20, 32, False, False, True, (-12, 0),
        (
            (16, 0), (16, 32), (32, 16),
        ),
    ),
    "sumtrafo_u_img": SldSymbol(
        "Sum Current Transformer", 20, 32, False, False, True, (-12, 0),
        (
            (16, 32), (16, 0), (32, 16),
        ),
    ),
    "GrImped_a_img": SldSymbol(
        "Grounding Impedance", 12, 32, False, False, False, (-20, 0),
        (
            (32, 8),
        ),
    ),
    "CurrDrain_a_img": SldSymbol(
        "Load (current drain)", 32, 32, False, False, True, (0, 0),
        (
            (16, 0), (8, 8),
        ),
    ),
    "Asmot_d_img": SldSymbol(
        "Asynchronous Motor or Generator", 22, 27, False, False, True, (-5, 0),
        (
            (16, 0), (12, 12), (8, 8),
        ),
    ),
    "wireb_a_img": SldSymbol(
        "wire", 32, 8, False, False, False, (0, -12),
        (
            (0, 16), (32, 16),
        ),
    ),
    "CurrTrafo_r_img": SldSymbol(
        "Current Transformer", 32, 20, False, False, True, (0, -12),
        (
            (0, 16), (32, 16), (0, 48),
        ),
    ),
    "imped_l_img": SldSymbol(
        "Impedance", 32, 16, False, False, True, (0, -8),
        (
            (32, 16), (0, 16),
        ),
    ),
    "imped_u_img": SldSymbol(
        "Impedance", 16, 32, False, False, True, (-8, 0),
        (
            (16, 32), (16, 0),
        ),
    ),
    "Load_r_img": SldSymbol(
        "Load", 24, 32, False, False, True, (0, 0),
        (
            (0, 16), (12, 12), (8, 8),
        ),
    ),
    "Cap_l_img": SldSymbol(
        "Capacitor", 32, 16, False, False, True, (0, -8),
        (
            (32, 16), (0, 16),
        ),
    ),
    "Trline_l_img": SldSymbol(
        "Transmission line/km", 32, 16, False, False, True, (0, -8),
        (
            (32, 16), (0, 16),
        ),
    ),
    "Load_l_img": SldSymbol(
        "Load", 21, 24, False, False, True, (-11, -4),
        (
            (32, 16), (12, 12), (8, 8),
        ),
    ),
    "Load_u_img": SldSymbol(
        "Load", 24, 21, False, False, True, (-4, -11),
        (
            (16, 32), (12, 12), (8, 8),
        ),
    ),
    "Cap_u_img": SldSymbol(
        "Capacitor", 16, 32, False, False, True, (-8, 0),
        (
            (16, 32), (16, 0),
        ),
    ),
    "Trline_u_img": SldSymbol(
        "Transmission line/km", 16, 32, False, False, True, (-8, 0),
        (
            (16, 32), (16, 0),
        ),
    ),
    "Gener_r_img": SldSymbol(
        "Generator", 32, 32, False, False, True, (0, 0),
        (
            (32, 16), (8, 8), (0, 24),
        ),
    ),
    "Gener_l_img": SldSymbol(
        "Generator", 26, 32, False, False, True, (0, 0),
        (
            (0, 16), (8, 8), (0, 24),
        ),
    ),
    "feeder_r_img": SldSymbol(
        "Feeder", 20, 26, False, False, True, (-12, -3),
        (
            (32, 16), (8, 8), (12, 12),
        ),
    ),
    "feeder_u_img": SldSymbol(
        "Feeder", 32, 20, False, False, True, (0, 0),
        (
            (16, 0), (8, 8), (12, 12),
        ),
    ),
    "feeder_l_img": SldSymbol(
        "Feeder", 20, 32, False, False, True, (0, 0),
        (
            (0, 16), (8, 8), (12, 12),
        ),
    ),
    "Asmot_r_img": SldSymbol(
        "Asynchronous Motor or Generator", 27, 22, False, False, True, (0, -5),
        (
            (0, 16), (12, 12), (8, 8),
        ),
    ),
    "Moto_r_img": SldSymbol(
        "Synch.Motor", 27, 22, False, False, True, (0, -5),
        (
            (0, 16), (8, 8), (12, 12),
        ),
    ),
    "Moto_u_img": SldSymbol(
        "Synch.Motor", 22, 27, False, False, True, (-5, -5),
        (
            (16, 32), (8, 8), (12, 12),
        ),
    ),
    "Moto_l_img": SldSymbol(
        "Synch.Motor", 27, 22, False, False, True, (-5, -5),
        (
            (32, 16), (8, 8), (12, 12),
        ),
    ),
    "Asmot_u_img": SldSymbol(
        "Asynchronous Motor or Generator", 22, 27, False, False, True, (-5, -5),
        (
            (16, 32), (12, 12), (8, 8),
        ),
    ),
    "Asmot_l_img": SldSymbol(
        "Asynchronous Motor or Generator", 27, 22, False, False, True, (-5, -5),
        (
            (32, 16), (12, 12), (8, 8),
        ),
    ),
    "trafoyy_r_img": SldSymbol(
        "Transformator", 32, 18, False, False, True, (0, -7),
        (
            (0, 16), (32, 16), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "trafoyy_u_img": SldSymbol(
        "Transformator", 18, 32, False, False, True, (-7, 0),
        (
            (16, 32), (16, 0), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "trafoyy_l_img": SldSymbol(
        "Transformator", 32, 18, False, False, True, (0, -7),
        (
            (32, 16), (0, 16), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "TrafoYD_r_img": SldSymbol(
        "Transformator Y D", 32, 18, False, False, True, (0, -7),
        (
            (0, 16), (32, 16), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "TrafoYD_u_img": SldSymbol(
        "Transformator Y D", 18, 32, False, False, True, (-7, 0),
        (
            (16, 32), (16, 0), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "TrafoYD_l_img": SldSymbol(
        "Transformator Y D", 32, 18, False, False, True, (0, -7),
        (
            (32, 16), (0, 16), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "TrafoDY_r_img": SldSymbol(
        "Transformator D Y", 32, 18, False, False, True, (0, -7),
        (
            (0, 16), (32, 16), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "TrafoDY_u_img": SldSymbol(
        "Transformator D Y", 18, 32, False, False, True, (-7, 0),
        (
            (16, 32), (16, 0), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "TrafoDY_l_img": SldSymbol(
        "Transformator D Y", 32, 18, False, False, True, (0, -7),
        (
            (32, 16), (0, 16), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "TrafoDD_r_img": SldSymbol(
        "Transformator D D", 32, 18, False, False, True, (0, -7),
        (
            (0, 16), (32, 16), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "TrafoDD_u_img": SldSymbol(
        "Transformator D D", 18, 32, False, False, True, (-7, 0),
        (
            (16, 32), (16, 0), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "TrafoDD_l_img": SldSymbol(
        "Transformator D D", 32, 18, False, False, True, (0, -7),
        (
            (32, 16), (0, 16), (8, 16), (24, 16), (8, 8), (12, 12),
        ),
    ),
    "CurrTrafo_l_img": SldSymbol(
        "Current Transformer", 32, 20, False, False, True, (0, -12),
        (
            (32, 16), (0, 16), (0, 48),
        ),
    ),
    "sumtrafo_r_img": SldSymbol(
        "Sum Current Transformer", 32, 20, False, False, True, (0, -12),
        (
            (0, 16), (32, 16), (0, 48),
        ),
    ),
    "sumtrafo_l_img": SldSymbol(
        "Sum Current Transformer", 32, 20, False, False, True, (0, -12),
        (
            (32, 16), (0, 16), (0, 48),
        ),
    ),
    "wye_a_img": SldSymbol(
        "Terminating Star", 16, 16, False, False, False, (-8, 0),
        (
            (16, 0), (9, 9), (16, 8),
        ),
    ),
    "measZ_d_img": SldSymbol(
        "Mho distance relay", 19, 32, False, False, True, (0, 0),
        (
            (16, 0),
        ),
    ),
    "wirevb_a_img": SldSymbol(
        "wire", 8, 32, False, False, False, (-12, 0),
        (
            (16, 0), (16, 32),
        ),
    ),
    "isol_a_img": SldSymbol(
        "Isolating impedance", 16, 32, False, False, True, (-8, 0),
        (
            (16, 0), (16, 32),
        ),
    ),
    "measZ_l_img": SldSymbol(
        "Mho distance relay", 32, 20, False, False, True, (0, 0),
        (
            (32, 16),
        ),
    ),
    "measZ_r_img": SldSymbol(
        "Mho distance relay", 32, 20, False, False, True, (0, 0),
        (
            (0, 16),
        ),
    ),
    "measZ_u_img": SldSymbol(
        "Mho distance relay", 19, 32, False, False, True, (0, 0),
        (
            (16, 32),
        ),
    ),
    "Short_r_img": SldSymbol(
        "Short Circuit", 26, 28, False, False, False, (0, 0),
        (
            (0, 16), (8, 9),
        ),
    ),
    "Short_u_img": SldSymbol(
        "Short Circuit", 28, 26, False, False, False, (0, -6),
        (
            (16, 32), (8, 9),
        ),
    ),
    "Short_l_img": SldSymbol(
        "Short Circuit", 26, 28, False, False, False, (-6, 0),
        (
            (32, 16), (8, 9),
        ),
    ),
    "Trafo3w_d_img": SldSymbol(
        "Three-winding transformer", 32, 26, False, False, True, (0, 0),
        (
            (16, 0), (0, 16), (32, 16), (8, 16), (16, 16), (24, 16), (8, 8), (10, 10),
            (12, 12),
        ),
    ),
    "PGQrelay_d_img": SldSymbol(
        "PGQ Overcurrent relay", 19, 32, False, False, True, (0, 0),
        (
            (16, 0),
        ),
    ),
    "PGQrelay_u_img": SldSymbol(
        "PGQ Overcurrent relay", 19, 32, False, False, True, (0, 0),
        (
            (16, 32),
        ),
    ),
    "PGQrelay_r_img": SldSymbol(
        "PGQ Overcurrent relay", 32, 20, False, False, True, (0, 0),
        (
            (0, 16),
        ),
    ),
    "PGQrelay_l_img": SldSymbol(
        "PGQ Overcurrent relay", 32, 20, False, False, True, (0, 0),
        (
            (32, 16),
        ),
    ),
    "text_a_img": SldSymbol(
        "Text", 8, 32, False, False, True, (0, 0), ()
    ),
    "polyg_d_img": SldSymbol(
        "Polygonal distance relay", 19, 32, False, False, True, (0, 0),
        (
            (16, 0),
        ),
    ),
    "polyg_u_img": SldSymbol(
        "Polygonal distance relay", 19, 32, False, False, True, (0, 0),
        (
            (16, 32),
        ),
    ),
    "polyg_r_img": SldSymbol(
        "Polygonal distance relay", 32, 20, False, False, True, (0, 0),
        (
            (0, 16),
        ),
    ),
    "polyg_l_img": SldSymbol(
        "Polygonal distance relay", 32, 20, False, False, True, (0, 0),
        (
            (32, 16),
        ),
    ),
    "EMrelay_d_img": SldSymbol(
        "Electromechanical relay", 19, 32, False, False, True, (0, 0),
        (
            (16, 0),
        ),
    ),
    "EMrelay_u_img": SldSymbol(
        "Electromechanical relay", 19, 32, False, False, True, (0, 0),
        (
            (16, 32),
        ),
    ),
    "EMrelay_r_img": SldSymbol(
        "Electromechanical relay", 32, 20, False, False, True, (0, 0),
        (
            (0, 16),
        ),
    ),
    "EMrelay_l_img": SldSymbol(
        "Electromechanical relay", 32, 20, False, False, True, (0, 0),
        (
            (32, 16),
        ),
    ),
    "RCrelay_d_img": SldSymbol(
        "Recloser relay", 19, 32, False, False, True, (0, 0),
        (
            (16, 0),
        ),
    ),
    "RCrelay_u_img": SldSymbol(
        "Recloser relay", 19, 32, False, False, True, (0, 0),
        (
            (16, 32),
        ),
    ),
    "RCrelay_l_img": SldSymbol(
        "Recloser relay", 32, 20, False, False, True, (0, 0),
        (
            (32, 16),
        ),
    ),
    "RCrelay_r_img": SldSymbol(
        "Recloser relay", 32, 20, False, False, True, (0, 0),
        (
            (0, 16),
        ),
    ),
    "UDrelay_d_img": SldSymbol(
        "User defined relay", 19, 32, False, False, True, (0, 0),
        (
            (16, 0),
        ),
    ),
    "UDrelay_u_img": SldSymbol(
        "User defined relay", 19, 32, False, False, True, (0, 0),
        (
            (16, 32),
        ),
    ),
    "UDrelay_l_img": SldSymbol(
        "User defined relay", 32, 20, False, False, True, (0, 0),
        (
            (32, 16),
        ),
    ),
    "UDrelay_r_img": SldSymbol(
        "User defined relay", 32, 20, False, False, True, (0, 0),
        (
            (0, 16),
        ),
    ),
    "VoltMeter_a_img": SldSymbol(
        "Voltmeter", 8, 8, False, False, True, (-12, -12),
        (
            (16, 16),
        ),
    ),
    "CTspec_d_img": SldSymbol(
        "Summing Current Transformer", 20, 32, False, False, True, (-12, 0),
        (
            (16, 0), (16, 32), (32, 16),
        ),
    ),
    "CTspec_u_img": SldSymbol(
        "Summing Current Transformer", 20, 32, False, False, True, (-12, 0),
        (
            (16, 32), (16, 0), (32, 16),
        ),
    ),
    "CTspec_l_img": SldSymbol(
        "Summing Current Transformer", 32, 20, False, False, True, (0, -12),
        (
            (32, 16), (0, 16), (0, 48),
        ),
    ),
    "CTspec_r_img": SldSymbol(
        "Summing Current Transformer", 32, 20, False, False, True, (0, -12),
        (
            (0, 16), (32, 16), (0, 48),
        ),
    ),
    "symbolv_a_img": SldSymbol(
        "breaker-2", 18, 32, False, False, True, (-7, 0),
        (
            (16, 0), (16, 32),
        ),
    ),
    "symbolh_a_img": SldSymbol(
        "breaker-2", 32, 18, False, False, True, (0, -7),
        (
            (0, 16), (32, 16),
        ),
    ),
    "Switch_u_img": SldSymbol(
        "Breaker", 16, 32, False, False, True, (-8, 0),
        (
            (16, 0), (16, 32),
        ),
    ),
    "Switch_r_img": SldSymbol(
        "Breaker", 32, 16, False, False, True, (0, -8),
        (
            (0, 16), (32, 16),
        ),
    ),
    "unsymm_d_img": SldSymbol(
        "Unsymmetrical load", 16, 16, False, False, True, (-8, 0),
        (
            (16, 0), (7, 7),
        ),
    ),
    "OpenLine_a_img": SldSymbol(
        "Open line fault", 16, 16, False, False, False, (-8, 0),
        (
            (16, 0), (16, 16), (7, 7), (9, 9),
        ),
    ),
    "OpenLineh_a_img": SldSymbol(
        "Open line fault", 16, 16, False, False, False, (0, -8),
        (
            (0, 16), (16, 16), (7, 7), (9, 9),
        ),
    ),
    "Trafo3c_d_img": SldSymbol(
        "Three-winding transformer", 32, 26, False, False, True, (0, 0),
        (
            (16, 0), (32, 16), (0, 16), (8, 16), (16, 16), (24, 16), (8, 8), (10, 10),
            (12, 12),
        ),
    ),
    "Trafo3w_r_img": SldSymbol(
        "Three-winding transformer", 28, 32, False, False, True, (0, 0),
        (
            (0, 16), (16, 32), (16, 0), (8, 16), (16, 16), (24, 16), (8, 8), (10, 10),
            (12, 12),
        ),
    ),
    "Trafo3c_r_img": SldSymbol(
        "Three-winding transformer", 28, 32, False, False, True, (0, 0),
        (
            (0, 16), (16, 0), (16, 32), (8, 16), (16, 16), (24, 16), (8, 8), (10, 10),
            (12, 12),
        ),
    ),
    "Trafo3w_u_img": SldSymbol(
        "Three-winding transformer", 32, 26, False, False, True, (0, -7),
        (
            (16, 32), (32, 16), (0, 16), (8, 16), (16, 16), (24, 16), (8, 8), (10, 10),
            (12, 12),
        ),
    ),
    "Trafo3c_u_img": SldSymbol(
        "Three-winding transformer", 32, 26, False, False, True, (0, -7),
        (
            (16, 32), (0, 16), (32, 16), (8, 16), (16, 16), (24, 16), (8, 8), (10, 10),
            (12, 12),
        ),
    ),
    "Trafo3w_l_img": SldSymbol(
        "Three-winding transformer", 25, 32, False, False, True, (-7, 0),
        (
            (32, 16), (16, 0), (16, 32), (8, 16), (16, 16), (24, 16), (8, 8), (10, 10),
            (12, 12),
        ),
    ),
    "Trafo3c_l_img": SldSymbol(
        "Three-winding transformer", 25, 32, False, False, True, (-7, 0),
        (
            (32, 16), (16, 32), (16, 0), (8, 16), (16, 16), (24, 16), (8, 8), (10, 10),
            (12, 12),
        ),
    ),
    "unsymm_r_img": SldSymbol(
        "Unsymmetrical load", 16, 16, False, False, True, (0, -8),
        (
            (0, 16), (7, 7),
        ),
    ),
    "unsymm_u_img": SldSymbol(
        "Unsymmetrical load", 16, 16, False, False, True, (-8, -16),
        (
            (16, 32), (7, 7),
        ),
    ),
    "unsymm_l_img": SldSymbol(
        "Unsymmetrical load", 16, 16, False, False, True, (-16, -8),
        (
            (32, 16), (7, 7),
        ),
    ),
    "mutual_a_img": SldSymbol(
        "Mutual impedance", 16, 18, False, False, True, (0, 1), ()
    ),
    "Z012_a_img": SldSymbol(
        "Sequence Impedance", 16, 32, False, False, True, (-8, 0),
        (
            (16, 0), (16, 32), (4, 4),
        ),
    ),
    "mutual8_r_img": SldSymbol(
        "Mutual impedance", 23, 40, False, False, True, (0, 4), ()
    ),
    "mutual8_d_img": SldSymbol(
        "Mutual impedance", 24, 32, False, False, True, (4, 0), ()
    ),
    "YDideal_a_img": SldSymbol(
        "Ideal 1:1 YD transformer", 16, 16, False, False, True, (-8, 0),
        (
            (16, 0), (16, 16), (4, 4), (6, 6), (8, 8), (12, 12),
        ),
    ),
    "mutual8_u_img": SldSymbol(
        "Mutual impedance", 24, 32, False, False, True, (4, 0), ()
    ),
    "mutual8_l_img": SldSymbol(
        "Mutual impedance", 23, 40, False, False, True, (0, 4), ()
    ),
    "GrCurrT_a_img": SldSymbol(
        "Ground current trafo", 28, 20, False, False, True, (0, 4),
        (
            (0, 16), (32, -8),
        ),
    ),
    "Autotrafo_a_img": SldSymbol(
        "Autotrafo", 27, 32, False, False, True, (-7, 0),
        (
            (16, 0), (16, 32), (32, 16), (8, 16), (24, 16), (8, 8), (12, 12), (8, 24),
            (30, 30), (14, 14),
        ),
    ),
}
