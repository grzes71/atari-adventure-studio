"""The whole game saved in another folder."""

import pytest

from adventure_studio.builder import build
from adventure_studio.editor.document import Document
from adventure_studio.editor.games import recent_games
from adventure_studio.errors import ProjectError
from adventure_studio.model import FONT, PROJECT, default_font, load_project
from conftest import ROOM, edit_json, make_old, read_yaml
from test_editor import app, make_window, settings, window  # noqa: F401 (fixtures)
from test_project_file import files, moved  # noqa: F401 (fixture)


def content(root):
    return {file: (root / file).read_bytes() for file in files(root)}


def recolor(document):
    document.change("kolory", {ROOM: document.project.rooms["pokoj"].model_copy(update={"colors": [2, 4, 6, 8, 10]})})


def test_the_copy_has_everything_and_the_old_folder_stays(moved, tmp_path):  # noqa: F811
    (moved / "notatki.txt").write_text("moje", encoding="utf-8")
    build(moved)
    before, target = content(moved), tmp_path / "kopie/Druga gra ąę"
    document = Document(moved)
    recolor(document)
    document.save_as(target)
    assert content(moved) == before
    assert files(target) == [file for file in files(moved) if file != "notatki.txt"] and not (target / "build").exists()
    assert read_yaml(target / PROJECT)["resources"] == read_yaml(moved / PROJECT)["resources"]
    assert load_project(target).rooms["pokoj"].colors == [2, 4, 6, 8, 10] and build(target)
    assert document.root == target and document.project.root == target and document.changed_files() == set()
    assert not document.check_disk().conflicts and document.changed_files() == set()


def test_work_goes_on_in_the_copy(mini, tmp_path):
    before = content(mini)
    document = Document(mini)
    recolor(document)
    document.save_as(tmp_path / "kopia")
    document.undo()
    document.create("rooms", "strych", document.project.rooms["sien"])
    document.save()
    assert content(mini) == before
    copy = load_project(tmp_path / "kopia")
    assert "strych" in copy.rooms and copy.rooms["pokoj"] == load_project(mini).rooms["pokoj"]


def test_an_old_game_keeps_its_files(mini, tmp_path):
    make_old(mini)
    (mini / FONT).unlink()
    before = content(mini)
    Document(mini).save_as(tmp_path / "kopia")
    assert content(mini) == before
    assert not list((tmp_path / "kopia").glob("*.json")) and (tmp_path / "kopia" / FONT).read_bytes() == default_font()
    assert build(tmp_path / "kopia").xex.read_bytes() == build(mini).xex.read_bytes()


def test_a_folder_with_something_in_it_is_refused(mini, tmp_path):
    (tmp_path / "zajety").mkdir()
    (tmp_path / "zajety/list.txt").write_text("x", encoding="utf-8")
    document = Document(mini)
    for folder in (tmp_path / "zajety", tmp_path / "zajety/list.txt", mini):
        with pytest.raises(ProjectError, match="nie jest pusty"):
            document.save_as(folder)
    assert files(tmp_path / "zajety") == ["list.txt"] and document.root == mini


@pytest.mark.parametrize("exists", [True, False])
def test_a_failed_copy_leaves_nothing(mini, tmp_path, monkeypatch, exists):
    from adventure_studio.editor import document as module

    target, save_file = tmp_path / "kopia", module.save_file
    if exists:
        target.mkdir()

    def full(path, data):
        if path.name == PROJECT:
            raise OSError(28, "Brak miejsca")
        save_file(path, data)

    document = Document(mini)
    recolor(document)
    monkeypatch.setattr(module, "save_file", full)
    with pytest.raises(ProjectError, match="Brak miejsca"):
        document.save_as(target)
    assert target.exists() == exists and (not exists or not files(target))
    assert document.root == mini and document.changed_files() == {ROOM}


# --- the window ---------------------------------------------------------------------


def test_menu(settings, window, mini, tmp_path):  # noqa: F811
    assert window.save_as_action in window.game_menu.actions()
    recolor(window.document)
    window.ask_folder = lambda title: None
    window.save_as_action.trigger()
    assert window.document.root == mini
    target = tmp_path / "kopia"
    target.mkdir()
    window.ask_folder = lambda title: target
    window.save_as_action.trigger()
    assert window.told == [] and window.document.root == target and not window.windowTitle().startswith("*")
    assert recent_games()[0] == target
    window.open_element("game", "Ustawienia")
    assert window.game_view.currentWidget().folder.text() == str(target)
    edit_json(mini / PROJECT, lambda c: c.update(title="Stara"))
    edit_json(target / PROJECT, lambda c: c.update(title="Nowa"))
    window.check_files()
    window.check_files()
    assert window.document.project.config.title == "Nowa"  # the files of the copy are watched


def test_a_full_folder_gets_the_game_inside(settings, window, mini, tmp_path):  # noqa: F811
    asked = []
    window.ask_folder = lambda title: mini.parent
    window.ask_yes = lambda question: asked.append(question)
    window.save_as()
    assert window.document.root == mini and str(mini.parent / "mini 2") in asked[0]
    window.ask_yes = lambda question: True
    window.save_as()
    assert window.document.root == mini.parent / "mini 2" and load_project(mini.parent / "mini 2")


def test_the_folder_of_the_open_game(window, mini):  # noqa: F811
    window.ask_folder = lambda title: mini
    window.save_as()
    assert "Zapisz" in window.told[0] and window.document.root == mini


def test_the_preview_of_the_old_folder_is_closed(settings, window, tmp_path):  # noqa: F811
    window.run_game()
    old = window.preview
    window.ask_folder = lambda title: tmp_path / "kopia"
    window.save_as()
    assert window.preview is None and not old.isVisible()
    window.run_game()
    assert window.preview.session.root == tmp_path / "kopia"
