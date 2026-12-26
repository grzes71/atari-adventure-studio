import json
import os
import re

import pytest

from adventure_studio.builder import build
from adventure_studio.editor.document import Document
from adventure_studio.errors import ProjectError
from adventure_studio.model import Item, load_project, project_files
from conftest import ROOM, edit_json, list_files

SIEN = "rooms/sien.json"


@pytest.fixture
def document(mini):
    return Document(mini)


def recolor(document, color, room="pokoj", **options):
    colors = [color, *document.project.rooms[room].colors[1:]]
    changed = document.project.rooms[room].model_copy(update={"colors": colors})
    document.change(f"kolor {color}", {f"rooms/{room}.json": changed}, **options)


def color(document, room="pokoj"):
    return document.project.rooms[room].colors[0]


def on_disk(mini, file=ROOM):
    return json.loads((mini / file).read_text(encoding="utf-8"))


def test_undo_and_redo(document):
    recolor(document, 2)
    recolor(document, 4, "sien")
    assert document.changed_files() == {ROOM, SIEN}
    assert document.label_undo == "kolor 4"
    document.undo()
    document.undo()
    document.undo()  # nothing left
    assert (color(document), color(document, "sien")) == (0, 0)
    assert document.changed_files() == set() and document.label_undo is None
    document.redo()
    document.redo()
    assert (color(document), color(document, "sien")) == (2, 4)


def test_a_new_change_forgets_the_undone_ones(document):
    recolor(document, 2)
    document.undo()
    recolor(document, 4)
    assert document.label_redo is None


def test_undo_after_save_marks_the_file_changed(document, mini):
    recolor(document, 2)
    document.save()
    assert document.changed_files() == set() and on_disk(mini)["colors"][0] == 2
    document.undo()
    assert document.changed_files() == {ROOM}


def test_changes_with_the_same_merge_key_are_one_undo_step(document):
    recolor(document, 2)
    for value in (4, 6, 8):
        recolor(document, value, merge="kolor")
    document.undo()
    assert color(document) == 2
    document.redo()
    recolor(document, 10, merge="kolor")  # another drag
    document.undo()
    assert color(document) == 8


def test_a_change_to_the_same_content_is_not_a_step(document):
    recolor(document, 0)
    assert document.label_undo is None


def test_only_changed_files_are_saved(document, mini):
    before = {path: path.stat().st_mtime_ns for path in project_files(mini)}
    recolor(document, 2)
    document.save()
    assert [p for p in project_files(mini) if p.stat().st_mtime_ns != before[p]] == [mini / ROOM]


def test_deleting_and_undoing(document, mini):
    document.create("charsets", "nowy", bytes(1024))
    document.save()
    document.delete("charsets", "nowy")
    document.save()
    assert not (mini / "charsets/nowy.fnt").exists()
    document.undo()
    document.save()
    assert (mini / "charsets/nowy.fnt").read_bytes() == bytes(1024)


def test_renaming_a_room_updates_every_reference(document, mini):
    edit_json(mini / SIEN, lambda r: r["hotspots"][0]["rules"][0].update(
        do=[{"if": [], "then": [{"goto_room": {"room": "pokoj", "at": [30, 15]}}]}]))
    before = build(mini).xex.with_name("main.bin").read_bytes()
    document = Document(mini)
    document.rename("rooms", "pokoj", "parter")
    document.save()
    project = load_project(mini)
    assert list(project.rooms) == ["parter", "sien"]
    assert project.config.start.room == project.items["klucz"].start == project.dialogs["rozmowa"].room == "parter"
    assert build(mini).xex.with_name("main.bin").read_bytes() == before
    document.undo()
    assert list(document.project.rooms) == ["pokoj", "sien"] and document.problems() == []


@pytest.mark.parametrize("kind, name", [("prefabs", "drzwi_otwarte"), ("charsets", "a"), ("sprites", "bohater")])
def test_renaming_other_files(document, mini, kind, name):
    document.rename(kind, name, "inny")
    assert document.problems() == []
    document.save()
    load_project(mini)


def test_texts_are_not_names(mini):
    edit_json(mini / "project.yaml/texts", lambda t: t.update(shared={"room": "pokoj"}))
    document = Document(mini)
    document.rename("rooms", "pokoj", "parter")
    assert document.project.texts.shared == {"room": "pokoj"}


def test_a_used_prefab_cannot_be_deleted(document):
    with pytest.raises(ProjectError) as caught:
        document.delete("prefabs", "drzwi_otwarte")
    assert "rooms/pokoj.json: drzwi" in caught.value.message
    assert document.uses("rooms", "sien") == ["rooms/pokoj.json: wyjscie"]


@pytest.mark.parametrize("name", ["", "Karczma", "a/b", "ą", "con", "a" * 41, "sien", "a.b"])
def test_bad_names_are_rejected(document, name):
    with pytest.raises(ProjectError):
        document.rename("rooms", "pokoj", name)
    assert document.changed_files() == set()


def test_disk_change_without_edits_is_loaded(document, mini):
    recolor(document, 2, "sien")
    edit_json(mini / ROOM, lambda r: r["colors"].__setitem__(0, 6))
    (mini / "charsets/b.fnt").write_bytes(bytes(1024))
    list_files(mini)
    change = document.check_disk()
    assert not change.conflicts
    assert color(document) == 6 and "b" in document.project.charsets
    assert document.changed_files() == {SIEN}
    document.undo()
    assert color(document) == 6 and document.changed_files() == set()  # only the user's own change is undone


def test_disk_change_with_edits_is_a_conflict(document, mini):
    recolor(document, 2)
    edit_json(mini / ROOM, lambda r: r["colors"].__setitem__(0, 6))
    conflicts = document.check_disk().conflicts
    assert list(conflicts) == [ROOM] and color(document) == 2
    document.keep_mine(conflicts)
    assert not document.check_disk().conflicts and document.changed_files() == {ROOM}
    document.save()
    assert on_disk(mini)["colors"][0] == 2
    recolor(document, 4)
    edit_json(mini / ROOM, lambda r: r["colors"].__setitem__(0, 8))
    document.take_disk_version(document.check_disk().conflicts)
    assert color(document) == 8 and document.changed_files() == set()


def test_a_broken_file_on_disk_keeps_the_old_version(document, mini):
    good = (mini / ROOM).read_text(encoding="utf-8")
    (mini / ROOM).write_text("{", encoding="utf-8")
    document.check_disk()
    assert color(document) == 0 and document.changed_files() == {ROOM}  # the good version is only here
    assert [problem.file for problem in document.problems()] == [ROOM]
    (mini / ROOM).write_text(good.replace("42", "44"), encoding="utf-8")
    assert not document.check_disk().conflicts
    assert document.project.rooms["pokoj"].colors[3] == 44 and document.changed_files() == set()
    (mini / ROOM).write_text("{", encoding="utf-8")
    document.check_disk()
    document.save()
    assert document.problems() == [] and on_disk(mini)["colors"][3] == 44 and document.changed_files() == set()


def test_undo_does_not_bring_back_a_version_older_than_the_disk(document, mini):
    recolor(document, 2)
    document.save()
    recolor(document, 4, "sien")
    edit_json(mini / ROOM, lambda r: r["colors"].__setitem__(0, 8))
    document.check_disk()
    for _ in range(5):
        document.undo()
    assert (color(document), color(document, "sien")) == (8, 0)
    document.save()
    assert on_disk(mini)["colors"][0] == 8


def test_a_file_deleted_by_another_program_can_be_brought_back(document, mini):
    (mini / "prefabs/klucz.json").unlink()
    document.check_disk()
    assert "klucz" not in document.project.prefabs
    document.undo()
    document.save()
    assert (mini / "prefabs/klucz.json").exists()


def test_a_room_with_a_door_to_itself_can_be_deleted(document):
    loop = document.project.rooms["sien"]
    text = loop.model_dump_json(by_alias=True, exclude_unset=True).replace('"room":"pokoj"', '"room":"kopia"')
    document.create("rooms", "kopia", type(loop).model_validate_json(text))
    document.delete("rooms", "kopia")
    assert "kopia" not in document.project.rooms


def test_failed_save_keeps_files_marked_as_changed(document, mini, monkeypatch):
    recolor(document, 2)
    recolor(document, 4, "sien")
    replace = os.replace

    def broken(source, target):
        if str(target).endswith("sien.json"):
            raise OSError(28, "Brak miejsca")
        replace(source, target)

    monkeypatch.setattr(os, "replace", broken)
    with pytest.raises(ProjectError) as caught:
        document.save()
    assert caught.value.file == SIEN and "Brak miejsca" in caught.value.message
    assert document.changed_files() == {SIEN}
    assert on_disk(mini, SIEN)["colors"][0] == 0


def test_a_project_with_problems_opens(mini):
    edit_json(mini / ROOM, lambda r: r["map"][0].update(prefab="duch"))
    assert [problem.item for problem in Document(mini).problems()] == ["duch"]


# --- names inside files ----------------------------------------------------

EVERYWHERE = [
    {"if": [{"flag": "ok"}, {"var_gt": ["licznik", 1]}, {"has_item": "klucz"}],
     "then": [{"if": [{"not_flag": "ok"}, {"var_eq": ["licznik", 2]}, {"item_here": "klucz"}],
               "else": [{"clear_flag": "ok"}, {"add_var": ["licznik", 1]}, {"drop": "klucz"}]}]},
    {"set_flag": "ok"}, {"set_var": ["licznik", 4]}, {"take": "klucz"}, {"remove_item": "klucz"},
    {"say": "@cisza"}, {"say": "ok"}, {"dialog": "rozmowa"},
]


@pytest.fixture
def busy(mini):
    """Every kind of name used in a rule, a script, an object, an item and a dialog."""
    def room(r):
        r["hotspots"][0]["rules"] = [{"verb": "Użyj", "item": "klucz", "do": EVERYWHERE}]
        r["on_enter"] = [{"end_game": "@cisza"}]
        r["objects"][0]["states"][0]["if"] = [{"flag": "ok"}]

    def talk(d):
        d["nodes"]["b"] = {"text": "@cisza", "options": [
            {"text": "@cisza", "if": [{"flag": "ok"}], "do": [{"clear_flag": "ok"}], "next": "a"}]}

    edit_json(mini / ROOM, room)
    edit_json(mini / "dialogs/rozmowa.json", talk)
    edit_json(mini / "project.yaml/items", lambda items: items["klucz"].update(look="@cisza", name="ok"))
    return Document(mini)


def text_of(document) -> str:
    return "\n".join(json.dumps(content.model_dump(mode="json", by_alias=True, exclude_unset=True), ensure_ascii=False)
                     for content in document._files.values() if not isinstance(content, bytes))


def expect_renamed(document, kind, old, new, before_after):
    """The rename changes these quoted names everywhere and nothing else; one undo step brings them back."""
    before = text_of(document)
    document.rename(kind, old, new)
    goal = before
    for pattern, replacement in before_after:
        goal, count = re.subn(pattern, replacement, goal)
        assert count, pattern
    assert text_of(document) == goal
    assert document.problems() == []
    document.undo()
    assert text_of(document) == before


def test_renaming_a_flag_updates_conditions_and_actions(busy):
    expect_renamed(busy, "flags", "ok", "gotowe", [
        (r'("(?:not_|set_|clear_)?flag": )"ok"', r'\1"gotowe"'), (r'("otwarte",\s*)"ok"', r'\1"gotowe"')])


def test_renaming_a_variable(busy):
    expect_renamed(busy, "vars", "licznik", "punkty", [('"licznik"', '"punkty"')])


def test_renaming_an_item(busy):
    expect_renamed(busy, "items", "klucz", "wytrych", [
        (r'("(?:item|has_item|item_here|take|drop|remove_item)": )"klucz"', r'\1"wytrych"'),
        (r'"klucz": \{', '"wytrych": {')])


def test_renaming_a_shared_text(busy):
    expect_renamed(busy, "texts", "cisza", "nikt", [('"@cisza"', '"@nikt"'), ('"cisza":', '"nikt":')])


def test_renaming_a_dialog(busy):
    busy.rename("dialogs", "rozmowa", "pogawedka")
    assert busy.names("dialogs") == ["pogawedka"] and busy.problems() == []
    assert '"dialog": "pogawedka"' in text_of(busy)


def test_renaming_a_node(busy):
    busy.rename_node("rozmowa", "a", "poczatek")
    dialog = busy.project.dialogs["rozmowa"]
    assert list(dialog.nodes) == ["poczatek", "b"] and dialog.start == "poczatek"
    assert dialog.nodes["b"].options[0].next == "poczatek"
    with pytest.raises(ProjectError):
        busy.rename_node("rozmowa", "b", "poczatek")


def test_renaming_a_verb(busy):
    before = text_of(busy)
    busy.rename_verb("Użyj", "Zastosuj")
    project = busy.project
    assert project.config.verbs[2] == "Zastosuj" and "Zastosuj" in project.texts.defaults
    assert project.rooms["pokoj"].hotspots[0].rules[0].verb == "Zastosuj" and busy.problems() == []
    busy.undo()
    assert text_of(busy) == before
    for bad in ("Patrz", " "):
        with pytest.raises(ProjectError):
            busy.rename_verb("Użyj", bad)


@pytest.mark.parametrize("kind, name, place", [
    ("flags", "ok", "rooms/pokoj.json: drzwi"), ("vars", "licznik", "rooms/pokoj.json: drzwi"),
    ("items", "klucz", "rooms/pokoj.json: klucz"), ("texts", "cisza", "rooms/pokoj.json: on_enter"),
    ("texts", "cisza", "project.yaml/items: klucz"), ("flags", "ok", "dialogs/rozmowa.json: b"),
    ("dialogs", "rozmowa", "rooms/pokoj.json: drzwi"),
])
def test_a_used_name_cannot_be_deleted(busy, kind, name, place):
    assert place in busy.uses(kind, name)
    with pytest.raises(ProjectError, match="używają"):
        busy.delete(kind, name)


@pytest.mark.parametrize("kind, content", [
    ("flags", None), ("vars", 7), ("items", Item(name="But", start=None)), ("texts", "Cześć.")])
def test_create_and_delete_an_entry(document, kind, content):
    names = document.names(kind)
    document.create(kind, "nowe", content)
    assert set(document.names(kind)) == {*names, "nowe"} and document.content(kind, "nowe") == content
    with pytest.raises(ProjectError, match="istnieje"):
        document.create(kind, "nowe", content)
    document.delete(kind, "nowe")
    assert document.names(kind) == names
    document.undo()
    document.undo()
    assert document.names(kind) == names


def test_the_order_of_flags_is_kept(document):
    document.rename("flags", "otwarte", "zzz")
    assert document.names("flags") == ["zzz", "ok"]


@pytest.mark.parametrize("kind, limit, content", [
    ("flags", 256, None), ("vars", 64, 0), ("items", 64, Item(name="But", start=None))])
def test_limits_are_checked(document, kind, limit, content):
    for number in range(limit - len(document.names(kind))):
        document.create(kind, f"n{number}", content)
    with pytest.raises(ProjectError, match=str(limit)):
        document.create(kind, "za_duzo", content)
    assert len(document.names(kind)) == limit


def test_a_shared_text_as_the_name_of_a_hotspot(mini):
    edit_json(mini / "project.yaml/texts", lambda t: t.update(shared={"brama": "Brama"}))
    edit_json(mini / ROOM, lambda r: r["hotspots"][0].update(name="@brama"))
    document = Document(mini)
    with pytest.raises(ProjectError, match="drzwi"):
        document.delete("texts", "brama")
    document.rename("texts", "brama", "wrota")
    assert document.project.rooms["pokoj"].hotspots[0].name == "@wrota" and document.problems() == []


def test_an_old_game_can_be_edited_and_saved(mini):
    edit_json(mini / "project.yaml", lambda d: d.update(verbs=d["verbs"][2:]))
    edit_json(mini / "project.yaml/texts", lambda d: d.update(defaults={verb: "Nie." for verb in list(d["defaults"])[2:]}))
    document = Document(mini)
    assert document.problems() == []
    document.rename_verb("Idź", "Chodź")
    document.save()
    saved = load_project(mini)
    assert saved.config.verbs[:3] == ["Chodź", "Mów", "Użyj"] and set(saved.texts.defaults) == set(saved.config.verbs)


# --- animations ----------------------------------------------------------------


@pytest.fixture
def animated(mini):
    """The hero's file has a copy, "kot", with the same names; both are used everywhere."""
    (mini / "sprites/kot.sprite.json").write_bytes((mini / "sprites/bohater.sprite.json").read_bytes())
    list_files(mini)
    play = [{"anim": {"actor": 0, "anim": "walk-right"}}, {"anim": {"actor": 1, "anim": "walk-right"}}]
    edit_json(mini / ROOM, lambda r: r.update(
        npcs=[{"actor": 1, "sprite": "kot", "anim": "walk-right", "at": [20, 15]}],
        on_enter=[{"if": [{"flag": "otwarte"}], "then": play}]))
    edit_json(mini / "dialogs/rozmowa.json", lambda d: d["nodes"][d["start"]].update(
        options=[{"text": "Hej.", "do": play}]))
    return Document(mini)


def played(document) -> list[str]:
    dialog = document.project.dialogs["rozmowa"]
    scripts = document.project.rooms["pokoj"].on_enter[0].then, dialog.nodes[dialog.start].options[0].actions
    return [action.anim.anim for script in scripts for action in script]


@pytest.mark.parametrize("sprite, hero, npc, names", [
    ("bohater", "idzie", "walk-right", ["idzie", "walk-right"] * 2),
    ("kot", "walk-right", "idzie", ["walk-right", "idzie"] * 2)])
def test_renaming_an_animation(animated, sprite, hero, npc, names):
    before = animated.project
    animated.rename_animation(sprite, "walk-right", "idzie")
    project = animated.project
    assert "idzie" in project.sprites[sprite] and "walk-right" not in project.sprites[sprite]
    assert (project.config.hero.walk, project.rooms["pokoj"].npcs[0].anim, played(animated)) == (hero, npc, names)
    assert animated.problems() == []
    animated.undo()
    assert animated.project == before


def test_deleting_an_animation(animated):
    with pytest.raises(ProjectError, match="rooms/pokoj.json.*dialogs/rozmowa.json"):
        animated.delete_animation("kot", "walk-right")
    with pytest.raises(ProjectError, match="project.yaml"):
        animated.delete_animation("bohater", "walk-right")
    animated.delete_animation("kot", "fall")
    assert "fall" not in animated.project.sprites["kot"] and "fall" in animated.project.sprites["bohater"]


def test_another_sprite_file_for_the_hero(animated):
    animated.set_hero(up="fall", down="jump-right")
    assert animated.project.config.hero.walks == ["walk-right", "fall", "jump-right"]
    animated.delete_animation("kot", "fall")
    animated.set_hero(sprite="kot")
    assert animated.project.config.hero.walks == ["walk-right", "jump-right"]
    animated.set_hero(down=None)
    assert "down" not in animated.project.config.hero.model_fields_set


@pytest.mark.parametrize("name", ["anim", "npcs"])
def test_things_named_like_fields_are_no_animations(animated, name):
    animated.create("items", name, Item(name="But", start=None))
    animated.rename_node("rozmowa", animated.project.dialogs["rozmowa"].start, name)
    animated.rename_animation("bohater", "walk-right", "idzie")
    assert played(animated) == ["idzie", "walk-right"] * 2
