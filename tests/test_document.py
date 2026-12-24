import json
import os

import pytest

from adventure_studio.builder import build
from adventure_studio.editor.document import Document
from adventure_studio.errors import ProjectError
from adventure_studio.model import load_project, project_files
from conftest import ROOM, edit_json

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
    before = build(mini).xex.with_name("data.bin").read_bytes()
    document = Document(mini)
    document.rename("rooms", "pokoj", "parter")
    document.save()
    project = load_project(mini)
    assert list(project.rooms) == ["parter", "sien"]
    assert project.config.start.room == project.items["klucz"].start == project.dialogs["rozmowa"].room == "parter"
    assert build(mini).xex.with_name("data.bin").read_bytes() == before
    document.undo()
    assert list(document.project.rooms) == ["pokoj", "sien"] and document.problems() == []


@pytest.mark.parametrize("kind, name", [("prefabs", "drzwi_otwarte"), ("charsets", "a"), ("sprites", "bohater")])
def test_renaming_other_files(document, mini, kind, name):
    document.rename(kind, name, "inny")
    assert document.problems() == []
    document.save()
    load_project(mini)


def test_texts_are_not_names(mini):
    edit_json(mini / "texts.json", lambda t: t.update(shared={"room": "pokoj"}))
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
    change = document.check_disk()
    assert not change.conflicts and not change.broken
    assert color(document) == 6 and "b" in document.project.charsets
    assert document.changed_files() == {SIEN}
    document.undo()
    assert color(document) == 0 and document.changed_files() == {ROOM, "charsets/b.fnt", SIEN}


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
    (mini / ROOM).write_text("{", encoding="utf-8")
    change = document.check_disk()
    assert [problem.file for problem in change.broken] == [ROOM]
    assert color(document) == 0 and document.changed_files() == set()
    recolor(document, 2)
    conflicts = document.check_disk().conflicts
    assert list(conflicts) == [ROOM]
    with pytest.raises(ProjectError):
        document.take_disk_version(conflicts)
    document.keep_mine(conflicts)
    document.save()
    assert on_disk(mini)["colors"][0] == 2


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
