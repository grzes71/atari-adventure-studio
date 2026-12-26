"""Sounds in the project files and in the engine."""

import array
import json
import shutil

import pytest

from adventure_studio import abi
from adventure_studio.assets import encode_sound
from adventure_studio.builder import build
from adventure_studio.emulator import SOUND_RATE
from adventure_studio.model import FOLDER_MODELS, ProjectError, Sound, load_project, read_files
from adventure_studio.player import Player
from adventure_studio.writer import to_json
from conftest import ROOM, edit_json, list_files
from test_wieza import GAME

PAL_CLOCK = 1773447


def step(pitch=121, volume=10, frames=10, tone="pure"):
    return {"tone": tone, "pitch": pitch, "volume": volume, "frames": frames}


def add_sound(root, name, *steps):
    (root / "sounds").mkdir(exist_ok=True)
    (root / f"sounds/{name}.json").write_text(json.dumps({"steps": list(steps)}))
    list_files(root)


def frequency(samples: bytes) -> tuple[float, int]:
    """Hertz and the height of the wave."""
    wave = array.array("h", samples)
    low, high = min(wave), max(wave)
    middle = (low + high) / 2
    ups = [n for n, (a, b) in enumerate(zip(wave, wave[1:])) if a < middle <= b]
    return ((len(ups) - 1) * SOUND_RATE / (ups[-1] - ups[0]) if len(ups) > 1 else 0), high - low


def expected(pitch):
    return PAL_CLOCK / 28 / (2 * (pitch + 1))


def click_door(player, verb="Otwórz"):
    player.verb(verb)
    player.move_to(*player.hotspot_center("drzwi"))
    player.emu.joystick(0, 0, True)
    player.emu.frame(3)
    player.emu.joystick(0, 0, False)


def listen(player, frames=200):
    """Frames of sound, from the first one that is not silent."""
    heard = [player.emu.record(1) for _ in range(frames)]
    loud = [number for number, samples in enumerate(heard) if frequency(samples)[1] > 1000]
    return heard[loud[0]:] if loud else []


def test_sound_file(mini):
    add_sound(mini, "gong", step(), step(0, 0, 255, "noise"), step(255, 15, 1, "buzz"))
    sound = load_project(mini).sounds["gong"]
    assert encode_sound(sound) == bytes([121, 0xAA, 10, 0, 0x80, 255, 255, 0xCF, 1, 0, 0, 0])
    assert json.loads(to_json(sound)) == json.loads((mini / "sounds/gong.json").read_text())


@pytest.mark.parametrize("wrong", [step(256), step(volume=16), step(frames=0), step(tone="glos")])
def test_wrong_steps(mini, wrong):
    add_sound(mini, "gong", wrong)
    with pytest.raises(ProjectError, match="sounds/gong.json"):
        load_project(mini)


def test_limits(mini):
    add_sound(mini, "gong")
    with pytest.raises(ProjectError):
        load_project(mini)
    add_sound(mini, "gong", *[step()] * 65)
    with pytest.raises(ProjectError):
        load_project(mini)
    for number in range(33):
        add_sound(mini, "gong" if not number else f"s{number}", step())
    with pytest.raises(ProjectError, match="limit to 32"):
        load_project(mini)


def test_unknown_sound_is_an_error(mini):
    edit_json(mini / ROOM, lambda r: r.update(on_enter=[{"sound": "gong"}]))
    with pytest.raises(ProjectError, match="gong.*dźwięk"):
        load_project(mini)


def test_projects_without_sounds_are_unchanged():
    for file, content in read_files(GAME).items():
        if file.partition("/")[0] in FOLDER_MODELS:
            assert json.loads(to_json(content)) == json.loads((GAME / file).read_text(encoding="utf-8")), file


def test_only_used_sounds_are_in_the_game(mini):
    add_sound(mini, "gong", *[step()] * 64)
    unused = build(mini).report
    edit_json(mini / ROOM, lambda r: r.update(on_enter=[{"sound": "gong"}]))
    used = build(mini).report
    assert unused.sounds == {} and used.sounds == {"gong": 64 * 3 + 3}
    assert used.data_used == sum([*used.rooms.values(), *used.charsets.values(), *used.sounds.values()]) + used.shared


def test_sound_is_heard_and_ends_in_silence(play, mini):
    add_sound(mini, "inny", step(200))
    add_sound(mini, "melodia", step(121, 10, 10), step(60, 4, 10), step(0, 0, 5), step(30, 15, 10))
    player = play(do=[{"sound": "melodia"}, {"sound": "inny"}, {"sound": "melodia"}])
    click_door(player)
    heard = listen(player)
    for first, pitch in (3, 121), (13, 60), (28, 30):
        hertz, _ = frequency(b"".join(heard[first : first + 6]))
        assert hertz == pytest.approx(expected(pitch), rel=0.03)
    heights = [frequency(b"".join(heard[first : first + 6]))[1] for first in (3, 13, 28)]
    assert heights[1] < heights[0] < heights[2]
    assert frequency(heard[23])[1] < 500 and all(frequency(samples)[1] < 500 for samples in heard[45:])


def test_a_new_sound_replaces_the_old(play, mini):
    add_sound(mini, "dlugi", step(121, 10, 250))
    add_sound(mini, "krotki", step(30, 10, 10))
    player = play(do=[{"sound": "dlugi"}, {"wait": 20}, {"sound": "krotki"}])
    click_door(player)
    heard = listen(player)
    assert frequency(b"".join(heard[5:15]))[0] == pytest.approx(expected(121), rel=0.03)
    assert frequency(b"".join(heard[23:28]))[0] == pytest.approx(expected(30), rel=0.03)
    assert frequency(b"".join(heard[40:50]))[1] < 500


@pytest.mark.parametrize("frames, heard_for", [(20, 20), (250, 50)])
def test_a_sound_finishes_before_the_room_changes(play, mini, frames, heard_for):
    """While a room is unpacked nothing plays, so a long sound is cut."""
    add_sound(mini, "drzwi", step(121, 10, frames))
    player = play(do=[{"sound": "drzwi"}, {"goto_room": {"room": "sien", "at": [5, 16]}}])
    click_door(player)
    loud = [frequency(samples)[1] > 1000 for samples in listen(player)]
    assert abs(loud.index(False) - heard_for) <= 3 and not any(loud[heard_for + 3 :])
    assert player.room == "sien" and player.wait_mode("IDLE") == "IDLE"


def test_sound_goes_on_under_a_text(play, mini):
    add_sound(mini, "gong", step(121, 10, 60))
    player = play(do=[{"sound": "gong"}, {"say": "Słyszysz?"}])
    click_door(player)
    heard = listen(player)
    assert player.wait_mode("TEXT") == "TEXT"
    assert frequency(b"".join(heard[40:50]))[0] == pytest.approx(expected(121), rel=0.03)


def test_noise(play, mini):
    add_sound(mini, "szum", step(10, 12, 20, "noise"))
    player = play(do=[{"sound": "szum"}])
    click_door(player)
    wave = array.array("h", b"".join(listen(player)[2:18]))
    middle = (min(wave) + max(wave)) / 2
    ups = [n for n, (x, y) in enumerate(zip(wave, wave[1:])) if x < middle <= y]
    gaps = {b - a for a, b in zip(ups, ups[1:])}
    assert len(gaps) > 10  # not a steady wave


def test_wieza_still_builds_without_sounds(tmp_path):
    root = shutil.copytree(GAME, tmp_path / "wieza", ignore=shutil.ignore_patterns("build"))
    result = build(root)
    with Player(result, result.project) as player:
        player.wait_mode("TEXT")
        assert frequency(player.emu.record(30))[1] < 500


def test_a_sound_before_the_end_leaves_the_hero_in_his_place(play, mini):
    add_sound(mini, "dlugi", step(121, 10, 250))
    player = play(do=[{"sound": "dlugi"}, {"end_game": "Koniec."}])
    click_door(player)
    assert player.wait_mode("ENDED") == "ENDED"
    place = player.state("HERO_X")
    player.click()
    seen = set()
    for _ in range(35):  # the sound may still last 50 frames
        seen.add(player.state("HERO_X"))
        player.emu.frame()
    assert seen == {place}
