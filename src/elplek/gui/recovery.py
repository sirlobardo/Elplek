"""Copies of the diagrams with changes that are not saved, for when the program does not end well.

Each window has a folder for its copies, with a lock that the system lets go of when the program
ends in any way. A folder with copies whose lock is free is of a program that did not end well.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Sequence
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QLockFile, QStandardPaths

from ..sld import SldDiagram, parse_sld
from ..sld_write import format_sld

_FORMAT = 1
_DAY = 86400


def folder() -> Path:
    """Where the copies of all windows are."""
    data = QStandardPaths.StandardLocation.GenericDataLocation
    return Path(QStandardPaths.writableLocation(data)) / "pyplek" / "recovery"


@dataclass(frozen=True)
class Copy:
    """A diagram as it was a few seconds before the program ended.

    ``contents`` is empty if the file is not any more the one that the changes began with.
    """

    diagram: SldDiagram
    path: Path | None
    contents: bytes
    losses: tuple[str, ...]
    time: float


def _lock(place: Path) -> QLockFile | None:
    lock = QLockFile(str(place / "lock"))
    lock.setStaleLockTime(0)  # a program can run for days; only one that is gone lets go
    return lock if lock.tryLock(0) else None


def _remove(place: Path, lock: QLockFile) -> None:
    """Remove the copies, and the folder unless it has something else."""
    for file in (*place.glob("*.json"), *place.glob("*.json.tmp")):
        file.unlink(missing_ok=True)
    lock.unlock()
    try:
        place.rmdir()
    except OSError:
        pass


class Recovery:
    """The copies of a window. Its folder is made with the first one."""

    def __init__(self) -> None:
        self._place: Path | None = None
        self._lock: QLockFile | None = None
        self.written: set[str] = set()

    def keep(
        self, name: str, diagram: SldDiagram, path: Path | None, contents: bytes,
        losses: Sequence[str],
    ) -> None:  # fmt: skip
        """Write the copy with this name, in place of the one before."""
        if self._place is None:
            place = folder() / uuid4().hex
            place.mkdir(parents=True)
            self._place, self._lock = place, _lock(place)
        text = json.dumps({
            "format": _FORMAT,
            "path": str(path.resolve()) if path is not None else None,
            "file": sha256(contents).hexdigest(),
            "losses": list(losses),
            "time": time.time(),
            "diagram": format_sld(diagram),
        })  # fmt: skip
        file = self._place / f"{name}.json"
        new = file.with_suffix(".json.tmp")
        with new.open("w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())  # or a computer that goes off could leave it empty
        os.replace(new, file)
        self.written.add(name)

    def forget(self, name: str) -> None:
        """Remove a copy, because its diagram was saved or closed."""
        if name in self.written:
            self.written.discard(name)
            (self._place / f"{name}.json").unlink(missing_ok=True)

    def close(self) -> None:
        """Remove all copies, when the window closes as it should."""
        if self._place is not None and self._lock is not None:
            _remove(self._place, self._lock)
        self._place = self._lock = None
        self.written.clear()


class Left:
    """What programs that did not end well have left, which no other window can take now."""

    def __init__(self) -> None:
        self._places: list[tuple[Path, QLockFile]] = []
        self.copies: list[Copy] = []
        for place in sorted(folder().glob("*")):
            if not place.is_dir():
                continue
            lock = _lock(place)
            if lock is None:  # another window uses it
                continue
            found = [copy for file in sorted(place.glob("*.json")) if (copy := _read(file))]
            if found:
                self._places.append((place, lock))
                self.copies += found
            elif any(place.glob("*.json")) or time.time() - place.stat().st_mtime < _DAY:
                lock.unlock()  # of another version, or of a window that begins just now
            else:
                _remove(place, lock)
        self.copies.sort(key=lambda copy: copy.time)

    def remove(self) -> None:
        for place, lock in self._places:
            _remove(place, lock)
        self._places = []

    def leave(self) -> None:
        """Let them be, for the next time."""
        for _, lock in self._places:
            lock.unlock()
        self._places = []


def _read(file: Path) -> Copy | None:
    try:
        kept = json.loads(file.read_text(encoding="utf-8"))
        if kept["format"] != _FORMAT:
            return None
        diagram = parse_sld(kept["diagram"])
        path = Path(kept["path"]) if kept["path"] is not None else None
        losses, moment, digest = tuple(kept["losses"]), float(kept["time"]), kept["file"]
    except Exception:  # whatever is wrong with a damaged copy, the program has to begin
        return None
    try:
        contents = path.read_bytes() if path is not None else b""
    except (OSError, ValueError):  # or it is no path
        contents = b""
    if sha256(contents).hexdigest() != digest:
        contents = b""
    return Copy(diagram, path, contents, losses, moment)
