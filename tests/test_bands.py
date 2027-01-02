"""The bands of a room's picture: their list, the memory and the clean borders between them."""

import json
import shutil
from concurrent.futures import ThreadPoolExecutor

import pytest

from adventure_studio import abi
from adventure_studio.assets import render_map
from adventure_studio.bands import Band, room_bands, room_charsets, shared_color
from adventure_studio.builder import build
from adventure_studio.emulator import SCREEN_WIDTH, Emulator
from adventure_studio.errors import ProjectError
from adventure_studio.model import load_project, read_project
from adventure_studio.picture import room_picture
from adventure_studio.problems import find_problems
from conftest import ROOM, edit_json, list_files

SDMCTL = 0x22F  # 0 while a room is loaded
TOP = 24  # of the room in the emulator's picture
COLORS = (2, 18, 54, 90), (4, 116, 200, 26), (6, 150, 72, 220), (0, 40, 170, 104)
PATTERNS = 0x1B, 0x6C, 0xB1, 0xC6  # every character has all four pixels


def add_band(mini, name, charset, colors, height):
    shutil.copyfile(mini / "charsets/a.fnt", mini / f"charsets/{charset}.fnt")
    (mini / f"prefabs/{name}.json").write_text(json.dumps(
        {"charset": charset, "colors": colors, "width": 40, "height": height, "tiles": [[height] * 40] * height}))


def test_bands_come_from_prefabs(mini):
    add_band(mini, "niebo", "b", [1, 2, 3, 4], 5)
    add_band(mini, "ziemia", "c", [6, 7, 8, 9], 13)
    list_files(mini)
    edit_json(mini / ROOM, lambda r: r.update(bands=["niebo", "ziemia"], shared_color=5, map=[], objects=[]))
    project = load_project(mini)
    found = room_bands(project, "pokoj")
    assert found == [Band(0, 5, "b", (1, 2, 3, 4)), Band(5, 13, "c", (6, 7, 8, 9))]
    assert room_charsets(found) == ["b", "c"] and shared_color(project.rooms["pokoj"]) == 5
    assert render_map("pokoj", project) == bytes([5] * 200 + [13] * 520)


def test_bands_with_mistakes_are_still_drawn(mini):
    add_band(mini, "niebo", "b", [1, 2, 3, 4], 12)
    list_files(mini)
    for names, ends, problem in ((["niebo"], [12], "pasy mają razem 12 wierszy, a potrzeba 18"),
                                 (["niebo", "niebo"], [12, 18], "pasy mają razem 24 wierszy, a potrzeba 18"),
                                 (["brak", "niebo"], [12], "nieznana nazwa: pas"),
                                 (["niebo", "klucz"], None, "prefab nie ma kolorów, więc nie może być pasem")):
        edit_json(mini / ROOM, lambda r: r.update(bands=names, map=[], objects=[]))
        project = read_project(mini)
        assert ends is None or [band.end for band in room_bands(project, "pokoj")] == ends
        assert len(room_picture(project, "pokoj", {})) == 160 * 144 and len(render_map("pokoj", project)) == 720
        assert problem in [one.message for one in find_problems(project)]


def test_a_band_cannot_lie_on_another(mini):
    edit_json(mini / ROOM, lambda r: r["map"].append({"prefab": "tlo_sien", "at": [0, 0]}))
    problem, = find_problems(read_project(mini))
    assert (problem.item, problem.message) == ("tlo_sien", "ten prefab ma własne kolory, więc może być tylko pasem")


@pytest.mark.parametrize("change", [{"colors": [1, 2, 3]}, {"colors": [1, 2, 3, 4, 5]}, {"height": 1, "tiles": [[0] * 40]},
                                    {"width": 39, "tiles": [[0] * 39] * 18}])
def test_wrong_bands(mini, change):
    edit_json(mini / "prefabs/tlo_sien.json", lambda p: p.update(change))
    with pytest.raises(ProjectError):
        load_project(mini)


def test_memory_of_charsets():
    main = abi.regions(2)["main"]
    assert main == abi.regions(1)["main"] == abi.REGIONS["main"] == (0x4000, 0x6000)
    assert abi.regions(3)["main"] == (0x4000, 0x5C00) and abi.regions(4)["main"] == (0x4000, 0x5800)
    assert abi.CHARSETS[2] == 0x4000 + 0x5C00 and abi.CHARSETS[3] == 0x4000 + 0x5800


def striped(mini, monkeypatch):
    """The game has charsets p0-p3 and its rooms have the bands that are in the result."""
    for number, pattern in enumerate(PATTERNS):
        lines = bytes([pattern, pattern, pattern, pattern ^ 255] * 2)
        (mini / f"charsets/p{number}.fnt").write_bytes(lines * 128)
    list_files(mini)
    of_rooms: dict[str, list[Band]] = {}
    for module in ("assets", "builder", "logic", "analysis", "picture"):
        monkeypatch.setattr(f"adventure_studio.{module}.room_bands", lambda _, name: of_rooms[name])
    edit_json(mini / "project.yaml", lambda c: c["start"].update(room="pokoj", at=[20, 15]))
    for room in ("pokoj", "sien"):
        edit_json(mini / f"rooms/{room}.json", lambda r: r.update(map=[], objects=[], hotspots=[], on_enter=[], on_exit=[],
                                                                  walk=[[0, 0, 39, 17]]))
    return of_rooms


def stack(rows, numbers):
    return [Band(sum(rows[:n]), size, f"p{number}", COLORS[number]) for n, (size, number) in enumerate(zip(rows, numbers))]


def record(xex, pal, moves):
    frames = []
    with Emulator(xex, pal=pal) as emu:
        while emu.peek(abi.STATE["MODE"])[0] != abi.MODE["IDLE"]:
            emu.frame()
        emu.frame(3)
        emu.poke(abi.SCREEN, bytes([0, 128]) * 360)  # with colour 4 too
        for move in moves:
            frame = emu.step(*move)
            frames.append((frame.pixels, frame.state, frame.sound))
    return frames


WALK = ([(0, 0, False)] * 10 + [(0, -1, False)] * 34 + [(0, 0, True)] * 3 + [(1, 0, False)] * 25 + [(0, 1, False)] * 50
        + [(0, 0, False)] * 28 + [(-1, 1, False)] * 16 + [(0, 0, True)] * 3 + [(0, -1, False)] * 60 + [(0, 1, False)] * 71)


@pytest.mark.parametrize("pal", [True, False], ids=["PAL", "NTSC"])
@pytest.mark.parametrize("rows, order", [((5, 4, 5, 4), (0, 1, 2, 3)), ((2, 2, 2, 12), (3, 1, 0, 2)), ((2, 14, 2), (1, 2, 1))])
def test_borders_are_clean(mini, monkeypatch, pal, rows, order):
    """Every band looks exactly as in a game where all the bands are like it, so nothing changes at the borders."""
    of_rooms = striped(mini, monkeypatch)
    of_rooms["sien"] = stack((18,), (0,))
    (mini / "sounds").mkdir(exist_ok=True)
    (mini / "sounds/ton.json").write_text(json.dumps(
        {"steps": [{"tone": "pure", "pitch": 50 + n, "volume": 8, "frames": 5} for n in range(64)]}))
    list_files(mini)
    border = sum(rows[:2])
    edit_json(mini / ROOM, lambda r: r.update(npcs=[{"actor": 1, "sprite": "bohater", "anim": "walk-right",
                                                     "at": [30, min(border + 1, 17)]}], on_enter=[{"sound": "ton"}]))
    games = []
    for numbers in [order, *([number] * len(rows) for number in order)]:
        of_rooms["pokoj"] = stack(rows, numbers)
        if numbers is not order:  # the same charsets in the memory, so that the loading takes as long
            of_rooms["sien"] = stack((18,), (0,))
        games.append(build(mini, out=mini / f"build/{len(games)}").xex)
    with ThreadPoolExecutor(3) as pool:
        real, *alike = pool.map(lambda xex: record(xex, pal, WALK), games)
    assert sum(max(sound) != min(sound) for _, _, sound in real) > 200
    assert len({state[abi.STATE["HERO_Y"] - abi.STATE["FLAGS"]] for _, state, _ in real}) > 60
    for number, band in enumerate(stack(rows, order)):
        part = slice((TOP + band.start * 8) * SCREEN_WIDTH, (TOP + band.end * 8) * SCREEN_WIDTH)
        for at, (one, other) in enumerate(zip(real, alike[number], strict=True)):
            assert one[1] == other[1], "the games go differently"
            assert one[0][part] == other[0][part], f"band {number}, frame {at}"


@pytest.mark.parametrize("hidden_first", [False, True])
def test_charsets_after_changing_rooms(mini, monkeypatch, hidden_first):
    of_rooms = striped(mini, monkeypatch)
    of_rooms["pokoj"], of_rooms["sien"] = stack((5, 4, 5, 4), (0, 1, 2, 3)), stack((9, 9), (3, 0))
    for room, other in (("pokoj", "sien"), ("sien", "pokoj")):
        edit_json(mini / f"rooms/{room}.json", lambda r: r.update(
            on_enter=[{"wait": 20}, {"goto_room": {"room": other, "at": [10, 10]}}]))
    result = build(mini, hidden_first=hidden_first)
    names = list(result.project.rooms)
    assert result.report.data_used + result.report.data_free == sum(size for _, size in abi.regions(4).values())
    with Emulator(result.xex) as emu:
        emu.frame(100)
        for turn in range(4):
            room = names.index(("pokoj", "sien")[turn % 2])
            for _ in range(400):
                emu.frame()
                if emu.peek(abi.STATE["ROOM"])[0] == room and emu.peek(SDMCTL)[0]:
                    break
            else:
                pytest.fail("the room has not changed")
            emu.frame(5)
            for slot, charset in enumerate(room_charsets(of_rooms[names[room]])):
                assert emu.peek(abi.CHARSETS[slot], 1024) == result.project.charsets[charset]
