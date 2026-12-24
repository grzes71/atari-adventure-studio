import json

import pytest

from adventure_studio.model import ProjectError, load_project
from conftest import edit_json

ROOM, CONFIG, ITEMS, TEXTS, DIALOG = (
    "rooms/pokoj.json", "project.json", "items.json", "texts.json", "dialogs/rozmowa.json",
)


def test_loads_the_smallest_project(mini):
    project = load_project(mini)
    assert list(project.rooms) == ["pokoj", "sien"]
    assert project.rooms["pokoj"].hotspots[0].rules[0].actions[0].set_flag == "otwarte"
    assert len(project.charsets["a"]) == 1024
    assert "walk-right" in project.sprites["bohater"]


def test_entries_are_sorted_by_name(mini):
    edit_json(mini / ITEMS, lambda d: d.update(baton={"name": "Baton", "start": None}))
    assert list(load_project(mini).items) == ["baton", "klucz"]


def first_rule(room, **rule):
    room["hotspots"][0]["rules"] = [rule]


def add_items(data):
    for n in range(12):
        data[f"p{n}"] = {"name": f"P{n}", "start": None}


BROKEN = {
    "nieznana flaga": (ROOM, lambda r: first_rule(r, verb="Otwórz", do=[{"set_flag": "duch"}]), "duch"),
    "nieznana flaga w if": (
        ROOM, lambda r: first_rule(r, verb="Otwórz", do=[{"if": [{"flag": "duch"}], "then": []}]), "duch"),
    "nieznany przedmiot": (ROOM, lambda r: first_rule(r, verb="Użyj", item="duch", do=[]), "duch"),
    "nieznany czasownik": (ROOM, lambda r: first_rule(r, verb="Zjedz", do=[]), "Zjedz"),
    "nieznany prefab": (ROOM, lambda r: r["map"][0].update(prefab="duch"), "duch"),
    "nieznany tekst": (ROOM, lambda r: first_rule(r, verb="Użyj", do=[{"say": "@duch"}]), "@duch"),
    "nieznana lokacja": (
        ROOM, lambda r: first_rule(r, verb="Użyj", do=[{"goto_room": {"room": "duch", "at": [3, 15]}}]), "duch"),
    "wyjście poza strefy": (
        ROOM, lambda r: first_rule(r, verb="Użyj", do=[{"goto_room": {"room": "pokoj", "at": [3, 5]}}]), "pokoj"),
    "dwie akcje naraz": (
        ROOM, lambda r: first_rule(r, verb="Użyj", do=[{"take": "klucz", "wait": 5}]), "do"),
    "stand poza strefą": (ROOM, lambda r: r["hotspots"][0].update(stand=[5, 5]), "drzwi"),
    "za dużo stref": (ROOM, lambda r: r.update(walk=[[2, 14, 37, 17]] * 9), "walk"),
    "za dużo obiektów": (ROOM, lambda r: r.update(objects=r["objects"] * 17), "objects"),
    "zły cel": (CONFIG, lambda c: c.update(target="xe128"), "target"),
    "siedem czasowników": (CONFIG, lambda c: c["verbs"].pop(), "verbs"),
    "start poza strefą": (CONFIG, lambda c: c["start"].update(at=[0, 0]), "start"),
    "literówka w polu": (CONFIG, lambda c: c.update(tytul="x"), "tytul"),
    "13 przedmiotów": (ITEMS, add_items, "items"),
    "brak odpowiedzi domyślnej": (TEXTS, lambda t: t["defaults"].pop("Daj"), "Daj"),
    "5 odpowiedzi": (DIALOG, lambda d: d["nodes"]["a"].update(options=[{"text": "x"}] * 5), "a"),
    "nieznany węzeł": (DIALOG, lambda d: d["nodes"]["b"]["options"][0].update(next="duch"), "duch"),
}


@pytest.mark.parametrize("name", BROKEN)
def test_broken_project_names_file_and_item(mini, name):
    file, change, item = BROKEN[name]
    edit_json(mini / file, change)
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert (caught.value.file, caught.value.item) == (file, item)


def test_syntax_error_in_json_names_the_file(mini):
    (mini / ROOM).write_text("{", encoding="utf-8")
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.file == ROOM


def test_missing_file_is_reported(mini):
    (mini / ITEMS).unlink()
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.file == ITEMS


def test_charset_must_have_1024_bytes(mini):
    (mini / "charsets/a.fnt").write_bytes(b"\0" * 1000)
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.file == "charsets/a.fnt"


def add_dialog(mini, name, *targets):
    options = [{"text": target, "do": [{"if": [], "then": [{"dialog": target}]}]} for target in targets]
    data = {"room": "pokoj", "start": "a", "nodes": {"a": {"text": "Tak?", "options": options}}}
    (mini / f"dialogs/{name}.json").write_text(json.dumps(data), encoding="utf-8")


def test_dialogs_that_start_each_other_are_rejected(mini):
    add_dialog(mini, "temat", "powrot")
    add_dialog(mini, "powrot", "temat")
    with pytest.raises(ProjectError, match="w kółko") as caught:
        load_project(mini)
    assert caught.value.file.startswith("dialogs/")


def test_two_dialogs_may_start_the_same_one(mini):
    add_dialog(mini, "a", "b", "c")
    add_dialog(mini, "b", "c")
    add_dialog(mini, "c")
    load_project(mini)


def test_three_color_animation_needs_the_npc_to_be_alone(mini):
    def flatten(data):
        for sprite in data["sprites"]:
            if sprite["description"] == "fall":
                for frame in sprite["frames"]:
                    frame["pixels"] = [row.replace("2", "1").replace("3", "1") for row in frame["pixels"]]

    def two_npcs(room):
        room["npcs"] = [{"actor": n, "sprite": "bohater", "anim": "fall", "at": [10 * n, 15]} for n in (1, 2)]

    edit_json(mini / "sprites/bohater.sprite.json", flatten)
    edit_json(mini / "rooms/pokoj.json", two_npcs)
    load_project(mini)
    edit_json(mini / "rooms/pokoj.json", lambda r: r.update(on_enter=[{"anim": {"actor": 1, "anim": "up-down"}}]))
    with pytest.raises(ProjectError, match="3 kolorach"):
        load_project(mini)


@pytest.mark.parametrize("change", [{"color": 300}, {"color2": -1}, {"frames": 128}])
def test_sprite_out_of_range_is_a_project_error(mini, change):
    def spoil(data):
        sprite = data["sprites"][0]
        sprite.update(change)
        if "frames" in change:
            sprite["frames"] = [{"pixels": ["0" * 8] * sprite["height"]}] * change["frames"]

    edit_json(mini / "sprites/bohater.sprite.json", spoil)
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.item == "fall"


def test_repeated_verb_is_rejected(mini):
    edit_json(mini / CONFIG, lambda c: c["verbs"].__setitem__(1, "Użyj"))
    edit_json(mini / TEXTS, lambda t: t["defaults"].pop("Podnieś"))
    edit_json(mini / ROOM, lambda r: r["hotspots"].pop(1))
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.item == "Użyj"


def test_too_many_object_states_are_rejected(mini):
    def states(count):
        many = [{"if": [{"flag": "ok"}], "prefab": "klucz"}] * count
        edit_json(mini / ROOM, lambda r: r["objects"][1].update(states=many))

    states(61)  # and the hidden state the builder adds
    load_project(mini)
    states(63)
    with pytest.raises(ProjectError):
        load_project(mini)


@pytest.mark.parametrize("path, value", [
    ([], []), (["sprites"], None), (["sprites"], [1]), (["sprites", 0, "height"], "wysoki"),
    (["sprites", 0, "frames"], None), (["sprites", 0, "frames", 0], 5), (["sprites", 0, "frames", 0, "pixels"], None),
    (["sprites", 0, "frames", 0, "pixels", 0], 7), (["sprites", 0, "animation"], None),
    (["sprites", 0, "animation", "loop"], 300), (["sprites", 0, "animation", "frame_duration"], None),
    (["sprites", 0, "color"], 1.5), (["sprites", 0, "color2"], "x"), (["sprites", 0, "width"], None),
])
def test_malformed_sprite_file_is_a_project_error(mini, path, value):
    file = mini / "sprites/bohater.sprite.json"
    data = json.loads(file.read_text(encoding="utf-8"))
    if path:
        target = data
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
    else:
        data = value
    file.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.file == "sprites/bohater.sprite.json"


@pytest.mark.parametrize("action", ["say", "end_game", "walk", "take", "dialog"])
def test_action_without_a_value_is_a_project_error(mini, action):
    edit_json(mini / ROOM, lambda r: r.update(on_enter=[{action: None}]))
    with pytest.raises(ProjectError):
        load_project(mini)


def test_hidden_files_are_not_rooms(mini):
    (mini / "rooms/.pokoj.json").write_text("{", encoding="utf-8")
    load_project(mini)
