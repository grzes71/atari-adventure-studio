"""The game project: JSON files on disk, checked and linked by name."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Iterator, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .errors import ProjectError
from .sprites import Animation, load_sprites

__all__ = ["Project", "ProjectError", "load_project"]

SCREEN_COLUMNS, SCREEN_ROWS, ZONE_ROWS = 40, 18, 9
MAX_ITEMS = 12  # the inventory panel has 3 rows of 4 and does not scroll yet
MAX_WALK_AREAS = 8
MAX_OPTIONS = 4
MAX_OBJECTS = 32
MAX_STATES = 62  # an object's record must fit in 255 bytes
MAX_HOTSPOTS = 20
MAX_ROOMS = 200
VERB_COUNT = 8

CONFIG_FILES = ("project.json", "items.json", "texts.json")
FOLDERS = {"charsets": ".fnt", "prefabs": ".json", "sprites": ".sprite.json", "rooms": ".json", "dialogs": ".json"}

Byte = Annotated[int, Field(ge=0, le=255)]
Column = Annotated[int, Field(ge=0, lt=SCREEN_COLUMNS)]
Row = Annotated[int, Field(ge=0, lt=SCREEN_ROWS)]
Cell = tuple[Column, Row]
Rect = tuple[Column, Row, Column, Row]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class OneOf(Strict):
    """An object that must have exactly one of its fields."""

    @model_validator(mode="after")
    def _exactly_one(self):
        if len(self.model_fields_set) != 1:
            raise ValueError("podaj dokładnie jedno pole")
        return self

    @property
    def kind(self) -> str:
        return next(iter(self.model_fields_set))

    @property
    def value(self):
        return getattr(self, self.kind)


class Condition(OneOf):
    flag: str | None = None
    not_flag: str | None = None
    var_eq: tuple[str, Byte] | None = None
    var_gt: tuple[str, Byte] | None = None
    has_item: str | None = None
    item_here: str | None = None


class Place(Strict):
    room: str
    at: Cell


class Anim(Strict):
    actor: Annotated[int, Field(ge=0, le=2)]
    anim: str


class Action(Strict):
    set_flag: str | None = None
    clear_flag: str | None = None
    set_var: tuple[str, Byte] | None = None
    add_var: tuple[str, Annotated[int, Field(ge=-128, le=127)]] | None = None
    take: str | None = None
    drop: str | None = None
    remove_item: str | None = None
    say: str | None = None
    walk: Cell | None = None
    anim: Anim | None = None
    wait: Byte | None = None
    dialog: str | None = None
    goto_room: Place | None = None
    end_game: str | None = None
    if_: list[Condition] | None = Field(None, alias="if")
    then: list[Action] = []
    else_: list[Action] = Field([], alias="else")

    @model_validator(mode="after")
    def _one_action(self):
        kinds = self.model_fields_set - {"then", "else_"}
        if len(kinds) != 1 or ("if_" not in kinds and self.model_fields_set != kinds):
            raise ValueError("każda akcja musi mieć dokładnie jedno polecenie")
        if self.value is None:
            raise ValueError(f"brak wartości: {self.kind}")
        return self

    @property
    def kind(self) -> str:
        return next(iter(self.model_fields_set - {"then", "else_"}))

    @property
    def value(self):
        return getattr(self, self.kind)


class Rule(Strict):
    verb: str | None  # None matches every verb except the last one ("look")
    item: str | None = None
    conditions: list[Condition] = Field([], alias="if")
    actions: list[Action] = Field(alias="do")


class Hotspot(Strict):
    id: str
    name: str
    rect: Rect
    stand: Cell
    facing: Literal["left", "right"]
    conditions: list[Condition] = Field([], alias="if")
    rules: list[Rule] = []


class ObjectState(Strict):
    conditions: list[Condition] = Field([], alias="if")
    prefab: str | None


class RoomObject(Strict):
    id: str
    at: Cell
    states: list[ObjectState] = Field(min_length=1)


class PlacedPrefab(Strict):
    prefab: str
    at: Cell


class Npc(Strict):
    actor: Literal[1, 2]
    sprite: str
    anim: str
    at: Cell


class Room(Strict):
    colors: Annotated[list[Byte], Field(min_length=5, max_length=5)]
    charset_a: str
    charset_b: str
    map: list[PlacedPrefab]
    objects: Annotated[list[RoomObject], Field(max_length=MAX_OBJECTS)] = []
    npcs: Annotated[list[Npc], Field(max_length=2)] = []
    walk: Annotated[list[Rect], Field(min_length=1, max_length=MAX_WALK_AREAS)]
    hotspots: Annotated[list[Hotspot], Field(max_length=MAX_HOTSPOTS)] = []
    on_enter: list[Action] = []
    on_exit: list[Action] = []


class DialogOption(Strict):
    text: str
    conditions: list[Condition] = Field([], alias="if")
    actions: list[Action] = Field([], alias="do")
    next: str | None = None


class DialogNode(Strict):
    text: str
    options: list[DialogOption] = []


class Dialog(Strict):
    room: str
    start: str
    nodes: dict[str, DialogNode]


class Item(Strict):
    name: str
    start: str | None
    look: str | None = None


class Texts(Strict):
    defaults: dict[str, str]
    shared: dict[str, str] = {}


class Prefab(Strict):
    charset: str
    width: Annotated[int, Field(ge=1, le=SCREEN_COLUMNS)]
    height: Annotated[int, Field(ge=1, le=SCREEN_ROWS)]
    tiles: list[list[Byte]]

    @model_validator(mode="after")
    def _shape(self):
        if len(self.tiles) != self.height or any(len(row) != self.width for row in self.tiles):
            raise ValueError(f"tiles musi mieć {self.height} wierszy po {self.width} kafli")
        return self


class Hero(Strict):
    sprite: str
    walk: str


class Config(Strict):
    version: Literal[1]
    target: Literal["xl64"]
    title: str
    start: Place
    hero: Hero
    flags: Annotated[list[str], Field(max_length=256)] = []
    vars: Annotated[dict[str, Byte], Field(max_length=64)] = {}
    verbs: Annotated[list[str], Field(min_length=VERB_COUNT, max_length=VERB_COUNT)]


@dataclass
class Project:
    root: Path
    config: Config
    items: dict[str, Item]
    texts: Texts
    charsets: dict[str, bytes]
    prefabs: dict[str, Prefab]
    sprites: dict[str, dict[str, Animation]]
    rooms: dict[str, Room]
    dialogs: dict[str, Dialog]


M = TypeVar("M", bound=BaseModel)


def _read_json(root: Path, file: str):
    try:
        return json.loads((root / file).read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ProjectError(file, "", "brak pliku") from error
    except (OSError, ValueError) as error:
        raise ProjectError(file, "", f"nie można wczytać pliku: {error}") from error


def _parse(model: type[M], data, file: str, item: str = "") -> M:
    try:
        return model.model_validate(data)
    except ValidationError as error:
        first = error.errors()[0]
        names = [part for part in first["loc"] if isinstance(part, str)]
        raise ProjectError(file, names[-1] if names else item, first["msg"]) from error


def _folder(root: Path, folder: str) -> list[tuple[str, str]]:
    """(name, relative path) of every project file in the folder, sorted by name."""
    suffix = FOLDERS[folder]
    names = sorted(
        p.name.removesuffix(suffix) for p in (root / folder).glob(f"*{suffix}") if not p.name.startswith(".")
    )
    return [(name, f"{folder}/{name}{suffix}") for name in names]


def project_files(root: Path) -> list[Path]:
    """Every file load_project reads."""
    files = [*CONFIG_FILES, *(file for folder in FOLDERS for _, file in _folder(root, folder))]
    return [Path(root, file) for file in files]


def load_project(root: Path) -> Project:
    root = Path(root)
    config = _parse(Config, _read_json(root, "project.json"), "project.json")
    raw_items = _read_json(root, "items.json")
    if not isinstance(raw_items, dict):
        raise ProjectError("items.json", "items", "plik musi zawierać obiekt")
    items = {name: _parse(Item, raw_items[name], "items.json", name) for name in sorted(raw_items)}
    charsets = {}
    for name, file in _folder(root, "charsets"):
        charsets[name] = (root / file).read_bytes()
        if len(charsets[name]) != 1024:
            raise ProjectError(file, name, f"zestaw ma {len(charsets[name])} B zamiast 1024 B")
    project = Project(
        root=root,
        config=config,
        items=items,
        texts=_parse(Texts, _read_json(root, "texts.json"), "texts.json"),
        charsets=charsets,
        prefabs={n: _parse(Prefab, _read_json(root, f), f) for n, f in _folder(root, "prefabs")},
        sprites={n: load_sprites(root / f, f) for n, f in _folder(root, "sprites")},
        rooms={n: _parse(Room, _read_json(root, f), f) for n, f in _folder(root, "rooms")},
        dialogs={n: _parse(Dialog, _read_json(root, f), f) for n, f in _folder(root, "dialogs")},
    )
    _Checker(project).run()
    return project


def contains(areas: list[Rect], cell: Cell) -> bool:
    return any(x1 <= cell[0] <= x2 and y1 <= cell[1] <= y2 for x1, y1, x2, y2 in areas)


class _Checker:
    """Checks limits and every reference between files."""

    def __init__(self, project: Project):
        self.p = project
        self.file = ""

    def fail(self, item: str, message: str):
        raise ProjectError(self.file, item, message)

    def known(self, name: str, names, what: str) -> None:
        if name not in names:
            self.fail(name, f"nieznana nazwa: {what}")

    def run(self) -> None:
        p = self.p
        self.file = "items.json"
        if len(p.items) > MAX_ITEMS:
            self.fail("items", f"{len(p.items)} przedmiotów; limit to {MAX_ITEMS}")
        for item in p.items.values():
            if item.start is not None:
                self.known(item.start, p.rooms, "lokacja")
            if item.look is not None:
                self.text(item.look)

        self.file = "texts.json"
        for verb in p.config.verbs:
            if p.config.verbs.count(verb) > 1:
                self.fail(verb, "czasownik powtarza się w project.json")
            if verb not in p.texts.defaults:
                self.fail(verb, "brak domyślnej odpowiedzi dla czasownika")
        for verb in p.texts.defaults:
            self.known(verb, p.config.verbs, "czasownik")

        for name, prefab in p.prefabs.items():
            self.file = f"prefabs/{name}.json"
            self.known(prefab.charset, p.charsets, "zestaw znaków")

        self.file = "project.json"
        if len(p.rooms) > MAX_ROOMS:
            self.fail("rooms", f"{len(p.rooms)} lokacji; limit to {MAX_ROOMS}")
        self.animation(p.config.hero.sprite, p.config.hero.walk)
        self.known(p.config.start.room, p.rooms, "lokacja")
        if not contains(p.rooms[p.config.start.room].walk, p.config.start.at):
            self.fail("start", "pozycja startowa leży poza strefami ruchu")

        for name, room in p.rooms.items():
            self.file = f"rooms/{name}.json"
            self.room(name, room)
        for name, dialog in p.dialogs.items():
            self.file = f"dialogs/{name}.json"
            self.dialog(dialog)
        for name in p.dialogs:
            self.dialog_cycle(name, [])

    def dialog_cycle(self, name: str, path: list[str]) -> None:
        """Each dialog started inside another one takes engine stack until both end."""
        if name in path:
            self.file = f"dialogs/{path[-1]}.json"
            loop = " → ".join([*path[path.index(name):], name])
            self.fail(name, f"dialogi uruchamiają się w kółko: {loop}; połącz je w jeden i użyj next")
        for node in self.p.dialogs[name].nodes.values():
            for option in node.options:
                for action in walk_actions(option.actions):
                    if action.dialog:
                        self.dialog_cycle(action.dialog, [*path, name])

    def text(self, text: str) -> None:
        if text.startswith("@") and text[1:] not in self.p.texts.shared:
            self.fail(text, "brak takiego tekstu w texts.json")

    def animation(self, sprite: str, anim: str) -> Animation:
        self.known(sprite, self.p.sprites, "plik sprite'ów")
        self.known(anim, self.p.sprites[sprite], f"animacja w {sprite}")
        return self.p.sprites[sprite][anim]

    def room(self, name: str, room: Room) -> None:
        p = self.p
        self.known(room.charset_a, p.charsets, "zestaw znaków")
        self.known(room.charset_b, p.charsets, "zestaw znaków")
        for area in room.walk:
            if area[0] > area[2] or area[1] > area[3]:
                self.fail("walk", f"odwrócony prostokąt {list(area)}")
        for placed in room.map:
            self.known(placed.prefab, p.prefabs, "prefab")
        for obj in room.objects:
            states = len(obj.states) + bool(obj.states[-1].conditions)  # the builder may add a hidden one
            if states > MAX_STATES:
                self.fail(obj.id, f"za dużo stanów; limit to {MAX_STATES} razem ze stanem ukrytym")
            for state in obj.states:
                self.conditions(state.conditions)
                if state.prefab is not None:
                    self.known(state.prefab, p.prefabs, "prefab")
        if len({npc.actor for npc in room.npcs}) != len(room.npcs):
            self.fail("npcs", "dwie postacie mają ten sam numer actor")
        for npc in room.npcs:
            if self.animation(npc.sprite, npc.anim).two_players and len(room.npcs) > 1:
                self.fail(npc.sprite, "postać w 3 kolorach musi być jedynym NPC w lokacji")
        for spot in room.hotspots:
            x1, y1, x2, y2 = spot.rect
            if x1 > x2 or y1 > y2:
                self.fail(spot.id, "odwrócony prostokąt rect")
            if spot.rules and not contains(room.walk, spot.stand):
                self.fail(spot.id, "punkt dojścia leży poza strefami ruchu")
            self.conditions(spot.conditions)
            for rule in spot.rules:
                if rule.verb is not None:
                    self.known(rule.verb, p.config.verbs, "czasownik")
                if rule.item is not None:
                    self.known(rule.item, p.items, "przedmiot")
                self.conditions(rule.conditions)
                self.actions(rule.actions, name)
        self.actions(room.on_enter, name)
        if any(action.goto_room for action in walk_actions(room.on_exit)):
            self.fail("on_exit", "skrypt wyjścia nie może zmieniać lokacji")
        self.actions(room.on_exit, name)

    def dialog(self, dialog: Dialog) -> None:
        self.known(dialog.room, self.p.rooms, "lokacja")
        self.known(dialog.start, dialog.nodes, "węzeł")
        for name, node in dialog.nodes.items():
            if len(node.options) > MAX_OPTIONS:
                self.fail(name, f"{len(node.options)} odpowiedzi; limit to {MAX_OPTIONS}")
            self.text(node.text)
            for option in node.options:
                self.text(option.text)
                self.conditions(option.conditions)
                self.actions(option.actions, dialog.room)
                if option.next is not None:
                    self.known(option.next, dialog.nodes, "węzeł")

    def conditions(self, conditions: list[Condition]) -> None:
        for condition in conditions:
            kind, value = condition.kind, condition.value
            if kind in ("flag", "not_flag"):
                self.known(value, self.p.config.flags, "flaga")
            elif kind in ("var_eq", "var_gt"):
                self.known(value[0], self.p.config.vars, "zmienna")
            else:
                self.known(value, self.p.items, "przedmiot")

    def actions(self, actions: list[Action], room: str) -> None:
        p = self.p
        for action in actions:
            kind, value = action.kind, action.value
            if kind == "if_":
                self.conditions(value)
                self.actions(action.then, room)
                self.actions(action.else_, room)
            elif kind in ("set_flag", "clear_flag"):
                self.known(value, p.config.flags, "flaga")
            elif kind in ("set_var", "add_var"):
                self.known(value[0], p.config.vars, "zmienna")
            elif kind in ("take", "drop", "remove_item"):
                self.known(value, p.items, "przedmiot")
            elif kind in ("say", "end_game"):
                self.text(value)
            elif kind == "walk":
                if not contains(p.rooms[room].walk, value):
                    self.fail("walk", f"cel {list(value)} leży poza strefami ruchu")
            elif kind == "dialog":
                self.known(value, p.dialogs, "dialog")
                if p.dialogs[value].room != room:
                    self.fail(value, f"dialog należy do lokacji {p.dialogs[value].room}")
            elif kind == "goto_room":
                self.known(value.room, p.rooms, "lokacja")
                if not contains(p.rooms[value.room].walk, value.at):
                    self.fail(value.room, f"pozycja {list(value.at)} leży poza strefami ruchu")
            elif kind == "anim":
                sprite = p.config.hero.sprite
                if value.actor:
                    npc = next((n for n in p.rooms[room].npcs if n.actor == value.actor), None)
                    if npc is None:
                        self.fail("anim", f"w lokacji nie ma postaci {value.actor}")
                    sprite = npc.sprite
                animation = self.animation(sprite, value.anim)
                if value.actor and animation.two_players and len(p.rooms[room].npcs) > 1:
                    self.fail(value.anim, "postać w 3 kolorach musi być jedynym NPC w lokacji")


def walk_actions(actions: list[Action]) -> Iterator[Action]:
    """Every action, including the ones nested in if/then/else."""
    for action in actions:
        yield action
        yield from walk_actions(action.then)
        yield from walk_actions(action.else_)
