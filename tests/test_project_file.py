"""project.yaml: everything about the game in one file, with the paths of its resources."""

import shutil

import pytest

from adventure_studio.builder import build
from adventure_studio.cli import main
from adventure_studio.editor.document import Document
from adventure_studio.editor.games import is_game
from adventure_studio.errors import ProjectError
from adventure_studio.model import FOLDERS, OLD_FILES, PROJECT, SINGLE, load_project
from adventure_studio.preview.watcher import Watcher
from conftest import FIXTURES, ROOM, edit_json, list_files, make_old, read_yaml
from test_editor import app, make_window, window  # noqa: F401 (fixtures)

EXAMPLES = FIXTURES.parents[1] / "examples"


def resources(change):
    return lambda data: change(data["resources"])


def files(root):
    return sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file() and "build" not in path.parts)


@pytest.mark.parametrize("name", ["wieza", "zamek"])
def test_every_file_of_an_example_is_listed(name):
    data = read_yaml(EXAMPLES / name / PROJECT)["resources"]
    listed = [data.pop(kind) for kind in SINGLE if kind in data] + [path for paths in data.values() for path in paths.values()]
    assert sorted([PROJECT, *listed]) == files(EXAMPLES / name)


# --- games made before ----------------------------------------------------------------


def test_an_old_game_becomes_a_new_one_when_saved(mini, tmp_path):
    old = shutil.copytree(mini, tmp_path / "stara")
    make_old(old)
    before = files(old)
    assert is_game(old) and build(old).xex.read_bytes() == build(mini).xex.read_bytes()
    document = Document(old)
    assert files(old) == before and document.changed_files() == set() and document.problems() == []
    document.save()
    assert files(old) == files(mini) and read_yaml(old / PROJECT) == read_yaml(FIXTURES / "mini" / PROJECT)
    assert not document.check_disk().conflicts and document.changed_files() == set()
    assert build(old).xex.read_bytes() == build(mini).xex.read_bytes()


def test_old_files_stay_when_the_new_one_cannot_be_written(mini, monkeypatch):
    make_old(mini)
    before = files(mini)
    document = Document(mini)
    document.change("tytuł", {PROJECT: document.project.config.model_copy(update={"title": "Inny"})})
    monkeypatch.setattr("adventure_studio.editor.document.save_file", lambda *_: (_ for _ in ()).throw(OSError(28, "Brak miejsca")))
    with pytest.raises(ProjectError, match="Brak miejsca"):
        document.save()
    assert files(mini) == before and document.changed_files() == {PROJECT}


def test_mistakes_in_an_old_game_name_its_file(mini):
    make_old(mini)
    (mini / "items.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.file == "items.json"
    assert set(OLD_FILES.values()) < set(files(mini))


def test_an_old_game_changed_by_another_program(mini):
    make_old(mini)
    document, watcher = Document(mini), Watcher(mini)
    edit_json(mini / "project.json", lambda c: c.update(title="Z zewnątrz"))
    assert not watcher.changed() and watcher.changed()
    document.check_disk()
    assert document.project.config.title == "Z zewnątrz"


# --- paths --------------------------------------------------------------------------------


@pytest.fixture
def moved(mini):
    """A room and a charset are elsewhere in the game's folder."""
    (mini / "grafika/znaki").mkdir(parents=True)
    (mini / "charsets/a.fnt").rename(mini / "grafika/znaki/Mój zestaw.fnt")
    (mini / ROOM).rename(mini / "parter.json")
    edit_json(mini / PROJECT, resources(lambda r: (
        r["charsets"].update(a="grafika/znaki/Mój zestaw.fnt"), r["rooms"].update(pokoj="parter.json"))))
    return mini


def test_resources_can_be_anywhere_in_the_folder(moved, tmp_path):
    assert build(moved).xex.read_bytes() == build(shutil.copytree(FIXTURES / "mini", tmp_path / "zwykla")).xex.read_bytes()
    document = Document(moved)
    document.change("kolory", {ROOM: document.project.rooms["pokoj"].model_copy(update={"colors": [2, 4, 6, 8, 10]})})
    document.save()
    assert not (moved / ROOM).exists() and load_project(moved).rooms["pokoj"].colors[0] == 2
    listed = read_yaml(moved / PROJECT)["resources"]
    assert listed["rooms"]["pokoj"] == "parter.json" and listed["charsets"]["a"] == "grafika/znaki/Mój zestaw.fnt"
    document.rename("rooms", "pokoj", "parter")
    document.save()
    assert not (moved / "parter.json").exists() and (moved / "rooms/parter.json").exists()
    document.undo()
    document.save()
    assert (moved / "parter.json").exists() and not (moved / "rooms/parter.json").exists()
    assert load_project(moved)


def test_mistakes_are_reported_with_the_real_path(moved):
    (moved / "parter.json").write_text("{", encoding="utf-8")
    with pytest.raises(ProjectError) as caught:
        load_project(moved)
    assert caught.value.file == "parter.json"


@pytest.mark.parametrize("path", ["../a.fnt", "/tmp/a.fnt", "C:/a.fnt", "charsets\\a.fnt", "charsets/../../a.fnt", "", None, 5,
                                  "project.yaml", "./font.fnt", "Rooms/Pokoj.json"])
def test_wrong_paths(mini, path):
    edit_json(mini / PROJECT, resources(lambda r: r["charsets"].update(a=path)))
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.file == PROJECT


@pytest.mark.parametrize("change", [
    lambda r: r.update(muzyka={}), lambda r: r.update(rooms=["rooms/pokoj.json"]), lambda r: r["rooms"].update({5: "a.json"}),
    lambda r: r["rooms"].update({"a/b": "a.json"})])
def test_wrong_list_of_resources(mini, change):
    edit_json(mini / PROJECT, resources(change))
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.file == PROJECT


@pytest.mark.parametrize("text", ["", "- a", "a: [", "title: a\ntitle: b", "a: &a [*a]", "\x00", "a: 2024-99-99"])
def test_files_that_are_not_a_game(mini, text):
    (mini / PROJECT).write_text(text, encoding="utf-8")
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.file == PROJECT


def test_a_name_given_twice(mini):
    text = (mini / PROJECT).read_text(encoding="utf-8")
    (mini / PROJECT).write_text(text.replace("items:\n", "items:\n  klucz: {name: Klucz, start: null}\n"), encoding="utf-8")
    with pytest.raises(ProjectError, match="„klucz” jest dwa razy"):
        load_project(mini)


def test_empty_sections_can_be_left_out(mini):
    edit_json(mini / PROJECT, lambda d: d.update(items=None, resources={**d["resources"], "sounds": None}))
    assert Document(mini).project.items == {}
    edit_json(mini / PROJECT, lambda d: d.pop("items"))
    assert Document(mini).project.items == {}


def test_a_path_with_a_dot(moved):
    edit_json(moved / PROJECT, resources(lambda r: r["rooms"].update(pokoj="./parter.json")))
    assert Document(moved).project.rooms.keys() == {"pokoj", "sien"}


# --- the editor ------------------------------------------------------------------------------


ODD = ["tak: nie", "- a", "# nic", "'", '"', "no", "12", "1:20", "null", "=", " a ", "a\nb\n", "„Ą” — ż…", "@x", "&a", "%", "😀", "a\u00a0b", "~", ""]


def test_any_text_survives_saving(mini):
    document = Document(mini)
    for number, text in enumerate(ODD):
        document.create("texts", f"t{number}", text)
    for name in ("no", "on", "null", "007", "1e3"):
        document.create("flags", name, None)
        document.create("rooms", name, document.project.rooms["pokoj"])
    document.save()
    project = Document(mini).project
    assert [project.texts.shared[f"t{number}"] for number in range(len(ODD))] == ODD
    assert project.config.flags == document.project.config.flags and project.rooms == document.project.rooms
    assert "&id" not in (mini / PROJECT).read_text(encoding="utf-8")


def test_only_the_changed_files_are_written(mini):
    document = Document(mini)
    before = {file: (mini / file).stat().st_mtime_ns for file in files(mini)}
    document.save()
    assert {file: (mini / file).stat().st_mtime_ns for file in files(mini)} == before
    document.create("rooms", "strych", document.project.rooms["sien"])
    document.save()
    assert read_yaml(mini / PROJECT)["resources"]["rooms"]["strych"] == "rooms/strych.json"
    document.delete("rooms", "strych")
    document.save()
    assert "strych" not in read_yaml(mini / PROJECT)["resources"]["rooms"] and not (mini / "rooms/strych.json").exists()
    assert {file: (mini / file).stat().st_mtime_ns for file in files(mini) if file != PROJECT} == {
        file: time for file, time in before.items() if file != PROJECT}


def test_a_file_that_is_not_listed_is_not_overwritten(window, mini):  # noqa: F811
    (mini / "charsets/reczny.fnt").write_bytes(bytes(1024))
    assert window.document.check_disk().conflicts == {} and "reczny" not in window.document.project.charsets
    with pytest.raises(ProjectError, match="jest już plik reczny.fnt"):
        window.document.create("charsets", "reczny", bytes(range(256)) * 4)
    window.ask_files = lambda *_: [mini / "charsets/reczny.fnt"]
    window.add_files("charsets")
    window.save()
    assert read_yaml(mini / PROJECT)["resources"]["charsets"]["reczny"] == "charsets/reczny.fnt"
    assert load_project(mini).charsets["reczny"] == bytes(1024)


def test_sections_changed_here_and_by_another_program(mini):
    document = Document(mini)
    document.create("flags", "nowa", None)
    edit_json(mini / "project.yaml/texts", lambda t: t["shared"].update(echo="Echo."))
    assert not document.check_disk().conflicts and document.project.texts.shared["echo"] == "Echo."
    document.save()
    data = read_yaml(mini / PROJECT)
    assert data["texts"]["shared"]["echo"] == "Echo." and "nowa" in data["flags"]


def test_a_broken_project_file_waits_until_it_is_good(mini):
    document, watcher = Document(mini), Watcher(mini)
    good = (mini / PROJECT).read_text(encoding="utf-8")
    (mini / PROJECT).write_text("a: [", encoding="utf-8")
    assert not watcher.changed() and watcher.changed()
    document.check_disk()
    assert document.problems()[0].file == PROJECT and document.project.rooms
    (mini / PROJECT).write_text(good, encoding="utf-8")
    document.check_disk()
    assert document.problems() == [] and document.changed_files() == set()


def test_command_line_with_an_old_game(mini, capsys):
    make_old(mini)
    assert main(["build", str(mini)]) == 0
    assert not (mini / PROJECT).exists()


def test_every_kind_of_resource_is_saved(mini):
    list_files(mini)
    assert read_yaml(mini / PROJECT)["resources"].keys() == {"font", *FOLDERS}
    assert load_project(mini)
