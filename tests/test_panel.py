import pytest

from adventure_studio import abi
from adventure_studio.builder import build
from adventure_studio.model import ProjectError, load_project
from adventure_studio.player import Player
from conftest import edit_json

ROOM = "rooms/pokoj.json"


@pytest.fixture
def player(mini):
    with Player(build(mini), load_project(mini)) as player:
        player.wait_idle()
        yield player


def test_panel_shows_verbs_and_marks_the_selected_one(player):
    panel = player.read_panel()
    assert panel[1].split() == ["Użyj", "Podnieś", "Otwórz", "Zamknij"]
    assert panel[2].split() == ["Popchnij", "Pociągnij", "Daj", "Patrz"]
    row = player.emu.peek(abi.PANEL + 40, 40)
    assert all(code & 0x80 for code in row[1:10]) and not any(code & 0x80 for code in row[10:])


def test_hover_names_the_hotspot(player):
    player.move_to(*player.hotspot_center("drzwi"))
    assert player.state("HOVER") == 0
    assert "Drzwi" in player.read_panel()[0]
    player.move_to(80, 40)
    assert player.state("HOVER") == abi.NONE
    assert "Drzwi" not in player.read_panel()[0]


def test_hidden_hotspot_is_not_hovered(player):
    player.emu.poke(abi.STATE["ITEMS"], bytes([abi.NOWHERE]))
    player.move_to(*player.hotspot_center("klucz"))
    assert player.state("HOVER") == abi.NONE


def test_clicking_a_verb_selects_it(player):
    player.verb("Otwórz")
    assert player.state("VERB") == 2
    assert player.read_panel()[0].split() == ["Otwórz"]


def test_cursor_stops_at_the_edges(player):
    for dx, dy, corner in ((-1, -1, (0, 0)), (1, 1, (159, 191))):
        player.emu.joystick(dx, dy, False)
        player.emu.frame(150)
        assert (player.state("CUR_X"), player.state("CUR_Y")) == corner


def test_short_tap_jumps_to_the_nearest_target(player):
    player.move_to(80, 100)
    player.tap(-1, 0)
    x, y = player.hotspot_center("drzwi")
    assert (player.state("CUR_X"), player.state("CUR_Y")) == (x, y)
    player.move_to(80, 130)     # the key is closer here than the exit
    player.tap(1, 0)
    x, y = player.hotspot_center("klucz")
    assert (player.state("CUR_X"), player.state("CUR_Y")) == (x, y)


def test_tap_down_reaches_the_verbs(player):
    player.move_to(100, 140)
    player.tap(0, 1)
    assert (player.state("CUR_X"), player.state("CUR_Y")) == (100, 156)


def test_tap_without_a_target_leaves_the_cursor(player):
    player.move_to(10, 4)
    before = player.state("CUR_X"), player.state("CUR_Y")
    player.tap(0, -1)
    assert (player.state("CUR_X"), player.state("CUR_Y")) == before


def test_holding_moves_smoothly(player):
    player.move_to(80, 100)
    start = player.state("CUR_X")
    player.emu.joystick(1, 0, False)
    seen = []
    for _ in range(30):
        player.emu.frame()
        seen.append(player.state("CUR_X"))
    player.emu.joystick(0, 0, False)
    steps = {b - a for a, b in zip([start, *seen], seen)}
    assert steps == {0, 2} and seen[-1] >= start + 38


def test_inventory_shows_only_carried_items(mini):
    edit_json(mini / "items.json", lambda d: d.update(baton={"name": "Baton", "start": None}))
    with Player(build(mini), load_project(mini)) as player:
        player.wait_idle()
        assert player.read_panel()[3].split() == []
        player.emu.poke(abi.STATE["ITEMS"], bytes([abi.INVENTORY]))
        player.verb("Daj")
        assert player.read_panel()[3].split() == ["Baton"]
        player.item("baton")
        assert player.state("HELD") == 0
        assert player.read_panel()[0].split() == ["Daj", "Baton"]
        player.verb("Otwórz")
        assert player.state("HELD") == abi.NONE


def test_too_many_hotspots_are_rejected(mini):
    edit_json(mini / ROOM, lambda r: r.update(hotspots=r["hotspots"] * 7))
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.item == "hotspots"


def test_verb_of_two_words_is_shown_whole(mini):
    def rename(name):
        def change(data):
            target = data.get("defaults")
            if target is None:
                data["verbs"][0] = name
            else:
                target[name] = target.pop("Użyj")
        return change

    for file in ("project.json", "texts.json"):
        edit_json(mini / file, rename("Idź do"))
    with Player(build(mini), load_project(mini)) as player:
        player.wait_idle()
        player.move_to(*player.hotspot_center("drzwi"))
        assert player.read_panel()[0].split() == ["Idź", "do", "Drzwi"]


@pytest.mark.parametrize("up_or_down", [-1, 1])
def test_diagonal_tap_goes_to_the_side_it_points_to(player, up_or_down):
    player.move_to(80, 100)
    player.tap(1, up_or_down)
    assert player.state("CUR_X") > 80
    player.move_to(80, 100)
    player.tap(-1, up_or_down)
    assert player.state("CUR_X") < 80


def test_push_interrupted_by_a_text_does_not_move_the_cursor(play):
    player = play(do=[{"say": "@cisza"}])
    player.verb("Otwórz")
    player.hotspot("drzwi")
    player.run_until(lambda: player.state("HERO_X") <= 24)
    player.emu.joystick(1, 0, False)
    player.wait_mode("TEXT")
    player.emu.frame(4)
    player.emu.joystick(0, 0, False)
    player.emu.frame(10)
    before = player.state("CUR_X")
    player.click()
    player.wait_idle()
    player.emu.frame(5)
    assert player.state("CUR_X") == before
