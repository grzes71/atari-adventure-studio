"""Rooms saved up to version 1.11, where a room had two halves with a charset each, turned into bands.

It works on the contents of files, in the memory. The same files always give the same result, also
when only a part of it has reached the disk: saving may be interrupted.
"""

from __future__ import annotations

from collections.abc import Callable

from .model import BAND_COLORS, SCREEN_COLUMNS, SCREEN_ROWS, Files, OldRoom, Prefab, Room, file_name

HALF = SCREEN_ROWS // 2
NAME_LENGTH = 40


def upgrade(files: Files, unlisted: Callable = lambda file: None) -> Files:
    """The files without old rooms; the given ones do not change. `unlisted` reads what is in the game's
    folder under the name of a file that the project does not have: a new band must not replace it."""
    old = sorted(file for file, content in files.items() if isinstance(content, OldRoom))
    if not old:
        return files
    files = dict(files)
    ordinary = _ordinary_uses(files)
    for file in old:
        room: OldRoom = files[file]
        name = file.removeprefix("rooms/").removesuffix(".json")
        whole = room.charset_a == room.charset_b
        parts = [(0, SCREEN_ROWS, room.charset_a, "tlo")] if whole else \
            [(0, HALF, room.charset_a, "gora"), (HALF, HALF, room.charset_b, "dol")]
        bands, used = [], set()
        for start, rows, charset, suffix in parts:
            number = _background(files, room, start, rows, charset)
            if number is None:
                empty = Prefab(charset=charset, colors=room.colors[:BAND_COLORS], width=SCREEN_COLUMNS, height=rows,
                               tiles=[[0] * SCREEN_COLUMNS for _ in range(rows)])
                bands.append(_add(files, f"{name}_{suffix}", empty, unlisted))
                continue
            used.add(number)
            own = room.map[number].prefab
            prefab: Prefab = files[file_name("prefabs", own)]
            colored = _with_colors(prefab, room.colors[:BAND_COLORS])
            if own not in ordinary and prefab.colors in (None, colored.colors):
                files[file_name("prefabs", own)] = colored
                bands.append(own)
            else:
                bands.append(_add(files, f"{own}_{name}", colored, unlisted))
        data = room.model_dump(mode="json", by_alias=True, exclude_unset=True)
        for field in ("colors", "charset_a", "charset_b"):
            del data[field]
        data["map"] = [placed for number, placed in enumerate(data["map"]) if number not in used]
        files[file] = Room.model_validate({"bands": bands, "shared_color": room.colors[BAND_COLORS], **data})
    return files


def _with_colors(prefab: Prefab, colors: list[int]) -> Prefab:
    data = prefab.model_dump()
    return Prefab(charset=data.pop("charset"), **data | {"colors": colors})


def _background(files: Files, room: OldRoom, start: int, rows: int, charset: str) -> int | None:
    """The place on the map of the prefab that lies under everything else here and fills it exactly."""
    for number, placed in enumerate(room.map):
        prefab = files.get(file_name("prefabs", placed.prefab))
        if prefab is None:
            continue
        top = placed.at[1]
        if top < start + rows and top + prefab.height > start:
            exact = (*placed.at, prefab.width, prefab.height) == (0, start, SCREEN_COLUMNS, rows)
            return number if exact and prefab.charset == charset else None
    return None


def _ordinary_uses(files: Files) -> set[str]:
    """Prefabs that lie somewhere as a part of a picture, so that they cannot become bands themselves."""
    found = set()
    for content in files.values():
        if not isinstance(content, Room):
            continue
        grounds = set()
        if isinstance(content, OldRoom):
            parts = [(0, SCREEN_ROWS)] if content.charset_a == content.charset_b else [(0, HALF), (HALF, HALF)]
            charsets = content.charset_a, content.charset_b
            grounds = {_background(files, content, *part, charset) for part, charset in zip(parts, charsets)}
        found |= {placed.prefab for number, placed in enumerate(content.map) if number not in grounds}
        found |= {state.prefab for one in content.objects for state in one.states}
    return found


def _add(files: Files, name: str, prefab: Prefab, unlisted: Callable) -> str:
    """Under this name or, when something else has it, with a number."""
    number, free = 1, name[:NAME_LENGTH]
    while (files.get(file := file_name("prefabs", free)) or unlisted(file) or prefab) != prefab:
        number += 1
        free = f"{name[:NAME_LENGTH - len(str(number))]}{number}"
    files[file_name("prefabs", free)] = prefab
    return free
