from pathlib import Path

import pytest

from adventure_studio import abi
from adventure_studio.builder import build
from adventure_studio.emulator import SCREEN_WIDTH, Emulator
from adventure_studio.model import load_project, read_project
from adventure_studio.picture import PALETTE, ROOM_HEIGHT, ROOM_WIDTH, draw_sprite, prefab_picture, room_picture
from conftest import ROOM, edit_json

EXAMPLE = Path(__file__).parents[1] / "examples/wieza"
LEFT, TOP = 32, 24  # of the room in the emulator's picture


@pytest.mark.parametrize("room", ["karczma", "podworze", "wieza"])
def test_room_looks_like_in_the_emulator(room, tmp_path):
    result = build(EXAMPLE, start_room=room, out=tmp_path)
    objects = {"karczma": {"lina": 0}, "podworze": {"drzwi_wiezy": 1}, "wieza": {"latarnia": 1}}[room]
    assert different_pixels(result, room, objects) == []


def different_pixels(result, room, objects) -> list[tuple[int, int]]:
    """Where the screen of a game that starts in the room is not like the editor's picture."""
    project = result.project
    picture = bytearray(room_picture(project, room, objects))
    start, hero = project.config.start, project.config.hero
    for npc in project.rooms[room].npcs:
        draw_sprite(picture, project.sprites[npc.sprite][npc.anim], 0, npc.at)
    draw_sprite(picture, project.sprites[hero.sprite][hero.walk], 0, start.at)  # in front of the others
    with Emulator(result.xex) as emulator:
        while emulator.peek(abi.STATE["MODE"])[0] in (0, 255) or emulator.peek(abi.STATE["CUR_X"])[0] != 80:
            emulator.frame()
        emulator.frame(8)
        screen = emulator._call("screen")[0]
        assert emulator.palette == list(PALETTE)
    return [
        (x, y) for y in range(ROOM_HEIGHT) for x in range(ROOM_WIDTH)
        if screen[(TOP + y) * SCREEN_WIDTH + LEFT + 2 * x] != picture[y * ROOM_WIDTH + x]
        and not (80 <= x < 85 and 72 <= y < 86)  # the cursor
    ]


def test_inverse_character_uses_the_fifth_colour(mini):
    project = load_project(mini)
    prefab = project.prefabs["klucz"].model_copy(update={"width": 2, "height": 1, "tiles": [[1, 129]]})
    charset = bytes(8) + bytes([0b00011011] * 8) + bytes(1008)
    row = prefab_picture(prefab, charset, [0, 2, 4, 6, 8])[:8]
    assert list(row) == [0, 2, 4, 6, 0, 2, 4, 8]


def test_a_room_with_problems_is_still_drawn(mini):
    def spoil(room):
        room["map"][0].update(prefab="duch")
        room["map"][1].update(at=[30, 17])
        room["bands"] = ["brak", "klucz", "tlo_pokoj", "tlo_pokoj"]
        room["objects"][0]["states"][0]["prefab"] = "duch"

    edit_json(mini / ROOM, spoil)
    picture = room_picture(read_project(mini), "pokoj", {"drzwi": 0, "klucz": 7})
    assert len(picture) == ROOM_WIDTH * ROOM_HEIGHT
    assert any(picture)  # the part of the floor that is on the screen


def test_a_sprite_outside_the_screen_is_cut(mini):
    animation = load_project(mini).sprites["bohater"]["walk-right"]
    for at in ((0, 0), (39, 17)):
        picture = bytearray(ROOM_WIDTH * ROOM_HEIGHT)
        draw_sprite(picture, animation, 0, at)
        assert len(picture) == ROOM_WIDTH * ROOM_HEIGHT and any(picture)


def test_mirrored_sprite(mini):
    animation = load_project(mini).sprites["bohater"]["walk-right"]
    pictures = []
    for mirrored in (False, True):
        picture = bytearray(ROOM_WIDTH * ROOM_HEIGHT)
        draw_sprite(picture, animation, 0, (10, 10), mirrored)
        pictures.append([bytes(picture[y * ROOM_WIDTH + 38 : y * ROOM_WIDTH + 46]) for y in range(ROOM_HEIGHT)])
    assert pictures[0] == [row[::-1] for row in pictures[1]] != pictures[1]
