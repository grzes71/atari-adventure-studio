"""What a rule or a script does: a list of actions and a form for the selected one."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton, QSpinBox, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..model import SCREEN_COLUMNS, SCREEN_ROWS, Action, Condition, Project, contains
from ..picture import TILE_HEIGHT, TILE_WIDTH, room_picture
from ..preview.wheel import ignore_wheel
from .images import to_image
from .widgets import Ask, Choice, ConditionList, NameChoice, NewName, TextField, ask_new, describe, follow

ACTIONS = {
    "say": "Powiedz", "set_flag": "Ustaw flagę", "clear_flag": "Wyczyść flagę", "set_var": "Ustaw zmienną",
    "add_var": "Dodaj do zmiennej", "take": "Weź przedmiot", "drop": "Połóż przedmiot tutaj",
    "remove_item": "Usuń przedmiot", "goto_room": "Zmień lokację", "dialog": "Zacznij dialog",
    "sound": "Zagraj dźwięk",
    "walk": "Idź do punktu", "anim": "Odtwórz animację", "wait": "Czekaj", "if": "Jeśli", "end_game": "Zakończ grę",
}
NAMED = {"set_flag": "flags", "clear_flag": "flags", "set_var": "vars", "add_var": "vars", "take": "items",
         "drop": "items", "remove_item": "items", "dialog": "dialogs",
         "sound": "sounds"}  # actions about a name of this kind
BRANCHES = {"then": "wtedy", "else": "w przeciwnym razie"}
FRAMES = 50  # a second

Path = tuple[int | str, ...]  # numbers in lists and the branches of "if" between them


def names_in(kind: str, project: Project, room: str) -> list[str]:
    if kind == "dialogs":
        return [name for name, dialog in project.dialogs.items() if dialog.room == room]
    return list({"flags": project.config.flags, "vars": project.config.vars, "items": project.items,
                 "sounds": project.sounds}[kind])


def describe_action(action: Action) -> str:
    kind = action.kind.rstrip("_")
    value, label = action.value, ACTIONS[kind]
    if kind in ("say", "end_game"):
        value = value if value.startswith("@") else f"„{' '.join(value.split())}”"
    elif kind == "if":
        value = describe(value)
    elif kind in ("set_var", "add_var"):
        value = f"{value[0]} {'=' if kind == 'set_var' else '+' if value[1] >= 0 else '−'} {abs(value[1])}"
    elif kind == "goto_room":
        value = value.room
    elif kind == "walk":
        value = f"{value[0]}, {value[1]}"
    elif kind == "anim":
        value = f"{'bohater' if not value.actor else f'postać {value.actor}'}, {value.anim}"
    elif kind == "wait":
        value = f"{value / FRAMES:g} s".replace(".", ",")
    return f"{label}: {value}"


def dump(actions: list[Action]) -> list[dict]:
    return [action.model_dump(mode="json", by_alias=True, exclude_unset=True) for action in actions]


def _middle(project: Project, room: str) -> list[int]:
    if room not in project.rooms:
        return [0, 0]
    x1, y1, x2, y2 = project.rooms[room].walk[0]
    return [(x1 + x2) // 2, (y1 + y2) // 2]


class CellPicker(QDialog):
    """The picture of a room where a cell in a walk area can be clicked."""

    SIDE = 24

    def __init__(self, project: Project, room: str, cell: tuple[int, int], parent=None):
        super().__init__(parent, windowTitle=f"Wskaż miejsce: {room}")
        self.areas, self.cell = project.rooms[room].walk, tuple(cell)
        self._image = to_image(room_picture(project, room, {}), SCREEN_COLUMNS * TILE_WIDTH, SCREEN_ROWS * TILE_HEIGHT)
        self.setFixedSize(QSize(SCREEN_COLUMNS * self.SIDE, SCREEN_ROWS * self.SIDE))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.drawImage(self.rect(), self._image)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 90))
        side = self.SIDE
        for x1, y1, x2, y2 in self.areas:
            area = QRect(x1 * side, y1 * side, (x2 - x1 + 1) * side, (y2 - y1 + 1) * side)
            painter.fillRect(area, QColor(80, 200, 120, 90))
        painter.setPen(QPen(Qt.white, 3))
        painter.drawRect(self.cell[0] * side, self.cell[1] * side, side, side)

    def mousePressEvent(self, event) -> None:
        cell = tuple(int(part) // self.SIDE for part in event.position().toTuple())
        if contains(self.areas, cell):
            self.cell = cell
            self.accept()


class Form(QWidget):
    """The fields of one action; `changed` sends its new value, the undo merge key and a new name."""

    changed = Signal(object, str, object)

    def __init__(self, kind: str, ask: Ask):
        super().__init__()
        self.kind, self.ask = kind, ask
        self.project: Project | None = None
        self.room = ""
        self.fields = QFormLayout(self)
        self.fields.setContentsMargins(0, 0, 0, 0)
        self.build()

    def build(self) -> None:
        raise NotImplementedError

    def show_value(self, value) -> None:
        raise NotImplementedError

    def load(self, value, project: Project, room: str) -> None:
        self.project, self.room = project, room
        self.show_value(value)

    def number(self, low: int, high: int) -> QSpinBox:
        box = QSpinBox(minimum=low, maximum=high)
        ignore_wheel(box)
        return box


class NameForm(Form):
    """A name, and for a variable also a number."""

    def build(self) -> None:
        self.name = NameChoice(self.ask)
        self.name.picked.connect(self._send)
        self.fields.addRow(ACTIONS[self.kind], self.name)
        self.value = None
        if NAMED[self.kind] == "vars":
            self.value = self.number(-128, 127) if self.kind == "add_var" else self.number(0, 255)
            self.value.valueChanged.connect(lambda _: self._send(self.name.currentText(), None, "number"))
            self.fields.addRow("Liczba", self.value)

    def _send(self, name: str, new: NewName | None, merge: str = "") -> None:
        self.changed.emit([name, self.value.value()] if self.value else name, merge, new)

    def show_value(self, value) -> None:
        kind = NAMED[self.kind]
        name = value[0] if self.value else value
        self.name.show_kind(kind, names_in(kind, self.project, self.room), name, self.room)
        if self.value:
            with QSignalBlocker(self.value):
                self.value.setValue(value[1])


class TextForm(Form):
    def build(self) -> None:
        self.text = TextField()
        self.text.edited.connect(lambda: self.changed.emit(self.text.value, "text", None))
        self.fields.addRow(ACTIONS[self.kind], self.text)

    def show_value(self, value) -> None:
        self.text.show_value(value, self.project)


class WaitForm(Form):
    def build(self) -> None:
        self.frames, self.seconds = self.number(0, 255), QLabel()
        self.frames.valueChanged.connect(lambda value: self.changed.emit(value, "wait", None))
        self.fields.addRow("Klatki", self.frames)
        self.fields.addRow("", self.seconds)

    def show_value(self, value) -> None:
        with QSignalBlocker(self.frames):
            self.frames.setValue(value)
        self.seconds.setText(f"{value / FRAMES:.2f} s w systemie PAL".replace(".", ","))


class CellForm(Form):
    """A place to walk to, in this room or in another one."""

    def build(self) -> None:
        self.target = Choice()
        self.target.chosen.connect(self._change_room)
        if self.kind == "goto_room":
            self.fields.addRow("Lokacja", self.target)
        self.column, self.row = self.number(0, SCREEN_COLUMNS - 1), self.number(0, SCREEN_ROWS - 1)
        cells = QHBoxLayout()
        for box in (self.column, self.row):
            box.valueChanged.connect(lambda _: self._send([self.column.value(), self.row.value()], "cell"))
            cells.addWidget(box)
        self.pick = QPushButton("Wskaż na ekranie…")
        self.pick.clicked.connect(self._pick)
        cells.addWidget(self.pick, 1)
        self.fields.addRow("Kolumna, wiersz", cells)
        self.outside = QLabel("To miejsce leży poza strefami ruchu.")
        self.fields.addRow("", self.outside)

    @property
    def _room(self) -> str:
        return self.target.currentText() if self.kind == "goto_room" else self.room

    def _send(self, cell: list[int], merge: str = "") -> None:
        value = {"room": self._room, "at": cell} if self.kind == "goto_room" else cell
        self.changed.emit(value, merge, None)

    def _change_room(self, room: str) -> None:
        self._send(_middle(self.project, room))

    def make_picker(self) -> CellPicker:
        return CellPicker(self.project, self._room, (self.column.value(), self.row.value()), self.window())

    def _pick(self) -> None:
        if self._room not in self.project.rooms:
            return
        picker = self.make_picker()
        if picker.exec():
            self._send(list(picker.cell))

    def show_value(self, value) -> None:
        cell = value["at"] if self.kind == "goto_room" else value
        if self.kind == "goto_room":
            self.target.show_names(list(self.project.rooms), value["room"])
        for box, number in zip((self.column, self.row), cell):
            with QSignalBlocker(box):
                box.setValue(number)
        room = self.project.rooms.get(self._room)
        self.outside.setVisible(room is not None and not contains(room.walk, tuple(cell)))


class AnimForm(Form):
    def build(self) -> None:
        self.actor, self.anim = Choice(), Choice()
        self.actor.chosen.connect(lambda _: self._change_actor())
        self.anim.chosen.connect(lambda name: self.changed.emit({"actor": self._actor, "anim": name}, "", None))
        self.fields.addRow("Postać", self.actor)
        self.fields.addRow("Animacja", self.anim)

    @property
    def _actor(self) -> int:
        return int(self.actor.currentText()[0])

    def _sprites(self) -> dict[int, str]:
        npcs = self.project.rooms[self.room].npcs if self.room in self.project.rooms else []
        return {0: self.project.config.hero.sprite, **{npc.actor: npc.sprite for npc in npcs}}

    def _animations(self, actor: int) -> list[str]:
        return list(self.project.sprites.get(self._sprites().get(actor, ""), {}))

    def _change_actor(self) -> None:
        names, current = self._animations(self._actor), self.anim.currentText()
        if names:
            name = current if current in names else names[0]
            self.changed.emit({"actor": self._actor, "anim": name}, "", None)

    def show_value(self, value) -> None:
        texts = {number: f"{number}: {sprite}" for number, sprite in sorted(self._sprites().items())}
        self.actor.show_names(list(texts.values()), texts.get(value["actor"], f"{value['actor']}: (brak postaci)"))
        self.anim.show_names(self._animations(value["actor"]), value["anim"])


class IfForm(Form):
    def build(self) -> None:
        self.conditions = ConditionList(self.ask)
        self.conditions.edited.connect(self._send)
        self.fields.addRow("Jeśli", self.conditions)

    def _send(self) -> None:
        value = [one.model_dump(mode="json", exclude_unset=True) for one in self.conditions.value]
        self.changed.emit(value, "if", self.conditions.new)

    def show_value(self, value) -> None:
        self.conditions.show_value([Condition.model_validate(one) for one in value], self.project)


FORMS = {"say": TextForm, "end_game": TextForm, "wait": WaitForm, "walk": CellForm, "goto_room": CellForm,
         "anim": AnimForm, "if": IfForm} | dict.fromkeys(NAMED, NameForm)


class ActionList(QWidget):
    """Actions in the order in which they run; "Jeśli" holds two lists of its own.

    While `edited` is sent, `new` is a name to add to the project and `merge` tells which
    changes in a row are one undo step.
    """

    edited = Signal()
    selected = Signal()

    def __init__(self, ask: Ask, rows: int = 8):
        super().__init__()
        self.ask = ask
        self.new: NewName | None = None
        self.merge = ""
        self.project: Project | None = None
        self.room, self.exiting = "", False
        self._data: list[dict] = []
        self.form: Form | None = None
        self._form_key = None
        self.tree = QTreeWidget(headerHidden=True)
        self.tree.setMinimumHeight(self.fontMetrics().lineSpacing() * rows)
        self.tree.currentItemChanged.connect(lambda *_: self._chosen())
        self.add_menu = QMenu(self)
        self.add_menu.aboutToShow.connect(self._fill_menu)
        self.add_button = QPushButton("Dodaj akcję")
        self.add_button.setMenu(self.add_menu)
        self.up, self.down, self.delete = QPushButton("Wyżej"), QPushButton("Niżej"), QPushButton("Usuń")
        self.up.clicked.connect(lambda: self._move(-1))
        self.down.clicked.connect(lambda: self._move(1))
        self.delete.clicked.connect(self._delete)
        buttons = QGridLayout()
        for column, button in enumerate((self.add_button, self.up, self.down, self.delete)):
            buttons.addWidget(button, 0, column)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.addWidget(self.tree, 1)
        self._layout.addLayout(buttons)

    # --- the value -----------------------------------------------------------

    @property
    def value(self) -> list[Action]:
        return [Action.model_validate(action) for action in self._data]

    def show_value(self, actions: list[Action], project: Project, room: str, exiting: bool = False,
                   same: bool = True) -> None:
        """`same` is false for the actions of another rule: nothing stays selected then."""
        self.project, self.room, self.exiting = project, room, exiting
        data = dump(actions)
        path = self.path if same else ()
        if data != self._data or not same:
            path = _follow(self._data, data, path)
            self._data = data
            self._fill(path)
        self._show_form()

    def _change(self, data: list[dict], select: Path, merge: str = "", new: NewName | None = None) -> None:
        self._data = data
        self._fill(select)
        self._show_form()
        self.new, self.merge = new, merge
        self.edited.emit()
        self.new, self.merge = None, ""

    # --- the tree ------------------------------------------------------------

    @property
    def path(self) -> Path:
        item = self.tree.currentItem()
        return item.data(0, Qt.UserRole) if item else ()

    def select(self, path: Path) -> None:
        self.tree.setCurrentItem(self._items.get(path))

    def _fill(self, select: Path) -> None:
        self._items: dict[Path, QTreeWidgetItem] = {}

        def add(parent, actions: list[dict], start: Path) -> None:
            for number, action in enumerate(actions):
                path = (*start, number)
                item = self._items[path] = QTreeWidgetItem(parent, [describe_action(Action.model_validate(action))])
                item.setData(0, Qt.UserRole, path)
                if "if" in action:
                    for branch, text in BRANCHES.items():
                        inside = self._items[*path, branch] = QTreeWidgetItem(item, [text])
                        inside.setData(0, Qt.UserRole, (*path, branch))
                        add(inside, action.get(branch, []), (*path, branch))

        with QSignalBlocker(self.tree):
            self.tree.clear()
            add(self.tree, self._data, ())
            self.tree.expandAll()
            self.tree.setCurrentItem(self._items.get(select))

    def _chosen(self) -> None:
        self._show_form()
        self.selected.emit()

    def _show_form(self) -> None:
        path = self.path
        action = _find(self._data, path) if path and isinstance(path[-1], int) else None
        kind = next((kind for kind in ACTIONS if kind in action), None) if action else None
        for button in (self.up, self.down, self.delete):
            button.setEnabled(action is not None)
        if (path, kind) != self._form_key:
            if self.form:
                self._layout.removeWidget(self.form)
                self.form.hide()
                self.form.deleteLater()
                self.form = None
            self._form_key = path, kind
            if kind:
                self.form = FORMS[kind](kind, self.ask)
                self.form.changed.connect(lambda value, merge, new: self._set(path, kind, value, merge, new))
                self._layout.addWidget(self.form)
        if kind:
            self.form.load(action[kind], self.project, self.room)

    def _set(self, path: Path, kind: str, value, merge: str, new: NewName | None) -> None:
        data = _copy(self._data)
        _find(data, path)[kind] = value
        self._change(data, path, f"{merge}-{path}" if merge else "", new)

    # --- the buttons ---------------------------------------------------------

    def _fill_menu(self) -> None:
        self.add_menu.clear()
        for kind, text in ACTIONS.items():
            if not (self.exiting and kind == "goto_room"):  # the engine is already changing rooms
                self.add_menu.addAction(text).triggered.connect(lambda _=False, kind=kind: self.add(kind))

    def add(self, kind: str) -> None:
        """Put a new action after the selected one."""
        new = None
        if kind in NAMED:
            names = names_in(NAMED[kind], self.project, self.room)
            if not names:
                taken = list(self.project.dialogs) if kind == "dialog" else []
                new = ask_new(self.ask, NAMED[kind], taken, self.room)
                if new is None:
                    return
            name = new.name if new else names[0]
            value = [name, 1] if NAMED[kind] == "vars" else name
        elif kind == "goto_room":
            room = next((room for room in self.project.rooms if room != self.room), self.room)
            value = {"room": room, "at": _middle(self.project, room)}
        else:
            value = {"say": "", "end_game": "Koniec.", "wait": FRAMES, "if": [],
                     "walk": _middle(self.project, self.room),
                     "anim": {"actor": 0, "anim": self.project.config.hero.walk}}[kind]
        action = {kind: value, "then": []} if kind == "if" else {kind: value}
        path, data = self.path or (len(self._data) - 1,), _copy(self._data)
        if isinstance(path[-1], str):  # a branch of "Jeśli"
            inside = _find(data, path[:-1]).setdefault(path[-1], [])
            inside.append(action)
            path = (*path, len(inside) - 1)
        else:
            path = (*path[:-1], path[-1] + 1)
            _list(data, path).insert(path[-1], action)
        self._change(data, path, "", new)
        if isinstance(self.form, TextForm):
            self.form.text.edit.setFocus()

    def _delete(self) -> None:
        path, data = self.path, _copy(self._data)
        actions = _list(data, path)
        del actions[path[-1]]
        left = len(actions)
        _tidy(data, path)
        self._change(data, (*path[:-1], min(path[-1], left - 1)) if left else path[:-1])

    def _move(self, step: int) -> None:
        """Up or down as on the screen, also into the branches of "Jeśli" and out of them."""
        data = _copy(self._data)
        path = _moved(data, self.path, step)
        if path:
            self._change(data, path)


def _copy(data):
    if isinstance(data, dict):
        return {key: _copy(value) for key, value in data.items()}
    return [_copy(value) for value in data] if isinstance(data, list) else data


def _follow(old: list[dict], new: list[dict], path: Path) -> Path:
    """Where the action is after a change made elsewhere; an empty path when it is gone."""
    if not path:
        return ()
    row = follow(old, new, path[0])
    if row is None or next(iter(old[path[0]])) != next(iter(new[row])):
        return ()
    if len(path) == 1:
        return (row,)
    branch = path[1]
    inside = _follow(old[path[0]].get(branch, []), new[row].get(branch, []), path[2:])
    return (row, branch, *inside) if inside or len(path) == 2 else ()


def _find(data, path: Path):
    for part in path:
        data = data.get(part, []) if isinstance(part, str) else data[part]
    return data


def _list(data: list[dict], path: Path) -> list[dict]:
    """The list that holds the action, made when the branch is not in the file."""
    if len(path) == 1:
        return data
    return _find(data, path[:-2]).setdefault(path[-2], [])


def _tidy(data: list[dict], path: Path) -> None:
    """An empty "else" is left out of the file."""
    if len(path) > 1 and path[-2] == "else" and not _list(data, path):
        del _find(data, path[:-2])["else"]


def _moved(data: list[dict], path: Path, step: int) -> Path | None:
    """Move the action by one place; where it is now, or None when there is no way further."""
    actions, number = _list(data, path), path[-1]
    other = number + step
    if 0 <= other < len(actions):
        if "if" in actions[other]:
            action = actions.pop(number)
            holder = actions[other if step < 0 else number]
            branch = "then" if step > 0 else "else"
            inside = holder.setdefault(branch, [])
            inside.insert(0 if step > 0 else len(inside), action)
            target = (*path[:-1], other if step < 0 else number, branch, 0 if step > 0 else len(inside) - 1)
        else:
            actions.insert(other, actions.pop(number))
            target = (*path[:-1], other)
    elif len(path) == 1:
        return None
    else:
        action, branch, holder = actions.pop(number), path[-2], path[:-2]
        if (branch, step) in (("then", 1), ("else", -1)):
            branch = "else" if step > 0 else "then"
            inside = _find(data, holder).setdefault(branch, [])
            inside.insert(0 if step > 0 else len(inside), action)
            target = (*holder, branch, 0 if step > 0 else len(inside) - 1)
        else:
            target = (*holder[:-1], holder[-1] + (step > 0))
            _list(data, target).insert(target[-1], action)
            if step < 0:  # the "if" it came from is one place further now
                path = (*holder[:-1], holder[-1] + 1, *path[-2:])
    _tidy(data, path)
    return target
