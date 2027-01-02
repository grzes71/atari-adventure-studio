"""The game project: project.yaml and the files it lists, checked and linked by name."""

from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Annotated, Iterator, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, RootModel, ValidationError, field_validator, model_validator

from . import abi, paths
from .abi import VERB_COUNT
from .errors import ProjectError
from .music import MusicError, Song, parse_music
from .sprites import Animation, parse_sprites

__all__ = ["Project", "ProjectError", "load_project"]

SCREEN_COLUMNS, SCREEN_ROWS = 40, 18
MAX_BANDS, MIN_BAND_ROWS, BAND_COLORS = abi.MAX_BANDS, 2, 4
MAX_ITEMS = 64
MAX_WALK_AREAS = 8
MAX_FLAGS, MAX_VARS = 256, 64
MAX_OPTIONS = 12  # the first four that can be chosen are shown
MAX_NODES = 127  # the engine finds a node's address with an 8-bit index
MAX_ROOM_DIALOGS = 128  # and a dialog's
MAX_OBJECTS = 32
MAX_STATES = 62  # an object's record must fit in 255 bytes
MAX_HOTSPOTS = 20
MAX_ROOMS = 200
MAX_CHARSETS = MAX_ANIMATIONS = 255  # the number 255 means none in the engine
MAX_SOUNDS, MAX_SOUND_STEPS = 32, 64
NEW_VERBS = {  # added at the front to games made when there were 8 verbs; the second name when the first is taken
    ("Idź", "Chodź"): "Nie dojdę tam.",
    ("Mów", "Gadaj"): "Nie ma z kim rozmawiać.",
}
OLD_VERB_COUNT = 8

PROJECT = "project.yaml"
ITEMS, TEXTS = f"{PROJECT}/items", f"{PROJECT}/texts"  # its sections, which the rest of the program sees as files
OLD_FILES = {PROJECT: "project.json", ITEMS: "items.json", TEXTS: "texts.json"}  # up to version 1.4
FONT = "font.fnt"  # of the panel; games made before version 1.4 may have none
POLISH = "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ"  # screen codes 64-81 of engine/font.fnt
TITLE_SCREEN, TITLE_ROWS = "title_screen.json", 24  # a game may have none
TITLE_MUSIC = "title_music.dsl"  # played while the title screen is shown
SINGLE = {"font": FONT, "title_screen": TITLE_SCREEN, "title_music": TITLE_MUSIC}  # resources that are one file
FOLDERS = {"charsets": ".fnt", "prefabs": ".json", "sprites": ".sprite.json", "rooms": ".json", "dialogs": ".json",
           "sounds": ".json"}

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
    sound: str | None = None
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
    facing: Literal["left", "right", "up", "down"]  # up and down matter when the hero has these walks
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
    bands: Annotated[list[str], Field(min_length=1, max_length=MAX_BANDS)]  # prefabs with colours, from the top
    shared_color: Byte  # colour 4, in every band the same, because the cursor has it too
    map: list[PlacedPrefab]
    objects: Annotated[list[RoomObject], Field(max_length=MAX_OBJECTS)] = []
    npcs: Annotated[list[Npc], Field(max_length=2)] = []
    walk: Annotated[list[Rect], Field(min_length=1, max_length=MAX_WALK_AREAS)]
    hotspots: Annotated[list[Hotspot], Field(max_length=MAX_HOTSPOTS)] = []
    on_enter: list[Action] = []
    on_exit: list[Action] = []


class OldRoom(Room):
    """As saved up to version 1.11: two halves with the same colours. Only read; see upgrade.py."""

    bands: None = Field(default=None, exclude=True)
    shared_color: None = Field(default=None, exclude=True)
    colors: Annotated[list[Byte], Field(min_length=5, max_length=5)]
    charset_a: str
    charset_b: str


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


class SoundStep(Strict):
    tone: Literal["pure", "noise", "buzz"]
    pitch: Byte  # the higher the number, the lower the tone
    volume: Annotated[int, Field(ge=0, le=15)]
    frames: Annotated[int, Field(ge=1, le=255)]


class Sound(Strict):
    steps: Annotated[list[SoundStep], Field(min_length=1, max_length=MAX_SOUND_STEPS)]


class Item(Strict):
    name: str
    start: str | None
    look: str | None = None


class Items(RootModel[dict[str, Item]]):
    pass


def _is_old(verbs, kind: type) -> bool:
    return isinstance(verbs, kind) and len(verbs) == OLD_VERB_COUNT


def _new_verbs(verbs) -> dict[str, str]:
    return {second if first in verbs else first: answer for (first, second), answer in NEW_VERBS.items()}


class Texts(Strict):
    defaults: dict[str, str]
    shared: dict[str, str] = {}

    @model_validator(mode="before")
    @classmethod
    def _upgrade(cls, data):
        if isinstance(data, dict) and _is_old(defaults := data.get("defaults"), dict):
            return data | {"defaults": _new_verbs(defaults) | defaults}
        return data


class Prefab(Strict):
    """Without colours it takes them from the band it lies on."""

    charset: str
    colors: Annotated[list[Byte], Field(min_length=BAND_COLORS, max_length=BAND_COLORS)] | None = None  # of a band
    width: Annotated[int, Field(ge=1, le=SCREEN_COLUMNS)]
    height: Annotated[int, Field(ge=1, le=SCREEN_ROWS)]
    tiles: list[list[Byte]]

    @model_validator(mode="after")
    def _shape(self):
        if len(self.tiles) != self.height or any(len(row) != self.width for row in self.tiles):
            raise ValueError(f"tiles musi mieć {self.height} wierszy po {self.width} kafli")
        if self.colors is not None and (self.width != SCREEN_COLUMNS or self.height < MIN_BAND_ROWS):
            raise ValueError(f"pas musi mieć {SCREEN_COLUMNS} znaków szerokości i co najmniej {MIN_BAND_ROWS} wiersze")
        return self


class Hero(Strict):
    sprite: str
    walk: str  # to the right; to the left it is mirrored
    up: str | None = None  # without them the hero walks up and down as he does to the side
    down: str | None = None

    @property
    def walks(self) -> list[str]:
        return [name for name in (self.walk, self.up, self.down) if name is not None]


class Panel(Strict):
    """Colours of the panel; the Atari takes only the brightness of its letters, the hue is the background's."""

    back: Byte = 0x92
    text: Annotated[int, Field(ge=0, le=14, multiple_of=2)] = 12


class TitleScreen(Strict):
    """A screen of ANTIC 2, shown before the game. The letters have the hue of the background."""

    back: Byte = 0
    text: Annotated[int, Field(ge=0, le=14, multiple_of=2)] = 14
    border: Byte = 0
    tiles: list[list[Byte]]  # screen codes in the game's font; from 128 on in inverse

    @model_validator(mode="after")
    def _shape(self):
        if len(self.tiles) != TITLE_ROWS or any(len(row) != SCREEN_COLUMNS for row in self.tiles):
            raise ValueError(f"tiles musi mieć {TITLE_ROWS} wiersze po {SCREEN_COLUMNS} znaków")
        return self


class Config(Strict):
    version: Literal[1]
    target: Literal["xl64"]
    title: str
    start: Place
    hero: Hero
    flags: Annotated[list[str], Field(max_length=MAX_FLAGS)] = []
    vars: Annotated[dict[str, Byte], Field(max_length=MAX_VARS)] = {}
    verbs: Annotated[list[str], Field(min_length=VERB_COUNT, max_length=VERB_COUNT)]
    panel: Panel = Panel()
    letters: dict[str, Annotated[int, Field(ge=0, le=127)]] = {}  # screen codes of Polish letters in the game's font

    @field_validator("letters")
    @classmethod
    def _polish(cls, letters):
        for letter in letters:
            if letter not in POLISH or len(letter) != 1:
                raise ValueError(f"{letter!r} nie jest polską literą")
        return letters

    @property
    def letter_codes(self) -> dict[str, int]:
        """All Polish letters; the ones not set are where the default font has them."""
        return {letter: 64 + number for number, letter in enumerate(POLISH)} | self.letters

    @model_validator(mode="before")
    @classmethod
    def _upgrade(cls, data):
        if isinstance(data, dict) and _is_old(verbs := data.get("verbs"), list):
            return data | {"verbs": [*_new_verbs(verbs), *verbs]}
        return data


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
    sounds: dict[str, Sound]
    font: bytes
    title_screen: TitleScreen | None = None
    title_music: Song | None = None


Files = dict[str, BaseModel | bytes]  # by relative path; sprites, charsets and music stay as bytes
MODELS = {PROJECT: Config, ITEMS: Items, TEXTS: Texts}
FOLDER_MODELS = {"prefabs": Prefab, "rooms": Room, "dialogs": Dialog, "sounds": Sound}


class _Loader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
    """A name given twice is a mistake, not a replacement."""

    def construct_mapping(self, node, deep=False):
        names = [key.value for key, _ in node.value if key.tag != "tag:yaml.org,2002:merge"]
        for name in names:
            if names.count(name) > 1:
                raise yaml.YAMLError(f"„{name}” jest dwa razy, drugi raz przed wierszem {node.end_mark.line + 1}")
        return super().construct_mapping(node, deep)


@lru_cache(maxsize=16)
def _read_yaml(data: bytes) -> dict:
    """The content of project.yaml; do not change the result."""
    try:
        raw = yaml.load(data.decode("utf-8-sig"), _Loader)
    except (yaml.YAMLError, ValueError, RecursionError) as error:
        raise ProjectError(PROJECT, "", f"nie można wczytać pliku: {error}") from error
    if not isinstance(raw, dict):
        raise ProjectError(PROJECT, "", "plik musi zawierać ustawienia gry")
    return raw


def _read_json(data: bytes, file: str):
    try:
        return json.loads(data.decode("utf-8-sig"))
    except ValueError as error:
        raise ProjectError(file, "", f"nie można wczytać pliku: {error}") from error


def _check(model: type[BaseModel], raw, file: str) -> BaseModel:
    if model is Items and not isinstance(raw, dict):
        raise ProjectError(file, "items", "plik musi zawierać obiekt")
    try:
        return model.model_validate(raw)
    except ValidationError as error:
        first = error.errors()[0]
        names = [part for part in first["loc"] if isinstance(part, str)]
        raise ProjectError(file, names[0 if model is Items else -1] if names else "", first["msg"]) from error


def file_name(folder: str, name: str) -> str:
    return f"{folder}/{name}{FOLDERS[folder]}"


def _read_bytes(root: Path, file: str) -> bytes:
    try:
        return Path(root, file).read_bytes()
    except FileNotFoundError as error:
        raise ProjectError(file, "", "brak pliku") from error
    except OSError as error:
        raise ProjectError(file, "", f"nie można wczytać pliku: {error}") from error


def _resources(raw) -> dict[str, str]:
    """The paths listed in project.yaml, by the names that the rest of the program uses."""
    def fail(item, message: str):
        raise ProjectError(PROJECT, str(item), message)

    if not isinstance(raw or {}, dict):
        fail("resources", "lista zasobów musi mieć postać „rodzaj: nazwa: ścieżka”")
    paths = {}
    for kind, entries in (raw or {}).items():
        if kind in SINGLE:
            found = {SINGLE[kind]: entries}
        elif kind not in FOLDERS:
            fail(kind, "nieznany rodzaj zasobów; są: " + ", ".join([*SINGLE, *FOLDERS]))
        elif not isinstance(entries or {}, dict):
            fail(kind, "lista zasobów musi mieć postać „nazwa: ścieżka”")
        else:
            for name in entries or {}:
                if not isinstance(name, str) or not name or "/" in name:
                    fail(name, "nazwa zasobu musi być tekstem bez znaku /; liczbę weź w cudzysłów")
            found = {file_name(kind, name): path for name, path in (entries or {}).items()}
        for file, path in found.items():
            if (not isinstance(path, str) or not path or "\\" in path or ":" in path or path.startswith("/")
                    or ".." in path.split("/")):
                fail(path, "ścieżka zasobu musi być względna, prowadzić do pliku w folderze gry i mieć znaki /")
            paths[file] = PurePosixPath(path).as_posix()
    known = {PROJECT}
    for path in paths.values():
        if path.casefold() in known:
            fail(path, "ten plik jest w projekcie dwa razy")
        known.add(path.casefold())
    return paths


class Layout:
    """What the game consists of and where it is on the disk."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.old = is_old(self.root)
        self._raw = {}
        if self.old:  # these games had whatever was in their folders
            self.paths = {}
            for folder, suffix in FOLDERS.items():
                for path in Path(root, folder).glob(f"*{suffix}"):
                    if not path.name.startswith("."):
                        self.paths[f"{folder}/{path.name}"] = f"{folder}/{path.name}"
        else:
            self._raw = _read_yaml(_read_bytes(self.root, PROJECT))
            self.paths = _resources(self._raw.get("resources"))
        if FONT not in self.paths and Path(root, FONT).is_file():
            self.paths[FONT] = FONT

    @property
    def files(self) -> list[str]:
        return [*MODELS, *self.paths]

    def read(self, file: str) -> BaseModel | bytes:
        """One file of the project or section of project.yaml, its own content checked."""
        if file not in MODELS:
            return read_file(self.root, file, self.paths[file])
        if self.old:
            old = OLD_FILES[file]
            return _check(MODELS[file], _read_json(_read_bytes(self.root, old), old), old)
        if file == PROJECT:
            sections = {"resources", *(one.partition("/")[2] for one in MODELS)}
            raw = {key: value for key, value in self._raw.items() if key not in sections}
        else:
            raw = self._raw.get(file.partition("/")[2]) or {}
        return _check(MODELS[file], raw, file)

    def unlisted(self, file: str) -> BaseModel | bytes | None:
        """What lies where this file would be written, although the project does not have such a file."""
        if file in self.paths or not (self.root / file).exists():
            return None
        try:
            return read_file(self.root, file, file)
        except ProjectError:
            return b"?"  # anything that is not equal to a file of the project


def is_old(root: Path) -> bool:
    """A game last saved by version 1.4 or older."""
    return not Path(root, PROJECT).exists() and Path(root, OLD_FILES[PROJECT]).is_file()


def is_game(root: Path) -> bool:
    return Path(root, PROJECT).is_file() or is_old(root)


def has_room(root: Path, name: str) -> bool:
    try:
        return file_name("rooms", name) in Layout(root).paths
    except ProjectError:
        return True  # building the game will tell what is wrong


def project_files(root: Path) -> list[Path]:
    """Every file on the disk that the project is read from."""
    heads = [Path(root, file) for file in (OLD_FILES.values() if is_old(root) else [PROJECT])]
    try:
        return heads + [Path(root, path) for path in Layout(root).paths.values()]
    except ProjectError:
        return heads


def read_file(root: Path, file: str, path: str) -> BaseModel | bytes:
    """A resource that is at this path; mistakes in it are reported with the path."""
    data = _read_bytes(root, path)
    try:
        return parse_file(file, data)
    except ProjectError as error:
        raise ProjectError(path, error.item, error.message) from error


def parse_file(file: str, data: bytes) -> BaseModel | bytes:
    folder, _, name = file.partition("/")
    if folder in FOLDER_MODELS:
        raw = _read_json(data, file)
        old = folder == "rooms" and isinstance(raw, dict) and "charset_a" in raw
        return _check(OldRoom if old else FOLDER_MODELS[folder], raw, file)
    if file == TITLE_SCREEN:
        return _check(TitleScreen, _read_json(data, file), file)
    if folder == "sprites":
        _animations(data, file)
    elif file == TITLE_MUSIC:
        _song(data)
    elif len(data) != 1024:
        raise ProjectError(file, name.removesuffix(".fnt"), f"{'czcionka' if file == FONT else 'zestaw'} ma {len(data)} B zamiast 1024 B")
    return data


@lru_cache(maxsize=256)
def _animations(data: bytes, file: str) -> dict[str, Animation]:
    return parse_sprites(data, file)


@lru_cache(maxsize=16)
def _song(data: bytes) -> Song:
    try:
        song = parse_music(data.decode("utf-8-sig"))
    except UnicodeDecodeError as error:
        raise ProjectError(TITLE_MUSIC, "", "to nie jest plik tekstowy UTF-8") from error
    except MusicError as error:
        raise ProjectError(TITLE_MUSIC, "", str(error)) from error
    size = len(song.data(abi.MUSIC_SONG))
    if size > abi.MUSIC_SONG_SIZE:
        raise ProjectError(TITLE_MUSIC, "", f"utwór zajmuje {size} B, a mieści się {abi.MUSIC_SONG_SIZE} B")
    return song


def default_font() -> bytes:
    return (paths.ENGINE / FONT).read_bytes()


def assemble(root: Path, files: Files) -> Project:
    """The project made of these files; references between them are not checked."""

    def folder(folder: str) -> dict[str, tuple[str, BaseModel | bytes]]:
        found = {}
        for file, content in files.items():
            if file.startswith(f"{folder}/"):
                found[file.removeprefix(f"{folder}/").removesuffix(FOLDERS[folder])] = file, content
        return dict(sorted(found.items()))

    return Project(
        root=root,
        config=files[PROJECT],
        items=dict(sorted(files[ITEMS].root.items())),
        texts=files[TEXTS],
        charsets={name: content for name, (_, content) in folder("charsets").items()},
        prefabs={name: content for name, (_, content) in folder("prefabs").items()},
        sprites={name: _animations(content, file) for name, (file, content) in folder("sprites").items()},
        rooms={name: content for name, (_, content) in folder("rooms").items()},
        dialogs={name: content for name, (_, content) in folder("dialogs").items()},
        sounds={name: content for name, (_, content) in folder("sounds").items()},
        font=files.get(FONT) or default_font(),
        title_screen=files.get(TITLE_SCREEN),
        title_music=_song(files[TITLE_MUSIC]) if TITLE_MUSIC in files else None,
    )


def read_files(root: Path) -> Files:
    from .upgrade import upgrade  # it needs this module

    layout = Layout(root)
    return upgrade({file: layout.read(file) for file in layout.files}, layout.unlisted)


def read_project(root: Path) -> Project:
    """The project as it is on disk, possibly with wrong references."""
    return assemble(Path(root), read_files(root))


def load_project(root: Path) -> Project:
    """A project fit for building; raises its first problem."""
    project = read_project(root)
    for problem in reference_problems(project):
        raise problem
    return project


def reference_problems(project: Project) -> list[ProjectError]:
    """Exceeded limits and wrong references, at most one for each element."""
    checker = _Checker(project)
    checker.run()
    return checker.problems


def contains(areas: list[Rect], cell: Cell) -> bool:
    return any(x1 <= cell[0] <= x2 and y1 <= cell[1] <= y2 for x1, y1, x2, y2 in areas)


class _Checker:
    """Checks limits and every reference between files."""

    def __init__(self, project: Project):
        self.p = project
        self.file = ""
        self.problems: list[ProjectError] = []

    def fail(self, item: str, message: str):
        raise ProjectError(self.file, item, message)

    @contextmanager
    def element(self):
        """A mistake ends the checks of one element only."""
        try:
            yield
        except ProjectError as problem:
            self.problems.append(problem)

    def known(self, name: str, names, what: str) -> None:
        if name not in names:
            self.fail(name, f"nieznana nazwa: {what}")

    def run(self) -> None:
        p = self.p
        self.file = ITEMS
        with self.element():
            if len(p.items) > MAX_ITEMS:
                self.fail("items", f"{len(p.items)} przedmiotów; limit to {MAX_ITEMS}")
        for item in p.items.values():
            with self.element():
                if item.start is not None:
                    self.known(item.start, p.rooms, "lokacja")
                if item.look is not None:
                    self.text(item.look)

        self.file = TEXTS
        for verb in dict.fromkeys(p.config.verbs):
            with self.element():
                if p.config.verbs.count(verb) > 1:
                    self.fail(verb, "czasownik powtarza się w project.yaml")
                if verb not in p.texts.defaults:
                    self.fail(verb, "brak domyślnej odpowiedzi dla czasownika")
        for verb in p.texts.defaults:
            with self.element():
                self.known(verb, p.config.verbs, "czasownik")
        for key, text in [*p.texts.defaults.items(), *p.texts.shared.items()]:
            with self.element():
                if text.startswith("@"):
                    self.fail(key, f"tu nie można wstawić tekstu wspólnego {text}; wpisz całą treść")

        for name, prefab in p.prefabs.items():
            self.file = f"prefabs/{name}.json"
            with self.element():
                self.known(prefab.charset, p.charsets, "zestaw znaków")

        self.file = PROJECT
        with self.element():
            if len(p.rooms) > MAX_ROOMS:
                self.fail("rooms", f"{len(p.rooms)} lokacji; limit to {MAX_ROOMS}")
        with self.element():
            if len(p.charsets) > MAX_CHARSETS:
                self.fail("charsets", f"{len(p.charsets)} zestawów znaków; limit to {MAX_CHARSETS}")
        with self.element():
            spaces = [letter for letter, code in p.config.letters.items() if code == 0]
            if spaces:
                self.fail("letters", f"litera {spaces[0]} ma miejsce 0, a to jest spacja; wybierz inny znak")
        with self.element():
            if len(p.sounds) > MAX_SOUNDS:
                self.fail("sounds", f"{len(p.sounds)} dźwięków; limit to {MAX_SOUNDS}")
        with self.element():
            for name in p.config.hero.walks:
                self.animation(p.config.hero.sprite, name)
        with self.element():
            self.known(p.config.start.room, p.rooms, "lokacja")
            if not contains(p.rooms[p.config.start.room].walk, p.config.start.at):
                self.fail("start", "pozycja startowa leży poza strefami ruchu")

        for name, room in p.rooms.items():
            self.file = f"rooms/{name}.json"
            self.room(name, room)
        before = len(self.problems)
        for name, dialog in p.dialogs.items():
            self.file = f"dialogs/{name}.json"
            self.dialog(dialog)
        if len(self.problems) == before:
            for name in p.dialogs:
                with self.element():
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

    def dialog_leaves(self, name: str, seen: set[str]) -> bool:
        """Whether the dialog, or one started in it, can change the room."""
        if name in seen or name not in self.p.dialogs:
            return False
        seen.add(name)
        actions = [action for node in self.p.dialogs[name].nodes.values() for option in node.options
                   for action in walk_actions(option.actions)]
        return any(action.goto_room or action.dialog and self.dialog_leaves(action.dialog, seen) for action in actions)

    def text(self, text: str) -> None:
        if text.startswith("@") and text[1:] not in self.p.texts.shared:
            self.fail(text, "brak takiego tekstu wspólnego w project.yaml")

    def animation(self, sprite: str, anim: str) -> Animation:
        self.known(sprite, self.p.sprites, "plik sprite'ów")
        self.known(anim, self.p.sprites[sprite], f"animacja w {sprite}")
        return self.p.sprites[sprite][anim]

    def placed(self, prefab: str) -> None:
        """One that lies on a band."""
        self.known(prefab, self.p.prefabs, "prefab")
        if self.p.prefabs[prefab].colors is not None:
            self.fail(prefab, "ten prefab ma własne kolory, więc może być tylko pasem")

    def room(self, name: str, room: Room) -> None:
        p = self.p
        for band in dict.fromkeys(room.bands):
            with self.element():
                self.known(band, p.prefabs, "pas")
                if p.prefabs[band].colors is None:
                    self.fail(band, "prefab nie ma kolorów, więc nie może być pasem")
        with self.element():
            rows = sum(p.prefabs[band].height for band in room.bands if band in p.prefabs)
            if rows != SCREEN_ROWS and all(band in p.prefabs for band in room.bands):
                self.fail("bands", f"pasy mają razem {rows} wierszy, a potrzeba {SCREEN_ROWS}")
        for area in room.walk:
            with self.element():
                if area[0] > area[2] or area[1] > area[3]:
                    self.fail("walk", f"odwrócony prostokąt {list(area)}")
        for placed in room.map:
            with self.element():
                self.placed(placed.prefab)
        for obj in room.objects:
            with self.element():
                states = len(obj.states) + bool(obj.states[-1].conditions)  # the builder may add a hidden one
                if states > MAX_STATES:
                    self.fail(obj.id, f"za dużo stanów; limit to {MAX_STATES} razem ze stanem ukrytym")
                for state in obj.states:
                    self.conditions(state.conditions)
                    if state.prefab is not None:
                        self.placed(state.prefab)
        with self.element():
            if len({npc.actor for npc in room.npcs}) != len(room.npcs):
                self.fail("npcs", "dwie postacie mają ten sam numer actor")
        for npc in room.npcs:
            with self.element():
                if self.animation(npc.sprite, npc.anim).two_players and len(room.npcs) > 1:
                    self.fail(npc.sprite, "postać w 3 kolorach musi być jedynym NPC w lokacji")
        with self.element():
            count = sum(dialog.room == name for dialog in self.p.dialogs.values())
            if count > MAX_ROOM_DIALOGS:
                self.fail("", f"{count} dialogów; limit to {MAX_ROOM_DIALOGS}")
        for spot in room.hotspots:
            with self.element():
                self.hotspot(spot, name, room)
        with self.element():
            self.actions(room.on_enter, name)
        with self.element():
            if any(action.goto_room for action in walk_actions(room.on_exit)):
                self.fail("on_exit", "skrypt wyjścia nie może zmieniać lokacji")
            self.actions(room.on_exit, name)
            if any(self.dialog_leaves(action.dialog, set()) for action in walk_actions(room.on_exit) if action.dialog):
                self.fail("on_exit", "dialog ze skryptu wyjścia nie może zmieniać lokacji")

    def hotspot(self, spot: Hotspot, name: str, room: Room) -> None:
        x1, y1, x2, y2 = spot.rect
        if x1 > x2 or y1 > y2:
            self.fail(spot.id, "odwrócony prostokąt rect")
        if spot.rules and not contains(room.walk, spot.stand):
            self.fail(spot.id, "punkt dojścia leży poza strefami ruchu")
        if spot.name.startswith("@") and spot.name[1:] not in self.p.texts.shared:
            self.fail(spot.id, f"brak tekstu wspólnego {spot.name} w project.yaml")
        self.conditions(spot.conditions)
        for rule in spot.rules:
            if rule.verb is not None:
                self.known(rule.verb, self.p.config.verbs, "czasownik")
            if rule.item is not None:
                self.known(rule.item, self.p.items, "przedmiot")
            self.conditions(rule.conditions)
            self.actions(rule.actions, name)

    def dialog(self, dialog: Dialog) -> None:
        before = len(self.problems)
        with self.element():
            self.known(dialog.room, self.p.rooms, "lokacja")
        if len(self.problems) > before:
            return
        with self.element():
            self.known(dialog.start, dialog.nodes, "węzeł")
        with self.element():
            if len(dialog.nodes) > MAX_NODES:
                self.fail("", f"{len(dialog.nodes)} węzłów; limit to {MAX_NODES}")
        for name, node in dialog.nodes.items():
            with self.element():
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
            elif kind == "sound":
                self.known(value, p.sounds, "dźwięk")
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
