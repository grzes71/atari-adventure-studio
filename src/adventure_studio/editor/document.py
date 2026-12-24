"""An open project: changes, undo, saving and names. Knows nothing about windows."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from pydantic import BaseModel

from ..errors import ProjectError
from ..model import Project, assemble, file_name, project_files, read_file, read_files
from ..problems import find_problems
from ..writer import save_file, to_json

Content = BaseModel | bytes | None  # None: there is no such file

# The fields that hold names of each kind, wherever they are in a file.
NAME_FIELDS = {
    "rooms": {"room"},
    "prefabs": {"prefab"},
    "charsets": {"charset", "charset_a", "charset_b"},
    "sprites": {"sprite"},
}
KIND_NAMES = {"rooms": "lokacja", "prefabs": "prefab", "charsets": "zestaw znaków", "sprites": "plik sprite'ów"}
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
        self._files = read_files(self.root)
        self._disk: dict[str, Content] = dict(self._files)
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
        return {f for f in self._files.keys() | self._disk.keys() if self._files.get(f) != self._disk.get(f)}

    def changed_files(self) -> set[str]:
        """Files whose newest good version is not on the disk."""
        return self._edited() | self.broken.keys()

    def save(self) -> None:
        """Write the changed files; new ones first, so that an interrupted rename loses nothing."""
        self.finish_step()
        for file in sorted(self.changed_files(), key=lambda file: (file not in self._files, file)):
            content = self._files.get(file)
            try:
                if content is None:
                    (self.root / file).unlink(missing_ok=True)
                else:
                    save_file(self.root / file, _to_bytes(content))
            except OSError as error:
                raise ProjectError(file, "", f"nie można zapisać pliku: {error.strerror or error}") from error
            self._disk[file] = content
            self.broken.pop(file, None)

    def check_disk(self) -> DiskChange:
        """Load what other programs changed, except files changed in the editor too.

        Files that cannot be read land in `broken` until they can; the last good version stays.
        """
        result, loaded = DiskChange(), {}
        on_disk = {path.relative_to(self.root).as_posix() for path in project_files(self.root)}
        edited = self._edited()
        for file in sorted(on_disk | self._disk.keys()):
            try:
                content = read_file(self.root, file) if file in on_disk else None
            except ProjectError as error:
                self.broken[file] = error
                continue
            self.broken.pop(file, None)
            if content == self._disk.get(file):
                continue
            if file in edited and content != self._files.get(file):
                result.conflicts[file] = content
            else:
                loaded[file] = content
        for file in self.broken.keys() - on_disk - self._disk.keys():
            del self.broken[file]  # it was never a part of the project and it is gone
        self._disk |= loaded
        self._load({file: content for file, content in loaded.items() if content != self._files.get(file)})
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
        self._disk |= conflicts

    def take_disk_version(self, conflicts: dict[str, Content]) -> None:
        self._disk |= conflicts
        self.finish_step()
        self.change("wczytanie plików z dysku", conflicts)

    # --- names ---------------------------------------------------------------

    def names(self, kind: str) -> list[str]:
        return list(getattr(self.project, kind))

    def content(self, kind: str, name: str) -> BaseModel | bytes:
        return self._files[file_name(kind, name)]

    def check_name(self, kind: str, name: str) -> None:
        file = file_name(kind, name)
        if not re.fullmatch(r"[a-z0-9_]{1,40}", name):
            raise ProjectError(file, name, "nazwa może mieć małe litery a–z, cyfry i znak _, najwyżej 40 znaków")
        if name in RESERVED:
            raise ProjectError(file, name, "tej nazwy nie wolno używać w systemie Windows")
        if name in self.names(kind):
            raise ProjectError(file, name, "taka nazwa już istnieje")

    def create(self, kind: str, name: str, content: BaseModel | bytes) -> None:
        self.check_name(kind, name)
        self.change(f"dodanie: {KIND_NAMES[kind]} {name}", {file_name(kind, name): content})

    def uses(self, kind: str, name: str) -> list[str]:
        """The places that refer to the name: a file and, in a room, the element."""
        return [f"{file}: {element}" if element else file
                for file, content in self._files.items() if isinstance(content, BaseModel)
                for element in dict.fromkeys(_uses(_dump(content), _fields(kind, file), name, ""))]

    def delete(self, kind: str, name: str) -> None:
        own = file_name(kind, name)
        uses = [use for use in self.uses(kind, name) if use.partition(": ")[0] != own]
        if uses:
            raise ProjectError(file_name(kind, name), name, "nie można usunąć, bo używają tego: " + "; ".join(uses))
        self.change(f"usunięcie: {KIND_NAMES[kind]} {name}", {file_name(kind, name): None})

    def rename(self, kind: str, old: str, new: str) -> None:
        """Give a file another name, here and in every reference to it."""
        if old == new:
            return
        self.check_name(kind, new)
        old_file, new_file = file_name(kind, old), file_name(kind, new)
        files: dict[str, Content] = {}
        for file, content in self._files.items():
            if isinstance(content, BaseModel):
                data = _dump(content)
                if _replace(data, _fields(kind, file), old, new):
                    files[file] = type(content).model_validate(data)
        files[new_file] = files.pop(old_file, self._files[old_file])
        files[old_file] = None
        self.change(f"zmiana nazwy {old} na {new}", files)


def _to_bytes(content: BaseModel | bytes) -> bytes:
    return content if isinstance(content, bytes) else to_json(content).encode("utf-8")


def _dump(content: BaseModel):
    return content.model_dump(mode="json", by_alias=True, exclude_unset=True)


def _fields(kind: str, file: str) -> set[str]:
    if file == "texts.json":  # its keys are names given by the author
        return set()
    if kind == "rooms" and file == "items.json":
        return {"start"}
    return NAME_FIELDS[kind]


def _uses(data, fields: set[str], name: str, element: str) -> Iterator[str]:
    if isinstance(data, dict):
        element = data.get("id", element)
        for key, value in data.items():
            if key in fields and value == name:
                yield element
            yield from _uses(value, fields, name, element)
    elif isinstance(data, list):
        for value in data:
            yield from _uses(value, fields, name, element)


def _replace(data, fields: set[str], old: str, new: str) -> bool:
    found = False
    if isinstance(data, dict):
        for key, value in data.items():
            if key in fields and value == old:
                data[key], found = new, True
            else:
                found |= _replace(value, fields, old, new)
    elif isinstance(data, list):
        for value in data:
            found |= _replace(value, fields, old, new)
    return found
