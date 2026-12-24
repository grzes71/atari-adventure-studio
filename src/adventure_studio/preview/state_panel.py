"""The game's state next to the picture."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QGroupBox, QLabel, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from ..game_state import INVENTORY_NAME, GameState
from ..model import Project

NOWHERE_NAME = "nigdzie"
MODE_NAMES = {
    "LOADING": "gra pracuje", "IDLE": "czeka na ruch", "WALKING": "bohater idzie",
    "TEXT": "tekst", "DIALOG": "rozmowa", "ENDED": "koniec gry",
}
HIGHLIGHT_UPDATES = 8  # how long a change stays marked


class StatePanel(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMinimumWidth(260)
        self.setFocusPolicy(Qt.NoFocus)
        self.room = self.mode = self.hero = QLabel()
        self.flags: dict[str, QCheckBox] = {}
        self.vars: dict[str, QSpinBox] = {}
        self.items: dict[str, QComboBox] = {}
        self._last: GameState | None = None
        self._marked: dict[QWidget, int] = {}

    def set_project(self, project: Project) -> None:
        """Build the controls for the names in the project."""
        self._last, self._marked = None, {}
        content = QWidget()
        layout = QVBoxLayout(content)
        self.room, self.mode, self.hero = QLabel(), QLabel(), QLabel()
        self._group(layout, "Gra", {"Lokacja": self.room, "Tryb": self.mode, "Bohater": self.hero})

        self.flags = {name: QCheckBox() for name in project.config.flags}
        self._group(layout, "Flagi", self.flags)

        self.vars = {name: QSpinBox(maximum=255) for name in project.config.vars}
        self._group(layout, "Zmienne", self.vars)

        self.items = {name: QComboBox() for name in project.items}
        for box in self.items.values():
            box.addItems([NOWHERE_NAME, INVENTORY_NAME, *project.rooms])
        self._group(layout, "Przedmioty", self.items)

        for control in [*self.flags.values(), *self.vars.values(), *self.items.values()]:
            control.setEnabled(False)
        layout.addStretch()
        self.setWidget(content)

    def _group(self, layout: QVBoxLayout, title: str, rows: dict[str, QWidget]) -> None:
        if not rows:
            return
        group = QGroupBox(title)
        form = QFormLayout(group)
        for name, widget in rows.items():
            form.addRow(name, widget)
        layout.addWidget(group)

    def show_state(self, state: GameState) -> None:
        self.room.setText(state.room or "")
        self.mode.setText(MODE_NAMES[state.mode])
        x, y = state.hero
        self.hero.setText(f"{x}, {y} (kolumna {x // 4}, wiersz {y // 8})")
        for controls, values, old in (
            (self.flags, state.flags, self._last and self._last.flags),
            (self.vars, state.vars, self._last and self._last.vars),
            (self.items, state.items, self._last and self._last.items),
        ):
            for name, control in controls.items():
                if old is None or old[name] != values[name]:
                    self._set(control, values[name])
                    if old is not None:
                        self._marked[control] = HIGHLIGHT_UPDATES
        self._last = state
        self._show_marks()

    def _set(self, control: QWidget, value) -> None:
        control.blockSignals(True)
        if isinstance(control, QCheckBox):
            control.setChecked(value)
        elif isinstance(control, QSpinBox):
            control.setValue(value)
        else:
            control.setCurrentText(NOWHERE_NAME if value is None else value)
        control.blockSignals(False)

    def _show_marks(self) -> None:
        for control, left in list(self._marked.items()):
            if left == HIGHLIGHT_UPDATES:
                control.setStyleSheet("background: #f2c14e; color: black;")
            elif left == 0:
                control.setStyleSheet("")
                del self._marked[control]
                continue
            self._marked[control] = left - 1
