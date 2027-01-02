"""One window for all diagrams: a program that is started later gives its files to the first one."""

from __future__ import annotations

import json
import os
import sys
import time
from collections.abc import Sequence
from hashlib import sha256
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from .recovery import folder

_PATIENCE = 10.0  # seconds for a window that is still opening or calculates
_READY = b"ready\n"  # the window looks at the socket now
_TAKEN = b"taken\n"


def own_name() -> str:
    """The same for each start of this installation by this user, and another one for others.

    So a pyplek that is being developed does not give its files to the one that is installed.
    """
    place = f"{Path.home()}|{Path(sys.prefix).resolve()}"
    return f"pyplek-{sha256(place.encode()).hexdigest()[:16]}"


class FirstWindow(QObject):
    """Takes the files of the programs that are started while this one runs."""

    asked = Signal(list)  # paths, or none to show the window only

    def __init__(self, lock: QLockFile, name: str) -> None:
        super().__init__()
        self._lock = lock
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._meet)
        QLocalServer.removeServer(name)  # of a program that did not end well; the lock is ours
        self._server.listen(name)

    def _meet(self) -> None:
        while (socket := self._server.nextPendingConnection()) is not None:
            socket.readyRead.connect(lambda socket=socket: self._read(socket))
            socket.disconnected.connect(socket.deleteLater)
            socket.write(_READY)
            socket.flush()

    def _read(self, socket: QLocalSocket) -> None:
        if not socket.canReadLine():
            return
        try:
            names = json.loads(bytes(socket.readLine().data()))
        except ValueError:
            names = None
        if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
            socket.abort()
            return
        socket.write(_TAKEN)
        socket.flush()
        self.asked.emit(names)

    def close(self) -> None:
        """Take no more files, so that the next program opens a window."""
        self._server.close()
        self._lock.unlock()


def _hears(socket: QLocalSocket, answer: bytes) -> bool:
    """Whether the first window gives this answer in time."""
    end = time.monotonic() + _PATIENCE
    while not socket.canReadLine() and time.monotonic() < end:
        if not socket.waitForReadyRead(500) and (
            socket.state() != QLocalSocket.LocalSocketState.ConnectedState
        ):
            break
    return bytes(socket.readLine().data()) == answer


def _give(name: str, message: bytes) -> bool:
    """Whether the first window took the files.

    It gets them only when it is ready. Most systems keep what is sent to a window that is busy,
    which would open the files later although another window has them by then.
    """
    socket = QLocalSocket()
    socket.connectToServer(name)
    if not socket.waitForConnected(500):
        return False
    if not _hears(socket, _READY):
        return False
    if sys.platform == "win32":  # only the program that was started may let another one come up
        import ctypes

        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    socket.write(message)
    socket.flush()
    return _hears(socket, _TAKEN)


def first_window(files: Sequence[str], name: str | None = None) -> FirstWindow | None:
    """The part of the first window, or nothing if one is there and has taken the files.

    A window that does not answer is left alone: the diagrams open in another one, without that
    part, rather than not at all.
    """
    name = own_name() if name is None else name
    message = json.dumps([os.path.abspath(file) for file in files]).encode() + b"\n"
    place = folder().parent
    place.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(place / f"{name}.lock"))
    lock.setStaleLockTime(0)  # only a program that is gone lets go
    end = time.monotonic() + _PATIENCE
    while time.monotonic() < end:
        if lock.tryLock(0):
            return FirstWindow(lock, name)
        if _give(name, message):
            return None
        time.sleep(0.1)  # it opens or closes just now
    raise TimeoutError("The window that is open does not answer")
