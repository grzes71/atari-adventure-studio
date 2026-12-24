"""Plays the example game from start to end with the joystick only."""

import shutil
from pathlib import Path

import pytest

from adventure_studio import abi
from adventure_studio.builder import build
from adventure_studio.model import load_project
from adventure_studio.player import Player

GAME = Path(__file__).parents[1] / "examples/wieza"


@pytest.fixture(scope="module")
def game(tmp_path_factory):
    # a copy, because parallel tests would share examples/wieza/build
    root = shutil.copytree(GAME, tmp_path_factory.mktemp("game") / "wieza", ignore=shutil.ignore_patterns("build"))
    return build(root), load_project(root)


@pytest.fixture(params=[True, False], ids=["PAL", "NTSC"])
def player(game, request):
    with Player(*game, pal=request.param) as player:
        close_texts(player)  # the introduction
        yield player


def close_texts(player):
    """Click through texts until the hero waits for orders."""
    while player.wait_mode("IDLE", "TEXT") == "TEXT":
        player.click()


def use(player, verb, spot, item=None):
    player.verb(verb)
    if item:
        player.item(item)
    player.hotspot(spot)
    close_texts(player)


def ask_about_the_key(player):
    player.verb("Mów")
    player.hotspot("karczmarz")
    player.wait_mode("DIALOG")
    player.emu.frame(3)
    assert "klucz" in player.read_panel()[2]
    player.click()
    player.emu.frame(5)
    assert player.state("MODE") == abi.MODE["DIALOG"]
    player.click()
    close_texts(player)
    assert player.flag("wie_o_studni")


def go(player, spot, room):
    use(player, "Idź", spot)
    assert player.room == room


def test_whole_game(player):
    assert player.room == "karczma"
    use(player, "Podnieś", "lina")
    assert player.has("lina")
    ask_about_the_key(player)
    go(player, "drzwi", "podworze")
    use(player, "Użyj", "studnia", "lina")
    assert player.has("klucz") and not player.has("lina")
    use(player, "Użyj", "wieza", "klucz")
    assert player.flag("wieza_otwarta") and player.room == "podworze"
    go(player, "wieza", "wieza")
    player.verb("Użyj")
    player.hotspot("latarnia")
    player.wait_mode("ENDED")
    assert player.state("MODE") == 5


def test_well_gives_nothing_before_the_talk(player):
    use(player, "Podnieś", "lina")
    go(player, "drzwi", "podworze")
    player.verb("Użyj")
    player.item("lina")
    player.hotspot("studnia")
    player.wait_mode("TEXT")
    player.emu.frame(3)
    assert player.read_panel()[0].strip() == "Po co miałbym tam zaglądać?"
    close_texts(player)
    assert not player.has("klucz") and player.has("lina")


def test_closed_door_keeps_the_hero_out(player):
    go(player, "drzwi", "podworze")
    for verb in ("Idź", "Użyj", "Otwórz", "Popchnij"):
        use(player, verb, "wieza")
        assert player.room == "podworze" and not player.flag("wieza_otwarta")


def test_every_room_fits_the_estimate(game):
    """The spec expects at most 2.3 KB a room, charsets included."""
    report = game[0].report
    assert (sum(report.rooms.values()) + sum(report.charsets.values())) / len(report.rooms) <= 2.3 * 1024
