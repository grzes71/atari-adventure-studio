"""Small widgets used by several forms."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from ..model import Condition, Project
from ..preview.wheel import ignore_wheel
from .images import color_of

CONDITIONS = {
    "flag": "flaga ustawiona", "not_flag": "flaga nieustawiona", "var_eq": "zmienna równa",
    "var_gt": "zmienna większa niż", "has_item": "przedmiot w ekwipunku", "item_here": "przedmiot w lokacji",
}


class Choice(QComboBox):
    """A list of names; a chosen name that no longer exists stays visible."""

    chosen = Signal(str)

    def __init__(self):
        super().__init__(sizeAdjustPolicy=QComboBox.AdjustToMinimumContentsLengthWithIcon, minimumContentsLength=8)
        ignore_wheel(self)
        self.textActivated.connect(self.chosen)

    def show_names(self, names: list[str], current: str) -> None:
        names = names if current in names else [*names, current]
        with QSignalBlocker(self):
            if [self.itemText(n) for n in range(self.count())] != names:
                self.clear()
                self.addItems(names)
            self.setCurrentIndex(names.index(current))


def names_for(kind: str, project: Project) -> list[str]:
    if kind in ("flag", "not_flag"):
        return list(project.config.flags)
    return list(project.config.vars if kind in ("var_eq", "var_gt") else project.items)


def describe(conditions: list[Condition]) -> str:
    parts = []
    for condition in conditions:
        value = condition.value
        parts.append(f"{CONDITIONS[condition.kind]} {value if isinstance(value, str) else ' '.join(map(str, value))}")
    return " i ".join(parts) or "zawsze"


class ConditionRow(QWidget):
    edited = Signal()
    removed = Signal()

    def __init__(self, condition: Condition, project: Project):
        super().__init__()
        self.project = project
        self.kind = Choice()
        kinds = [text for kind, text in CONDITIONS.items() if names_for(kind, project)]
        self.kind.show_names(kinds, CONDITIONS[condition.kind])
        self.name = Choice()
        self.number = QSpinBox(maximum=255)
        ignore_wheel(self.number)
        remove = QToolButton(text="✕", toolTip="Usuń warunek")
        first, second = QHBoxLayout(), QHBoxLayout()
        first.addWidget(self.kind, 1)
        first.addWidget(remove)
        second.addWidget(self.name, 1)
        second.addWidget(self.number)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 4)
        layout.addLayout(first)
        layout.addLayout(second)
        self._show_value(condition)
        self.kind.chosen.connect(self._change_kind)
        self.name.chosen.connect(self.edited)
        self.number.valueChanged.connect(self.edited)
        remove.clicked.connect(self.removed)

    def _show_value(self, condition: Condition) -> None:
        name, number = condition.value if condition.kind.startswith("var") else (condition.value, 0)
        self.name.show_names(names_for(condition.kind, self.project), name)
        with QSignalBlocker(self.number):
            self.number.setValue(number)
        self.number.setVisible(condition.kind.startswith("var"))

    @property
    def _kind(self) -> str:
        return next(kind for kind, text in CONDITIONS.items() if text == self.kind.currentText())

    def _change_kind(self) -> None:
        names = names_for(self._kind, self.project)
        name = self.name.currentText()
        self.name.show_names(names, name if name in names else names[0])
        self.number.setVisible(self._kind.startswith("var"))
        self.edited.emit()

    @property
    def value(self) -> Condition:
        kind, name = self._kind, self.name.currentText()
        return Condition(**{kind: (name, self.number.value()) if kind.startswith("var") else name})


class ConditionList(QWidget):
    """All of these conditions must hold."""

    edited = Signal()

    def __init__(self):
        super().__init__()
        self.project: Project | None = None
        self.rows: list[ConditionRow] = []
        self.always = QLabel("zawsze")
        self.add = QPushButton("Dodaj warunek")
        self.add.clicked.connect(self._add)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.addWidget(self.always)
        self._layout.addWidget(self.add)
        self._names = None

    @property
    def value(self) -> list[Condition]:
        return [row.value for row in self.rows]

    def show_value(self, conditions: list[Condition], project: Project) -> None:
        names = [names_for(kind, project) for kind in ("flag", "var_eq", "has_item")]
        if self.value == conditions and names == self._names:
            return  # most likely our own change: keep the widgets and the focus
        self.project, self._names = project, names
        self._show(conditions)
        self.add.setEnabled(any(names))
        self.add.setToolTip("" if any(names) else "Projekt nie ma jeszcze flag, zmiennych ani przedmiotów")

    def _show(self, conditions: list[Condition]) -> None:
        for row in self.rows:
            self._layout.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.rows = []
        for condition in conditions:
            row = ConditionRow(condition, self.project)
            row.edited.connect(self.edited)
            row.removed.connect(lambda row=row: self._remove(row))
            self.rows.append(row)
            self._layout.insertWidget(len(self.rows), row)
        self.always.setVisible(not conditions)

    def _add(self) -> None:
        kind = next(kind for kind in CONDITIONS if names_for(kind, self.project))
        name = names_for(kind, self.project)[0]
        self._show([*self.value, Condition(**{kind: (name, 0) if kind.startswith("var") else name})])
        self.edited.emit()

    def _remove(self, row: ConditionRow) -> None:
        self._show([other.value for other in self.rows if other is not row])
        self.edited.emit()


class ColorGrid(QWidget):
    """All colours of the Atari: 16 hues down, 8 luminances across."""

    chosen = Signal(int)
    SIDE = 26

    def __init__(self, current: int):
        super().__init__(mouseTracking=True)
        self.current = current & 254

    def sizeHint(self) -> QSize:
        return QSize(8 * self.SIDE, 16 * self.SIDE)

    minimumSizeHint = sizeHint

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        for number in range(0, 256, 2):
            x, y = (number & 15) // 2 * self.SIDE, (number >> 4) * self.SIDE
            painter.fillRect(x, y, self.SIDE, self.SIDE, color_of(number))
            if number == self.current:
                painter.setPen(QPen(Qt.white, 3))
                painter.drawRect(x + 2, y + 2, self.SIDE - 5, self.SIDE - 5)
                painter.setPen(QPen(Qt.black, 1))
                painter.drawRect(x + 4, y + 4, self.SIDE - 9, self.SIDE - 9)

    def _number(self, event) -> int | None:
        x, y = (int(part) // self.SIDE for part in event.position().toTuple())
        return y * 16 + x * 2 if 0 <= x < 8 and 0 <= y < 16 else None

    def mouseMoveEvent(self, event) -> None:
        number = self._number(event)
        self.setToolTip("" if number is None else f"{number} (${number:02X})")

    def mousePressEvent(self, event) -> None:
        number = self._number(event)
        if number is not None and event.button() == Qt.LeftButton:
            self.chosen.emit(number)


class ColorButton(QPushButton):
    chosen = Signal(int)

    def __init__(self):
        super().__init__()
        self.color = 0
        self.clicked.connect(self._pick)

    def show_color(self, color: int) -> None:
        self.color = color
        text = "black" if color & 15 >= 8 else "white"
        self.setStyleSheet(f"background: {color_of(color).name()}; color: {text}; padding: 3px; border: 1px solid #555;")
        self.setText(f"{color} (${color:02X})")

    def _pick(self) -> None:
        dialog = QDialog(self.window(), windowTitle="Wybierz kolor")
        grid = ColorGrid(self.color)
        QVBoxLayout(dialog).addWidget(grid)
        grid.chosen.connect(self.chosen)
        grid.chosen.connect(dialog.accept)
        dialog.exec()
