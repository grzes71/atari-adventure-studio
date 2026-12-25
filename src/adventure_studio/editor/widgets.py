"""Small widgets used by several forms."""

from __future__ import annotations

from typing import Callable, Iterator, NamedTuple

from pydantic import BaseModel
from PySide6.QtCore import QEvent, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QKeySequence, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit, QPushButton, QSizePolicy, QSpinBox,
    QToolButton, QVBoxLayout, QWidget,
)

from ..assets import NEWLINE, PAGE, TEXT_LINES, TEXT_WIDTH, encode_text
from ..errors import ProjectError
from ..model import Condition, Dialog, DialogNode, Item, Project, Sound, SoundStep
from ..preview.wheel import ignore_wheel
from .images import color_of

BAD_FIELD = "border: 2px solid #c1121f;"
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


NEW_NAMES = {"flags": ("Nowa flaga…", "flaga"), "vars": ("Nowa zmienna…", "zmienna"),
             "items": ("Nowy przedmiot…", "przedmiot"), "dialogs": ("Nowy dialog…", "dialog"),
             "sounds": ("Nowy dźwięk…", "dzwiek")}
KIND_OF = {"flag": "flags", "not_flag": "flags", "var_eq": "vars", "var_gt": "vars", "has_item": "items",
           "item_here": "items"}  # what a condition asks about
Ask = Callable[[str, str], "str | None"]  # a title and a suggestion -> a name


class NewName(NamedTuple):
    """Something to add to the project together with its first use."""

    kind: str
    name: str
    content: object


def new_content(kind: str, room: str = ""):
    if kind == "items":
        return Item(name="Nowy", start=None)
    if kind == "dialogs":
        return Dialog(room=room, start="start", nodes={"start": DialogNode(text="Witaj.")})
    if kind == "sounds":
        return Sound(steps=[SoundStep(tone="pure", pitch=60, volume=10, frames=10)])
    return 0 if kind == "vars" else None


def ask_new(ask: Ask, kind: str, taken: list[str], room: str = "") -> NewName | None:
    title, base = NEW_NAMES[kind]
    number, name = 2, base
    while name in taken:
        number, name = number + 1, f"{base}{number}"
    name = ask(title.rstrip("…"), name)
    return None if name is None else NewName(kind, name, new_content(kind, room))


class NameChoice(Choice):
    """A list of the project's names that can also make a new one."""

    picked = Signal(str, object)  # the name and, when it is new, what to add

    def __init__(self, ask: Ask | None = None):
        super().__init__()
        self.ask, self._kind, self._names, self._current, self._room = ask, "", [], "", ""
        self.chosen.connect(self._pick)

    def show_kind(self, kind: str, names: list[str], current: str, room: str = "") -> None:
        self._kind, self._names, self._current, self._room = kind, names, current, room
        names = names if current in names else [*names, current]
        self.show_names([*names, NEW_NAMES[kind][0]] if self.ask else names, current)

    def _pick(self, text: str) -> None:
        new = None
        if self.ask and text == NEW_NAMES[self._kind][0]:
            new = ask_new(self.ask, self._kind, self._names, self._room)
            text = new.name if new else self._current
        self.show_kind(self._kind, self._names, text, self._room)
        if new or text in self._names:
            self.picked.emit(text, new)


def describe(conditions: list[Condition]) -> str:
    parts = []
    for condition in conditions:
        value = condition.value
        parts.append(f"{CONDITIONS[condition.kind]} {value if isinstance(value, str) else ' '.join(map(str, value))}")
    return " i ".join(parts) or "zawsze"


class ConditionRow(QWidget):
    edited = Signal()
    removed = Signal()

    def __init__(self, condition: Condition, project: Project, ask: Ask | None = None):
        super().__init__()
        self.project, self.ask = project, ask
        self.new: NewName | None = None
        self.kind = Choice()
        kinds = [text for kind, text in CONDITIONS.items() if ask or names_for(kind, project)]
        self.kind.show_names(kinds, CONDITIONS[condition.kind])
        self._shown_kind = condition.kind
        self.name = NameChoice(ask)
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
        self.name.picked.connect(self._pick)
        self.number.valueChanged.connect(self.edited)
        remove.clicked.connect(self.removed)

    def _show_value(self, condition: Condition) -> None:
        name, number = condition.value if condition.kind.startswith("var") else (condition.value, 0)
        self.name.show_kind(KIND_OF[condition.kind], names_for(condition.kind, self.project), name)
        with QSignalBlocker(self.number):
            self.number.setValue(number)
        self.number.setVisible(condition.kind.startswith("var"))

    @property
    def _kind(self) -> str:
        return next(kind for kind, text in CONDITIONS.items() if text == self.kind.currentText())

    def _pick(self, _name: str, new: NewName | None) -> None:
        self.new = new
        self.edited.emit()
        self.new = None

    def _change_kind(self) -> None:
        kind = self._kind
        names, name = names_for(kind, self.project), self.name.currentText()
        new = None
        if not names:
            new = ask_new(self.ask, KIND_OF[kind], [])
            if new is None:
                self.kind.setCurrentText(CONDITIONS[self._shown_kind])
                return
            name = new.name
        elif name not in names:
            name = names[0]
        self._shown_kind = kind
        self.name.show_kind(KIND_OF[kind], names, name)
        self.number.setVisible(kind.startswith("var"))
        self._pick(name, new)

    @property
    def value(self) -> Condition:
        kind, name = self._kind, self.name.currentText()
        return Condition(**{kind: (name, self.number.value()) if kind.startswith("var") else name})


class ConditionList(QWidget):
    """All of these conditions must hold."""

    edited = Signal()

    def __init__(self, ask: Ask | None = None):
        """With `ask` the lists of names also offer a new one; `new` then holds it while `edited` is sent."""
        super().__init__()
        self.ask = ask
        self.new: NewName | None = None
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
        self.add.setEnabled(bool(self.ask) or any(names))
        self.add.setToolTip("" if self.add.isEnabled() else "Projekt nie ma jeszcze flag, zmiennych ani przedmiotów")

    def _show(self, conditions: list[Condition]) -> None:
        for row in self.rows:
            self._layout.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.rows = []
        for condition in conditions:
            row = ConditionRow(condition, self.project, self.ask)
            row.edited.connect(lambda row=row: self._send(row.new))
            row.removed.connect(lambda row=row: self._remove(row))
            self.rows.append(row)
            self._layout.insertWidget(len(self.rows), row)
        self.always.setVisible(not conditions)

    def _send(self, new: NewName | None = None) -> None:
        self.new = new
        self.edited.emit()
        self.new = None

    def _add(self) -> None:
        kind = next((kind for kind in CONDITIONS if names_for(kind, self.project)), None)
        new = None
        if kind is None:
            kind, new = "flag", ask_new(self.ask, "flags", [])
            if new is None:
                return
        name = new.name if new else names_for(kind, self.project)[0]
        self._show([*self.value, Condition(**{kind: (name, 0) if kind.startswith("var") else name})])
        self._send(new)

    def _remove(self, row: ConditionRow) -> None:
        self._show([other.value for other in self.rows if other is not row])
        self._send()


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


def follow(old: list, new: list, row: int) -> int | None:
    """Where the element of a list is after a change made elsewhere, such as an undo; None when it is gone."""
    if not 0 <= row < len(old):
        return None
    if len(old) == len(new) and (old[row] == new[row] or old[:row] + old[row + 1 :] == new[:row] + new[row + 1 :]):
        return row  # nothing moved
    if old[:row] + old[row + 1 :] == new:
        return None  # it is this one that was removed, even when another one is just the same
    return new.index(old[row]) if old[row] in new else None


def _strings(data) -> Iterator[str]:
    if isinstance(data, str):
        yield data
    elif isinstance(data, (dict, list)):
        for value in data.values() if isinstance(data, dict) else data:
            yield from _strings(value)


def holders(parts: dict, element: str) -> list:
    """The keys of the parts of a project that hold the name or text; when there are none,
    of those that hold it inside a longer text: a problem may be about one word."""
    strings = {key: list(_strings(part.model_dump(mode="json", by_alias=True, exclude_unset=True)
                                  if isinstance(part, BaseModel) else part)) for key, part in parts.items()}
    return ([key for key, texts in strings.items() if element in texts]
            or [key for key, texts in strings.items() if any(element in text for text in texts)])


class NameField(QLineEdit):
    """A name that changes when it is ready, not at every letter."""

    renamed = Signal(str)

    def __init__(self):
        super().__init__()
        self.shown = ""
        self.editingFinished.connect(self.finish)

    def show_name(self, name: str) -> None:
        self.shown = name
        if self.text() != name:
            self.setText(name)

    def finish(self) -> None:
        text = self.text()
        if text != self.shown:
            self.setText(self.shown)  # it stays when the new name is refused
            self.renamed.emit(text)


def lines_text(count: int, one: str, few: str, many: str) -> str:
    """A Polish noun after a number."""
    if count == 1:
        return f"1 {one}"
    return f"{count} {few if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14) else many}"


class _TextEdit(QPlainTextEdit):
    def __init__(self, rows: int):
        super().__init__(tabChangesFocus=True)
        self.setFixedHeight(self.fontMetrics().lineSpacing() * rows + 14)


class TextField(QWidget):
    """A text of the game: how much room it takes and what cannot be shown."""

    edited = Signal()

    def __init__(self, lines: int = TEXT_LINES, single: bool = False, can_share: bool = True):
        super().__init__()
        self.lines, self.single, self.can_share = lines, single, can_share
        self.project: Project | None = None
        self.edit = QLineEdit() if single else _TextEdit(min(lines, 4))
        self.info = QLabel(wordWrap=True)
        self.shared_menu = QMenu(self)
        self.shared_menu.aboutToShow.connect(self._fill_menu)
        self.shared = QToolButton(text="@", toolTip="Wstaw tekst wspólny", popupMode=QToolButton.InstantPopup)
        self.shared.setMenu(self.shared_menu)
        if not can_share:
            self.shared.hide()
        below = QHBoxLayout()
        below.addWidget(self.info, 1)
        below.addWidget(self.shared)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(self.edit)
        layout.addLayout(below)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self.edit.textChanged.connect(self._typed)
        self.edit.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        """Undo is the window's: every letter is already a change of the document."""
        if event.type() == QEvent.ShortcutOverride and (
                event.matches(QKeySequence.Undo) or event.matches(QKeySequence.Redo)):
            event.ignore()
            return True
        return super().eventFilter(watched, event)

    @property
    def value(self) -> str:
        return self.edit.text() if self.single else self.edit.toPlainText()

    def show_value(self, text: str, project: Project) -> None:
        self.project = project
        if self.value != text:
            with QSignalBlocker(self.edit):
                self.edit.setText(text) if self.single else self.edit.setPlainText(text)
        self._describe()

    def _typed(self) -> None:
        self._describe()
        self.edited.emit()

    def _describe(self) -> None:
        try:
            text, good = self._size(), True
        except ProjectError as error:
            text, good = error.message, False
        self.info.setText(text)
        self.edit.setStyleSheet("" if good else BAD_FIELD)

    def _size(self) -> str:
        text = self.value
        if text.startswith("@"):
            if not self.can_share:
                raise ProjectError("", text, "tu nie można wstawić tekstu wspólnego; @ nie może być na początku")
            if text[1:] not in self.project.texts.shared:
                raise ProjectError("", text, f"brak tekstu wspólnego {text[1:]}")
            shared = self.project.texts.shared[text[1:]]
            if self.single:
                self._check_line(shared)
            return f"wspólny tekst: {shared}"
        if self.single:
            return f"{self._check_line(text)} z {TEXT_WIDTH} znaków"
        encoded = encode_text(text, lines=self.lines)
        lines = 1 + encoded.count(NEWLINE) + encoded.count(PAGE)
        if lines <= self.lines:
            return f"{lines} z {self.lines} wierszy"
        pages = 1 + encoded.count(PAGE)
        return (f"{lines_text(lines, 'wiersz', 'wiersze', 'wierszy')}, "
                f"{lines_text(pages, 'strona', 'strony', 'stron')} po {self.lines}")

    @staticmethod
    def _check_line(text: str) -> int:
        """The length of a text that must fit in one line."""
        encoded = encode_text(text)
        if NEWLINE in encoded or PAGE in encoded:
            raise ProjectError("", text, "tekst musi zmieścić się w jednym wierszu")
        return len(encoded) - 1

    def _fill_menu(self) -> None:
        self.shared_menu.clear()
        for name, text in self.project.texts.shared.items():
            action = self.shared_menu.addAction(f"{name}: {text[:40]}")
            action.triggered.connect(lambda _=False, name=name: self._use_shared(name))
        if not self.project.texts.shared:
            self.shared_menu.addAction("Teksty wspólne dodaje się w „Gra” → „Teksty”").setEnabled(False)

    def _use_shared(self, name: str) -> None:
        self.edit.setText(f"@{name}") if self.single else self.edit.setPlainText(f"@{name}")
