"""The commands of ``pyplek`` in the window, for the open diagram."""

from __future__ import annotations

import shlex
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import QEvent, QProcess, QProcessEnvironment, Qt
from PySide6.QtGui import QFontDatabase, QTextCursor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..cli import commands

_WELCOME = """\
Commands of pyplek for the open diagram, with the changes that are not saved. For example:
  info                    what the diagram has
  fault --type le --ct    a line-to-earth fault with the current transformers
  load-flow --csv
help lists all of them, and fault --help the options of one.
"""


def program() -> tuple[str, list[str]]:
    """What runs a command: Python, or the program beside an installed window."""
    if getattr(sys, "frozen", False):
        return str(Path(sys.executable).with_name("pyplek" + Path(sys.executable).suffix)), []
    return sys.executable, ["-m", "elplek.cli"]


def split(line: str) -> list[str]:
    """The words of a line. A backslash is a part of a name, as in Windows."""
    reader = shlex.shlex(line, posix=True, punctuation_chars=False)
    reader.whitespace_split = True
    reader.escape = reader.commenters = ""
    return list(reader)


def needs_diagram(words: Sequence[str]) -> bool:
    """Whether a command calculates a diagram and names none."""
    if not words or not commands().get(words[0], ('', False))[1]:
        return False
    if {"-h", "--help"} & set(words):
        return False
    named = sum(word.lower().endswith(".sld") for word in words[1:])
    return named < (2 if words[0] == "write" else 1)  # that one names the copy too


class TerminalPanel(QWidget):
    """A line for a command and what the commands wrote."""

    def __init__(self, diagram: Callable[[], tuple[Path | None, Path]]) -> None:
        """``diagram`` gives the file of the open diagram, if there is one, and the folder."""
        super().__init__(objectName="panel")
        self._diagram = diagram
        self._lines: list[str] = []  # that were entered
        self._at = 0
        self._process: QProcess | None = None
        self._broken = b""  # a character of which only the first bytes came
        self.output = QPlainTextEdit(readOnly=True, lineWrapMode=QPlainTextEdit.LineWrapMode.NoWrap)
        self.output.setMaximumBlockCount(20000)
        self.output.setPlainText(_WELCOME)
        self.output.document().setDocumentMargin(10)
        self.line = QLineEdit(placeholderText="fault --type le")
        self.line.returnPressed.connect(self._enter)
        self.line.installEventFilter(self)
        self.stop_button = QToolButton(text="Stop", enabled=False)
        self.stop_button.clicked.connect(self.stop)
        clear = QToolButton(text="Clear")
        clear.clicked.connect(self.output.clear)
        family = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()
        for part in (self.output, self.line):
            part.setStyleSheet(f'font-family: "{family}";')
        entry = QHBoxLayout()
        entry.setContentsMargins(10, 4, 10, 6)
        entry.setSpacing(8)
        for part in (QLabel("pyplek "), self.line, self.stop_button, clear):
            entry.addWidget(part)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.output)
        layout.addLayout(entry)
        self.setFocusProxy(self.line)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        """The arrows bring back what was entered."""
        if event.type() == QEvent.Type.KeyPress:
            step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(event.key(), 0)
            if step:
                self._at = min(max(self._at + step, 0), len(self._lines))
                self.line.setText((*self._lines, "")[self._at])
                return True
        return super().eventFilter(watched, event)

    def _enter(self) -> None:
        line = self.line.text().strip()
        if not line or self.is_running():
            return
        self.line.clear()
        if self._lines[-1:] != [line]:
            self._lines.append(line)
        self._at = len(self._lines)
        self.run(line)

    def is_running(self) -> bool:
        return self._process is not None

    def run(self, line: str) -> None:
        """Run a command, which writes here as it goes."""
        self._write(f"> {line}\n")
        try:
            words = split(line)
        except ValueError as error:  # a quotation mark without another
            self._write(f"{error}\n")
            return
        if words[:1] == ["pyplek"]:
            words = words[1:]
        if words[:1] in (["clear"], ["cls"]):
            self.output.clear()
            return
        if words in ([], ["help"]):
            width = max(map(len, commands()))
            for name, (text, _) in commands().items():
                self._write(f"  {name:{width}}  {text}\n")
            return
        try:
            diagram, folder = self._diagram()
        except (OSError, ValueError, NotImplementedError) as error:
            self._write(f"{error}\n")
            return
        if needs_diagram(words):
            if diagram is None:
                self._write("Open a diagram first, or name a file after the command.\n")
                return
            words.insert(1, str(diagram))
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("PYTHONUTF8", "1")
        environment.insert("PYTHONUNBUFFERED", "1")
        environment.insert("COLUMNS", "100")
        process = self._process = QProcess(self)
        process.setProcessEnvironment(environment)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.setWorkingDirectory(str(folder))
        process.readyRead.connect(self._read)
        process.finished.connect(self._finished)
        process.errorOccurred.connect(self._failed)
        self.stop_button.setEnabled(True)
        name, before = program()
        process.start(name, [*before, *words])
        process.closeWriteChannel()

    def stop(self) -> None:
        if self._process is not None:
            self._process.kill()

    def _read(self) -> None:
        data = self._broken + bytes(self._process.readAll())
        text = data.decode("utf-8", "surrogateescape")
        whole = text.rstrip("".join(map(chr, range(0xDC80, 0xDD00))))
        self._broken = text[len(whole):].encode("utf-8", "surrogateescape")  # fmt: skip
        whole = whole.encode("utf-8", "replace").decode("utf-8")
        self._write(whole.replace("\r\n", "\n"))

    def _finished(self, status: int, how: QProcess.ExitStatus) -> None:
        self._read()
        self._broken = b""
        if how == QProcess.ExitStatus.CrashExit:
            self._write("Stopped.\n")
        self._end()

    def _failed(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:  # the others also finish
            self._write(f"The command could not start: {self._process.errorString()}\n")
            self._end()

    def _end(self) -> None:
        process, self._process = self._process, None
        process.deleteLater()
        self.stop_button.setEnabled(False)

    def close_process(self) -> None:
        """Before the window goes away, so that nothing runs on without it."""
        if self._process is not None:
            process = self._process
            process.blockSignals(True)
            process.kill()
            process.waitForFinished(2000)
            self._end()

    def _write(self, text: str) -> None:
        bar = self.output.verticalScrollBar()
        cursor = QTextCursor(self.output.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text)
        bar.setValue(bar.maximum())
