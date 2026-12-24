"""The rules of a room: what clicking its hotspots does, and its entry and exit scripts."""

from __future__ import annotations

from typing import Iterator

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem, QPushButton,
    QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..model import Action, Hotspot, Project, Room, Rule, walk_actions
from .actions import ActionList, describe_action
from .document import Document
from .widgets import Ask, Choice, ConditionList, NameChoice, NewName, describe

SCRIPTS = {"on_enter": "Po wejściu do lokacji", "on_exit": "Przy wyjściu z lokacji"}
ANY_VERB, NO_ITEM = "(każdy oprócz ostatniego)", "(bez przedmiotu)"


def places_of(room: Room, element: str) -> Iterator[tuple[str, int | None]]:
    """The rules and scripts that hold the name or text."""
    def inside(actions: list[Action]) -> bool:
        return any(element in str(action.value) for action in walk_actions(actions))

    for spot in room.hotspots:
        for number, rule in enumerate(spot.rules):
            if element in (rule.verb, rule.item) or any(element in str(one.value) for one in rule.conditions) \
                    or inside(rule.actions):
                yield spot.id, number
    for script in SCRIPTS:
        if inside(getattr(room, script)):
            yield script, None


class RulesView(QWidget):
    act = Signal(object)  # a function of the document

    def __init__(self, ask: Ask):
        super().__init__()
        self.document: Document | None = None
        self.room = ""
        self._place: str | None = None
        self._rules: list[Rule] = []
        self._form_of: tuple | None = None

        self.places = QListWidget()
        self.places.setFixedWidth(180)
        self.places.currentRowChanged.connect(lambda _: self._place_chosen())
        self.header = QLabel(wordWrap=True)
        self.table = QTableWidget(0, 4, selectionBehavior=QAbstractItemView.SelectRows, showGrid=False,
                                  selectionMode=QAbstractItemView.SingleSelection, alternatingRowColors=True,
                                  editTriggers=QAbstractItemView.NoEditTriggers)
        self.table.setHorizontalHeaderLabels(["Czasownik", "Przedmiot", "Gdy", "Co się dzieje"])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(2 * self.fontMetrics().lineSpacing() + 8)  # the rest is cut
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        for column, width in enumerate((90, 90, 190)):
            self.table.setColumnWidth(column, width)
        self.table.currentCellChanged.connect(lambda row, _c, old, _o: row != old and self._rule_chosen())
        self.add, self.copy = QPushButton("Dodaj regułę"), QPushButton("Duplikuj")
        self.up, self.down, self.delete = QPushButton("Wyżej"), QPushButton("Niżej"), QPushButton("Usuń")
        self.add.clicked.connect(self._add)
        self.copy.clicked.connect(self._copy)
        self.up.clicked.connect(lambda: self._move(-1))
        self.down.clicked.connect(lambda: self._move(1))
        self.delete.clicked.connect(self._delete)
        self.buttons = QWidget()
        row = QHBoxLayout(self.buttons)
        row.setContentsMargins(0, 0, 0, 0)
        for button in (self.add, self.copy, self.up, self.down, self.delete):
            row.addWidget(button)
        row.addStretch()

        self.form = QWidget()
        self.rule_fields = QWidget()
        fields = QFormLayout(self.rule_fields)
        fields.setContentsMargins(0, 0, 0, 0)
        self.verb, self.item, self.conditions = Choice(), NameChoice(ask), ConditionList(ask)
        self.verb.chosen.connect(lambda verb: self._set_rule("zmiana czasownika", verb=None if verb == ANY_VERB else verb))
        self.item.picked.connect(lambda item, new: self._set_rule(
            "zmiana przedmiotu", new=new, item=None if item == NO_ITEM else item))
        self.conditions.edited.connect(lambda: self._set_rule(
            "zmiana warunków", "if", self.conditions.new,
            **{"if": [one.model_dump(mode="json", exclude_unset=True) for one in self.conditions.value]}))
        fields.addRow("Czasownik", self.verb)
        fields.addRow("Przedmiot", self.item)
        fields.addRow("Gdy", self.conditions)
        self.actions = ActionList(ask)
        self.actions.edited.connect(self._actions_edited)
        self.actions.selected.connect(self._note_selection)
        column = QVBoxLayout(self.form)
        column.addWidget(self.rule_fields)
        column.addWidget(QLabel("Co się dzieje, po kolei"))
        column.addWidget(self.actions, 1)

        self.list = QWidget()
        middle = QVBoxLayout(self.list)
        middle.setContentsMargins(0, 0, 0, 0)
        middle.addWidget(self.header)
        middle.addWidget(self.table, 1)
        middle.addWidget(self.buttons)
        layout = QHBoxLayout(self)
        layout.addWidget(self.places)
        layout.addWidget(self.list, 5)
        area = QScrollArea(widgetResizable=True, minimumWidth=400)
        area.setWidget(self.form)
        layout.addWidget(area, 4)

    # --- what is shown -------------------------------------------------------

    @property
    def project(self) -> Project:
        return self.document.project

    @property
    def content(self) -> Room:
        return self.project.rooms[self.room]

    @property
    def place(self) -> str | None:
        """A hotspot's identifier or the name of a script."""
        item = self.places.currentItem()
        return item.data(Qt.UserRole) if item else None

    @property
    def spot(self) -> Hotspot | None:
        return next((spot for spot in self.content.hotspots if spot.id == self.place), None)

    @property
    def rule(self) -> int | None:
        row = self.table.currentRow()
        return row if self.spot and 0 <= row < len(self.spot.rules) else None

    def load(self, document: Document, room: str) -> None:
        place = self.place if room == self.room else None
        self.document, self.room = document, room
        places = [(spot.id, f"{spot.name}  ({len(spot.rules)})") for spot in self.content.hotspots]
        places += [(script, text + ("  (jest)" if getattr(self.content, script) else ""))
                   for script, text in SCRIPTS.items()]
        with QSignalBlocker(self.places):
            self.places.clear()
            for name, text in places:
                item = QListWidgetItem(text, self.places)
                item.setData(Qt.UserRole, name)
            names = [name for name, _ in places]
            self.places.setCurrentRow(names.index(place) if place in names else 0)
        self._show_place()

    def select(self, place: str, rule: int | None = None) -> None:
        for row in range(self.places.count()):
            if self.places.item(row).data(Qt.UserRole) == place:
                self.places.setCurrentRow(row)
        if rule is not None:
            self.table.setCurrentCell(rule, 0)

    def _show_place(self) -> None:
        spot, key = self.spot, (self.room, self.place)
        self.header.setText(f"{spot.name}: działa pierwsza reguła od góry, która pasuje." if spot else "")
        self.list.setVisible(spot is not None)
        self.rule_fields.setVisible(spot is not None)
        rules = spot.rules if spot else []
        row = self._row_of_old_rule(rules) if key == self._place else 0 if rules else None
        self._place, self._rules = key, rules
        with QSignalBlocker(self.table):
            self.table.setRowCount(len(rules))
            for number, rule in enumerate(rules):
                texts = (rule.verb or "każdy", rule.item or "—", describe(rule.conditions),
                         ", ".join(map(describe_action, rule.actions)) or "nic")
                for column, text in enumerate(texts):
                    item = QTableWidgetItem(text)
                    item.setToolTip(text)
                    self.table.setItem(number, column, item)
            self.table.setCurrentCell(-1 if row is None else row, 0)
        self._show_rule()

    def _row_of_old_rule(self, rules: list[Rule]) -> int | None:
        """Where the selected rule is after a change made elsewhere, such as an undo."""
        row = self.table.currentRow()
        if len(rules) == len(self._rules):
            return row if row >= 0 else None
        old = self._rules[row] if 0 <= row < len(self._rules) else None
        return rules.index(old) if old in rules else None

    def _show_rule(self) -> None:
        spot, number = self.spot, self.rule
        self.form.setVisible(spot is None or number is not None)
        for button in (self.copy, self.up, self.down, self.delete):
            button.setEnabled(number is not None)
        key = (self.room, self.place, number)
        same, self._form_of = key == self._form_of, key
        if spot is None:
            self.actions.show_value(getattr(self.content, self.place), self.project, self.room,
                                    self.place == "on_exit", same)
        elif number is not None:
            rule = spot.rules[number]
            verbs = self.project.config.verbs
            self.verb.show_names([*verbs, ANY_VERB], rule.verb or ANY_VERB)
            self.item.show_kind("items", [NO_ITEM, *self.project.items], rule.item or NO_ITEM)
            self.conditions.show_value(rule.conditions, self.project)
            self.actions.show_value(rule.actions, self.project, self.room, False, same)

    def _place_chosen(self) -> None:
        self._show_place()
        self._note_selection()

    def _rule_chosen(self) -> None:
        self._show_rule()
        self._note_selection()

    def _note_selection(self) -> None:
        self.document.finish_selection("rules", self.room, self.place, self.rule, self.actions.path)

    # --- changes -------------------------------------------------------------

    def _put(self, label: str, room: Room, merge: str = "", new: NewName | None = None) -> None:
        file = f"rooms/{self.room}.json"

        def change(document: Document) -> None:
            added = document.with_new(*new) if new else {}
            document.change(label, {file: room, **added}, merge or None)

        self.act.emit(change)

    def _put_rules(self, label: str, rules: list[Rule], select: int | None, merge: str = "",
                   new: NewName | None = None, same: bool = False) -> None:
        """`same` tells that the selected rule stays the same one, so its selected action stays too."""
        spots = [spot.model_copy(update={"rules": rules}) if spot.id == self.place else spot
                 for spot in self.content.hotspots]
        if len(rules) != len(self._rules):  # what is selected next is known here, not found by comparing
            self._rules = rules
        if not same:
            self._form_of = None
        with QSignalBlocker(self.table):
            self.table.setRowCount(len(rules))
            self.table.setCurrentCell(-1 if select is None else select, 0)
        self._put(label, self.content.model_copy(update={"hotspots": spots}), merge, new)

    def _set_rule(self, label: str, merge: str = "", new: NewName | None = None, **fields) -> None:
        number, rules = self.rule, list(self.spot.rules)
        data = rules[number].model_dump(mode="json", by_alias=True, exclude_unset=True) | fields
        for field in ("item", "if"):  # left out of the file when there is nothing to say
            if not data.get(field):
                data.pop(field, None)
        rules[number] = Rule.model_validate(data)
        self._put_rules(label, rules, number, merge and f"rule-{self.room}-{self.place}-{number}-{merge}", new,
                        same=True)

    def _actions_edited(self) -> None:
        actions, merge, new = self.actions.value, self.actions.merge, self.actions.new
        if self.spot is None:
            script = self.place
            self._put("zmiana skryptu", self.content.model_copy(update={script: actions}),
                      merge and f"{script}-{self.room}-{merge}", new)
        elif self.rule is not None:
            data = [one.model_dump(mode="json", by_alias=True, exclude_unset=True) for one in actions]
            self._set_rule("zmiana akcji", merge, new, do=data)

    def _add(self) -> None:
        row = len(self.spot.rules) if self.rule is None else self.rule + 1
        rules = list(self.spot.rules)
        rules.insert(row, Rule.model_validate({"verb": self.project.config.verbs[0], "do": []}))
        self._put_rules("dodanie reguły", rules, row)

    def _copy(self) -> None:
        rules, row = list(self.spot.rules), self.rule
        rules.insert(row + 1, rules[row])
        self._put_rules("kopia reguły", rules, row + 1)

    def _delete(self) -> None:
        rules, row = list(self.spot.rules), self.rule
        del rules[row]
        self._put_rules("usunięcie reguły", rules, min(row, len(rules) - 1) if rules else None)

    def _move(self, step: int) -> None:
        rules, row = list(self.spot.rules), self.rule
        if 0 <= row + step < len(rules):
            rules.insert(row + step, rules.pop(row))
            self._put_rules("zmiana kolejności reguł", rules, row + step)
