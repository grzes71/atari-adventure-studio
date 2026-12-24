"""Reads project.sprite.json files saved by the Sprite Editor."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ValidationError

from .errors import ProjectError

MAX_HEIGHT = 32
MAX_FRAMES = 127  # the engine doubles the frame number in one byte


@dataclass(frozen=True)
class Animation:
    name: str
    frame_duration: int
    loop: bool
    color: int
    color2: int
    # One (first player, second player) pair of row bytes per frame.
    frames: list[tuple[bytes, bytes]]

    @property
    def height(self) -> int:
        return len(self.frames[0][0])

    @property
    def two_players(self) -> bool:
        return any(any(second) for _, second in self.frames)


def _plane(rows: list[str], bit: int) -> bytes:
    return bytes(sum((int(pixel) >> bit & 1) << (7 - x) for x, pixel in enumerate(row)) for row in rows)


class _Timing(BaseModel):
    frame_duration: int
    loop: bool


class _Frame(BaseModel):
    pixels: list[str]


class _Sprite(BaseModel):
    """One animation as the Sprite Editor writes it; other fields are ignored."""

    width: int
    height: int
    color: int
    color2: int | None = None
    animation: _Timing
    frames: list[_Frame]


def _animation(name: str, raw: _Sprite) -> Animation:
    width, height = raw.width, raw.height
    if width != 8 or not 1 <= height <= MAX_HEIGHT:
        raise ValueError(f"rozmiar {width}×{height}; dozwolona szerokość 8 i wysokość 1–{MAX_HEIGHT}")
    frames = []
    for number, frame in enumerate(raw.frames):
        rows = frame.pixels
        if len(rows) != height or any(len(row) != 8 or set(row) - set("0123") for row in rows):
            raise ValueError(f"klatka {number} nie ma {height} wierszy po 8 pikseli 0–3")
        frames.append((_plane(rows, 0), _plane(rows, 1)))
    if not frames:
        raise ValueError("animacja nie ma klatek")
    if len(frames) > MAX_FRAMES:
        raise ValueError(f"{len(frames)} klatek; limit to {MAX_FRAMES}")
    duration = raw.animation.frame_duration
    if not 1 <= duration <= 255:
        raise ValueError(f"czas klatki {duration} poza zakresem 1–255")
    color, color2 = raw.color, raw.color if raw.color2 is None else raw.color2
    if not (0 <= color <= 255 and 0 <= color2 <= 255):
        raise ValueError(f"kolory {color} i {color2}; dozwolone 0–255")
    return Animation(name, duration, raw.animation.loop, color, color2, frames)


def load_sprites(path: Path) -> dict[str, Animation]:
    return parse_sprites(path.read_bytes(), path.name)


def parse_sprites(content: bytes, file: str) -> dict[str, Animation]:
    """The animations by name; `file` names the source in errors."""
    try:
        data = json.loads(content.decode("utf-8-sig"))
    except ValueError as error:
        raise ProjectError(file, "", f"nie można wczytać pliku: {error}") from error
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ProjectError(file, "version", "obsługiwana jest tylko wersja 1")
    sprites = data.get("sprites", [])
    if not isinstance(sprites, list) or not all(isinstance(raw, dict) for raw in sprites):
        raise ProjectError(file, "sprites", "to musi być lista animacji")
    animations = {}
    for raw in sprites:
        name = str(raw.get("description", raw.get("id")))
        try:
            animations[name] = _animation(name, _Sprite.model_validate(raw))
        except ValidationError as error:
            first = error.errors()[0]
            field = ".".join(str(part) for part in first["loc"])
            raise ProjectError(file, name, f"{field}: {first['msg']}") from error
        except ValueError as error:
            raise ProjectError(file, name, str(error)) from error
    return animations
