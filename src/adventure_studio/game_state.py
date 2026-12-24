"""The game's state bytes, named as in the project."""

from __future__ import annotations

from dataclasses import dataclass

from . import abi
from .model import Project

INVENTORY_NAME = "ekwipunek"
_MODES = {number: name for name, number in abi.MODE.items()}


def _offset(name: str) -> int:
    return abi.STATE[name] - abi.STATE["FLAGS"]


@dataclass(frozen=True)
class GameState:
    room: str | None
    mode: str
    hero: tuple[int, int]
    flags: dict[str, bool]
    vars: dict[str, int]
    items: dict[str, str | None]  # a room, INVENTORY_NAME or None for nowhere

    @classmethod
    def read(cls, state: bytes, project: Project) -> GameState:
        """Decode abi.STATE_SIZE bytes from FLAGS on. Works before the game has set them, too."""
        rooms = dict(enumerate(project.rooms))
        flags = state[_offset("FLAGS") :]
        places = rooms | {abi.INVENTORY: INVENTORY_NAME}
        return cls(
            room=rooms.get(state[_offset("ROOM")]),
            mode=_MODES.get(state[_offset("MODE")], "LOADING"),
            hero=(state[_offset("HERO_X")], state[_offset("HERO_Y")]),
            flags={name: bool(flags[n >> 3] >> (n & 7) & 1) for n, name in enumerate(project.config.flags)},
            vars={name: state[_offset("VARS") + n] for n, name in enumerate(project.config.vars)},
            items={name: places.get(state[_offset("ITEMS") + n]) for n, name in enumerate(project.items)},
        )


def flag_poke(project: Project, name: str, value: bool, state: bytes) -> tuple[int, bytes]:
    """Address and bytes that set a flag; `state` supplies the flags sharing its byte."""
    number = project.config.flags.index(name)
    mask = 1 << (number & 7)
    byte = state[_offset("FLAGS") + (number >> 3)]
    return abi.STATE["FLAGS"] + (number >> 3), bytes([byte | mask if value else byte & ~mask])


def var_poke(project: Project, name: str, value: int) -> tuple[int, bytes]:
    return abi.STATE["VARS"] + list(project.config.vars).index(name), bytes([value])


def item_poke(project: Project, name: str, place: str | None) -> tuple[int, bytes]:
    if place is None:
        number = abi.NOWHERE
    elif place == INVENTORY_NAME:
        number = abi.INVENTORY
    else:
        number = list(project.rooms).index(place)
    return abi.STATE["ITEMS"] + list(project.items).index(name), bytes([number])
