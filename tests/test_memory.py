"""Rooms in ordinary memory and under the system ROM."""

import json
import random
import shutil
from pathlib import Path

import pytest

from adventure_studio import abi
from adventure_studio.assets import render_map
from adventure_studio.builder import build, place
from adventure_studio.model import ProjectError, load_project
from adventure_studio.player import Player
import test_wieza

INITAD = 0x2E2
SIZES = {name: size for name, (_, size) in abi.REGIONS.items()}


def segments(xex: Path) -> list[tuple[int, int]]:
    """Start and size of every part of the file."""
    data, at, found = xex.read_bytes(), 0, []
    while at < len(data):
        if data[at : at + 2] == b"\xff\xff":
            at += 2
        start, end = (int.from_bytes(data[at + n : at + n + 2], "little") for n in (0, 2))
        found.append((start, end + 1 - start))
        at += 4 + end + 1 - start
    return found


def noisy(root, count, seed=1):
    """Rooms that hardly pack; each tells its number and leads to the next one."""
    noise = random.Random(seed)
    like = json.loads((root / "rooms/pokoj.json").read_text(encoding="utf-8"))
    names = [f"r{number:02}" for number in range(count)]
    for number, name in enumerate(names):
        (root / f"charsets/z{number:02}.fnt").write_bytes(noise.randbytes(950) + bytes(74))
        tiles = [[noise.randrange(128) for _ in range(40)] for _ in range(12)]
        (root / f"prefabs/t{number:02}.json").write_text(json.dumps(
            {"charset": f"z{number:02}", "width": 40, "height": 12, "tiles": tiles}))
        follow = names[(number + 1) % count]
        (root / f"rooms/{name}.json").write_text(json.dumps(like | {
            "charset_a": f"z{number:02}", "charset_b": f"z{number:02}", "objects": [], "hotspots": [],
            "map": [{"prefab": f"t{number:02}", "at": [0, 0]}],
            "on_enter": [{"say": name}, {"goto_room": {"room": follow, "at": [20, 16]}}]}))
    config = json.loads((root / "project.json").read_text(encoding="utf-8"))
    config["start"]["room"] = names[0]
    (root / "project.json").write_text(json.dumps(config), encoding="utf-8")
    return names


def test_a_small_game_stays_in_ordinary_memory(mini):
    result = build(mini)
    assert INITAD not in [start for start, _ in segments(result.xex)]
    assert result.report.free["rom_low"] == 0x1000 and result.report.free["rom_high"] == 0x27FA


def test_blocks_do_not_overlap():
    dice = random.Random(3)
    for _ in range(50):
        blocks = {str(number): bytes(dice.randrange(1, 2500)) for number in range(24)}
        try:
            places = place(blocks, SIZES)
        except ProjectError:
            assert sum(map(len, blocks.values())) > 0.85 * sum(SIZES.values())
            continue
        taken = sorted((address, address + len(blocks[name])) for name, address in places.items())
        assert len(taken) == 24
        assert all(end <= start for (_, end), (start, _) in zip(taken, taken[1:]))
        for start, end in taken:
            assert any(first <= start and end <= first + size for first, size in abi.REGIONS.values())


def test_a_block_that_fits_nowhere():
    """There is enough room together, but not in one place."""
    with pytest.raises(ProjectError, match=r"2000, 2500, 1000 B.*wieza: 3000 B") as error:
        place({"wieza": bytes(3000)}, {"main": 2000, "rom_low": 2500, "rom_high": 1000})
    assert "5500 B" in str(error.value)


@pytest.mark.parametrize("pal", [True, False])
def test_example_under_rom_plays_to_the_end(tmp_path, pal):
    root = shutil.copytree(test_wieza.GAME, tmp_path / "wieza", ignore=shutil.ignore_patterns("build"))
    result = build(root, hidden_first=True)
    assert [start for start, _ in segments(result.xex)].count(INITAD) == 1  # it all fits in the larger part
    assert result.report.free["main"] > 20000
    with Player(result, result.project, pal=pal) as player:
        while player.wait_mode("IDLE", "TEXT") == "TEXT":
            player.click()
        test_wieza.test_whole_game(player)


def test_22_rooms_of_noise(mini):
    names = noisy(mini, 22)
    result = build(mini)
    assert result.report.data_used > 30 * 1024
    assert len([start for start, _ in segments(result.xex) if start == INITAD]) == 2
    project = load_project(mini)
    with Player(result, project) as player:
        for name in [*names, names[0]]:
            player.run_until(lambda: player.room == name and player.state("MODE") == abi.MODE["TEXT"])
            player.emu.frame(5)
            assert player.read_panel()[0].strip() == name
            assert player.emu.peek(abi.SCREEN, 720) == render_map(name, project)
            assert player.emu.peek(abi.CHARSET_A, 1024) == project.charsets[f"z{name[1:]}"]
            player.click()


def test_the_vectors_are_left_alone(mini):
    """They are in the last six bytes of the memory under the ROM."""
    start, size = abi.REGIONS["rom_high"]
    assert start + size == 0xFFFA
