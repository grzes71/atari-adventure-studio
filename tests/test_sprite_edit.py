import json
from pathlib import Path

import pytest

from adventure_studio import sprite_edit as edit
from adventure_studio.errors import ProjectError
from adventure_studio.sprites import parse_sprites

SAMPLE = (Path(__file__).parent / "fixtures/project.sprite.json").read_bytes()


def raw(data: bytes, name: str) -> dict:
    return next(sprite for sprite in json.loads(data)["sprites"] if sprite["description"] == name)


def pixels(data: bytes, name: str = "stoi", frame: int = 0) -> list[str]:
    return raw(data, name)["frames"][frame]["pixels"]


@pytest.fixture
def small():
    """Two rows high, with three frames told apart by their first pixel."""
    data = edit.resize(edit.new_file(), "stoi", 2)
    for number in (1, 2):
        data = edit.add_frame(data, "stoi", number - 1, False)
        data = edit.set_pixels(data, "stoi", number, {(0, 0): number})
    return data


def firsts(data: bytes) -> list[str]:
    return [frame["pixels"][0][0] for frame in raw(data, "stoi")["frames"]]


def test_a_new_file():
    animation, = parse_sprites(edit.new_file(), "nowy").values()
    assert (animation.name, animation.height, len(animation.frames), animation.two_players) == ("stoi", 24, 1, False)


def test_one_pixel_changes_only_itself():
    data = json.loads(SAMPLE)
    data |= {"autor": "ktoś"}
    data["sprites"][1] |= {"uwaga": [1]}
    data["sprites"][1]["frames"][1]["czas"] = 7
    name = data["sprites"][1]["description"]
    result = json.loads(edit.set_pixels(json.dumps(data).encode("utf-8-sig"), name, 1, {(3, 5): 2}))
    row = data["sprites"][1]["frames"][1]["pixels"][5]
    data["sprites"][1]["frames"][1]["pixels"][5] = row[:3] + "2" + row[4:]
    assert result == data


def test_pixels_outside_the_picture_are_left_out(small):
    assert edit.set_pixels(small, "stoi", 0, {(8, 0): 1, (0, 2): 1, (-1, 0): 1}) == small


def test_the_second_colour_appears_with_its_first_pixel():
    data = json.loads(edit.new_file())
    data["sprites"][0].pop("color2", None)
    result = edit.set_pixels(json.dumps(data).encode(), "stoi", 0, {(0, 0): 2})
    animation = parse_sprites(result, "nowy")["stoi"]
    assert animation.two_players and animation.color2 != animation.color


def test_animations():
    data = edit.set_pixels(edit.new_file(), "stoi", 0, {(1, 1): 1})
    data = edit.add_animation(data, "idzie", like="stoi")
    data = edit.add_animation(data, "śpi")
    assert list(parse_sprites(data, "x")) == ["stoi", "idzie", "śpi"]
    assert pixels(data, "idzie") == pixels(data, "stoi") and pixels(data, "śpi") == ["0" * 8] * 24
    assert len({sprite["id"] for sprite in json.loads(data)["sprites"]}) == 3
    data = edit.rename_animation(data, "idzie", "biegnie")
    assert list(parse_sprites(edit.delete_animation(data, "stoi"), "x")) == ["biegnie", "śpi"]


@pytest.mark.parametrize("change", [
    lambda data: edit.add_animation(data, "stoi"),
    lambda data: edit.add_animation(data, " "),
    lambda data: edit.add_animation(data, "x" * 41),
    lambda data: edit.rename_animation(edit.add_animation(data, "b"), "b", "stoi"),
    lambda data: edit.delete_animation(data, "stoi"),
    lambda data: edit.delete_frame(edit.new_file(), "stoi", 0),
    lambda data: edit.resize(data, "stoi", 33),
    lambda data: edit.set_timing(data, "stoi", duration=0)])
def test_refused(small, change):
    with pytest.raises(ProjectError):
        change(small)


def test_the_most_frames():
    data = json.loads(edit.new_file())
    data["sprites"][0]["frames"] *= 127
    with pytest.raises(ProjectError, match="127"):
        edit.add_frame(json.dumps(data).encode(), "stoi", 0, True)


def test_frames(small):
    assert firsts(small) == ["0", "1", "2"]
    assert firsts(edit.add_frame(small, "stoi", 1, True)) == ["0", "1", "1", "2"]
    assert firsts(edit.add_frame(small, "stoi", 1, False)) == ["0", "1", "0", "2"]
    assert firsts(edit.delete_frame(small, "stoi", 1)) == ["0", "2"]
    assert firsts(edit.move_frame(small, "stoi", 0, 2)) == ["1", "2", "0"]


def test_the_height_changes_from_the_top(small):
    data = edit.set_pixels(small, "stoi", 0, {(0, 1): 3})
    assert pixels(edit.resize(data, "stoi", 3)) == ["00000000", "00000000", "30000000"]
    assert pixels(edit.resize(data, "stoi", 1)) == ["30000000"]


def test_timing_and_colours(small):
    data = edit.set_colors(edit.set_timing(small, "stoi", 9, False), "stoi", 20, 70)
    animation = parse_sprites(data, "x")["stoi"]
    assert (animation.frame_duration, animation.loop, animation.color, animation.color2) == (9, False, 20, 70)
    assert edit.set_timing(data, "stoi", loop=False) == data == edit.set_colors(data, "stoi", color2=70)


@pytest.mark.parametrize("move, expected", [
    ("left", ["20000000", "00000000"]), ("right", ["01200000", "00000000"]), ("up", ["00000000", "00000000"]),
    ("down", ["00000000", "12000000"]), ("flip", ["00000021", "00000000"])])
def test_moving_the_picture(small, move, expected):
    data = edit.set_pixels(small, "stoi", 0, {(0, 0): 1, (1, 0): 2})
    assert pixels(edit.transform(data, "stoi", 0, move)) == expected


def test_numbers_written_as_texts():
    data = json.loads(edit.new_file())
    data["sprites"][0].update(height="24", color=26.0)
    del data["sprites"][0]["color2"]
    data = json.dumps(data).encode()
    assert len(pixels(edit.resize(data, "stoi", 25))) == 25
    assert len(pixels(edit.add_frame(data, "stoi", 0, False), frame=1)) == 24
    assert parse_sprites(edit.set_pixels(data, "stoi", 0, {(0, 0): 2}), "x")["stoi"].two_players
    assert edit.set_pixels(data, "stoi", 0, {(-1, 0): 2}) == data


def test_files_with_less_than_usual():
    assert list(parse_sprites(edit.add_animation(b'{"version": 1}', "stoi"), "x")) == ["stoi"]
    data = edit.set_pixels(edit.new_file(), "stoi", 0, {(0, 0): 1}).replace(b'"stoi"', b'""')
    assert pixels(edit.add_animation(data, "kopia", like=""), "kopia")[0] == "10000000"


def test_import_animations_selected_and_all():
    base = edit.new_file()
    result, imported = edit.import_animations(base, SAMPLE, ["walk-right", "fall"])
    assert imported == ["walk-right", "fall"]
    anims = parse_sprites(result, "x")
    assert list(anims) == ["stoi", "walk-right", "fall"]
    sample_anims = parse_sprites(SAMPLE, "sample")
    assert anims["walk-right"] == sample_anims["walk-right"]
    assert anims["fall"] == sample_anims["fall"]
    assert len({sprite["id"] for sprite in json.loads(result)["sprites"]}) == 3
    assert raw(result, "walk-right")["frames"][0]["description"] == "Frame #0"

    all_result, all_imported = edit.import_animations(base, SAMPLE)
    assert all_imported == list(sample_anims)
    assert len(parse_sprites(all_result, "x")) == 1 + len(sample_anims)


def test_import_animations_collision_rename_and_replace():
    base, _ = edit.import_animations(edit.new_file(), SAMPLE, ["walk-right"])
    modified = edit.set_pixels(base, "walk-right", 0, {(0, 0): 3})
    original_id = raw(modified, "walk-right")["id"]

    renamed, names = edit.import_animations(modified, SAMPLE, ["walk-right"], replace=False)
    assert names == ["walk-right2"]
    assert list(parse_sprites(renamed, "x")) == ["stoi", "walk-right", "walk-right2"]
    assert pixels(renamed, "walk-right")[0][0] == "3"
    assert pixels(renamed, "walk-right2") == pixels(SAMPLE, "walk-right")

    replaced, names = edit.import_animations(modified, SAMPLE, ["walk-right"], replace=True)
    assert names == ["walk-right"]
    assert list(parse_sprites(replaced, "x")) == ["stoi", "walk-right"]
    assert raw(replaced, "walk-right")["id"] == original_id
    assert pixels(replaced, "walk-right") == pixels(SAMPLE, "walk-right")


def test_import_animations_edge_cases():
    base = edit.new_file()
    assert edit.import_animations(base, SAMPLE, []) == (base, [])
    assert edit.import_animations(base, b'{"version": 1, "sprites": []}') == (base, [])
    with pytest.raises(ProjectError):
        edit.import_animations(base, b"{")
    with pytest.raises(ProjectError, match="brak takiej animacji"):
        edit.import_animations(base, SAMPLE, ["nie_ma"])


def test_names_of_imported_animations_follow_the_rules():
    long = "a" * edit.MAX_NAME
    source = edit.rename_animation(SAMPLE, "walk-right", long)
    once, _ = edit.import_animations(edit.new_file(), source, [long])
    _, names = edit.import_animations(once, source, [long])
    assert names == ["a" * (edit.MAX_NAME - 1) + "2"]
    data = json.loads(SAMPLE)
    data["sprites"] = data["sprites"][:1]
    data["sprites"][0]["description"] = "   "
    assert edit.import_animations(edit.new_file(), json.dumps(data).encode())[1] == ["animacja"]
