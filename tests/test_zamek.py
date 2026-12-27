"""The bigger example: it can be finished, and the engine agrees with the analyser and with the editor's pictures."""

import shutil
from pathlib import Path

import pytest

from adventure_studio.analysis import analyse, warnings
from adventure_studio.builder import build
from adventure_studio.model import load_project
from adventure_studio.player import Player
from test_game_rules import make_move, settle
from test_picture import different_pixels

GAME = Path(__file__).parents[1] / "examples/zamek"
PROJECT = load_project(GAME)


@pytest.fixture(scope="module")
def way():
    moves, = analyse(PROJECT).endings.values()
    return moves


def test_can_be_finished():
    result = analyse(PROJECT)
    assert result.complete and not result.dead_ends and not result.loops
    assert result.rooms == set(PROJECT.rooms) and len(PROJECT.rooms) == 15
    assert len(result.endings) == 1 and len(next(iter(result.endings.values()))) >= 25
    assert warnings(PROJECT, result) == []


def test_size():
    assert 8 <= len(PROJECT.items) <= 12 and len(PROJECT.dialogs) >= 3 and len(PROJECT.sounds) == 6


@pytest.mark.parametrize("pal, hidden_first", [(True, False), (False, False), (True, True), (False, True)],
                         ids=["PAL", "NTSC", "PAL, pod ROM-em", "NTSC, pod ROM-em"])
def test_walkthrough_in_the_engine(way, tmp_path, pal, hidden_first):
    result = build(GAME, out=tmp_path, hidden_first=hidden_first)
    with Player(result, PROJECT, pal=pal) as player:
        player.start()
        settle(player)
        assert [make_move(player, move) for move in way] == ["IDLE"] * (len(way) - 1) + ["ENDED"]


@pytest.mark.parametrize("name", PROJECT.rooms)
def test_every_room_looks_right(name, tmp_path):
    result = build(GAME, start_room=name, out=tmp_path)
    seen = {one.id: 0 if one.states[0].conditions[0].kind == "item_here" else 1 for one in PROJECT.rooms[name].objects}
    assert different_pixels(result, name, seen) == []
