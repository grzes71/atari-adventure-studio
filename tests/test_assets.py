import pytest

from adventure_studio.assets import encode_text, object_tiles, render_map, zx0_pack, zx0_unpack
from adventure_studio.model import ProjectError, load_project
from adventure_studio.sprites import load_sprites
from conftest import FIXTURES, edit_json, list_files

ROOM = "rooms/pokoj.json"


def test_walk_right_planes():
    walk = load_sprites(FIXTURES / "project.sprite.json")["walk-right"]
    assert (len(walk.frames), walk.frame_duration, walk.color, walk.color2) == (5, 4, 246, 250)
    first, second = walk.frames[0]
    assert (first[0], second[0]) == (0b00010000, 0b00001000)  # "00012000"
    assert (first[1], second[1]) == (0b00011000, 0b00111000)  # "00233000"


@pytest.mark.parametrize("data", [b"\0" * 720, bytes(range(256)) * 4, b"a", b"abcabcabd" * 90])
def test_zx0_roundtrip(data):
    packed = zx0_pack(data)
    assert zx0_unpack(packed) == data


def test_zx0_compresses_repeated_data():
    assert len(zx0_pack(b"\0" * 720)) < 12


def test_polish_text_wraps_at_38_columns():
    out = encode_text("Zażółć gęślą jaźń " * 4)
    assert out[-1] == 0xFF
    lines = out[:-1].split(b"\xfe")
    assert [len(line) for line in lines] == [35, 35]


def test_screen_codes():
    assert encode_text("Aa ą?") == bytes([33, 97, 0, 64, 31, 0xFF])


def test_typographic_characters_become_plain():
    assert encode_text("„a” – b…") == encode_text('"a" - b...')


def test_long_text_is_split_into_pages():
    out = encode_text("raz dwa trzy cztery", width=6, lines=2)
    assert out == encode_text("raz")[:-1] + b"\xfe" + encode_text("dwa")[:-1] + b"\xfd" \
        + encode_text("trzy")[:-1] + b"\xfe" + encode_text("cztery")


def test_explicit_newline_starts_a_line():
    assert encode_text("a\nb") == bytes([97, 0xFE, 98, 0xFF])


def test_unknown_character_is_reported():
    with pytest.raises(ProjectError, match="€") as caught:
        encode_text("5 €", file="project.yaml/texts")
    assert caught.value.file == "project.yaml/texts"


def test_word_longer_than_line_is_reported():
    with pytest.raises(ProjectError):
        encode_text("a" * 39)


def test_map_is_built_from_prefabs(mini):
    tiles = render_map("pokoj", load_project(mini))
    assert len(tiles) == 720
    assert (tiles[0], tiles[1], tiles[40], tiles[14 * 40]) == (1, 2, 2, 4)


def test_hidden_object_state_shows_the_background(mini):
    project = load_project(mini)
    key = project.rooms["pokoj"].objects[1]
    rect, states = object_tiles(key, "pokoj", project)
    background = render_map("pokoj", project)[16 * 40 + 30]
    assert rect == (30, 16, 1, 1)
    assert states == [bytes([20]), bytes([background])]


def test_object_states_share_one_rectangle(mini):
    def small_first(room):
        room["objects"][0]["states"][0]["prefab"] = "klucz"

    edit_json(mini / ROOM, small_first)
    project = load_project(mini)
    rect, states = object_tiles(project.rooms["pokoj"].objects[0], "pokoj", project)
    background = render_map("pokoj", project)
    assert rect == (4, 10, 3, 4)
    assert states[0][:3] == bytes([20]) + background[10 * 40 + 5 : 10 * 40 + 7]
    assert len(states[0]) == len(states[1]) == 12


def test_prefab_from_the_other_zone_is_rejected(mini):
    (mini / "charsets/b.fnt").write_bytes(b"\0" * 1024)
    list_files(mini)
    edit_json(mini / "prefabs/sciana.json", lambda p: p.update(charset="b"))
    with pytest.raises(ProjectError) as caught:
        render_map("pokoj", load_project(mini))
    assert (caught.value.file, caught.value.item) == (ROOM, "sciana")


def test_prefab_outside_the_screen_is_rejected(mini):
    edit_json(mini / ROOM, lambda r: r["map"][1].update(at=[0, 15]))
    with pytest.raises(ProjectError) as caught:
        render_map("pokoj", load_project(mini))
    assert caught.value.item == "podloga"
