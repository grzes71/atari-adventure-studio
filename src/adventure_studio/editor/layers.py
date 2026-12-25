"""What can be pointed at, moved and removed in a room, layer by layer.

Every change returns the new content of files, ready for Document.change().
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel

from ..errors import ProjectError
from ..model import (
    MAX_HOTSPOTS, MAX_OBJECTS, MAX_WALK_AREAS, SCREEN_COLUMNS, SCREEN_ROWS, ZONE_ROWS,
    Cell, Config, Hotspot, Npc, ObjectState, PlacedPrefab, Prefab, Project, Rect, Room, RoomObject,
)
from ..assets import object_rect, render_map
from ..picture import SPRITE_WIDTH, TILE_HEIGHT, TILE_WIDTH, sprite_place
from .geometry import clamp_cell, nearest_cell

Changes = dict[str, BaseModel | bytes | None]
MAX_NPCS = 2
NEW_COLORS = [0, 6, 10, 134, 28]  # of a room, when there is none to take them from


@dataclass(frozen=True)
class Item:
    rect: Rect
    label: str
    frame: tuple[int, int, int, int]  # x, y, width, height in the picture's pixels
    resizable: bool = False
    stand: Cell | None = None


def _item(rect: Rect, label: str, **options) -> Item:
    x1, y1, x2, y2 = rect
    frame = x1 * TILE_WIDTH, y1 * TILE_HEIGHT, (x2 - x1 + 1) * TILE_WIDTH, (y2 - y1 + 1) * TILE_HEIGHT
    return Item(rect, label, frame, **options)


def _sized(x: int, y: int, width: int, height: int) -> Rect:
    return x, y, x + width - 1, y + height - 1


def _replaced(items: list, index: int, new) -> list:
    return [new if n == index else old for n, old in enumerate(items)]


def unique(name: str, taken) -> str:
    """The name, with a number when it is taken."""
    number, result = 2, name
    while result in taken:
        result, number = f"{name}{number}", number + 1
    return result


class Layer:
    field = ""  # the list in Room

    def items(self, project: Project, room: str) -> list[Item]:
        raise NotImplementedError

    def place(self, project: Project, room: str, index: int, rect: Rect) -> Changes:
        """Move or resize one item."""
        raise NotImplementedError

    def content(self, project: Project, room: str) -> list:
        return getattr(project.rooms[room], self.field)

    def update(self, project: Project, room: str, content: list) -> Changes:
        return {f"rooms/{room}.json": project.rooms[room].model_copy(update={self.field: content})}

    def replace(self, project: Project, room: str, index: int, **fields) -> Changes:
        content = self.content(project, room)
        return self.update(project, room, _replaced(content, index, content[index].model_copy(update=fields)))

    def delete(self, project: Project, room: str, index: int) -> Changes:
        content = self.content(project, room)
        return self.update(project, room, content[:index] + content[index + 1 :])

    def reorder(self, project: Project, room: str, index: int, step: int) -> Changes:
        content = list(self.content(project, room))
        if 0 <= index + step < len(content):
            content.insert(index + step, content.pop(index))
        return self.update(project, room, content)

    def _add(self, project: Project, room: str, new, limit: int | None = None) -> Changes:
        content = self.content(project, room)
        if limit is not None and len(content) >= limit:
            raise ProjectError(f"rooms/{room}.json", self.field, f"więcej się nie zmieści; limit to {limit}")
        return self.update(project, room, [*content, new])


def zone_rows(room: Room, charset: str | None) -> tuple[int, int]:
    """The first row and the end of the zone where this charset is used."""
    if charset == room.charset_a != room.charset_b:
        return 0, ZONE_ROWS
    if charset == room.charset_b != room.charset_a:
        return ZONE_ROWS, SCREEN_ROWS
    return 0, SCREEN_ROWS


def usable_prefabs(project: Project, room: str) -> list[str]:
    charsets = project.rooms[room].charset_a, project.rooms[room].charset_b
    return [name for name, prefab in project.prefabs.items() if prefab.charset in charsets]


def _place_prefab(project: Project, room: str, prefab: str | None, cell: Cell) -> Cell:
    found = project.prefabs.get(prefab)
    width, height = (found.width, found.height) if found else (1, 1)
    return clamp_cell(cell, width, height, zone_rows(project.rooms[room], found and found.charset))


class MapLayer(Layer):
    field = "map"

    def items(self, project, room):
        found = []
        for placed in project.rooms[room].map:
            prefab = project.prefabs.get(placed.prefab)
            size = (prefab.width, prefab.height) if prefab else (1, 1)
            found.append(_item(_sized(*placed.at, *size), placed.prefab))
        return found

    def place(self, project, room, index, rect):
        prefab = self.content(project, room)[index].prefab
        return self.replace(project, room, index, at=_place_prefab(project, room, prefab, rect[:2]))

    def add(self, project: Project, room: str, prefab: str, cell: Cell) -> Changes:
        return self._add(project, room, PlacedPrefab(prefab=prefab, at=_place_prefab(project, room, prefab, cell)))


class ObjectLayer(Layer):
    field = "objects"

    def fit(self, project: Project, room: str, states: list[ObjectState], cell: Cell) -> Cell:
        for state in states:  # the biggest one has the last word
            cell = _place_prefab(project, room, state.prefab, cell)
        return cell

    def items(self, project, room):
        found = []
        for obj in project.rooms[room].objects:
            known = [state for state in obj.states if state.prefab in project.prefabs]
            x, y, width, height = object_rect(obj.model_copy(update={"states": known}), project)
            found.append(_item(_sized(x, y, width, height), obj.id))
        return found

    def place(self, project, room, index, rect):
        states = self.content(project, room)[index].states
        return self.replace(project, room, index, at=self.fit(project, room, states, rect[:2]))

    def add(self, project: Project, room: str, prefab: str, cell: Cell) -> Changes:
        name = unique(prefab, [obj.id for obj in project.rooms[room].objects])
        states = [ObjectState(prefab=prefab)]
        new = RoomObject(id=name, at=self.fit(project, room, states, cell), states=states)
        return self._add(project, room, new, MAX_OBJECTS)


class HotspotLayer(Layer):
    field = "hotspots"

    def items(self, project, room):
        return [_item(spot.rect, spot.name, resizable=True, stand=spot.stand)
                for spot in project.rooms[room].hotspots]

    def place(self, project, room, index, rect):
        return self.replace(project, room, index, rect=rect)

    def move_stand(self, project: Project, room: str, index: int, cell: Cell) -> Changes:
        return self.replace(project, room, index, stand=clamp_cell(cell))

    def add(self, project: Project, room: str, rect: Rect) -> Changes:
        content = project.rooms[room]
        stand = nearest_cell(content.walk, ((rect[0] + rect[2]) // 2, rect[3] + 1))
        new = Hotspot(id=unique("hotspot", [spot.id for spot in content.hotspots]), name="Nowy", rect=rect,
                      stand=stand, facing="right", rules=[])
        return self._add(project, room, new, MAX_HOTSPOTS)


class WalkLayer(Layer):
    field = "walk"

    def items(self, project, room):
        return [_item(rect, str(number), resizable=True)
                for number, rect in enumerate(project.rooms[room].walk, start=1)]

    def place(self, project, room, index, rect):
        return self.update(project, room, _replaced(self.content(project, room), index, rect))

    def add(self, project: Project, room: str, rect: Rect) -> Changes:
        return self._add(project, room, rect, MAX_WALK_AREAS)

    def delete(self, project, room, index):
        if len(self.content(project, room)) == 1:
            raise ProjectError(f"rooms/{room}.json", "walk", "lokacja musi mieć co najmniej jedną strefę ruchu")
        return super().delete(project, room, index)


class ActorLayer(Layer):
    """The NPCs and, last, the hero if the game starts in this room."""

    field = "npcs"

    def items(self, project, room):
        config = project.config
        found = [self._actor(project, npc.sprite, npc.anim, npc.at, npc.sprite) for npc in project.rooms[room].npcs]
        if config.start.room == room:
            found.append(self._actor(project, config.hero.sprite, config.hero.walk, config.start.at, "Bohater"))
        return found

    def _actor(self, project: Project, sprite: str, anim: str, at: Cell, label: str) -> Item:
        animation = project.sprites.get(sprite, {}).get(anim)
        if animation is None:
            return _item((*at, *at), label)
        return Item((*at, *at), label, (*sprite_place(animation, at), SPRITE_WIDTH, animation.height))

    def is_hero(self, project: Project, room: str, index: int) -> bool:
        return index == len(project.rooms[room].npcs)

    def place(self, project, room, index, rect):
        if self.is_hero(project, room, index):
            return self.start_here(project, room, rect[:2])
        return self.replace(project, room, index, at=clamp_cell(rect[:2]))

    def renumber(self, project: Project, room: str, index: int, number: int) -> Changes:
        """Give an NPC this number, here and in the room's scripts; the NPC that had it gets the old one."""
        npcs = self.content(project, room)
        swap = {npcs[index].actor: number} | {npc.actor: npcs[index].actor for npc in npcs if npc.actor == number}
        files = {f"rooms/{room}.json": project.rooms[room]}
        files |= {f"dialogs/{name}.json": dialog for name, dialog in project.dialogs.items() if dialog.room == room}
        changes = {}
        for file, content in files.items():
            data = content.model_dump(mode="json", by_alias=True, exclude_unset=True)
            for npc in data.get("npcs", []):
                npc["actor"] = swap.get(npc["actor"], npc["actor"])
            _renumber_animations(data, swap)
            changes[file] = type(content).model_validate(data)
        return changes

    def start_here(self, project: Project, room: str, cell: Cell | None = None) -> Changes:
        config: Config = project.config
        x1, y1, x2, y2 = project.rooms[room].walk[0]
        at = clamp_cell(cell) if cell else ((x1 + x2) // 2, (y1 + y2) // 2)
        return {"project.json": config.model_copy(
            update={"start": config.start.model_copy(update={"room": room, "at": at})})}

    def add(self, project: Project, room: str, sprite: str, cell: Cell) -> Changes:
        taken = {npc.actor for npc in project.rooms[room].npcs}
        if len(taken) >= MAX_NPCS:
            raise ProjectError(f"rooms/{room}.json", "npcs", f"więcej się nie zmieści; limit to {MAX_NPCS}")
        animations = project.sprites[sprite]
        if not animations:
            raise ProjectError(f"sprites/{sprite}.sprite.json", sprite, "plik nie ma animacji")
        new = Npc(actor=min({1, 2} - taken), sprite=sprite, anim=next(iter(animations)), at=clamp_cell(cell))
        return self._add(project, room, new)

    def delete(self, project, room, index):
        if self.is_hero(project, room, index):
            raise ProjectError("project.json", "start", "bohater musi gdzieś zaczynać; ustaw start w innej lokacji")
        return super().delete(project, room, index)


def _renumber_animations(data, swap: dict[int, int]) -> None:
    for value in data.values() if isinstance(data, dict) else data if isinstance(data, list) else ():
        _renumber_animations(value, swap)
    if isinstance(data, dict) and isinstance(data.get("anim"), dict):
        actor = data["anim"].get("actor", 0)
        if actor in swap:
            data["anim"]["actor"] = swap[actor]


LAYERS: dict[str, Layer] = {
    "map": MapLayer(), "objects": ObjectLayer(), "hotspots": HotspotLayer(), "walk": WalkLayer(),
    "actors": ActorLayer(),
}


def cut_prefab(project: Project, room: str, rect: Rect) -> Prefab:
    """A prefab with this part of the room's background."""
    content = project.rooms[room]
    x1, y1, x2, y2 = rect
    if content.charset_a != content.charset_b and y1 < ZONE_ROWS <= y2:
        raise ProjectError(f"rooms/{room}.json", "map", "fragment musi leżeć w jednej połowie ekranu")
    tiles = render_map(room, project)
    rows = [list(tiles[y * SCREEN_COLUMNS + x1 : y * SCREEN_COLUMNS + x2 + 1]) for y in range(y1, y2 + 1)]
    charset = content.charset_a if y1 < ZONE_ROWS else content.charset_b
    return Prefab(charset=charset, width=x2 - x1 + 1, height=y2 - y1 + 1, tiles=rows)
