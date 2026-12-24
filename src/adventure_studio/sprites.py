"""Reads project.sprite.json files saved by the Sprite Editor."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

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


def _animation(raw: dict) -> Animation:
    width, height = raw["width"], raw["height"]
    if width != 8 or not 1 <= height <= MAX_HEIGHT:
        raise ValueError(f"rozmiar {width}×{height}; dozwolona szerokość 8 i wysokość 1–{MAX_HEIGHT}")
    frames = []
    for number, frame in enumerate(raw["frames"]):
        rows = frame["pixels"]
        if len(rows) != height or any(len(row) != 8 or set(row) - set("0123") for row in rows):
            raise ValueError(f"klatka {number} nie ma {height} wierszy po 8 pikseli 0–3")
        frames.append((_plane(rows, 0), _plane(rows, 1)))
    if not frames:
        raise ValueError("animacja nie ma klatek")
    if len(frames) > MAX_FRAMES:
        raise ValueError(f"{len(frames)} klatek; limit to {MAX_FRAMES}")
    duration = raw["animation"]["frame_duration"]
    if not 1 <= duration <= 255:
        raise ValueError(f"czas klatki {duration} poza zakresem 1–255")
    color = raw["color"]
    color2 = raw.get("color2", color)
    if not (0 <= color <= 255 and 0 <= color2 <= 255):
        raise ValueError(f"kolory {color} i {color2}; dozwolone 0–255")
    return Animation(raw["description"], duration, raw["animation"]["loop"], color, color2, frames)


def load_sprites(path: Path, label: str | None = None) -> dict[str, Animation]:
    file = label or path.name
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ProjectError(file, "", f"nie można wczytać pliku: {error}") from error
    if data.get("version") != 1:
        raise ProjectError(file, "version", "obsługiwana jest tylko wersja 1")
    animations = {}
    for raw in data.get("sprites", []):
        name = str(raw.get("description", raw.get("id")))
        try:
            animations[name] = _animation(raw)
        except KeyError as error:
            raise ProjectError(file, name, f"brak pola {error}") from error
        except ValueError as error:
            raise ProjectError(file, name, str(error)) from error
    return animations
