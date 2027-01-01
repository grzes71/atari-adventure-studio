"""Changes to a sprite file: every function takes the file's bytes and gives new ones.

Fields that this program does not know stay in the file.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable, Collection

from .errors import ProjectError
from .sprites import MAX_FRAMES, parse_sprites
from .writer import format_json

WIDTH = 8
EMPTY = "0" * WIDTH
MAX_NAME = 40
NEW_HEIGHT, NEW_COLOR, NEW_COLOR2, NEW_DURATION = 24, 0x1A, 0x84, 8


def _blank(name: str, number: int) -> dict:
    return {"id": number, "description": name, "width": WIDTH, "height": NEW_HEIGHT, "color": NEW_COLOR,
            "color_mode": 4, "color2": NEW_COLOR2, "animation": {"frame_duration": NEW_DURATION, "loop": True},
            "frames": [{"pixels": [EMPTY] * NEW_HEIGHT}]}


def _write(data: dict) -> bytes:
    content = (format_json(data) + "\n").encode("utf-8")
    parse_sprites(content, "")  # refuses what the game could not show
    return content


def _read(content: bytes) -> dict:
    data = json.loads(content.decode("utf-8-sig"))
    data.setdefault("sprites", [])
    return data


def _name(raw: dict) -> str:
    return str(raw.get("description", raw.get("id")))


def _find(data: dict, name: str) -> dict:
    return next(raw for raw in reversed(data["sprites"]) if _name(raw) == name)  # the last one counts when reading


def _change(content: bytes, name: str, change: Callable[[dict], None]) -> bytes:
    """The same bytes when nothing has changed."""
    data = _read(content)
    before = copy.deepcopy(data)
    change(_find(data, name))
    return content if data == before else _write(data)


def new_file() -> bytes:
    return _write({"version": 1, "sprites": [_blank("stoi", 1)]})


# --- animations --------------------------------------------------------------


def _check_name(data: dict, name: str) -> None:
    if not name.strip() or len(name) > MAX_NAME:
        raise ProjectError("", name, f"nazwa animacji musi mieć od 1 do {MAX_NAME} znaków")
    if name in map(_name, data["sprites"]):
        raise ProjectError("", name, "taka animacja już jest w tym pliku")


def add_animation(content: bytes, name: str, like: str | None = None) -> bytes:
    """A copy of the animation `like`, or an empty one."""
    data = _read(content)
    _check_name(data, name)
    number = 1 + max((raw["id"] for raw in data["sprites"] if isinstance(raw.get("id"), int)), default=0)
    new = copy.deepcopy(_find(data, like)) | {"id": number, "description": name} if like is not None else _blank(name, number)
    data["sprites"].append(new)
    return _write(data)


def delete_animation(content: bytes, name: str) -> bytes:
    data = _read(content)
    left = [raw for raw in data["sprites"] if _name(raw) != name]
    if not left:
        raise ProjectError("", name, "to jedyna animacja w pliku")
    return _write(data | {"sprites": left})


def _unique(name: str, taken: Collection[str]) -> str:
    name = name[:MAX_NAME] if name.strip() else "animacja"
    number, result = 2, name
    while result in taken:
        result, number = f"{name[:MAX_NAME - len(str(number))]}{number}", number + 1
    return result


def import_animations(
    content: bytes,
    source: bytes,
    names: list[str] | None = None,
    replace: bool = False,
) -> tuple[bytes, list[str]]:
    """Copy animations from a Sprite Editor file into `content`; returns new bytes and imported names."""
    parse_sprites(source, "")
    src_data = _read(source)
    src_by_name = {_name(raw): raw for raw in src_data["sprites"]}
    wanted = list(src_by_name) if names is None else list(dict.fromkeys(names))
    for name in wanted:
        if name not in src_by_name:
            raise ProjectError("", name, "brak takiej animacji w pliku źródłowym")
    if not wanted:
        return content, []

    dst_data = _read(content)
    dst_data.setdefault("version", 1)
    sprites = dst_data["sprites"]
    existing = [_name(raw) for raw in sprites]
    next_id = 1 + max((raw["id"] for raw in sprites if isinstance(raw.get("id"), int)), default=0)
    imported: list[str] = []

    for name in wanted:
        raw = copy.deepcopy(src_by_name[name])
        if replace and name in existing:
            index = next(i for i in range(len(sprites) - 1, -1, -1) if _name(sprites[i]) == name)
            old_id = sprites[index].get("id")
            raw["id"] = old_id if isinstance(old_id, int) else next_id
            if not isinstance(old_id, int):
                next_id += 1
            raw["description"] = name
            sprites[index] = raw
            imported.append(name)
        else:
            target = _unique(name, existing)
            raw["id"] = next_id
            next_id += 1
            raw["description"] = target
            sprites.append(raw)
            existing.append(target)
            imported.append(target)

    return _write(dst_data), imported


def rename_animation(content: bytes, old: str, new: str) -> bytes:
    data = _read(content)
    _check_name(data, new)
    _find(data, old)["description"] = new
    return _write(data)


def set_timing(content: bytes, name: str, duration: int | None = None, loop: bool | None = None) -> bytes:
    fields = {"frame_duration": duration, "loop": loop}
    return _change(content, name, lambda raw: raw["animation"].update(
        {key: value for key, value in fields.items() if value is not None}))


def set_colors(content: bytes, name: str, color: int | None = None, color2: int | None = None) -> bytes:
    fields = {"color": color, "color2": color2}
    return _change(content, name, lambda raw: raw.update(
        {key: value for key, value in fields.items() if value is not None}))


def resize(content: bytes, name: str, height: int) -> bytes:
    """Rows come and go at the top, because the feet are at the bottom."""
    def change(raw: dict) -> None:
        missing = height - int(raw["height"])
        for frame in raw["frames"]:
            frame["pixels"] = [EMPTY] * missing + frame["pixels"][max(0, -missing):]
        raw["height"] = height

    return _change(content, name, change)


# --- frames ------------------------------------------------------------------


def add_frame(content: bytes, name: str, at: int, duplicate: bool) -> bytes:
    """Put a frame after frame `at`: its copy or an empty one."""
    def change(raw: dict) -> None:
        if len(raw["frames"]) >= MAX_FRAMES:
            raise ProjectError("", name, f"animacja może mieć najwyżej {MAX_FRAMES} klatek")
        frame = copy.deepcopy(raw["frames"][at])
        if not duplicate:
            frame["pixels"] = [EMPTY] * int(raw["height"])
        raw["frames"].insert(at + 1, frame)

    return _change(content, name, change)


def delete_frame(content: bytes, name: str, at: int) -> bytes:
    def change(raw: dict) -> None:
        if len(raw["frames"]) == 1:
            raise ProjectError("", name, "animacja musi mieć choć jedną klatkę")
        del raw["frames"][at]

    return _change(content, name, change)


def move_frame(content: bytes, name: str, at: int, to: int) -> bytes:
    return _change(content, name, lambda raw: raw["frames"].insert(to, raw["frames"].pop(at)))


def set_pixels(content: bytes, name: str, frame: int, pixels: dict[tuple[int, int], int]) -> bytes:
    """Pixels are 0 (background), 1 (first colour), 2 (second) or 3 (both); places outside are left out."""
    def change(raw: dict) -> None:
        rows = [list(row) for row in raw["frames"][frame]["pixels"]]
        inside = {(x, y): value for (x, y), value in pixels.items() if 0 <= x < WIDTH and 0 <= y < len(rows)}
        for (x, y), value in inside.items():
            rows[y][x] = str(value)
        raw["frames"][frame]["pixels"] = ["".join(row) for row in rows]
        if raw.get("color2") is None and any(value & 2 for value in inside.values()):
            raw["color2"] = int(raw["color"]) ^ 8  # until now the same as the first one

    return _change(content, name, change)


def transform(content: bytes, name: str, frame: int, move: str) -> bytes:
    """Move the picture by a pixel ("left", "right", "up", "down") or turn it round ("flip")."""
    moves = {
        "left": lambda rows: [row[1:] + "0" for row in rows],
        "right": lambda rows: ["0" + row[:-1] for row in rows],
        "up": lambda rows: [*rows[1:], EMPTY],
        "down": lambda rows: [EMPTY, *rows[:-1]],
        "flip": lambda rows: [row[::-1] for row in rows],
    }

    def change(raw: dict) -> None:
        raw["frames"][frame]["pixels"] = moves[move](raw["frames"][frame]["pixels"])

    return _change(content, name, change)
