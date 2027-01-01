import json

import pytest

from adventure_studio.logic import used_animations
from adventure_studio.model import Action, Anim, ProjectError, load_project, read_project
from adventure_studio.problems import find_problems
from conftest import edit_json, list_files

ROOM, CONFIG, ITEMS, TEXTS, DIALOG = (
    "rooms/pokoj.json", "project.yaml", "project.yaml/items", "project.yaml/texts", "dialogs/rozmowa.json",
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
    for n in range(64):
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
    "za dużo przedmiotów": (ITEMS, add_items, "items"),
    "brak odpowiedzi domyślnej": (TEXTS, lambda t: t["defaults"].pop("Daj"), "Daj"),
    "za dużo odpowiedzi": (DIALOG, lambda d: d["nodes"]["a"].update(options=[{"text": "x"}] * 13), "a"),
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


@pytest.mark.parametrize("file", [CONFIG, ROOM, "charsets/a.fnt", "font.fnt"])
def test_missing_file_is_reported(mini, file):
    (mini / file).unlink()
    with pytest.raises(ProjectError, match="brak pliku") as caught:
        load_project(mini)
    assert caught.value.file == file


def test_charset_must_have_1024_bytes(mini):
    (mini / "charsets/a.fnt").write_bytes(b"\0" * 1000)
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.file == "charsets/a.fnt"


def add_dialog(mini, name, *targets):
    options = [{"text": target, "do": [{"if": [], "then": [{"dialog": target}]}]} for target in targets]
    data = {"room": "pokoj", "start": "a", "nodes": {"a": {"text": "Tak?", "options": options}}}
    (mini / f"dialogs/{name}.json").write_text(json.dumps(data), encoding="utf-8")
    list_files(mini)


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
    edit_json(mini / TEXTS, lambda t: t["defaults"].pop("Weź"))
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


def test_all_problems_are_found(mini):
    def spoil(room):
        room["map"][0]["prefab"] = "duch"
        room["hotspots"][0]["rules"] = [{"verb": "Użyj", "item": "smok", "do": []}]

    edit_json(mini / ROOM, spoil)
    edit_json(mini / "rooms/sien.json", lambda r: r.update(charset_a="brak"))
    found = [(p.file, p.item) for p in find_problems(read_project(mini))]
    assert found == [(ROOM, "duch"), (ROOM, "smok"), ("rooms/sien.json", "brak")]
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.item == "duch"


def test_a_correct_project_has_no_problems(mini):
    assert find_problems(read_project(mini)) == []


@pytest.mark.parametrize("change, item", [
    (lambda r: r["map"][1].update(at=[1, 14]), "podloga"),
    (lambda r: r["objects"][1].update(at=[5, 11]), "klucz"),
    (lambda r: r["hotspots"][0].update(name="☃"), "drzwi"),
])
def test_problems_that_only_the_builder_reported_are_found(mini, change, item):
    edit_json(mini / ROOM, change)
    problems = find_problems(read_project(mini))
    assert [(p.file, p.item) for p in problems] == [(ROOM, item)]


def test_a_dialog_of_a_missing_room_is_one_problem(mini):
    edit_json(mini / DIALOG, lambda d: d.update(room="duch"))
    assert [p.item for p in find_problems(read_project(mini))] == ["duch"]


def test_names_too_long_for_the_panel_are_problems(mini):
    edit_json(mini / "project.yaml/items", lambda i: i["klucz"].update(name="Bardzo stary klucz"))
    edit_json(mini / "project.yaml", lambda c: c.update(verbs=[
        "Rozmawiaj z" if verb == "Popchnij" else verb for verb in c["verbs"]]))
    edit_json(mini / "project.yaml/texts", lambda t: t["defaults"].update({"Rozmawiaj z": t["defaults"].pop("Popchnij")}))
    assert {(p.file, p.item) for p in find_problems(read_project(mini))} == {
        ("project.yaml", "Rozmawiaj z"), ("project.yaml/items", "klucz")}


# --- games made when there were 8 verbs ----------------------------------------


def make_old(root, **renamed):
    def shorten(data):
        old = data.get("verbs") or data["defaults"]
        names = [renamed.get(name, name) for name in list(old)[2:]]
        if "verbs" in data:
            data["verbs"] = names
        else:
            data["defaults"] = dict.fromkeys(names, "Nie.")

    for file in (CONFIG, "project.yaml/texts"):
        edit_json(root / file, shorten)


def test_an_old_game_gets_go_and_talk(mini):
    verbs = load_project(mini).config.verbs
    make_old(mini)
    project = load_project(mini)
    assert project.config.verbs == verbs and list(project.texts.defaults) == verbs
    assert project.texts.defaults["Idź"] == "Nie dojdę tam." and project.texts.defaults["Użyj"] == "Nie."


def test_an_old_game_that_has_such_a_verb_already(mini):
    make_old(mini, Popchnij="Idź", Zamknij="Mów")
    project = load_project(mini)
    assert project.config.verbs[:2] == ["Chodź", "Gadaj"] and "Idź" in project.config.verbs[2:]
    assert set(project.texts.defaults) == set(project.config.verbs)


def test_dialog_with_too_many_nodes(mini):
    nodes = {f"n{number}": {"text": "Nic.", "options": []} for number in range(127)}
    edit_json(mini / DIALOG, lambda d: d.update(start="n0", nodes=nodes))
    assert load_project(mini)
    edit_json(mini / DIALOG, lambda d: d["nodes"].update(n127={"text": "Nic.", "options": []}))
    problem, = find_problems(read_project(mini))
    assert problem.file == DIALOG and "128 węzłów; limit to 127" in problem.message


def test_room_with_too_many_dialogs(mini):
    dialog = {"room": "pokoj", "start": "a", "nodes": {"a": {"text": "Nic.", "options": []}}}
    for number in range(127):  # the project has one already
        (mini / f"dialogs/d{number}.json").write_text(json.dumps(dialog), encoding="utf-8")
    list_files(mini)
    assert load_project(mini)
    (mini / "dialogs/d127.json").write_text(json.dumps(dialog), encoding="utf-8")
    list_files(mini)
    problem, = find_problems(read_project(mini))
    assert problem.file == ROOM and "129 dialogów; limit to 128" in problem.message


@pytest.mark.parametrize("part, key", [("defaults", "Daj"), ("shared", "echo")])
def test_a_text_of_the_game_cannot_stand_for_another(mini, part, key):
    edit_json(mini / TEXTS, lambda t: t.setdefault("shared", {}).update(cisza="Cicho."))
    edit_json(mini / TEXTS, lambda t: t[part].update({key: "@cisza"}))
    problem, = find_problems(read_project(mini))
    assert (problem.file, problem.item) == (TEXTS, key) and "@cisza" in problem.message


def test_unknown_shared_text_in_a_hotspot_name(mini):
    edit_json(mini / ROOM, lambda r: r["hotspots"][0].update(name="@nie_ma"))
    with pytest.raises(ProjectError) as error:
        load_project(mini)
    assert (error.value.file, error.value.item) == (ROOM, "drzwi") and "@nie_ma" in error.value.message


@pytest.mark.parametrize("text", ["Raz.\nDwa.", "x" * 50])
def test_a_problem_with_a_shared_text_names_who_uses_it(mini, text):
    edit_json(mini / TEXTS, lambda t: t.setdefault("shared", {}).update(dlugi=text))
    edit_json(mini / DIALOG, lambda d: next(iter(d["nodes"].values())).update(
        options=[{"text": "@dlugi", "do": [], "next": None}]))
    assert [(p.file, p.item) for p in find_problems(read_project(mini))] == [(DIALOG, "@dlugi")]
    edit_json(mini / DIALOG, lambda d: next(iter(d["nodes"].values())).update(options=[]))
    edit_json(mini / ROOM, lambda r: r["hotspots"][0].update(name="@dlugi"))
    assert [(p.file, p.item) for p in find_problems(read_project(mini))] == [(ROOM, "drzwi")]


def test_the_most_answers_and_items(mini):
    node = {"text": "Nic.", "options": [{"text": "Tak."}] * 12}
    edit_json(mini / DIALOG, lambda d: d.update(start="a", nodes={"a": node}))
    edit_json(mini / ITEMS, lambda d: d.update({f"r{n}": {"name": f"R{n}", "start": None} for n in range(63)}))
    assert find_problems(load_project(mini)) == []
    node["options"].append({"text": "Nie."})
    edit_json(mini / DIALOG, lambda d: d.update(nodes={"a": node}))
    edit_json(mini / ITEMS, lambda d: d.update(r63={"name": "R63", "start": None}))
    messages = [problem.message for problem in find_problems(read_project(mini))]
    assert messages == ["65 przedmiotów; limit to 64", "13 odpowiedzi; limit to 12"]


@pytest.mark.parametrize("panel", [{"text": 13}, {"text": 16}, {"back": 256}])
def test_wrong_colours_of_the_panel(mini, panel):
    edit_json(mini / CONFIG, lambda c: c.update(panel=panel))
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.file == CONFIG


@pytest.mark.parametrize("count, fits", [(255, True), (256, False)])
def test_limits_of_charsets_and_animations(mini, count, fits):
    project = load_project(mini)
    charset = next(iter(project.charsets.values()))
    project.charsets |= {f"z{number}": charset for number in range(count - len(project.charsets))}
    assert [problem.item for problem in find_problems(project)] == ([] if fits else ["charsets"])

    project = load_project(mini)
    hero = project.sprites[project.config.hero.sprite]
    new = [f"a{number}" for number in range(count - len(used_animations(project)))]
    hero |= dict.fromkeys(new, next(iter(hero.values())))
    for room in project.rooms.values():
        room.on_enter.extend(Action(anim=Anim(actor=0, anim=name)) for name in new)
    if fits:
        assert len(used_animations(project)) == count and find_problems(project) == []
    else:
        assert [problem.item for problem in find_problems(project)] == ["sprites"]
