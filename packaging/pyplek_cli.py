"""The command line of an installed pyplek, which the terminal of the window also runs."""

import os
import sys

from elplek.cli import main

if os.environ.get("PYTHONUTF8") == "1":  # Python itself reads this only when it is not packed
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", line_buffering=True)
sys.exit(main())
