"""The window with the breakers that choose the group of settings of a relay."""

from __future__ import annotations

from copy import deepcopy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..sld import SldDiagram
from ..sld_relay_groups import _CLOSED, GroupConditions, is_automatic, relay_conditions
from .edit import BREAKERS
from .language import tr

_PAIR = 2  # the first two conditions belong together, and so do the last two


def breaker_names(diagram: SldDiagram, used: set[int]) -> dict[int, str]:
    """The breakers with a label by their place, and those that are used already.

    Those with the same label get a number.
    """
    names: dict[int, str] = {}
    counts: dict[str, int] = {}
    for place, component in enumerate(diagram.components):
        label = component.label.strip(".").strip()
        if place not in used and not (component.kind in BREAKERS and label):
            continue
        name = label or tr("(no label)")
        counts[name] = counts.get(name, 0) + 1
        names[place] = name if counts[name] == 1 else f"{name} ({counts[name]})"
    return dict(sorted(names.items(), key=lambda item: item[1].casefold()))


class _Condition:
    """The widgets of one condition."""

    def __init__(self, names: dict[int, str]) -> None:
        self.breaker = QComboBox()
        self.breaker.addItem(tr("(none)"), None)
        for place, name in names.items():
            self.breaker.addItem(name, place)
        self.position = QComboBox()
        self.position.addItem(tr("closed"), True)
        self.position.addItem(tr("open"), False)
        self.active = QCheckBox(tr("Counts"))
        self.active.setToolTip(tr("A condition that does not count stays in the file"))
        self.now = QLabel()

    def value(self) -> tuple[int, bool, bool] | None:
        place = self.breaker.currentData()
        if place is None:
            return None
        return place, self.position.currentData(), self.active.isChecked()


class ConditionsDialog(QDialog):
    """The conditions of a relay, with a page for each group, and the group they give now."""

    def __init__(self, diagram: SldDiagram, place: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        relay = diagram.components[place]
        self.setWindowTitle(tr(f"Groups of settings of {relay.label}"))
        self._diagram = diagram
        before = deepcopy(relay_conditions(diagram, place))
        used = {c[0] for group in before.breakers for c in group if c is not None}
        names = breaker_names(diagram, used)
        self.automatic = QCheckBox(
            tr("The breakers choose the group"), checked=is_automatic(relay)
        )
        self.automatic.toggled.connect(self._show)
        self.pages = QTabWidget()
        self.rows: list[list[_Condition]] = []
        self.either: list[QComboBox] = []
        for number, group in enumerate(before.breakers):
            self.pages.addTab(self._page(names, group, before.either[number]), "")
        self.result = QLabel(wordWrap=True, objectName="heading")
        rule = QLabel(
            tr("The first group whose conditions are met is in use, and group 1 if none is."),
            wordWrap=True,
        )
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Use"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(self.automatic)
        layout.addWidget(self.pages)
        if not names:
            layout.addWidget(
                QLabel(tr("No breaker of the diagram has a label. Give it one to choose it here."),
                       wordWrap=True, objectName="problem")
            )  # fmt: skip
        layout.addWidget(rule)
        layout.addWidget(self.result)
        layout.addStretch()
        layout.addWidget(buttons)
        self.resize(540, self.sizeHint().height())
        self._show()
        # what it chooses now, or the first group that has a condition
        filled = [i for i, group in enumerate(before.breakers) if any(group)]
        self.pages.setCurrentIndex(filled[0] if filled else 1)

    def _page(self, names: dict[int, str], group: list, either: bool) -> QWidget:
        page = QWidget()
        grid = QGridLayout(page)
        grid.setColumnStretch(0, 1)
        grid.setHorizontalSpacing(10)
        both = QComboBox()
        both.addItem(tr("and"), False)
        both.addItem(tr("or"), True)
        both.setCurrentIndex(int(either))
        both.setToolTip(tr("Whether the two conditions above and the two below are both needed"))
        both.currentIndexChanged.connect(self._show)
        rows = []
        for index, value in enumerate(group):
            row = _Condition(names)
            if value is not None:
                row.breaker.setCurrentIndex(row.breaker.findData(value[0]))
                row.position.setCurrentIndex(row.position.findData(value[1]))
                row.active.setChecked(value[2])
            line = 2 * index
            if index == _PAIR:
                grid.addWidget(both, line - 1, 0, Qt.AlignmentFlag.AlignLeft)
            elif index:
                grid.addWidget(QLabel(tr("and")), line - 1, 0)
            grid.addWidget(row.breaker, line, 0)
            grid.addWidget(row.position, line, 1)
            grid.addWidget(row.active, line, 2)
            grid.addWidget(row.now, line, 3)
            # a breaker that is chosen is meant to count
            row.breaker.activated.connect(
                lambda _, row=row: row.active.setChecked(row.breaker.currentData() is not None)
            )
            row.breaker.currentIndexChanged.connect(self._show)
            row.position.currentIndexChanged.connect(self._show)
            row.active.toggled.connect(self._show)
            rows.append(row)
        self.rows.append(rows)
        self.either.append(both)
        return page

    def conditions(self) -> GroupConditions:
        return GroupConditions(
            [[row.value() for row in rows] for rows in self.rows],
            [both.currentData() for both in self.either],
        )

    def _show(self, *_) -> None:
        """What is met with the breakers as they are."""
        if not hasattr(self, "result"):  # the pages are being made
            return
        for rows in self.rows:
            for row in rows:
                value = row.value()
                row.position.setEnabled(value is not None)
                row.active.setEnabled(value is not None)
                text = ""
                if value is not None and value[2]:
                    status = self._diagram.components[value[0]].status
                    met = (status in _CLOSED) == value[1]
                    text = tr("met now" if met else "not met now")
                row.now.setText(text)
        automatic = self.automatic.isChecked()
        chosen = self.conditions().group(self._diagram.components)
        for number in range(self.pages.count()):
            mark = " ✓" if automatic and number + 1 == chosen else ""
            self.pages.setTabText(number, tr(f"Group {number + 1}") + mark)
        self.result.setText(
            tr(f"With the breakers as they are now: group {chosen}") if automatic
            else tr("The group is the one that is chosen in the properties")
        )  # fmt: skip
