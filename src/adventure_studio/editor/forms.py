"""The panels on the right: what the current layer offers and what its selected item is like."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QSignalBlocker, QSize, Signal
from PySide6.QtWidgets import (
    QFormLayout, QGridLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget,
)

from ..bands import room_bands
from ..errors import ProjectError
from ..model import BAND_COLORS, MAX_BANDS, MAX_STATES, SCREEN_ROWS, ObjectState, Project, Room
from .images import prefab_icon
from .layers import LAYERS, Changes, add_band, move_band, remove_band, usable_prefabs
from .widgets import BAD_FIELD, Ask, Choice, ColorButton, ConditionList, NewName, describe, follow, line_length

HIDDEN = "(ukryty)"
FACING = {"left": "w lewo", "right": "w prawo", "up": "w górę (tyłem do gracza)", "down": "w dół (przodem do gracza)"}


def _place(rect: tuple[int, ...]) -> str:
    x1, y1, x2, y2 = rect
    return f"{x1}, {y1}" if (x1, y1) == (x2, y2) else f"{x1}, {y1} – {x2}, {y2}"


class PrefabList(QListWidget):
    """The prefabs that can be used in the room, with pictures."""

    def __init__(self):
        super().__init__()
        self.setIconSize(QSize(48, 48))
        self.setMinimumHeight(120)
        self._shown = None

    def show_prefabs(self, project: Project, room: str) -> None:
        names, colors = usable_prefabs(project, room), {}
        for band in reversed(room_bands(project, room)):  # the highest one with the charset has the last word
            colors[band.charset] = [*band.colors, project.rooms[room].shared_color]
        shown = [(name, prefab, project.charsets.get(prefab.charset), colors[prefab.charset])
                 for name, prefab in ((name, project.prefabs[name]) for name in names)]
        if shown == self._shown:
            return
        self._shown = shown
        current = self.current
        self.clear()
        for name, _, _, used in shown:
            self.addItem(QListWidgetItem(prefab_icon(project, name, used), name))
        if names:
            self.setCurrentRow(names.index(current) if current in names else 0)

    @property
    def current(self) -> str | None:
        return self.currentItem().text() if self.currentItem() else None


class LayerForm(QWidget):
    """Shows one item of a layer; `edited` carries what was done, the new files, the undo merge key
    and a name to add to the project together with its first use, or None."""

    layer = ""
    hint = ""
    edited = Signal(str, object, str, object)
    refused = Signal(str)
    place = Signal(object, int, int)  # let the user click where to add: function, width, height
    order_text = ("Wyżej", "Niżej")

    def __init__(self, ask: Ask | None = None):
        super().__init__()
        self.ask = ask
        self.project: Project | None = None
        self.room = ""
        self.index: int | None = None
        self.box = QVBoxLayout(self)
        self.build_tools()
        if self.hint:
            self.box.addWidget(QLabel(self.hint, wordWrap=True))
        self.details = QWidget()
        self.fields = QFormLayout(self.details)
        self.fields.setContentsMargins(0, 0, 0, 0)
        self.build_fields()
        self.box.addWidget(self.details)
        self.box.addStretch()

    def build_tools(self) -> None:
        pass

    def build_fields(self) -> None:
        raise NotImplementedError

    def show_item(self, item) -> None:
        raise NotImplementedError

    def show_tools(self) -> None:
        pass

    def load(self, project: Project, room: str, index: int | None) -> None:
        self.project, self.room, self.index = project, room, index
        self.show_tools()
        self.details.setVisible(index is not None)
        if index is not None:
            self.show_item(self.current_item())

    def current_item(self):
        return LAYERS[self.layer].content(self.project, self.room)[self.index]

    # --- helpers for the fields ----------------------------------------------

    def change(self, label: str, change: Callable[[], Changes], merge: str = "", new: NewName | None = None) -> None:
        self.edited.emit(label, change(), merge, new)

    def set_fields(self, label: str, merge: str = "", new: NewName | None = None, **fields) -> None:
        self.change(label, lambda: LAYERS[self.layer].replace(self.project, self.room, self.index, **fields), merge, new)

    def button(self, text: str, slot) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(lambda: slot())
        return button

    def text_field(self, field: str, label: str, check: Callable[[str], str] = lambda text: "") -> QLineEdit:
        """A line of text saved as it is typed; `check` returns why it cannot be."""
        line = QLineEdit()

        def typed(text: str) -> None:
            problem = check(text)
            line.setStyleSheet(BAD_FIELD if problem else "")
            line.setToolTip(problem)
            if not problem:
                self.set_fields(f"zmiana pola {label}", f"{self.layer}-{field}-{self.index}", **{field: text})

        line.textEdited.connect(typed)
        self.fields.addRow(label, line)
        return line

    @staticmethod
    def show_text(line: QLineEdit, text: str) -> None:
        if line.text() != text and not (line.hasFocus() and line.styleSheet()):
            line.setText(text)
        if line.text() == text:
            line.setStyleSheet("")
            line.setToolTip("")

    def check_id(self, text: str) -> str:
        others = [item.id for n, item in enumerate(LAYERS[self.layer].content(self.project, self.room))
                  if n != self.index]
        return "Podaj identyfikator" if not text else "Taki identyfikator już jest" if text in others else ""

    def order_buttons(self, delete: bool = True) -> None:
        grid = QGridLayout()
        for column, (text, step) in enumerate(zip(self.order_text, self.order_steps)):
            grid.addWidget(self.button(text, lambda step=step: self.reorder(step)), 0, column)
        if delete:
            grid.addWidget(self.button("Usuń", lambda: self.delete_requested.emit()), 1, 0, 1, 2)
        self.fields.addRow(grid)

    order_steps = (-1, 1)
    delete_requested = Signal()
    moved = Signal(int)  # the item's new number

    def reorder(self, step: int) -> None:
        index = self.index + step
        if 0 <= index < len(LAYERS[self.layer].content(self.project, self.room)):
            self.change("zmiana kolejności",
                        lambda: LAYERS[self.layer].reorder(self.project, self.room, self.index, step))
            self.moved.emit(index)


class MapForm(LayerForm):
    layer = "map"
    order_text, order_steps = ("Na wierzch", "Pod spód"), (1, -1)
    cut_requested = Signal()

    def build_tools(self) -> None:
        self.prefabs = PrefabList()
        self.insert = self.button("Wstaw prefab", self._insert)
        self.prefabs.itemDoubleClicked.connect(lambda: self._insert())
        self.box.addWidget(self.prefabs)
        self.box.addWidget(self.insert)
        self.cut = self.button("Nowy prefab z fragmentu tła…", lambda: self.cut_requested.emit())
        self.box.addWidget(self.cut)

    def show_tools(self) -> None:
        self.prefabs.show_prefabs(self.project, self.room)
        self.insert.setEnabled(self.prefabs.count() > 0)

    def _insert(self) -> None:
        name = self.prefabs.current
        if name:
            prefab = self.project.prefabs[name]
            self.place.emit(lambda cell: LAYERS[self.layer].add(self.project, self.room, name, cell),
                            prefab.width, prefab.height)

    def build_fields(self) -> None:
        self.where = QLabel()
        self.prefab = Choice()
        self.prefab.chosen.connect(self._change_prefab)
        self.fields.addRow("Prefab", self.prefab)
        self.fields.addRow("Miejsce", self.where)
        self.order_buttons()

    def _change_prefab(self, name: str) -> None:
        layer, item = LAYERS["map"], self.current_item()
        content = list(layer.content(self.project, self.room))
        added = layer.add(self.project, self.room, name, item.at)[f"rooms/{self.room}.json"].map[-1]
        content[self.index] = added
        self.change("zmiana prefabu", lambda: layer.update(self.project, self.room, content))

    def show_item(self, item) -> None:
        self.prefab.show_names(usable_prefabs(self.project, self.room), item.prefab)
        self.where.setText(_place((*item.at, *item.at)))


class ObjectForm(LayerForm):
    layer = "objects"
    hint = "Obiekt pokazuje pierwszy stan, którego warunek jest spełniony."
    state_shown = Signal(str, int)

    def build_tools(self) -> None:
        self.prefabs = PrefabList()
        self.insert = self.button("Wstaw obiekt", self._insert)
        self.prefabs.itemDoubleClicked.connect(lambda: self._insert())
        self.box.addWidget(self.prefabs)
        self.box.addWidget(self.insert)

    show_tools = MapForm.show_tools
    _insert = MapForm._insert

    def build_fields(self) -> None:
        self.id = self.text_field("id", "Identyfikator", self.check_id)
        self.where = QLabel()
        self.fields.addRow("Miejsce", self.where)
        self.states = QListWidget(maximumHeight=110)
        self.states.currentRowChanged.connect(self._show_state)
        self.fields.addRow("Stany", self.states)
        buttons = QGridLayout()
        self.add_state = self.button("Dodaj stan", self._add_state)
        self.remove_state = self.button("Usuń stan", self._remove_state)
        buttons.addWidget(self.add_state, 0, 0)
        buttons.addWidget(self.remove_state, 0, 1)
        buttons.addWidget(self.button("Stan wyżej", lambda: self._move_state(-1)), 1, 0)
        buttons.addWidget(self.button("Stan niżej", lambda: self._move_state(1)), 1, 1)
        self.fields.addRow(buttons)
        self.prefab = Choice()
        self.prefab.chosen.connect(
            lambda name: self._set_state("zmiana prefabu stanu", prefab=None if name == HIDDEN else name))
        self.fields.addRow("Prefab stanu", self.prefab)
        self.conditions = ConditionList(self.ask)
        self.conditions.edited.connect(
            lambda: self._set_state("zmiana warunków", f"state-if-{self.index}-{self.states.currentRow()}",
                                    self.conditions.new, conditions=self.conditions.value))
        self.fields.addRow("Gdy", self.conditions)
        self.fields.addRow(self.button("Usuń obiekt", lambda: self.delete_requested.emit()))
        self._object = None

    def show_item(self, item) -> None:
        self.show_text(self.id, item.id)
        self.where.setText(_place((*item.at, *item.at)))
        row = self.states.currentRow() if self._object == (self.room, self.index) else len(item.states) - 1
        self._object = self.room, self.index
        row = max(0, min(row, len(item.states) - 1))
        with QSignalBlocker(self.states):
            self.states.clear()
            self.states.addItems([f"{state.prefab or HIDDEN}: {describe(state.conditions)}" for state in item.states])
            self.states.setCurrentRow(row)
        self.remove_state.setEnabled(len(item.states) > 1)
        self.add_state.setEnabled(len(item.states) < MAX_STATES - 1)
        self._show_state(row)

    def _show_state(self, row: int) -> None:
        if row < 0:
            return
        item = self.current_item()
        state = item.states[row]
        self.prefab.show_names([*usable_prefabs(self.project, self.room), HIDDEN], state.prefab or HIDDEN)
        self.conditions.show_value(state.conditions, self.project)
        self.state_shown.emit(item.id, row)

    def _set_states(self, label: str, states: list[ObjectState], merge: str = "",
                    new: NewName | None = None) -> None:
        layer, item = LAYERS["objects"], self.current_item()
        at = layer.fit(self.project, self.room, states, item.at)
        self.set_fields(label, merge, new, states=states, at=at)

    def _set_state(self, label: str, merge: str = "", new: NewName | None = None, **fields) -> None:
        states = list(self.current_item().states)
        row = self.states.currentRow()
        states[row] = states[row].model_copy(update=fields)
        self._set_states(label, states, merge, new)

    def _add_state(self) -> None:
        """A new state goes first: the last one is usually the one without conditions."""
        states = self.current_item().states
        with QSignalBlocker(self.states):
            self.states.setCurrentRow(0)
        self._set_states("dodanie stanu", [ObjectState(prefab=states[0].prefab), *states])

    def _remove_state(self) -> None:
        states, row = self.current_item().states, self.states.currentRow()
        self._set_states("usunięcie stanu", [*states[:row], *states[row + 1 :]])

    def _move_state(self, step: int) -> None:
        states, row = list(self.current_item().states), self.states.currentRow()
        if 0 <= row + step < len(states):
            states.insert(row + step, states.pop(row))
            with QSignalBlocker(self.states):
                self.states.setCurrentRow(row + step)
            self._set_states("zmiana kolejności stanów", states)


class HotspotForm(LayerForm):
    layer = "hotspots"
    hint = ("Przeciągnij myszą po pustym miejscu, żeby narysować hotspot (z klawiszem Shift także na innym). "
            "Krzyżyk to punkt dojścia bohatera.")
    rules_requested = Signal()

    def build_fields(self) -> None:
        self.id = self.text_field("id", "Identyfikator", self.check_id)
        self.name = self.text_field("name", "Nazwa", self.check_name)
        self.area, self.stand = QLabel(), QLabel()
        self.fields.addRow("Obszar", self.area)
        self.fields.addRow("Punkt dojścia", self.stand)
        self.facing = Choice()
        self.facing.chosen.connect(
            lambda text: self.set_fields("zmiana kierunku", facing=next(k for k, v in FACING.items() if v == text)))
        self.fields.addRow("Bohater patrzy", self.facing)
        self.conditions = ConditionList(self.ask)
        self.conditions.edited.connect(
            lambda: self.set_fields("zmiana warunków", f"spot-if-{self.index}", self.conditions.new,
                                    conditions=self.conditions.value))
        self.fields.addRow("Działa, gdy", self.conditions)
        self.rules = self.button("", lambda: self.rules_requested.emit())
        self.fields.addRow("Reguły", self.rules)
        self.order_buttons()

    def check_name(self, text: str) -> str:
        if not text.strip():
            return "Podaj nazwę"
        shared = self.project.texts.shared
        if text.startswith("@") and text[1:] not in shared:
            return f"Brak tekstu wspólnego {text[1:]}"
        try:
            line_length(shared[text[1:]] if text.startswith("@") else text)
        except ProjectError as error:
            return error.message
        return ""

    def show_item(self, item) -> None:
        self.show_text(self.id, item.id)
        self.show_text(self.name, item.name)
        self.area.setText(_place(item.rect))
        self.stand.setText(_place((*item.stand, *item.stand)))
        self.facing.show_names(list(FACING.values()), FACING[item.facing])
        self.conditions.show_value(item.conditions, self.project)
        self.rules.setText(f"{len(item.rules)} – pokaż")


class WalkForm(LayerForm):
    layer = "walk"
    hint = "Przeciągnij myszą po pustym miejscu, żeby narysować strefę. Bohater przechodzi między strefami, które się stykają."

    def build_fields(self) -> None:
        self.area = QLabel()
        self.fields.addRow("Obszar", self.area)
        self.fields.addRow(self.button("Usuń", lambda: self.delete_requested.emit()))

    def show_item(self, item) -> None:
        self.area.setText(_place(item))


class ActorForm(LayerForm):
    layer = "actors"
    hint = "Postać stoi na dole zaznaczonej komórki."

    def build_tools(self) -> None:
        self.sprites = Choice()
        self.insert = self.button("Wstaw postać", self._insert)
        self.start = self.button("Bohater zaczyna w tej lokacji", self._start_here)
        for widget in (self.sprites, self.insert, self.start):
            self.box.addWidget(widget)

    def show_tools(self) -> None:
        names = list(self.project.sprites)
        self.insert.setEnabled(bool(names))
        if names:
            current = self.sprites.currentText()
            self.sprites.show_names(names, current if current in names else names[0])
        self.start.setEnabled(self.project.config.start.room != self.room)

    def _insert(self) -> None:
        sprite = self.sprites.currentText()
        self.place.emit(lambda cell: LAYERS["actors"].add(self.project, self.room, sprite, cell), 1, 1)

    def _start_here(self) -> None:
        self.change("zmiana lokacji startowej", lambda: LAYERS["actors"].start_here(self.project, self.room))

    def build_fields(self) -> None:
        self.sprite, self.anim, self.actor, self.where = Choice(), Choice(), Choice(), QLabel()
        self.sprite.chosen.connect(self._change_sprite)
        self.anim.chosen.connect(lambda name: self.set_fields("zmiana animacji", anim=name))
        self.actor.chosen.connect(self._change_number)
        self.fields.addRow("Plik sprite'ów", self.sprite)
        self.fields.addRow("Animacja", self.anim)
        self.fields.addRow("Numer w regułach", self.actor)
        self.fields.addRow("Miejsce", self.where)
        self.delete = self.button("Usuń", lambda: self.delete_requested.emit())
        self.fields.addRow(self.delete)

    def current_item(self):
        """None stands for the hero."""
        if LAYERS["actors"].is_hero(self.project, self.room, self.index):
            return None
        return super().current_item()

    def _change_sprite(self, name: str) -> None:
        animations = list(self.project.sprites.get(name, {}))
        current = self.current_item().anim
        self.set_fields("zmiana postaci", sprite=name,
                        anim=current if current in animations or not animations else animations[0])

    def _change_number(self, text: str) -> None:
        """Swap the numbers when the other NPC has this one."""
        self.change("zmiana numeru postaci",
                    lambda: LAYERS["actors"].renumber(self.project, self.room, self.index, int(text)))

    def show_item(self, item) -> None:
        config, hero = self.project.config, item is None
        sprite, anim = (config.hero.sprite, config.hero.walk) if hero else (item.sprite, item.anim)
        self.sprite.show_names(list(self.project.sprites), sprite)
        self.anim.show_names(list(self.project.sprites.get(sprite, {})), anim)
        self.actor.show_names(["0"] if hero else ["1", "2"], "0" if hero else str(item.actor))
        self.where.setText(_place((*(config.start.at if hero else item.at),) * 2))
        for widget in (self.sprite, self.anim, self.actor, self.delete):
            widget.setEnabled(not hero)


class RoomForm(QWidget):
    """The bands of the room, from the top, and their colours."""

    edited = Signal(str, object, str)
    refused = Signal(str)
    opened = Signal(str)  # a band to paint

    def __init__(self):
        super().__init__()
        self.project: Project | None = None
        self.room, self.content = "", None
        self.bands = QListWidget()
        self.bands.setMaximumHeight(100)
        self.bands.currentRowChanged.connect(self._show_band)
        self.size_label = QLabel(wordWrap=True)
        self.add_name = Choice()
        self.add = self._button("Dodaj pas", self._add)
        self.up = self._button("Wyżej", lambda: self._move(-1))
        self.down = self._button("Niżej", lambda: self._move(1))
        self.open = self._button("Edytuj", lambda: self.opened.emit(self.current))
        self.remove = self._button("Usuń", self._remove)
        buttons = QGridLayout()
        for number, button in enumerate((self.up, self.down, self.open, self.remove)):
            buttons.addWidget(button, number // 2, number % 2)
        buttons.addWidget(self.add_name, 2, 0)
        buttons.addWidget(self.add, 2, 1)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Pasy od góry"))
        layout.addWidget(self.bands)
        layout.addWidget(self.size_label)
        layout.addLayout(buttons)
        fields = QFormLayout()
        self.colors = []
        for number, text in enumerate(("Tło pasa", "Kolor 1", "Kolor 2", "Kolor 3", "Kolor 4 i kursor")):
            button = ColorButton()
            button.chosen.connect(lambda color, number=number: self._set_color(number, color))
            self.colors.append(button)
            fields.addRow(text, button)
        layout.addLayout(fields)
        self.shared_label = QLabel(wordWrap=True)
        layout.addWidget(self.shared_label)
        layout.addStretch()

    @staticmethod
    def _button(text: str, slot) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(lambda: slot())
        return button

    @property
    def current(self) -> str | None:
        row = self.bands.currentRow()
        return self.content.bands[row] if self.content and 0 <= row < len(self.content.bands) else None

    def load(self, project: Project, room: str) -> None:
        old = follow(self.content.bands, project.rooms[room].bands, self.bands.currentRow()) \
            if room == self.room and self.content else None
        self.project, self.room, self.content = project, room, project.rooms[room]
        names = self.content.bands
        with QSignalBlocker(self.bands):
            self.bands.clear()
            for name in names:
                band = project.prefabs.get(name)
                self.bands.addItem(f"{name} — wiersze: {band.height}, {band.charset}" if band else f"{name} (brak)")
            self.bands.setCurrentRow(min(old or 0, len(names) - 1))
        rows = sum(project.prefabs[name].height for name in names if name in project.prefabs)
        self.size_label.setText(f"Razem {rows} z {SCREEN_ROWS} wierszy")
        self.size_label.setStyleSheet("" if rows == SCREEN_ROWS else BAD_FIELD)
        known = [name for name, prefab in project.prefabs.items() if prefab.colors is not None]
        self.add.setEnabled(bool(known) and len(names) < MAX_BANDS)
        self.add_name.setEnabled(bool(known))
        if known:
            chosen = self.add_name.currentText()
            self.add_name.show_names(known, chosen if chosen in known else known[0])
        self._show_band()

    def _show_band(self) -> None:
        row, count = self.bands.currentRow(), len(self.content.bands)
        band = self.project.prefabs.get(self.current)
        colored = band is not None and band.colors is not None
        for button, color in zip(self.colors, [*(band.colors if colored else [0] * BAND_COLORS), self.content.shared_color]):
            button.show_color(color)
        for button in self.colors[:BAND_COLORS]:
            button.setEnabled(colored)
        self.up.setEnabled(row > 0)
        self.down.setEnabled(row < count - 1)
        self.remove.setEnabled(count > 1)
        self.open.setEnabled(band is not None)
        others = [name for name, one in self.project.rooms.items() if name != self.room and self.current in one.bands]
        self.shared_label.setText(f"Ten pas jest też w: {', '.join(others)}. Zmiana kolorów zmieni go i tam." if others else "")

    def _add(self) -> None:
        self._change("dodanie pasa", lambda: add_band(self.project, self.room, self.add_name.currentText(),
                                                      self.bands.currentRow() + 1))

    def _remove(self) -> None:
        self._change("usunięcie pasa", lambda: remove_band(self.project, self.room, self.bands.currentRow()))

    def _move(self, step: int) -> None:
        row = self.bands.currentRow()
        if self._change("przesunięcie pasa", lambda: move_band(self.project, self.room, row, step)):
            self.bands.setCurrentRow(row + step)

    def _change(self, label: str, change: Callable[[], Changes]) -> bool:
        try:
            self.edited.emit(label, change(), "")
        except ProjectError as error:
            self.refused.emit(error.message)
            return False
        return True

    def _set_color(self, number: int, color: int) -> None:
        if number == BAND_COLORS:
            room: Room = self.content.model_copy(update={"shared_color": color})
            self.edited.emit("zmiana koloru", {f"rooms/{self.room}.json": room}, "")
            return
        band = self.project.prefabs[self.current]
        colors = [color if n == number else old for n, old in enumerate(band.colors)]
        self.edited.emit("zmiana koloru pasa", {f"prefabs/{self.current}.json": band.model_copy(update={"colors": colors})}, "")


FORMS = (MapForm, ObjectForm, HotspotForm, WalkForm, ActorForm)
