import pytest

from adventure_studio import abi
from adventure_studio.game_state import INVENTORY_NAME, GameState, flag_poke, item_poke, var_poke
from adventure_studio.model import load_project
from conftest import edit_json


def read(player):
    return player.game


def test_names_the_state_of_a_game(play):
    player = play()
    state = read(player)
    assert (state.room, state.mode, state.hero) == ("pokoj", "IDLE", (42, 135))
    assert state.flags == {"otwarte": False, "ok": False}
    assert state.vars == {"licznik": 0}
    assert state.items == {"klucz": "pokoj"}

    for verb, spot in (("Otwórz", "drzwi"), ("Podnieś", "klucz")):
        player.verb(verb)
        player.hotspot(spot)
        if player.wait_mode("IDLE", "TEXT") == "TEXT":
            player.click()
            player.wait_idle()
    state = read(player)
    assert state.flags == {"otwarte": True, "ok": False}
    assert state.items == {"klucz": INVENTORY_NAME}


def test_flag_number_15_is_in_the_second_byte(play, mini):
    edit_json(mini / "project.yaml", lambda c: c["flags"].extend(f"f{n}" for n in range(2, 20)))
    player = play(do=[{"set_flag": "f15"}])
    player.verb("Otwórz")
    player.hotspot("drzwi")
    player.wait_idle()
    assert [name for name, value in read(player).flags.items() if value] == ["f15"]


@pytest.mark.parametrize("value", [True, False])
def test_poked_flag_leaves_the_others_alone(play, mini, value):
    edit_json(mini / "project.yaml", lambda c: c["flags"].extend(f"f{n}" for n in range(2, 20)))
    player = play()
    start = b"\xff\xff\xff" if not value else bytes(3)
    player.emu.poke(abi.STATE["FLAGS"], start)
    before = read(player).flags
    state = player.emu.peek(abi.STATE["FLAGS"], abi.STATE_SIZE)
    player.emu.poke(*flag_poke(player.project, "f12", value, state))
    assert read(player).flags == before | {"f12": value}


def test_poked_variable_and_items(play, mini):
    edit_json(mini / "project.yaml/items", lambda d: d.update(baton={"name": "Baton", "start": None}))
    player = play()
    assert read(player).items == {"klucz": "pokoj", "baton": None}
    player.emu.poke(*var_poke(player.project, "licznik", 200))
    player.emu.poke(*item_poke(player.project, "baton", INVENTORY_NAME))
    player.emu.poke(*item_poke(player.project, "klucz", None))
    assert read(player).vars == {"licznik": 200}
    assert read(player).items == {"klucz": None, "baton": INVENTORY_NAME}
    player.emu.poke(*item_poke(player.project, "klucz", "sien"))
    assert read(player).items["klucz"] == "sien"


@pytest.mark.parametrize("byte", [0x00, 0x7F, 0xFF])
def test_memory_before_the_start_is_not_an_error(mini, byte):
    state = GameState.read(bytes([byte]) * abi.STATE_SIZE, load_project(mini))
    assert state.mode == "LOADING"
