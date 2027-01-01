import json

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from adventure_studio import sprite_edit as edit
from adventure_studio.editor.sprite_view import ImportAnimationsDialog
from adventure_studio.model import load_project
from adventure_studio.sprites import parse_sprites
from conftest import FIXTURES, ROOM, edit_json, list_files, read_yaml
from test_editor import app, make_window, window  # noqa: F401 (fixtures)

FILE = "sprites/postac.sprite.json"


@pytest.fixture
def view(window):
    window.names = ["postac"]
    window.new_sprite_action.trigger()
    assert window.current == ("sprites", "postac")
    return window.sprite_view


def pixels(window, name="stoi", frame=0):
    data = json.loads(window.document.content("sprites", "postac"))
    return next(raw for raw in data["sprites"] if raw["description"] == name)["frames"][frame]["pixels"]


def mouse(view, kind, x, y, button=Qt.LeftButton):
    where = QPointF(view.grid.pixel_rect(x, y).center())
    held = Qt.NoButton if kind == QEvent.MouseButtonRelease else button
    QApplication.sendEvent(view.grid, QMouseEvent(kind, where, view.grid.mapToGlobal(where), button, held, Qt.NoModifier))


def stroke(view, *places, button=Qt.LeftButton):
    mouse(view, QEvent.MouseButtonPress, *places[0], button)
    for place in places[1:]:
        mouse(view, QEvent.MouseMove, *place, button)
    mouse(view, QEvent.MouseButtonRelease, *places[-1], button)


def test_drawing(window, view):
    stroke(view, (0, 0), (4, 4))  # a quick mouse skips pixels
    assert [row[:5] for row in pixels(window)[:5]] == ["10000", "01000", "00100", "00010", "00001"]
    view.pens.button(3).click()
    stroke(view, (0, 0), (1, 0), (2, 0))
    assert pixels(window)[0] == "33300000"
    stroke(view, (1, 0), button=Qt.RightButton)
    assert pixels(window)[0] == "30300000"
    window.undo_action.trigger()
    window.undo_action.trigger()
    assert pixels(window)[0] == "10000000"
    window.undo_action.trigger()
    assert window.document.content("sprites", "postac") == edit.new_file()


def test_a_stroke_out_of_the_picture(window, view):
    stroke(view, (6, 0), (12, 0), (12, 2), (6, 2))
    assert pixels(window)[:3] == ["00000011", "00000000", "00000011"]


def test_frames(window, view):
    stroke(view, (0, 0))
    view.copy_frame.click()
    assert (view.frames.count(), view.frame) == (2, 1) and not view.later.isEnabled()
    stroke(view, (1, 0))
    assert [pixels(window, frame=n)[0][:2] for n in (0, 1)] == ["10", "11"] and view.frame == 1
    view.earlier.click()
    assert [pixels(window, frame=n)[0][:2] for n in (0, 1)] == ["11", "10"] and view.frame == 0
    view.add_frame.click()
    assert view.frame == 1 and pixels(window, frame=1)[0] == "00000000" and view.frames.count() == 3
    view.delete_frame.click()
    view.delete_frame.click()
    assert view.frames.count() == 1 and not view.delete_frame.isEnabled()
    window.undo_action.trigger()
    assert view.frames.count() == 2


def test_fields(window, view):
    stroke(view, (0, 23))
    view.height_box.setValue(16)
    view.duration.setValue(30)
    view.loop.click()
    view.color.chosen.emit(0x46)
    view.moves["flip"].click()
    animation = window.document.project.sprites["postac"]["stoi"]
    assert (animation.height, animation.frame_duration, animation.loop, animation.color) == (16, 30, False, 0x46)
    assert pixels(window)[-1] == "00000001"
    assert (view.picture.animation, view.grid.height()) == (animation, 16 * 16 + 1)


def test_animations(window, view):
    window.names = ["idzie", "stoi", "biegnie"]
    view.copy.click()
    assert view.current == "idzie"
    view.add.click()  # the name is taken
    assert len(window.told) == 1 and view.current == "idzie"
    view.rename.click()
    assert view.current == "biegnie"
    view.delete.click()
    assert view.current == "stoi"
    view.delete.click()
    assert "jedyna" in window.told[-1]


def test_the_hero(window, view, mini):
    window.names = ["gora"]
    assert not view.hero_up.isEnabled()  # another file is the hero's
    view.hero.click()
    view.add.click()
    view.hero_up.click()
    hero = window.document.project.config.hero
    assert (hero.sprite, hero.walk, hero.up, hero.down) == ("postac", "stoi", "gora", None)
    view.delete.click()
    assert "project.yaml" in window.told[-1]
    window.save()
    assert read_yaml(mini / "project.yaml")["hero"] == {
        "sprite": "postac", "walk": "stoi", "up": "gora"}
    window.open_element("sprites", "bohater")
    view.hero.click()
    hero = window.document.project.config.hero
    assert (hero.sprite, hero.up) == ("bohater", None)


def test_another_program_changes_the_file(window, view, mini):
    window.save()
    view.add_frame.click()
    window.save()
    view.frames.setCurrentRow(1)
    (mini / FILE).write_bytes(edit.set_pixels(edit.new_file(), "stoi", 0, {(2, 0): 1}))
    window._load_disk_changes()
    assert (view.frames.count(), view.frame) == (1, 0)
    stroke(view, (0, 0))
    assert pixels(window)[0] == "10100000"


def test_a_new_sprite_stands_in_a_room(window, view, mini):
    stroke(view, (0, 0))
    window.save()
    edit_json(mini / ROOM, lambda r: r.update(npcs=[{"actor": 1, "sprite": "postac", "anim": "stoi", "at": [20, 15]}]))
    assert load_project(mini).sprites["postac"]["stoi"].height == 24
    window._load_disk_changes()
    assert window.document.problems() == []


def test_a_file_without_animations(window, mini):
    (mini / "sprites/pusty.sprite.json").write_text('{"version": 1, "sprites": []}', encoding="utf-8")
    list_files(mini)
    window._load_disk_changes()
    window.open_element("sprites", "pusty")
    view = window.sprite_view
    window.document.set_hero(sprite="pusty")
    window.refresh()
    assert view.hero_up.text().startswith("Ustaw")
    assert view.current is None and not view.hero.isEnabled() and not view.copy_frame.isEnabled()
    window.names = ["stoi"]
    view.add.click()
    assert view.current == "stoi"


def test_a_refused_frame_leaves_the_selection(window, view):
    data = json.loads(edit.new_file())
    data["sprites"][0]["frames"] *= 127
    window.document.change("klatki", {FILE: json.dumps(data).encode()})
    window.refresh()
    view.frames.setCurrentRow(5)
    view.add_frame.click()
    assert "127" in window.told[0] and view.frame == 5


def test_only_the_changed_thumbnail_is_drawn_again(window, view):
    stroke(view, (0, 0))
    view.copy_frame.click()
    icons = [view.frames.item(n).icon().cacheKey() for n in (0, 1)]
    stroke(view, (1, 0))
    now = [view.frames.item(n).icon().cacheKey() for n in (0, 1)]
    assert now[0] == icons[0] and now[1] != icons[1]


def test_import_animations_dialog(app):
    sample = parse_sprites((FIXTURES / "project.sprite.json").read_bytes(), "project.sprite.json")
    dialog = ImportAnimationsDialog(sample, {"walk-right"}, "project.sprite.json")
    assert dialog.selected_names() == list(sample)
    assert dialog.ok_button.isEnabled()
    assert not dialog.replace.isHidden() and not dialog.replace_existing()
    assert "[istnieje]" in dialog.list.item(list(sample).index("walk-right")).text()

    dialog.select_none.click()
    assert dialog.selected_names() == [] and not dialog.ok_button.isEnabled()
    dialog.list.item(0).setCheckState(Qt.Checked)
    assert dialog.selected_names() == [next(iter(sample))] and dialog.ok_button.isEnabled()
    dialog.select_all.click()
    assert dialog.selected_names() == list(sample)
    dialog.close()

    dialog_no_conflict = ImportAnimationsDialog(sample, {"inna"}, "project.sprite.json")
    assert dialog_no_conflict.replace.isHidden()
    dialog_no_conflict.close()


def test_import_animations_into_sprite_and_undo(window, view, monkeypatch):
    source = FIXTURES / "project.sprite.json"
    window.ask_file = lambda title, pattern: source
    monkeypatch.setattr(view, "choose_import", lambda animations, path: (["walk-right", "jump-right"], False))
    view.import_button.click()
    assert list(window.document.project.sprites["postac"]) == ["stoi", "walk-right", "jump-right"]
    assert view.current == "walk-right" and view.frames.count() == 5

    # Re-importing the same name with replace=True overwrites it cleanly
    stroke(view, (0, 0))
    assert pixels(window, "walk-right")[0][0] == "1"
    monkeypatch.setattr(view, "choose_import", lambda animations, path: (["walk-right"], True))
    view.import_button.click()
    assert list(window.document.project.sprites["postac"]) == ["stoi", "walk-right", "jump-right"]
    assert pixels(window, "walk-right")[0][0] == "0"

    # Undo reverts replace, stroke, and initial import
    window.undo_action.trigger()
    assert pixels(window, "walk-right")[0][0] == "1"
    window.undo_action.trigger()
    window.undo_action.trigger()
    assert list(window.document.project.sprites["postac"]) == ["stoi"]


def test_import_animations_errors(window, view, tmp_path):
    broken = tmp_path / "zepsuty.sprite.json"
    broken.write_text("{", encoding="utf-8")
    window.ask_file = lambda title, pattern: broken
    view.import_button.click()
    assert "zepsuty.sprite.json" in window.told[-1]

    empty = tmp_path / "pusty.sprite.json"
    empty.write_text('{"version": 1, "sprites": []}', encoding="utf-8")
    window.ask_file = lambda title, pattern: empty
    view.import_button.click()
    assert "nie zawiera żadnych animacji" in window.told[-1]


def test_the_sprite_is_removed_during_the_import(window, view, monkeypatch):
    window.ask_file = lambda title, pattern: FIXTURES / "project.sprite.json"

    def choose(animations, path):
        window.undo_action.trigger()  # as if another program had removed it
        return ["walk-right"], False

    monkeypatch.setattr(view, "choose_import", choose)
    view.import_button.click()
    assert "postac" in window.told[-1] and "postac" not in window.document.project.sprites
