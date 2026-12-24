import pytest

from adventure_studio import abi
from adventure_studio.builder import build
from adventure_studio.logic import shared_text_id
from adventure_studio.model import ProjectError, load_project
from adventure_studio.player import Player
from conftest import edit_json

ROOM = "rooms/pokoj.json"
DOOR_CELL = 10 * 40 + 4
CLOSED, OPEN = 5, 17


@pytest.fixture
def play(mini):
    players = []

    def run(change=None, do=None, room=ROOM, wait="IDLE") -> Player:
        if do is not None:
            edit_json(mini / ROOM, lambda r: r["hotspots"][0].update(rules=[{"verb": "Otwórz", "do": do}]))
        if change:
            edit_json(mini / room, change)
        player = Player(build(mini), load_project(mini))
        players.append(player)
        player.wait_mode(wait)
        player.emu.frame(2)
        return player

    yield run
    for player in players:
        player.emu.close()


def open_door(player):
    player.verb("Otwórz")
    player.hotspot("drzwi")


def do_and_wait(player):
    open_door(player)
    player.wait_idle()
    return player


# --- actions ---------------------------------------------------------------


def test_set_and_clear_flag(play):
    player = do_and_wait(play(do=[{"set_flag": "ok"}, {"set_flag": "otwarte"}, {"clear_flag": "ok"}]))
    assert player.flag("otwarte") and not player.flag("ok")


def test_flags_above_seven_use_the_next_byte(play, mini):
    edit_json(mini / "project.json", lambda c: c["flags"].extend(f"f{n}" for n in range(20)))
    player = do_and_wait(play(do=[{"set_flag": "f15"}]))
    assert [name for name in player.project.config.flags if player.flag(name)] == ["f15"]


@pytest.mark.parametrize(
    "start, change, result", [(250, 10, 255), (3, -5, 0), (10, 5, 15), (10, -5, 5), (0, 0, 0), (200, -128, 72)]
)
def test_add_var_saturates(play, start, change, result):
    player = do_and_wait(play(do=[{"set_var": ["licznik", start]}, {"add_var": ["licznik", change]}]))
    assert player.var("licznik") == result


@pytest.mark.parametrize(
    "action, place", [("take", abi.INVENTORY), ("remove_item", abi.NOWHERE), ("drop", 0)]
)
def test_items_move(play, action, place):
    player = do_and_wait(play(do=[{"take": "klucz"}, {action: "klucz"}]))
    assert player.item_place("klucz") == place


def test_say_waits_for_the_button(play):
    player = play(do=[{"say": "@cisza"}, {"set_flag": "ok"}])
    open_door(player)
    player.wait_mode("TEXT")
    player.emu.frame(60)
    assert player.state("MODE") == abi.MODE["TEXT"] and not player.flag("ok")
    assert player.read_panel()[0].strip() == "Nikt nie odpowiada."
    assert player.state("TEXT_ID") == shared_text_id("@cisza", player.project)
    player.click()
    player.wait_idle()
    assert player.flag("ok")
    assert "Otwórz" in player.read_panel()[1]


def test_walk_action_moves_the_hero(play):
    player = do_and_wait(play(do=[{"walk": [12, 16]}]))
    assert (player.state("HERO_X"), player.state("HERO_Y")) == (12 * 4 + 2, 16 * 8 + 7)


def test_click_does_not_interrupt_a_scripted_walk(play):
    player = play(do=[{"walk": [30, 16]}, {"set_flag": "ok"}])
    open_door(player)
    player.run_until(lambda: player.state("HERO_X") >= 60)
    player.click()
    player.wait_idle()
    assert player.state("HERO_X") == 30 * 4 + 2 and player.flag("ok")


def test_wait_lasts_the_given_time(play):
    player = play(do=[{"set_flag": "ok"}, {"wait": 50}, {"set_flag": "otwarte"}])
    open_door(player)
    player.run_until(lambda: player.flag("ok"))
    frames = player.run_until(lambda: player.flag("otwarte"))
    assert 49 <= frames <= 52


def test_hero_animation_plays_once_and_returns_to_standing(play):
    player = play(do=[{"anim": {"actor": 0, "anim": "jump-right"}}, {"set_flag": "ok"}])
    player.verb("Otwórz")
    player.hotspot("drzwi")
    animations = player.project.sprites["bohater"]
    seen = set()

    def finished():
        top = 32 + player.state("HERO_Y") - 23
        seen.add(player.emu.peek(0xA400 + top, 24))
        return player.flag("ok")

    player.run_until(finished)
    mirror = lambda rows: bytes(int(f"{row:08b}"[::-1], 2) for row in rows)  # noqa: E731
    assert {mirror(first) for first, _ in animations["jump-right"].frames} <= seen
    player.wait_idle()
    assert player.emu.peek(0xA400 + 32 + 127 - 23, 24) == mirror(animations["walk-right"].frames[0][0])


@pytest.mark.parametrize("has_flag, result", [(True, 1), (False, 2)])
def test_if_then_else(play, has_flag, result):
    prepare = [{"set_flag": "ok"}] if has_flag else []
    branch = {"if": [{"flag": "ok"}], "then": [{"add_var": ["licznik", 1]}], "else": [{"add_var": ["licznik", 2]}]}
    player = do_and_wait(play(do=[*prepare, branch, {"set_flag": "otwarte"}]))
    assert player.var("licznik") == result and player.flag("otwarte")


@pytest.mark.parametrize(
    "condition, holds",
    [
        ({"flag": "ok"}, True), ({"not_flag": "ok"}, False), ({"not_flag": "otwarte"}, True),
        ({"var_eq": ["licznik", 5]}, True), ({"var_eq": ["licznik", 4]}, False),
        ({"var_gt": ["licznik", 4]}, True), ({"var_gt": ["licznik", 5]}, False),
        ({"has_item": "klucz"}, False), ({"item_here": "klucz"}, True),
    ],
)
def test_conditions(play, condition, holds):
    do = [{"set_flag": "ok"}, {"set_var": ["licznik", 5]},
          {"if": [condition], "then": [{"set_var": ["licznik", 99]}]}]
    player = do_and_wait(play(do=do))
    assert (player.var("licznik") == 99) == holds


def test_end_game_shows_the_text_and_restarts(play):
    player = play(do=[{"set_flag": "ok"}, {"end_game": "Koniec."}])
    open_door(player)
    player.wait_mode("ENDED")
    player.emu.frame(5)
    assert player.read_panel()[0].strip() == "Koniec."
    player.click()
    player.wait_idle()
    assert not player.flag("ok") and player.state("HERO_X") == 10 * 4 + 2


# --- rules -----------------------------------------------------------------


def test_rule_runs_when_already_in_place(play, mini):
    edit_json(mini / "project.json", lambda c: c["start"].update(at=[5, 15]))
    player = play()
    before = player.state("HERO_X"), player.state("HERO_Y")
    do_and_wait(player)
    assert player.flag("otwarte")
    assert (player.state("HERO_X"), player.state("HERO_Y")) == before


def test_hero_stands_and_faces_as_the_hotspot_says(play):
    player = do_and_wait(play())
    assert (player.state("HERO_X"), player.state("HERO_Y"), player.state("FACING")) == (22, 127, 0)


def test_new_click_cancels_pending_rule(play):
    def two_flags(room):
        room["hotspots"][2]["rules"] = [{"verb": "Użyj", "do": [{"set_flag": "otwarte"}]}]
        room["hotspots"][1]["rules"] = [{"verb": "Użyj", "do": [{"set_flag": "ok"}]}]

    player = play(two_flags)
    player.hotspot("wyjscie")
    player.hotspot("klucz")
    assert player.state("MODE") == abi.MODE["WALKING"]
    player.wait_idle()
    assert player.flag("ok") and not player.flag("otwarte")


def test_click_on_the_floor_cancels_the_pending_rule(play):
    player = play()
    player.verb("Podnieś")
    player.hotspot("klucz")
    player.move_to(100, 124)
    player.click()
    assert player.state("MODE") == abi.MODE["WALKING"]
    player.wait_idle()
    assert not player.has("klucz")
    assert (player.state("HERO_X"), player.state("HERO_Y")) == (25 * 4 + 2, 15 * 8 + 7)


def test_first_matching_rule_wins(play):
    def rules(room):
        room["hotspots"][0]["rules"] = [
            {"verb": "Otwórz", "if": [{"flag": "ok"}], "do": [{"set_var": ["licznik", 1]}]},
            {"verb": "Zamknij", "do": [{"set_var": ["licznik", 2]}]},
            {"verb": "Otwórz", "do": [{"set_var": ["licznik", 3]}]},
            {"verb": "Otwórz", "do": [{"set_var": ["licznik", 4]}]},
        ]

    assert do_and_wait(play(rules)).var("licznik") == 3


def test_default_answer(play):
    player = play()
    player.verb("Popchnij")
    player.hotspot("drzwi")
    player.wait_mode("TEXT")
    assert player.state("TEXT_ID") == abi.SHARED_TEXT + 4


def test_look_works_without_walking(play):
    def look(room):
        room["hotspots"][0]["rules"].append({"verb": "Patrz", "do": [{"set_flag": "ok"}]})

    player = play(look)
    player.verb("Patrz")
    player.hotspot("drzwi")
    player.wait_idle()
    assert player.flag("ok") and player.state("HERO_X") == 10 * 4 + 2


def test_using_an_item_needs_the_right_one(play, mini):
    edit_json(mini / "items.json", lambda d: d.update(baton={"name": "Baton", "start": None}))

    def rules(room):
        room["on_enter"] = [{"take": "klucz"}, {"take": "baton"}]
        room["hotspots"][0]["rules"] = [{"verb": "Użyj", "item": "klucz", "do": [{"set_flag": "otwarte"}]}]

    player = play(rules)
    player.verb("Użyj")
    player.item("baton")
    player.hotspot("drzwi")
    player.wait_mode("TEXT")
    player.click()
    player.wait_idle()
    assert not player.flag("otwarte") and player.state("HELD") == abi.NONE
    player.item("klucz")
    player.hotspot("drzwi")
    player.wait_idle()
    assert player.flag("otwarte")


def test_looking_at_a_carried_item(play):
    player = play(lambda r: r.update(on_enter=[{"take": "klucz"}]))
    player.verb("Patrz")
    player.item("klucz")
    player.wait_mode("TEXT")
    player.emu.frame(2)
    assert player.read_panel()[0].strip() == "Mały klucz."


def test_unreachable_hotspot_gives_the_default_answer(play):
    def far(room):
        room["walk"] = [[2, 14, 20, 17], [26, 14, 37, 17]]

    player = play(far)
    player.verb("Podnieś")
    player.hotspot("klucz")
    player.wait_mode("TEXT")
    assert player.state("TEXT_ID") == abi.SHARED_TEXT + 1 and not player.has("klucz")


# --- objects and rooms -------------------------------------------------------


def test_picked_up_item_disappears(play):
    player = play()
    player.verb("Podnieś")
    player.hotspot("klucz")
    player.wait_mode("TEXT")
    background = player.emu.peek(abi.SCREEN + 16 * 40 + 29)
    assert player.emu.peek(abi.SCREEN + 16 * 40 + 30) == background
    player.click()
    player.wait_idle()
    assert "Klucz" in player.read_panel()[3]


def test_object_state_survives_room_change(play):
    player = play()
    assert player.emu.peek(abi.SCREEN + DOOR_CELL)[0] == CLOSED
    do_and_wait(player)
    assert player.emu.peek(abi.SCREEN + DOOR_CELL)[0] == OPEN
    player.hotspot("wyjscie")
    player.wait_idle()
    assert player.room == "sien"
    assert (player.state("HERO_X"), player.state("HERO_Y")) == (22, 135)
    player.hotspot("powrot")
    player.wait_idle()
    assert player.room == "pokoj"
    assert player.emu.peek(abi.SCREEN + DOOR_CELL)[0] == OPEN


def test_exit_and_enter_scripts_run(play, mini):
    edit_json(mini / "rooms/sien.json", lambda r: r.update(on_enter=[{"add_var": ["licznik", 10]}]))
    player = play(lambda r: r.update(on_exit=[{"add_var": ["licznik", 1]}]))
    player.hotspot("wyjscie")
    player.wait_idle()
    assert player.room == "sien" and player.var("licznik") == 11


def test_commands_after_goto_room_are_skipped(play):
    player = play(do=[{"goto_room": {"room": "sien", "at": [5, 16]}}, {"set_flag": "ok"}])
    do_and_wait(player)
    assert player.room == "sien" and not player.flag("ok")


def test_goto_room_in_an_exit_script_is_rejected(mini):
    leave = [{"goto_room": {"room": "sien", "at": [5, 16]}}]
    edit_json(mini / ROOM, lambda r: r.update(on_exit=leave))
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.item == "on_exit"
