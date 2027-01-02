"""The colors of the window, light or dark.

The program names a color by its light value. `tone` gives the one to paint with.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager

from PySide6.QtGui import QColor, QPalette

THEMES = ("system", "light", "dark")
_DARK = {
    # surfaces, from the paper of the diagram to what is chosen
    "#F8FAFC": "#151A23",
    "white": "#161C26",
    "#F5F7FA": "#1B222D",
    "#EEF1F5": "#1E2530",
    "#DDE3EB": "#2C3646",
    "#DBE7FE": "#243F73",
    # lines
    "#CBD5E1": "#3A4556",
    "#D5DCE6": "#364050",
    # texts
    "#1E293B": "#E2E8F0",
    "#475569": "#B6C2D2",
    "#64748B": "#9AA8BC",
    "#94A3B8": "#67758A",
    "#B8C0CC": "#566173",
    # components, and what is selected or connected
    "#2563EB": "#5C97F7",
    "#1D4ED8": "#82AEFF",
    "#15803D": "#4ADE80",
    "#16A34A": "#4ADE80",
    "#DC2626": "#F87171",
    "#B91C1C": "#FCA5A5",
    "#EA580C": "#FB923C",
    "#0891B2": "#22D3EE",
    "#C026D3": "#E879F9",
    "#A21CAF": "#E58CF2",
    "#9F1239": "#FB7F9B",
    "#BAE6FD": "#17506A",
    "#FDE047": "#75600F",
    "#EAB308": "#EAB308",
    # results: text, tag and border
    "#78350F": "#FDE68A",
    "#FEF3C7": "#3A2F14",
    "#F2C94C": "#8F7428",
    "#991B1B": "#FECACA",
    "#FEE2E2": "#481C21",
    "#F19A9A": "#B25454",
    # graphs
    "#191919": "#EFEFEF",
    "#666666": "#A3ABB8",
    "#D5DAE1": "#3C4657",
    "#EEF0F4": "#262E3B",
    "#7C8796": "#7C8796",
    # the same hues of the graphs, in steps for a dark surface
    "#257DE0": "#338CED",
    "#F47230": "#E76624",
    "#00B894": "#00A888",
    "#F2A600": "#D28E05",
    "#EE7FAC": "#E24D8B",
    "#008A17": "#04851A",
    "#6A4CE2": "#9887EF",
    "#EC4647": "#EB6263",
}
_dark = False


def use(dark: bool) -> None:
    global _dark
    _dark = dark


def is_dark() -> bool:
    return _dark


@contextmanager
def on_paper() -> Iterator[None]:
    """The light colors, for what is copied and saved."""
    before = _dark
    use(False)
    try:
        yield
    finally:
        use(before)


def tone(color: str, alpha: int = 255) -> QColor:
    found = QColor(_DARK[color] if _dark else color)
    found.setAlpha(alpha)
    return found


def adapted(color: str, surface: bool = False) -> QColor:
    """A color that the user chose, which a dark theme shows with as much contrast.

    It keeps its hue; ``surface`` is for an area, on which there may be light texts.
    """
    found = QColor(color)
    if not _dark:
        return found
    hue, saturation, light, _ = found.getHslF()
    if surface:
        light = min(light, 0.2) if light < 0.95 else 0.12
        saturation *= 0.7
    else:
        light = max(light, 0.7) if saturation else 0.35 + 0.55 * abs(1 - light)
    return QColor.fromHslF(max(hue, 0.0), saturation, light)


def palette() -> QPalette:
    """The colors of what has no style of its own, as the lists and the dialogs."""
    found = QPalette()
    if _dark:
        role = QPalette.ColorRole
        for color, roles in (
            ("#EEF1F5", (role.Window,)),
            ("white", (role.Base,)),
            ("#F5F7FA", (role.AlternateBase,)),
            ("#DDE3EB", (role.Button, role.ToolTipBase)),
            ("#DBE7FE", (role.Highlight,)),
            ("#1E293B", (role.WindowText, role.Text, role.ButtonText, role.ToolTipText,
                         role.HighlightedText)),
            ("#94A3B8", (role.PlaceholderText,)),
        ):  # fmt: skip
            for one in roles:
                found.setColor(one, tone(color))
        for one in (role.WindowText, role.Text, role.ButtonText):
            found.setColor(QPalette.ColorGroup.Disabled, one, tone("#94A3B8"))
    return found


def style(sheet: str) -> str:
    """A style sheet in the colors of the theme."""
    return re.sub(r"#[0-9A-F]{6}|\bwhite\b", lambda found: tone(found[0]).name(), sheet)
