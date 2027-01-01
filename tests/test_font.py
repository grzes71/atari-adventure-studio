"""The font of the panel and Polish letters, which belong to the game."""

import json

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from adventure_studio import abi
from adventure_studio.assets import encode_text
from adventure_studio.builder import build
from adventure_studio.editor.document import Document
from adventure_studio.errors import ProjectError
from adventure_studio.model import FONT, POLISH, default_font, load_project
from adventure_studio.player import Player
from adventure_studio.problems import find_problems
from conftest import ROOM, edit_json, list_files, read_yaml
from test_editor import app, make_window, undo, window  # noqa: F401 (fixtures)

OTHER = bytes(range(256)) * 4


def test_letters_in_other_places():
    assert encode_text("aą Ż", letters={"ą": 1, "Ż": 127}) == bytes([97, 1, 0, 127, 0xFF])
    assert encode_text("ąć", letters={"ą": 1}) == bytes([1, 65, 0xFF])


def test_the_game_uses_its_own_font_and_letters(mini):
    (mini / FONT).write_bytes(OTHER)
    edit_json(mini / "project.yaml", lambda c: c.update(letters={"ź": 91, "ó": 92, "ę": 93}))
    edit_json(mini / "project.yaml/items", lambda items: items["klucz"].update(name="Kłęb", start="pokoj"))
    edit_json(mini / ROOM, lambda r: r.update(on_enter=[{"take": "klucz"}, {"say": "Idź, mów."}]))
    project = load_project(mini)
    with Player(build(mini), project) as player:
        player.wait_mode("TEXT")
        player.emu.frame(3)
        assert player.emu.peek(abi.PANEL_FONT, 1024) == OTHER
        assert bytes([41, 100, 91, 12, 0, 109, 92, 119, 14]) in player.emu.peek(abi.PANEL, 240)  # what the hero says
        player.click()
        player.wait_idle()
        panel = player.emu.peek(abi.PANEL, 240)
        assert bytes([41, 100, 91]) in panel and bytes([45, 92, 119]) in panel  # the verbs
        assert bytes([43, 66 + 1, 93, 98]) in panel  # the item
        assert any("Idź" in line and "Mów" in line for line in player.read_panel())


def test_a_game_without_a_font_gets_the_default_one(mini):
    (mini / FONT).unlink()
    list_files(mini)
    assert load_project(mini).font == default_font()
    build(mini)
    assert not (mini / FONT).exists()
    document = Document(mini)
    assert document.changed_files() == set()
    document.save()
    assert (mini / FONT).read_bytes() == default_font()
    assert not document.check_disk().conflicts and document.changed_files() == set()


def test_the_font_is_deleted_by_another_program(mini):
    (mini / FONT).write_bytes(OTHER)
    document = Document(mini)
    (mini / FONT).unlink()
    document.check_disk()
    assert document.project.font == default_font()
    document.undo()
    document.save()
    assert (mini / FONT).read_bytes() == OTHER


@pytest.mark.parametrize("letters", [{"a": 5}, {"ąć": 5}, {"": 5}, {"ą": 128}, {"ą": -1}])
def test_wrong_letters(mini, letters):
    edit_json(mini / "project.yaml", lambda c: c.update(letters=letters))
    with pytest.raises(ProjectError):
        load_project(mini)


def test_a_font_of_a_wrong_size(mini):
    (mini / FONT).write_bytes(bytes(100))
    with pytest.raises(ProjectError, match="czcionka ma 100 B"):
        load_project(mini)


# --- the page --------------------------------------------------------------------


@pytest.fixture
def page(window):
    window.open_element("game", "Czcionka")
    return window.game_view.font


def click(page, code):
    page_cell = page.table.cell_rect(code % 16, code // 16).center()
    QTest.mouseClick(page.table, Qt.LeftButton, Qt.NoModifier, QPoint(page_cell))


def test_placing_letters(window, page, mini):
    assert page.table.tile == 64 and not page.default.isEnabled()
    page.letters.setCurrentRow(POLISH.index("ł"))
    assert page.table.tile == 67
    click(page, 76)
    assert window.document.project.config.letters == {"ł": 76} and (page.letter, page.table.tile) == ("ł", 76)
    click(page, 76)
    page.letters.setCurrentRow(0)
    click(page, 97)
    window.save()
    assert read_yaml(mini / "project.yaml")["letters"] == {"ł": 76, "ą": 97}
    undo(window)
    undo(window)
    assert window.document.project.config.letters == {}


def test_loading_a_font(window, page, mini, tmp_path):
    before = page.sample.image.copy()
    (tmp_path / "zly.fnt").write_bytes(bytes(10))
    window.ask_file = lambda *_: tmp_path / "zly.fnt"
    page.load_font.click()
    assert "10 B" in window.told[0] and window.document.project.font == default_font()
    (tmp_path / "Moja.fnt").write_bytes(OTHER)
    window.ask_file = lambda *_: tmp_path / "Moja.fnt"
    page.load_font.click()
    assert window.document.project.font == OTHER and page.sample.image != before
    click(page, 5)
    window.save()
    assert (mini / FONT).read_bytes() == OTHER and find_problems(window.document.project) == []
    page.default.click()
    project = window.document.project
    assert (project.font, project.config.letters) == (default_font(), {}) and page.sample.image == before
    undo(window)
    assert (window.document.project.font, window.document.project.config.letters) == (OTHER, {"ą": 5})


def test_the_folder_of_the_game_is_shown(window, mini):
    window.open_element("game", "Ustawienia")
    assert window.game_view.currentWidget().folder.text() == str(mini)


def test_a_letter_cannot_stand_where_the_space_is(window, page, mini):
    page.letters.setCurrentRow(0)
    click(page, 0)
    assert "spacja" in window.told[-1] and window.document.project.config.letters == {}
    edit_json(mini / "project.yaml", lambda c: c.update(letters={"ź": 0}))
    (problem,) = Document(mini).problems()  # the game still opens, so it can be mended
    assert problem.item == "letters" and "ź" in problem.message
