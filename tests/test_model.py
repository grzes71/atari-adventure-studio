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
