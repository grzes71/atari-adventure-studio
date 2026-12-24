import pytest

from adventure_studio import abi
from adventure_studio.builder import build
from adventure_studio.model import contains, load_project
from adventure_studio.player import Player
from conftest import edit_json

ROOM = "rooms/pokoj.json"
U_SHAPE = [[2, 8, 6, 15], [7, 14, 28, 15], [29, 8, 33, 15], [36, 14, 38, 17]]
HERO_PAGE = 0xA400


@pytest.fixture
def start(mini):
    """Start the game in a room with the given changes."""
    players = []

    def run(**changes) -> Player:
        edit_json(mini / ROOM, lambda room: room.update(hotspots=[], objects=[], **changes))
        edit_json(mini / "project.json", lambda c: c["start"].update(at=[4, 9]))
        player = Player(build(mini), load_project(mini))
        players.append(player)
        player.wait_idle()
        return player

    yield run
    for player in players:
        player.emu.close()


def feet(player):
    return player.state("HERO_X"), player.state("HERO_Y")


def pixels(column, row):
    return column * 4 + 2, row * 8 + 7


def test_walks_around_the_corner_inside_the_areas(start):
    player = start(walk=U_SHAPE)
    player.cell(31, 9)
    player.wait_mode("WALKING")
    visited = set()

    def arrived():
        x, y = feet(player)
        visited.add((x // 4, y // 8))
        return player.state("MODE") != abi.MODE["WALKING"]

    player.run_until(arrived)
    assert feet(player) == pixels(31, 9)
    assert all(contains(U_SHAPE, cell) for cell in visited)
    assert any(contains([U_SHAPE[1]], cell) for cell in visited)


@pytest.mark.parametrize("cell", [(37, 15), (20, 5)], ids=["separate area", "outside areas"])
def test_unreachable_place_does_not_move_the_hero(start, cell):
    player = start(walk=U_SHAPE)
    player.cell(*cell)
    player.emu.frame(60)
    assert player.state("MODE") == abi.MODE["IDLE"]
    assert feet(player) == pixels(4, 9)


def test_new_click_changes_the_destination(start):
    player = start(walk=U_SHAPE)
    player.cell(31, 9)
    player.emu.frame(20)
    player.cell(3, 14)
    player.wait_idle()
    assert feet(player) == pixels(3, 14)


def hero_rows(player, plane):
    height = 24
    top = 32 + player.state("HERO_Y") - height + 1
    page = player.emu.peek(HERO_PAGE + 256 * plane, 256)
    assert not any(page[:top]) and not any(page[top + height :])
    return page[top : top + height]


def mirrored(rows):
    return bytes(int(f"{row:08b}"[::-1], 2) for row in rows)


def test_hero_uses_mirrored_frames_when_walking_left(start):
    player = start(walk=[[2, 8, 37, 17]])
    walk = player.project.sprites["bohater"]["walk-right"]
    assert (hero_rows(player, 0), hero_rows(player, 1)) == walk.frames[0]
    player.cell(20, 9)
    player.wait_idle()
    player.cell(5, 12)
    player.wait_idle()
    assert player.state("FACING") == 0
    assert (hero_rows(player, 0), hero_rows(player, 1)) == tuple(map(mirrored, walk.frames[0]))


def test_all_frames_are_shown_while_walking(start):
    player = start(walk=[[2, 8, 37, 17]])
    frames = player.project.sprites["bohater"]["walk-right"].frames
    player.cell(30, 9)
    player.wait_mode("WALKING")
    seen = []
    for _ in range(60):
        player.emu.frame()
        number = frames.index((hero_rows(player, 0), hero_rows(player, 1)))
        if not seen or seen[-1] != number:
            seen.append(number)
    assert seen[:7] == [seen[0] + n if seen[0] + n < 5 else seen[0] + n - 5 for n in range(7)]
    assert len(seen) in (15, 16)  # a new frame every 4 screens


def test_npc_stands_in_its_place(start):
    npc = {"actor": 2, "sprite": "bohater", "anim": "fall", "at": [20, 12]}
    player = start(walk=[[2, 8, 37, 17]], npcs=[npc])
    first, second = player.project.sprites["bohater"]["fall"].frames[0]
    top = 32 + 12 * 8 + 7 - 23
    assert player.emu.peek(0xA600 + top, 24) == first
    assert player.emu.peek(0xA700 + top, 24) == second
    assert player.emu.peek(0x2C2, 2) == bytes([246, 250])


def test_animation_in_fewer_colors_leaves_no_old_pixels(play, mini):
    def one_color(data):
        for sprite in data["sprites"]:
            if sprite["description"] == "jump-right":
                for frame in sprite["frames"]:
                    frame["pixels"] = [row.replace("2", "1").replace("3", "1") for row in frame["pixels"]]

    edit_json(mini / "sprites/bohater.sprite.json", one_color)
    player = play(do=[{"set_flag": "ok"}, {"anim": {"actor": 0, "anim": "jump-right"}}])
    assert any(player.emu.peek(0xA500, 256))
    player.verb("Otwórz")
    player.hotspot("drzwi")
    player.run_until(lambda: player.flag("ok"))
    player.emu.frame(3)
    assert player.state("MODE") != abi.MODE["IDLE"]
    assert not any(player.emu.peek(0xA500, 256))
