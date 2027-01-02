"""The window with the reports: what is in them on the left, and how they look on the right."""

from __future__ import annotations

import warnings
from pathlib import Path

from PySide6.QtCore import QMarginsF, Qt
from PySide6.QtGui import (
    QFont,
    QGuiApplication,
    QPageLayout,
    QPageSize,
    QPdfWriter,
    QTextDocument,
)
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..sld import SldDiagram
from .calculation_report import calculation_report, has_calculation
from .language import tr
from .report import (
    Report,
    as_html,
    as_text,
    is_wide,
    marked,
    parameter_report,
    results_report,
)
from .study import Study, StudyResult

RESULTS, PARAMETERS, CALCULATION = "results", "parameters", "calculation"
FORMATS = {".pdf": "PDF (*.pdf)", ".txt": "Text (*.txt)", ".html": "Web page (*.html)"}


def document(report: Report) -> QTextDocument:
    found = QTextDocument()
    found.setDefaultFont(QFont("Segoe UI", 9))
    found.setHtml(as_html(report))
    return found


def _layout(report: Report) -> QPageLayout:
    """A sheet without margins, because the document adds its own of 2 cm."""
    turned = QPageLayout.Orientation.Landscape
    side = turned if is_wide(report) else QPageLayout.Orientation.Portrait
    return QPageLayout(QPageSize(QPageSize.PageSizeId.A4), side,
                       QMarginsF())  # fmt: skip


def write(report: Report, path: Path) -> None:
    """Save it as PDF, as text or as a page, by the name of the file."""
    kind = path.suffix.lower()
    if kind == ".txt":
        path.write_text(as_text(report), encoding="utf-8")
    elif kind == ".html":
        path.write_text(as_html(report), encoding="utf-8")
    elif kind == ".pdf":
        path.open("ab").close()  # the error of a place where nothing can be written
        writer = QPdfWriter(str(path))
        writer.setTitle(report.title)
        writer.setPageLayout(_layout(report))
        document(report).print_(writer)
    else:
        raise ValueError(f"A report can be saved as {', '.join(FORMATS)}, not as {kind}")


class ReportDialog(QDialog):
    def __init__(
        self,
        diagram: SldDiagram,
        result: StudyResult | None,
        study: Study | None,
        step: int,
        path: Path,
        parent: QWidget | None = None,
    ) -> None:
        """``path`` is that of the diagram, whose name the reports get."""
        super().__init__(parent)
        self.setWindowTitle(tr("Report"))
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self.resize(1080, 720)
        self._diagram, self._result, self._study, self._path = diagram, result, study, path
        self.report: Report | None = None
        self.kind = QComboBox()
        if result is not None:
            self.kind.addItem(tr("Results"), RESULTS)
        if has_calculation(study) and result is not None:
            self.kind.addItem(tr("Calculation step by step"), CALCULATION)
        self.kind.addItem(tr("Parameters"), PARAMETERS)
        self.time = QComboBox()
        times = [] if result is None else [f.time for f in result.frames if f.time is not None]
        self.time.addItems([f"{time:g} s" for time in times])
        self.time.setCurrentIndex(step if times else -1)
        self._marked = marked(diagram)
        self.scope = QComboBox()
        self.scope.addItem(tr("All components"), False)
        if self._marked:
            self.scope.addItem(tr(f"Only the {len(self._marked)} marked ones"), True)
            self.scope.setCurrentIndex(1)
        self.scope_hint = QLabel(wordWrap=True, objectName="meaning")
        self.scope_hint.setText(
            tr("To choose components, select them in the diagram and check \"Include in the "
               "report\" in Properties")
        )  # fmt: skip
        self.scope_hint.setVisible(not self._marked)
        self.groups = QCheckBox(tr("All groups of settings of the relays"), checked=True)
        self.meanings = QCheckBox(tr("What each parameter is"))
        self.zeros = QCheckBox(tr("Also parameters that are zero"))
        self.comments = QPlainTextEdit(tabChangesFocus=True)
        self.comments.setPlaceholderText(tr("Comments, written below the title"))
        self.comments.setMaximumHeight(110)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        form.setVerticalSpacing(8)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow(tr("Report"), self.kind)
        form.addRow(tr("Time"), self.time)
        form.addRow(tr("Components"), self.scope)
        form.addRow(self.scope_hint)
        for box in (self.groups, self.meanings, self.zeros):
            form.addRow(box)
        form.addRow(tr("Comments"), self.comments)
        self.form = form
        options = QWidget()
        options.setFixedWidth(270)
        side = QVBoxLayout(options)
        side.setContentsMargins(0, 0, 8, 0)
        side.addLayout(form)
        side.addStretch()
        self.preview = QTextBrowser()
        # it looks as on paper, also with the dark theme
        self.preview.setStyleSheet(
            "QTextBrowser { background: white; color: black; padding: 12px; }"
        )
        self.copy_button = QPushButton(tr("Copy the text"))
        self.copy_button.clicked.connect(self._copy)
        self.print_button = QPushButton(tr("Print..."))
        self.print_button.clicked.connect(self._print)
        self.save_button = QPushButton(tr("Save..."), default=True)
        self.save_button.clicked.connect(self._save)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.reject)
        self.told = QLabel(objectName="meaning")
        buttons = QHBoxLayout()
        buttons.addWidget(self.told, 1)
        for button in (self.copy_button, self.print_button, self.save_button, close):
            buttons.addWidget(button)
        middle = QHBoxLayout()
        middle.addWidget(options)
        middle.addWidget(self.preview, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 12)
        layout.addLayout(middle, 1)
        layout.addLayout(buttons)
        for box in (self.kind, self.time, self.scope):
            box.currentIndexChanged.connect(self.show_report)
        for box in (self.groups, self.meanings, self.zeros):
            box.toggled.connect(self.show_report)
        self.comments.textChanged.connect(self.show_report)
        self.show_report()

    def show_report(self, *_: object) -> None:
        kind = self.kind.currentData()
        self.form.setRowVisible(self.time, kind == RESULTS and self.time.count() > 0)
        for box in (self.groups, self.meanings, self.zeros):
            self.form.setRowVisible(box, kind == PARAMETERS)
        self.form.setRowVisible(self.scope, kind != CALCULATION)
        self.form.setRowVisible(self.scope_hint, kind != CALCULATION and not self._marked)
        places = self._marked if self.scope.currentData() else None
        common = {"places": places, "file": self._path.name,
                  "comments": self.comments.toPlainText()}  # fmt: skip
        if kind == CALCULATION:
            self.report = self._calculation(common["file"], common["comments"])
        elif kind == RESULTS:
            self.report = results_report(
                self._diagram, self._result, self._study,
                step=max(self.time.currentIndex(), 0), **common,
            )  # fmt: skip
        else:
            self.report = parameter_report(
                self._diagram, all_groups=self.groups.isChecked(),
                meanings=self.meanings.isChecked(), zeros=self.zeros.isChecked(), **common,
            )  # fmt: skip
        bar = self.preview.verticalScrollBar()
        at = bar.value()
        self.preview.setHtml(as_html(self.report))
        bar.setValue(at)
        self.told.clear()

    def _calculation(self, file: str, comments: str) -> Report:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # the study has told of them
                return calculation_report(self._diagram, self._study, file, comments)
        except (ArithmeticError, LookupError, ValueError, RuntimeError) as error:
            return Report(tr("Calculation of the fault"), messages=(tr(str(error)),))

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(as_text(self.report))
        self.told.setText(tr("The text was copied"))

    def _print(self) -> None:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setDocName(self.report.title)
        printer.setPageLayout(_layout(self.report))
        dialog = QPrintPreviewDialog(printer, self)
        dialog.setWindowTitle(self.report.title)
        dialog.resize(1000, 750)
        dialog.paintRequested.connect(document(self.report).print_)
        dialog.exec()
        dialog.deleteLater()

    def _save(self) -> None:
        kind = tr(self.kind.currentData())
        name = f"{self._path.stem}-{kind}.pdf"
        name, _ = QFileDialog.getSaveFileName(
            self, tr("Save the report"), str(self._path.with_name(name)),
            ";;".join(tr(text) for text in FORMATS.values()),
        )  # fmt: skip
        if not name:
            return
        try:
            write(self.report, Path(name))
        except (OSError, ValueError) as error:
            text = f"{Path(name).name}\n\n{tr(str(error))}"
            QMessageBox.warning(self, tr("The report was not saved"), text)
            return
        self.told.setText(tr(f"Saved {Path(name).name}"))
