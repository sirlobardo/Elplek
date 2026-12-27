"""``pyplek-gui [--new-window] [diagram.sld ...]`` or ``python -m elplek.gui``."""

from __future__ import annotations

import sys


def main() -> int:
    try:
        from .window import run
    except ModuleNotFoundError as error:
        if (error.name or "").partition(".")[0] not in ("PySide6", "shiboken6"):
            raise
        print(
            'The graphical interface needs PySide6: pip install "pyplek[gui]"', file=sys.stderr
        )
        return 1
    return run(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
