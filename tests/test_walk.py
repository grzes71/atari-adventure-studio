import pytest

from adventure_studio import abi, sprite_edit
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
        edit_json(mini / ROOM, lambda room: room.update({"hotspots": [], "objects": []} | changes))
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


# --- walking up and down ---------------------------------------------------------


UP, DOWN = 30, 8  # heights; the walk to the side has 24 rows


@pytest.fixture
def four_ways(mini):
    """Start the game with a hero whose walks up and down have other heights and one colour."""
    file = mini / "sprites/bohater.sprite.json"
    data = file.read_bytes()
    for name, height in (("gora", UP), ("dol", DOWN)):
        data = sprite_edit.resize(sprite_edit.add_animation(data, name), name, height)
        data = sprite_edit.add_frame(data, name, 0, False)
        for frame in (0, 1):
            data = sprite_edit.set_pixels(data, name, frame, {(0, row): 1 for row in range(height)} | {(3 + frame, 0): 1})
        data = sprite_edit.set_colors(data, name, color=height * 2)
    file.write_bytes(data)
    edit_json(mini / "project.json", lambda c: (c["hero"].update(up="gora", down="dol"), c["start"].update(at=[10, 14])))
    players = []

    def run(**changes) -> Player:
        edit_json(mini / ROOM, lambda room: room.update({"hotspots": [], "objects": [], "walk": [[2, 5, 37, 17]]} | changes))
        players.append(Player(build(mini), load_project(mini)))
        players[-1].wait_idle()
        return players[-1]

    yield run
    for player in players:
        player.emu.close()


def picture(player) -> tuple[bytes, bytes]:
    """All that is drawn in the hero's two players, so also what is left of another picture."""
    return tuple(player.emu.peek(HERO_PAGE + 256 * plane, 256).strip(b"\0") for plane in (0, 1))


def is_walk(player, height) -> bool:
    first, second = picture(player)
    return len(first) == height and first[0] in (0x90, 0x88) and set(first[1:]) == {0x80} and not second


def is_side(player, mirror: bool) -> bool:
    frames = player.project.sprites["bohater"]["walk-right"].frames
    drawn = [tuple((mirrored(plane) if mirror else plane).strip(b"\0") for plane in frame) for frame in frames]
    return picture(player) in drawn


def go(player, column, row):
    player.cell(column, row)
    player.wait_mode("WALKING")
    player.emu.frame(6)


def test_four_ways(four_ways):
    player = four_ways()
    assert is_side(player, mirror=False)
    go(player, 10, 8)
    assert is_walk(player, UP)
    player.wait_idle()
    player.emu.frame(3)
    assert is_walk(player, UP) and picture(player)[0][0] == 0x90  # he stands with his back to us
    go(player, 10, 15)
    assert is_walk(player, DOWN)
    player.wait_idle()
    go(player, 5, 15)
    assert is_side(player, mirror=True)
    player.wait_idle()
    go(player, 9, 15)
    assert is_side(player, mirror=False)


def test_a_slanting_way_starts_to_the_side(four_ways):
    player = four_ways()
    go(player, 5, 6)
    assert is_side(player, mirror=True)
    player.run_until(lambda: player.state("HERO_X") == 5 * 4 + 2)
    player.emu.frame(3)
    assert player.state("MODE") == abi.MODE["WALKING"] and is_walk(player, UP)
    seen = {picture(player)[0][0] for _ in range(60) if not player.emu.frame()}
    assert seen == {0x90, 0x88}  # and it moves


def test_a_new_click_turns_the_hero(four_ways):
    player = four_ways()
    go(player, 10, 6)
    player.cell(30, 14)
    player.emu.frame(8)
    assert is_side(player, mirror=False)


@pytest.mark.parametrize("facing, check", [
    ("left", lambda player: is_side(player, True)), ("right", lambda player: is_side(player, False)),
    ("up", lambda player: is_walk(player, UP)), ("down", lambda player: is_walk(player, DOWN))])
def test_the_direction_at_a_hotspot(four_ways, facing, check):
    player = four_ways(hotspots=[{"id": "okno", "name": "Okno", "rect": [10, 1, 12, 3], "stand": [10, 8], "facing": facing,
                                  "rules": [{"verb": "Otwórz", "do": [{"say": "Nie."}]}]}])
    player.verb("Otwórz")
    player.hotspot("okno")
    player.wait_mode("TEXT")
    player.emu.frame(3)
    assert check(player)


def test_up_and_down_without_their_animations(start):
    player = start(walk=[[2, 8, 37, 17]], hotspots=[{
        "id": "okno", "name": "Okno", "rect": [10, 1, 12, 3], "stand": [4, 14], "facing": "up",
        "rules": [{"verb": "Otwórz", "do": [{"say": "Nie."}]}]}])
    go(player, 10, 9)
    player.wait_idle()
    go(player, 4, 9)
    player.wait_idle()
    player.verb("Otwórz")
    player.hotspot("okno")
    player.run_until(lambda: player.state("HERO_Y") > 9 * 8 + 20)
    assert is_side(player, mirror=True)
    player.wait_mode("TEXT")
    player.emu.frame(3)
    walk = player.project.sprites["bohater"]["walk-right"]
    assert hero_rows(player, 0) == mirrored(walk.frames[0][0])


def test_a_script_plays_an_animation_of_a_hero_who_stands_with_his_back(four_ways):
    player = four_ways(hotspots=[{"id": "okno", "name": "Okno", "rect": [10, 1, 12, 3], "stand": [10, 8], "facing": "up",
                                  "rules": [{"verb": "Otwórz", "do": [{"anim": {"actor": 0, "anim": "jump-right"}}]}]}])
    player.verb("Otwórz")
    player.hotspot("okno")
    player.wait_mode("WALKING")
    player.wait_idle()
    player.emu.frame(3)
    assert is_walk(player, UP)
    go(player, 20, 8)
    assert is_side(player, mirror=False)


def test_the_next_room_starts_from_the_side(four_ways):
    player = four_ways(hotspots=[{"id": "drzwi", "name": "Drzwi", "rect": [10, 1, 12, 3], "stand": [10, 8], "facing": "up",
                                  "rules": [{"verb": "Idź", "do": [{"goto_room": {"room": "sien", "at": [5, 15]}}]}]}])
    player.hotspot("drzwi")
    player.wait_mode("WALKING")
    player.run_until(lambda: player.state("ROOM") == 1 and player.state("MODE") == abi.MODE["IDLE"])
    player.emu.frame(3)
    assert is_side(player, mirror=False)


@pytest.mark.parametrize("pal", [True, False])
@pytest.mark.parametrize("way", [(10, 6), (10, 17), (20, 6), (4, 17)])
def test_the_hero_is_seen_in_every_frame(four_ways, mini, way, pal):
    """Also when the new picture has another height and other colours."""
    player = four_ways()
    with Player(build(mini), player.project, pal=pal) as player:
        player.wait_idle()
        colors = {246, 250, 254, 2 * UP, 2 * DOWN}
        player.cell(*way)
        for column, row in (way, (10, 11)):
            player.cell(column, row)
            for _ in range(130):
                pixels = player.emu.step(0, 0, False).pixels
                assert sum(map(pixels.count, colors)) > 10
