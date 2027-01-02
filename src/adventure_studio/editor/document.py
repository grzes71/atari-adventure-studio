"""An open project: changes, undo, saving and names. Knows nothing about windows."""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from pydantic import BaseModel

from ..errors import ProjectError
from ..logic import MAX_SHARED_TEXTS
from ..model import (
    FONT, ITEMS, MAX_FLAGS, MAX_ITEMS, MAX_VARS, MODELS, OLD_FILES, PROJECT, TEXTS, Hero, Layout, OldRoom, Project, Room,
    assemble, file_name,
)
from ..problems import find_problems
from ..sprite_edit import delete_animation, rename_animation
from ..upgrade import upgrade
from ..writer import dump as _dump, project_yaml, save_file, to_json

Content = BaseModel | bytes | None  # None: there is no such file

# The fields that hold names of each kind, wherever they are in a file.
NAME_FIELDS = {
    "rooms": {"room"},
    "prefabs": {"prefab", "bands"},
    "charsets": {"charset"},
    "sprites": {"sprite"},
    "dialogs": {"dialog"},
    "sounds": {"sound"},
    "flags": {"flag", "not_flag", "set_flag", "clear_flag"},
    "vars": {"var_eq", "var_gt", "set_var", "add_var"},  # pairs of a name and a number
    "items": {"item", "has_item", "item_here", "take", "drop", "remove_item"},
    "texts": {"say", "end_game", "text", "look"},  # with @ before the name
    "verbs": {"verb"},
}
KIND_NAMES = {
    "rooms": "lokacja", "prefabs": "prefab", "charsets": "zestaw znaków", "sprites": "plik sprite'ów",
    "dialogs": "dialog", "sounds": "dźwięk", "flags": "flaga", "vars": "zmienna", "items": "przedmiot", "texts": "tekst",
}
# Kinds that are entries of one file: the file, the place in it (empty: the whole file) and the limit.
ENTRIES = {
    "flags": (PROJECT, "flags", MAX_FLAGS),
    "vars": (PROJECT, "vars", MAX_VARS),
    "items": (ITEMS, "", MAX_ITEMS),
    "texts": (TEXTS, "shared", MAX_SHARED_TEXTS),
}
RESERVED = {"con", "nul", "aux", "prn"} | {f"{port}{n}" for port in ("com", "lpt") for n in range(1, 10)}


@dataclass
class _Step:
    label: str
    before: dict[str, Content]
    after: dict[str, Content]
    merge: str | None


@dataclass
class DiskChange:
    """What other programs did to files changed in the editor too. Everything else is already loaded."""

    conflicts: dict[str, Content] = field(default_factory=dict)


class Document:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        layout = Layout(self.root)
        # As on the disk, where rooms may be in the old format, and the same with new rooms: what the editor starts with.
        self._disk: dict[str, Content] = {file: layout.read(file) for file in layout.files}
        self._base: dict[str, Content] = upgrade(self._disk, layout.unlisted)
        self._seen: dict[str, Content] = {}  # the contents of files that other programs changed, not accepted yet
        self._files = dict(self._base)
        self._paths = layout.paths  # where the resources are, also the ones deleted here
        self._listed = None if layout.old else layout.paths  # in project.yaml on the disk
        self._undo: list[_Step] = []
        self._redo: list[_Step] = []
        self._selection: tuple = ()
        self.broken: dict[str, ProjectError] = {}  # files that another program left unreadable
        self.project: Project = assemble(self.root, self._files)

    # --- changes --------------------------------------------------------------

    def change(self, label: str, files: dict[str, Content], merge: str | None = None) -> None:
        """Replace whole files. Changes in a row with the same `merge` key are undone together."""
        after = {file: content for file, content in files.items() if content != self._files.get(file)}
        if not after:
            return
        before = {file: self._files.get(file) for file in after}
        last = self._undo[-1] if self._undo else None
        if last and merge and last.merge == merge:
            last.before = before | last.before
            last.after |= after
        else:
            self._undo.append(_Step(label, before, after, merge))
        self._redo.clear()
        self._put(after)

    def _put(self, files: dict[str, Content]) -> None:
        for file, content in files.items():
            if content is None:
                self._files.pop(file, None)
            else:
                self._files[file] = content
        self.project = assemble(self.root, self._files)

    @property
    def label_undo(self) -> str | None:
        return self._undo[-1].label if self._undo else None

    @property
    def label_redo(self) -> str | None:
        return self._redo[-1].label if self._redo else None

    def undo(self) -> None:
        if self._undo:
            step = self._undo.pop()
            self._redo.append(step)
            self._put(step.before)

    def redo(self) -> None:
        if self._redo:
            step = self._redo.pop()
            step.merge = None
            self._undo.append(step)
            self._put(step.after)

    def finish_step(self) -> None:
        """The next change is a separate undo step, whatever its merge key."""
        if self._undo:
            self._undo[-1].merge = None

    def finish_selection(self, *selection) -> None:
        """Typing in the same field of another element is a separate undo step."""
        if selection != self._selection:
            self._selection = selection
            self.finish_step()

    def problems(self) -> list[ProjectError]:
        return [*self.broken.values(), *find_problems(self.project)]

    # --- the disk ------------------------------------------------------------

    def _edited(self) -> set[str]:
        """Files changed here since they were last read or written."""
        return _different(self._files, self._base)

    def changed_files(self) -> set[str]:
        """Files whose newest good version is not on the disk."""
        return _different(self._files, self._disk) | self.broken.keys()

    def save(self) -> None:
        """Write the changed files; new ones first, so that an interrupted rename loses nothing."""
        self.finish_step()
        if FONT not in self._files:  # an older game: from now on it has everything in its folder
            self._files[FONT] = self.project.font
        changed = self.changed_files()
        paths = {file: self._paths.get(file, file) for file in self._files if file not in MODELS}
        # An old room has to wait until project.yaml lists its bands; after an error it is still an old one.
        last = {file for file in changed & self._files.keys() if isinstance(self._disk.get(file), OldRoom)}
        for file in sorted((changed & self._files.keys()) - MODELS.keys() - last):
            self._write(paths[file], _to_bytes(self._files[file]))
            self._saved(file)
        if changed & MODELS.keys() or paths != self._listed:
            self._write(PROJECT, project_yaml(self._files, paths))
            for file in MODELS:
                self._saved(file)
        for file in sorted(last):
            self._write(paths[file], _to_bytes(self._files[file]))
            self._saved(file)
        for file in sorted(changed - self._files.keys()):
            self._write(self._paths.get(file, file), None)
            self._saved(file)
        if self._listed is None:  # everything from them is in project.yaml now
            for file in OLD_FILES.values():
                self._write(file, None)
        self._paths, self._listed = self._paths | paths, paths

    def save_as(self, folder: Path) -> None:
        """Write the whole game to a new or empty folder and work there from now on; the old one stays as it is."""
        folder = Path(folder).resolve()
        if not is_free(folder):
            raise ProjectError(folder.name, "", "ten folder nie jest pusty; wybierz albo utwórz pusty")
        self.finish_step()
        files = {FONT: self.project.font, **self._files}
        paths = {file: self._paths.get(file, file) for file in files if file not in MODELS}
        existed = folder.exists()
        try:
            for file, path in paths.items():
                save_file(folder / path, _to_bytes(files[file]))
            save_file(folder / PROJECT, project_yaml(files, paths))
        except OSError as error:
            shutil.rmtree(folder, ignore_errors=True)  # there was nothing in it
            if existed:
                folder.mkdir(exist_ok=True)
            raise ProjectError(folder.name, "", f"nie można zapisać gry: {error.strerror or error}") from error
        self.root, self._files, self._disk, self._base = folder, files, dict(files), dict(files)
        self._paths, self._listed = self._paths | paths, paths
        self.broken.clear()
        self.project = assemble(folder, files)

    def _write(self, path: str, data: bytes | None) -> None:
        try:
            if data is None:
                (self.root / path).unlink(missing_ok=True)
            else:
                save_file(self.root / path, data)
        except OSError as error:
            raise ProjectError(path, "", f"nie można zapisać pliku: {error.strerror or error}") from error

    def _saved(self, file: str) -> None:
        self._disk[file] = self._base[file] = self._files.get(file)
        self.broken.pop(file, None)

    def check_disk(self) -> DiskChange:
        """Load what other programs changed, except files changed in the editor too.

        Files that cannot be read land in `broken` until they can; the last good version stays.
        """
        result, loaded, seen = DiskChange(), {}, {}
        try:
            layout = Layout(self.root)
        except ProjectError as error:
            self.broken[PROJECT] = error
            return result
        self._paths, self._listed = self._paths | layout.paths, None if layout.old else layout.paths
        on_disk = {file for file in layout.files if file in MODELS or (self.root / layout.paths[file]).is_file()}
        edited = self._edited()
        for file in sorted(on_disk | self._disk.keys()):
            try:
                content = layout.read(file) if file in on_disk else None
            except ProjectError as error:
                self.broken[file] = error
                continue
            self.broken.pop(file, None)
            if content != self._disk.get(file):
                seen[file] = content
        # Together, because a room in the old format changes prefabs too.
        disk = self._disk | seen
        base = upgrade({file: content for file, content in disk.items() if content is not None}, layout.unlisted) \
            if seen else self._base
        for file in _different(base, self._base):
            content = base.get(file)
            if file in edited and content != self._files.get(file):
                result.conflicts[file] = content
            else:
                loaded[file] = content
        self._seen = {file: disk.get(file) for file in result.conflicts}
        for file in self.broken.keys() - on_disk - self._disk.keys():
            del self.broken[file]  # it was never a part of the project and it is gone
        self._disk |= {file: content for file, content in seen.items() if file not in result.conflicts}
        self._base = self._base | loaded
        # A band made of an old room was never a file, so nobody deleted it: a room that waits for an answer may use it.
        used = {file_name("prefabs", band) for file in result.conflicts
                if isinstance(room := self._files.get(file), Room) for band in room.bands}
        self._load({file: content for file, content in loaded.items()
                    if content != self._files.get(file) and not (content is None and file in used and file not in seen)})
        return result

    def _load(self, files: dict[str, Content]) -> None:
        """Take newer versions. Undo must not bring back older ones, because saving would then
        destroy another program's work; only a deleted file can be brought back."""
        self.finish_step()
        newer = {file for file, content in files.items() if content is not None}
        for steps in (self._undo, self._redo):
            for number in range(len(steps) - 1, -1, -1):
                if newer & steps[number].before.keys():
                    del steps[: number + 1]
                    break
        self._put({file: files[file] for file in newer})
        self.change("usunięcie plików przez inny program", {file: None for file in files.keys() - newer})

    def keep_mine(self, conflicts: dict[str, Content]) -> None:
        """The versions in the editor will replace the ones on the disk."""
        self._accept(conflicts)

    def _accept(self, conflicts: dict[str, Content]) -> None:
        self._disk |= {file: self._seen.get(file, content) for file, content in conflicts.items()}
        self._base = self._base | conflicts

    def take_disk_version(self, conflicts: dict[str, Content]) -> None:
        self._accept(conflicts)
        self.finish_step()
        self.change("wczytanie plików z dysku", conflicts)

    # --- names ---------------------------------------------------------------

    def _entries(self, kind: str) -> list[str] | dict:
        project = self.project
        return {"flags": project.config.flags, "vars": project.config.vars, "items": project.items,
                "texts": project.texts.shared}[kind]

    def names(self, kind: str) -> list[str]:
        return list(self._entries(kind) if kind in ENTRIES else getattr(self.project, kind))

    def content(self, kind: str, name: str) -> BaseModel | bytes | int | str | None:
        if kind in ENTRIES:
            entries = self._entries(kind)
            return entries[name] if isinstance(entries, dict) else None
        return self._files[file_name(kind, name)]

    @staticmethod
    def _home(kind: str, name: str) -> str:
        """The file in which the name is defined."""
        return ENTRIES[kind][0] if kind in ENTRIES else file_name(kind, name)

    def check_name(self, kind: str, name: str, source: Path | None = None) -> None:
        """Whether something new can have this name; `source` is the file it is made of, if any."""
        file = self._home(kind, name)
        _check_name(file, name, self.names(kind))
        path = self.root / self._paths.get(file, file)
        if kind not in ENTRIES and self._disk.get(file) is None and path.exists() and not (source and path.samefile(source)):
            raise ProjectError(file, name, f"w folderze gry jest już plik {path.name}, którego nie ma w projekcie; "
                               "wybierz inną nazwę")
        if kind not in ENTRIES and name in RESERVED:
            raise ProjectError(file, name, "tej nazwy nie wolno używać w systemie Windows")

    def with_new(self, kind: str, name: str, content) -> dict[str, Content]:
        """The files changed by adding the name; a flag has no content."""
        self.check_name(kind, name)
        if kind not in ENTRIES:
            return {file_name(kind, name): content}
        file, _, limit = ENTRIES[kind]
        if len(self.names(kind)) >= limit:
            raise ProjectError(file, name, f"nie można dodać: limit to {limit}")
        return self._with_entries(kind, lambda entries: _put_entry(entries, name, content))

    def _with_entries(self, kind: str, change) -> dict[str, Content]:
        file, place, _ = ENTRIES[kind]
        data = _dump(self._files[file])
        change(data.setdefault(place, [] if kind == "flags" else {}) if place else data)
        return {file: type(self._files[file]).model_validate(data)}

    def create(self, kind: str, name: str, content, files: dict[str, Content] | None = None) -> None:
        """`files` are new ones that it needs."""
        for file in files or {}:
            folder, _, other = file.partition("/")
            self.check_name(folder, other.partition(".")[0])
        self.change(f"dodanie: {KIND_NAMES[kind]} {name}", self.with_new(kind, name, content) | (files or {}))

    def set_entry(self, kind: str, name: str, content, merge: str | None = None) -> None:
        self.change(f"zmiana: {KIND_NAMES[kind]} {name}",
                    self._with_entries(kind, lambda entries: _put_entry(entries, name, content)), merge)

    def uses(self, kind: str, name: str) -> list[str]:
        """The places that refer to the name: a file and, in a room, the element."""
        return [f"{file}: {element}" if element else file
                for file, content in self._files.items() if isinstance(content, BaseModel)
                for element in dict.fromkeys(
                    _uses(_dump(content), _fields(kind, file), _reference(kind, name), "", file == ITEMS))]

    def delete(self, kind: str, name: str) -> None:
        own = self._home(kind, name)
        uses = [use for use in self.uses(kind, name) if use.partition(": ")[0] != own]
        if uses:
            raise ProjectError(own, name, "nie można usunąć, bo używają tego: " + "; ".join(uses))
        files = {own: None}
        if kind in ENTRIES:
            files = self._with_entries(kind, lambda entries: entries.remove(name) if kind == "flags" else entries.pop(name))
        self.change(f"usunięcie: {KIND_NAMES[kind]} {name}", files)

    def rename(self, kind: str, old: str, new: str) -> None:
        """Give something another name, here and in every reference to it."""
        if old == new:
            return
        self.check_name(kind, new)
        files = self._with_references(kind, old, new)
        old_file = self._home(kind, old)
        content = files.pop(old_file, self._files[old_file])
        if kind in ENTRIES:
            data, place = _dump(content), ENTRIES[kind][1]
            if place:
                data[place] = _renamed(data[place], old, new)
            else:
                data = _renamed(data, old, new)
            files[old_file] = type(content).model_validate(data)
        else:
            files |= {file_name(kind, new): content, old_file: None}
        self.change(f"zmiana nazwy {old} na {new}", files)

    def _with_references(self, kind: str, old: str, new: str) -> dict[str, Content]:
        files: dict[str, Content] = {}
        for file, content in self._files.items():
            if isinstance(content, BaseModel):
                data = _dump(content)
                if _replace(data, _fields(kind, file), _reference(kind, old), _reference(kind, new)):
                    files[file] = type(content).model_validate(data)
        return files

    def _animation_places(self, sprite: str, name: str) -> Iterator[tuple[str, dict, list[tuple[dict, str]]]]:
        """Files with this animation of this sprite file, their data and the fields in it that hold the name."""
        hero = self.project.config.hero.sprite
        for file, content in self._files.items():
            if file != PROJECT and not file.startswith(("rooms/", "dialogs/")):
                continue
            data = _dump(content)
            if file == PROJECT:
                places = [(data["hero"], key) for key in ("walk", "up", "down")] if hero == sprite else []
            else:
                room = self._files.get(file if file.startswith("rooms/") else file_name("rooms", str(data.get("room"))))
                npcs = room.npcs if room else []
                scripts = list(data["nodes"].values()) if "nodes" in data else data  # nodes have any names
                actors = {npc.actor for npc in npcs if npc.sprite == sprite} | ({0} if hero == sprite else set())
                places = [(npc, "anim") for npc in data.get("npcs", []) if npc["sprite"] == sprite]
                places += [(play, "anim") for play in _plays(scripts) if play["actor"] in actors]
            places = [(holder, key) for holder, key in places if holder.get(key) == name]
            if places:
                yield file, data, places

    def set_hero(self, **fields) -> None:
        """Change the hero; another sprite file keeps only the walks that it has too."""
        config = self.project.config
        hero = {**config.hero.model_dump(), **fields}
        animations = self.project.sprites.get(hero["sprite"], {})
        if hero["walk"] not in animations and animations:
            hero["walk"] = next(iter(animations))
        for way in ("up", "down"):
            if hero[way] is None or hero["sprite"] != config.hero.sprite and hero[way] not in animations:
                del hero[way]
        self.change("zmiana bohatera", {PROJECT: config.model_copy(update={"hero": Hero(**hero)})})

    def rename_animation(self, sprite: str, old: str, new: str) -> None:
        """Give an animation another name, here and wherever a character with this sprite file plays it."""
        if old == new:
            return
        own = file_name("sprites", sprite)
        files: dict[str, Content] = {own: rename_animation(self._files[own], old, new)}
        for file, data, places in self._animation_places(sprite, old):
            for holder, key in places:
                holder[key] = new
            files[file] = type(self._files[file]).model_validate(data)
        self.change(f"zmiana nazwy animacji {old} na {new}", files)

    def delete_animation(self, sprite: str, name: str) -> None:
        own = file_name("sprites", sprite)
        uses = [file for file, _, _ in self._animation_places(sprite, name)]
        if uses:
            raise ProjectError(own, name, "nie można usunąć, bo używają tego: " + "; ".join(uses))
        self.change(f"usunięcie animacji {name}", {own: delete_animation(self._files[own], name)})

    def rename_verb(self, old: str, new: str) -> None:
        verbs, texts = self.project.config.verbs, self.project.texts
        if old == new:
            return
        if not new.strip() or new in verbs:
            raise ProjectError(PROJECT, new, "taki czasownik już jest" if new.strip() else "podaj czasownik")
        files = self._with_references("verbs", old, new)
        files[PROJECT] = self.project.config.model_copy(update={"verbs": _renamed(verbs, old, new)})
        files[TEXTS] = texts.model_copy(update={"defaults": _renamed(texts.defaults, old, new)})
        self.change(f"zmiana czasownika {old} na {new}", files)

    def rename_node(self, dialog: str, old: str, new: str) -> None:
        if old == new:
            return
        file, content = file_name("dialogs", dialog), self.project.dialogs[dialog]
        _check_name(file, new, list(content.nodes))
        data = _dump(content)
        _replace(data, {"start", "next"}, old, new)
        data["nodes"] = _renamed(data["nodes"], old, new)
        self.change(f"zmiana nazwy węzła {old} na {new}", {file: type(content).model_validate(data)})


def _different(one: dict[str, Content], other: dict[str, Content]) -> set[str]:
    return {file for file in one.keys() | other.keys() if one.get(file) != other.get(file)}


def is_free(folder: Path) -> bool:
    """Whether a new game can be put there."""
    return not folder.exists() or folder.is_dir() and not any(folder.iterdir())


def _check_name(file: str, name: str, names: list[str]) -> None:
    if not re.fullmatch(r"[a-z0-9_]{1,40}", name):
        raise ProjectError(file, name, "nazwa może mieć małe litery a–z, cyfry i znak _, najwyżej 40 znaków")
    if name in names:
        raise ProjectError(file, name, "taka nazwa już istnieje")


def _put_entry(entries: list | dict, name: str, content) -> None:
    if isinstance(entries, list):
        entries.append(name)
    else:
        entries[name] = _dump(content) if isinstance(content, BaseModel) else content


def _renamed(entries: list | dict, old: str, new: str) -> list | dict:
    """The same order, one name changed."""
    if isinstance(entries, list):
        return [new if name == old else name for name in entries]
    return {new if name == old else name: content for name, content in entries.items()}


def _reference(kind: str, name: str) -> str:
    return f"@{name}" if kind == "texts" else name


def _to_bytes(content: BaseModel | bytes) -> bytes:
    return content if isinstance(content, bytes) else to_json(content).encode("utf-8")


def _fields(kind: str, file: str) -> set[str]:
    if file == TEXTS:  # its keys are names given by the author
        return set()
    if kind == "rooms" and file == ITEMS:
        return {"start"}
    if kind == "texts" and file.startswith("rooms/"):
        return NAME_FIELDS[kind] | {"name"}  # of a hotspot
    return NAME_FIELDS[kind]


def _plays(data) -> Iterator[dict]:
    """The contents of all "anim" actions."""
    if isinstance(data, dict):
        if isinstance(data.get("anim"), dict):
            yield data["anim"]
        data = list(data.values())
    if isinstance(data, list):
        for value in data:
            yield from _plays(value)


def _uses(data, fields: set[str], name: str, element: str, named: bool = False) -> Iterator[str]:
    """The elements that hold the name; the keys of a `named` dictionary are elements too."""
    if isinstance(data, dict):
        element = data.get("id", element)
        for key, value in data.items():
            if not named and key in fields and name in _names(key, value):
                yield element
            inside = key if named or key in ("on_enter", "on_exit") else element
            yield from _uses(value, fields, name, inside, key == "nodes" and not named)
    elif isinstance(data, list):
        for value in data:
            yield from _uses(value, fields, name, element)


def _names(key: str, value) -> list:
    """The names in a field: a pair has a number after the name, and only the bands are a list of names."""
    if not isinstance(value, list):
        return [value]
    return value if key == "bands" else value[:1] if len(value) == 2 else []


def _replace(data, fields: set[str], old: str, new: str) -> bool:
    found = False
    if isinstance(data, dict):
        for key, value in data.items():
            if key in fields and old in _names(key, value):
                data[key], found = _renamed(value, old, new) if isinstance(value, list) else new, True
            else:
                found |= _replace(value, fields, old, new)
    elif isinstance(data, list):
        for value in data:
            found |= _replace(value, fields, old, new)
    return found
