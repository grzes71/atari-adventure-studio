"""Music of the title screen: the language, the player in the game and the buttons on the title's page."""

import hashlib
from pathlib import Path

import pytest

from adventure_studio import abi
from adventure_studio.builder import assemble, build, read_labels
from adventure_studio.editor.document import Document
from adventure_studio.errors import ProjectError
from adventure_studio.model import TITLE_MUSIC, TITLE_SCREEN, load_project
from adventure_studio.music import MusicError, parse_music
from adventure_studio.player import Player
from conftest import list_files, read_yaml
from test_editor import app, make_window, undo, window  # noqa: F401 (fixtures)
from test_title import add_title

ZAMEK = Path(__file__).parents[1] / "examples/zamek" / TITLE_MUSIC
SWITCH = """
TITLE "Zmiana"  # comment
BPM 150
LOOP 0
SEQUENCE A B C B
INSTRUMENT tuba character=bass dec=6 sus=9
INSTRUMENT flet character=bell att=3 rel=4
INSTRUMENT stuk character=kick dist=$C0
[PATTERN A length=40 role=intro]
CH1 tuba V12
C2/4 R/4 Db3/8:15
CH2 flet V9 C5/8 R/8
G#4/8
CH3 echo
C4/16
CH4 stuk V10
C3/2 R/2 F#3/2:7 -/2
[PATTERN B]
CH1 flet
C5/8 E5/8
CH4 snare V8
C6/4 C6/4
[C]
CH1 tuba
A1/16
CH2 flet
Bb4/12
"""
WIDE = """
TITLE Szeroki bas
BASS 16BIT
BPM 70
SEQUENCE A B
INSTRUMENT bas character=bass
INSTRUMENT ciemny character=dark
[PATTERN A]
CH1 bas V13
C2/2 G2/2 C3/2 G3/2 C4/2 R/2
CH3 ciemny V11
C4/6 E4/6
[PATTERN B]
CH1 ciemny V12
C3/4 F1/8
CH4 perc V9
C4/2 R/2 C4/8
"""


# --- the language ------------------------------------------------------------------


@pytest.mark.parametrize("text, digest", [
    (ZAMEK.read_text(encoding="utf-8"), "7df1e0ef58fd142bd279f003ce13ca219090cbc8f69bcb3deb448c0b1561de38"),
    (SWITCH, "8f2c5d8be539e3327f698f9eb26cb70a43e46022c02b0183fb7fe51d99c93b4b"),
    (WIDE, "ef6f3917ef5970816bd6e6f05918acc048dca075b81e76f4c8ba146f5131ebfe"),
], ids=["zamek", "switch", "wide"])
def test_the_data_is_what_the_composer_exports(text, digest):
    """The digests are of what atari-music-composer a9839e6 gave with format_version=2, assembled at $A300."""
    assert hashlib.sha256(parse_music(text).data(0xA300)).hexdigest() == digest


def test_what_is_known_about_a_song():
    song = parse_music(ZAMEK.read_text(encoding="utf-8"))
    assert (song.title, song.seconds, song.low_notes, song.loop) == ("Echoes of the Forgotten Realm", 58, 9, 0)
    assert parse_music("TITLE Bez cudzysłowu\n[A]\nCH1\nC4/200").title == "Bez cudzysłowu"
    assert parse_music(WIDE).low_notes == 0  # 16 bits reach every note


def test_long_silence_is_split():
    song = parse_music("[A length=600]\nCH1 lead\nC4/4")
    rests = bytes([0, 255, 0, 0, 255, 0, 0])
    assert song.patterns[0][0][3:].startswith(rests) and song.patterns[0][1].startswith(rests)
    assert sum(song.patterns[0][1][1::3]) == 600


@pytest.mark.parametrize("text, message", [
    ("", "żadnego wzorca"),
    ("BPM 300\n[A]", "wiersz 1: BPM"),
    ("CH1 lead C4/4", "wiersz 1: kanał 1 jest poza"),
    ("[A]\nCH5 lead", "wiersz 2: numer kanału"),
    ("[A]\nCH1 lead\nC4/4 X4/4", "wiersz 3: nieznana nuta"),
    ("[A]\nCH1 lead\nC4", "wiersz 3: „C4” nie jest nutą"),
    ("[A]\nCH1 lead V16", "wiersz 2: głośność"),
    ("[A]\nCH1 lead C4/4\nCH1 lead C4/4", "wiersz 3: kanał 1 jest w tym wzorcu drugi raz"),
    ("[A]\n[A]", "wiersz 2: wzorzec A"),
    ("[A length=4]\nCH1 lead C4/8", "wiersz 1: kanał 1 wzorca A ma 8"),
    ("SEQUENCE A B\n[A]", "nie ma wzorca B"),
    ("LOOP 1\n[A]", "LOOP 1"),
    ("BASS 16BIT\n[A]\nCH2 lead C4/4", "kanał 2 musi być pusty"),
    ("CHANNELS 2\n[A]\nCH3 lead C4/4", "CHANNELS to 2"),
    ("INSTRUMENT a catalog=lead_pure\n[A]", "wiersz 1: instrumentów z katalogu"),
    ("INSTRUMENT a dist=$A1\n[A]", "wiersz 1: dist"),
    ("INSTRUMENT a smak=1\n[A]", "nieznane ustawienie"),
    ("TEMPO 5\n[A]", "wiersz 1: nieznane polecenie"),
    ('TITLE "a\n[A]', "wiersz 1: brakuje cudzysłowu"),
])
def test_mistakes(text, message):
    with pytest.raises(MusicError, match=message):
        parse_music(text)


@pytest.mark.parametrize("data, message", [
    (b"\xff\xfe", "UTF-8"), (b"BPM 1", "wiersz 1"),
    (b"[A]\nCH1 lead\n" + b"C4/1 " * 1100, "mie"),
])
def test_a_wrong_file_in_the_game(mini, data, message):
    add_music(mini, data)
    with pytest.raises(ProjectError, match=message) as caught:
        load_project(mini)
    assert caught.value.file == TITLE_MUSIC


# --- the game ----------------------------------------------------------------------


def add_music(root, data):
    (root / TITLE_MUSIC).write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    add_title(root)


@pytest.fixture(scope="module")
def inside(tmp_path_factory):
    """Addresses in the player."""
    folder = tmp_path_factory.mktemp("music")
    abi.write_inc(folder / "abi.inc")
    assemble("music.asm", folder)
    return read_labels(folder / "labels.txt")


def notes(player, inside, frames):
    """What each frame of every channel sounds like: divider, volume and distortion."""
    player.run_until(lambda: player.emu.peek(inside["ch_dur"])[0])
    heard = []
    for _ in range(frames):
        heard.append(list(zip(*(player.emu.peek(inside[name], 4) for name in ("ch_audf", "ch_out_vol", "ch_out_dist")))))
        player.emu.frame()
    return heard


@pytest.mark.parametrize("hidden_first", [False, True])
def test_the_title_plays(mini, inside, hidden_first):
    add_music(mini, SWITCH)
    with Player(build(mini, hidden_first=hidden_first), load_project(mini)) as player:
        heard = notes(player, inside, 3 * 100)
        silent = [frame[2][1] for frame in heard[48:120]]
        assert heard[0][0][1:] == (12, 0xC0) and heard[0][1][1:] == (3, 0xA0)  # tuba, and flet with its attack
        assert [frame[1][1] for frame in heard[24:48]] == [0] * 24  # a rest
        assert silent == [0] * 72  # the rest of the pattern
        assert heard[122][0][1:] == (14, 0xA0)  # another instrument in the next one
        assert any(player.emu.record(10))
        player.start()
        player.wait_idle()
        player.emu.frame(5)
        assert len(set(player.emu.record(10))) <= 2  # silence
        assert player.room == "pokoj"


def test_high_notes_of_a_wide_bass(mini, inside):
    """Their dividers have a zero in the high byte."""
    add_music(mini, WIDE)
    with Player(build(mini), load_project(mini)) as player:
        heard = notes(player, inside, 60)
        for note in range(5):
            assert heard[12 * note + 6][1][1] == 11, note


def test_the_loop_point(mini, inside):
    add_music(mini, "BPM 250\nLOOP 1\nSEQUENCE A B C\n[A]\nCH1 lead C4/2\n[B]\nCH1 lead D4/2\n[C]\nCH1 lead E4/2")
    with Player(build(mini), load_project(mini)) as player:
        heard = [frame[0][0] for frame in notes(player, inside, 6 * 8)]
        c, d, e = (parse_music(f"[A]\nCH1 lead {note}/2").patterns[0][0][0] for note in ("C4", "D4", "E4"))
        assert heard[2::6] == [c, d, e, d, e, d, e, d]


def test_the_same_tempo_in_ntsc(mini, inside):
    add_music(mini, "BPM 250\nSEQUENCE A B\n[A]\nCH1 lead C4/100\n[B]\nCH1 lead C5/100")
    with Player(build(mini), load_project(mini), pal=False) as player:
        first = [frame[0][0] for frame in notes(player, inside, 400)]
        assert abs(first.index(first[-1]) - 300 * 6 / 5) <= 1


def test_the_music_comes_back_and_leaves_the_game_alone(mini, inside):
    """After the end the title plays again, and the rooms look the same as without music."""
    from conftest import ROOM, edit_json

    edit_json(mini / ROOM, lambda room: room.update(on_enter=[{"end_game": "Koniec."}]))
    add_music(mini, SWITCH)
    shown = []
    with Player(build(mini), load_project(mini)) as player:
        for _ in range(2):
            assert notes(player, inside, 1)[0][0][1] == 12
            player.start()
            player.wait_mode("ENDED")
            player.emu.frame(5)
            shown.append(player.emu._call("screen")[0])
            player.click()
            player.wait_mode("TITLE")
    with Player(build(mini, title=False), load_project(mini)) as plain:
        plain.wait_mode("ENDED")
        plain.emu.frame(5)
        assert shown == [plain.emu._call("screen")[0]] * 2


def test_it_is_packed_and_counted_only_with_a_title(mini):
    add_music(mini, SWITCH)
    with_music = build(mini).report
    assert with_music.music > 500 and "Muzyka" in str(with_music)
    assert with_music.data_used == build(mini, title=False).report.data_used + with_music.title + with_music.music
    (mini / TITLE_SCREEN).unlink()
    list_files(mini)
    assert load_project(mini).title_music and build(mini).report.music == 0


def test_the_copy_of_the_game_has_the_music(mini, tmp_path):
    add_music(mini, SWITCH)
    Document(mini).save_as(tmp_path / "kopia")
    assert (tmp_path / "kopia" / TITLE_MUSIC).read_bytes() == (mini / TITLE_MUSIC).read_bytes()


# --- the page ----------------------------------------------------------------------


def test_choosing_and_removing(window, mini, tmp_path):  # noqa: F811
    window.open_element("game", "Ekran tytułowy")
    page = window.game_view.title
    page.add.click()
    assert "cichy" in page.music.text() and not page.remove_music.isEnabled()
    wrong, right = tmp_path / "zla.dsl", tmp_path / "Moja muzyka.dsl"
    wrong.write_text("BPM 1", encoding="utf-8")
    right.write_text(SWITCH, encoding="utf-8")
    window.ask_files = lambda *_: [wrong]
    page.choose_music.click()
    assert window.told[0].startswith("zla.dsl: wiersz 1") and window.document.project.title_music is None
    window.ask_files = lambda *_: [right]
    page.choose_music.click()
    assert window.document.project.title_music.title == "Zmiana" and "Zmiana (0:05)" in page.music.text()
    window.save()
    assert (mini / TITLE_MUSIC).read_bytes() == right.read_bytes()
    assert read_yaml(mini / "project.yaml")["resources"]["title_music"] == TITLE_MUSIC
    page.remove_music.click()
    assert window.document.project.title_music is None
    undo(window)
    page.remove.click()  # the title, and the music with it
    window.save()
    assert not (mini / TITLE_MUSIC).exists() and not (mini / TITLE_SCREEN).exists()
    undo(window)
    assert window.document.project.title_music and window.document.project.title_screen


def test_low_notes_are_mentioned(window, tmp_path):  # noqa: F811
    window.open_element("game", "Ekran tytułowy")
    window.game_view.title.add.click()
    window.ask_files = lambda *_: [ZAMEK]
    window.game_view.title.choose_music.click()
    assert "za niskie dla Atari: 9" in window.game_view.title.music.text()
