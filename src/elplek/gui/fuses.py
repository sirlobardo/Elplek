"""The window that gives a user defined relay the curve of a fuse."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..fuse_curves import GROUPS, FuseCurve, Points, fuse_curves, read_curve_table
from ..sld_relay_characteristics import SldRelayCharacteristic
from .curves import COLORS, CurveChart, ShownCurve
from .language import tr
from .settings import fuse_name

MODULES = ("P1", "P2", "G1", "G2", "Q1", "Q2")
_LIMITS = {"min": "Minimum melting", "max": "Total clearing"}


class FuseDialog(QDialog):
    """Elplek's fuses by group, nominal current and time, or a file, with the curve."""

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr(f"Fuse curve for {label}"))
        self._of_file: tuple[tuple[str, Points], ...] = ()
        self.group = QComboBox()
        for number, name in GROUPS.items():
            self.group.addItem(tr(name), number)
        self.rating, self.limit, self.module = QComboBox(), QComboBox(), QComboBox()
        self.module.addItems(MODULES)
        self.module.setToolTip(
            tr("P is the phase, G the earth and Q the negative sequence current; each has two "
               "curves, for example for both times of a fuse")
        )  # fmt: skip
        self.file_button = QToolButton(text=tr("From a file..."))
        self.file_button.setToolTip(
            tr("A table in CSV format, with the captions Current and Time for each curve")
        )
        self.file_button.clicked.connect(self._choose_file)
        self.problem = QLabel(objectName="problem", wordWrap=True)
        self.problem.hide()
        form = QFormLayout()
        form.addRow(tr("Fuse"), self.group)
        form.addRow(tr("Nominal current"), self.rating)
        form.addRow(tr("Time"), self.limit)
        form.addRow(tr("Column of the relay"), self.module)
        self.form = form
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Use"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        side = QVBoxLayout()
        side.addLayout(form)
        side.addWidget(self.file_button, 0, Qt.AlignmentFlag.AlignLeft)
        side.addWidget(self.problem)
        side.addStretch()
        side.addWidget(buttons)
        self.chart = CurveChart()
        layout = QHBoxLayout(self)
        layout.addLayout(side)
        layout.addWidget(self.chart, 1)
        self.resize(680, 420)
        self.group.currentIndexChanged.connect(self._fill_ratings)
        self.rating.currentIndexChanged.connect(self._fill_limits)
        self.limit.currentIndexChanged.connect(self._show)
        self._fill_ratings()

    def _in_group(self) -> list[FuseCurve]:
        return [c for c in fuse_curves() if c.number // 1000 == self.group.currentData()]

    def _fill_ratings(self) -> None:
        self.rating.blockSignals(True)
        self.rating.clear()
        if self.group.currentData() is None:  # the curves of the file
            for name, points in self._of_file:
                self.rating.addItem(name, points)
        else:
            for rating in dict.fromkeys(curve.rating for curve in self._in_group()):
                self.rating.addItem(f"{rating:g} A", rating)
        self.rating.blockSignals(False)
        self._fill_limits()

    def _fill_limits(self) -> None:
        before = self.limit.currentText()
        self.limit.blockSignals(True)
        self.limit.clear()
        if self.group.currentData() is not None:
            found = [c for c in self._in_group() if c.rating == self.rating.currentData()]
            for curve in sorted(found, key=lambda c: c.limit != "min"):
                self.limit.addItem(tr(_LIMITS.get(curve.limit or "", "")), curve)
        self.limit.setCurrentIndex(max(self.limit.findText(before), 0))
        self.limit.blockSignals(False)
        self.form.setRowVisible(self.limit, self.limit.count() > 1)
        self._show()

    def chosen(self) -> tuple[str, Points, int | None]:
        """The name and the points of the curve, and its number if it is one of Elplek's."""
        curve = self.limit.currentData()
        if curve is not None:
            return fuse_name(curve), curve.points, curve.number
        return self.rating.currentText(), self.rating.currentData(), None

    def _show(self) -> None:
        name, points, _ = self.chosen()
        curve = SldRelayCharacteristic("", (name,), points)
        self.chart.show_curves([ShownCurve(name, curve, COLORS[0])])

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Fuse curves"), "", tr("Tables (*.csv *.txt);;All files (*)")
        )
        if path:
            self.read(Path(path))

    def read(self, path: Path) -> None:
        try:
            data = path.read_bytes()
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                text = data.decode("latin-1")
            self._of_file = read_curve_table(text)
        except (OSError, ValueError) as error:
            self.problem.setText(tr(str(error)))
            self.problem.show()
            return
        self.problem.hide()
        place = self.group.findData(None)
        if place < 0:
            place = self.group.count()
            self.group.addItem("")
        self.group.setItemText(place, path.name)
        self.group.setCurrentIndex(place)
        self._fill_ratings()
