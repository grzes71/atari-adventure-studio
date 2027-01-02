
import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest

from adventure_studio.editor.window import plain_name
from conftest import edit_json
from test_editor import app, make_window, mouse, undo, window  # noqa: F401


def grid_mouse(window, kind, cell, button=Qt.LeftButton):
    grid = window.prefab_view.grid
    mouse(grid, kind, grid.cell_rect(*cell).center(), button=button)


def tiles(window, name="klucz"):
    return window.document.project.prefabs[name].tiles


def test_paint_tiles(window):
    window.names = ["szafa"]
    window.new_prefab_action.trigger()
    view = window.prefab_view
    assert window.views.currentWidget() is view and tiles(window, "szafa") == [[0] * 4] * 4
    QTest.mouseClick(view.table, Qt.LeftButton, pos=view.table.cell_rect(5, 1).center())
    assert view.table.tile == 21
    grid_mouse(window, QEvent.MouseButtonPress, (0, 0))
    grid_mouse(window, QEvent.MouseMove, (1, 0))
    grid_mouse(window, QEvent.MouseMove, (2, 1))
    grid_mouse(window, QEvent.MouseButtonRelease, (2, 1))
    assert tiles(window, "szafa")[:2] == [[21, 21, 0, 0], [0, 0, 21, 0]]
    view.fifth.setChecked(True)
    grid_mouse(window, QEvent.MouseButtonPress, (3, 3))
    grid_mouse(window, QEvent.MouseButtonRelease, (3, 3))
    assert tiles(window, "szafa")[3][3] == 21 + 128
    grid_mouse(window, QEvent.MouseButtonPress, (3, 0), Qt.RightButton)
    assert view.table.tile == 0 and not view.fifth.isChecked()
    undo(window)
    undo(window)  # the whole first stroke
    assert tiles(window, "szafa") == [[0] * 4] * 4


def test_resize_keeps_tiles(window):
    window.open_element("prefabs", "drzwi_otwarte")
    before = tiles(window, "drzwi_otwarte")
    view = window.prefab_view
    view.width_box.setValue(len(before[0]) + 1)
    view.height_box.setValue(2)
    assert tiles(window, "drzwi_otwarte") == [[*row, 0] for row in before[:2]]
    view.height_box.setValue(3)
    assert tiles(window, "drzwi_otwarte")[2] == [0] * (len(before[0]) + 1)


def test_change_the_charset_of_a_prefab(window):
    window.document.create("charsets", "b", bytes(1024))
    window.open_element("prefabs", "klucz")
    window.prefab_view.charset.chosen.emit("b")
    assert window.document.project.prefabs["klucz"].charset == "b"


def test_import_charset(window, tmp_path):
    good, bad = tmp_path / "Mój Zestaw.fnt", tmp_path / "zly.fnt"
    good.write_bytes(bytes(range(256)) * 4)
    bad.write_bytes(bytes(1023))
    window.ask_files = lambda *_: [good, bad]
    window.add_charset_action.trigger()
    assert window.document.project.charsets["moj_zestaw"] == good.read_bytes()
    assert window.current == ("charsets", "moj_zestaw") and "zly" not in window.document.project.charsets
    assert "1023" in window.told[0]


def test_import_sprites_unchanged(window, mini, tmp_path):
    source = tmp_path / "Kot.sprite.json"
    source.write_bytes((mini / "sprites/bohater.sprite.json").read_bytes().replace(b"\n", b"\r\n") + b"  ")
    broken = tmp_path / "zepsuty.json"
    broken.write_text("{", encoding="utf-8")
    window.ask_files = lambda *_: [source, broken]
    window.add_sprites_action.trigger()
    assert "zepsuty" in window.told[0] and list(window.document.project.sprites) == ["bohater", "kot"]
    window.save()
    assert (mini / "sprites/kot.sprite.json").read_bytes() == source.read_bytes()


@pytest.mark.parametrize("answer", [True, False])
def test_importing_again_asks(window, tmp_path, answer):
    (tmp_path / "a.fnt").write_bytes(b"\1" * 1024)
    window.ask_files = lambda *_: [tmp_path / "a.fnt"]
    window.ask_yes = lambda question: answer
    window.add_charset_action.trigger()
    assert (window.document.project.charsets["a"] == b"\1" * 1024) == answer


def test_choose_the_hero_animation(window):
    window.open_element("sprites", "bohater")
    view = window.sprite_view
    view.list.setCurrentRow([view.list.item(n).text() for n in range(view.list.count())].index("walk-left"))
    view.hero.click()
    assert window.document.project.config.hero.walk == "walk-left" and not view.hero.isEnabled()


def test_the_animation_plays_and_follows_the_file(window, mini):
    window.open_element("sprites", "bohater")
    picture = window.sprite_view.picture
    assert picture.clock.isActive()
    picture._next()
    assert picture.frame == 1 % len(picture.animation.frames)

    def slow(data):
        data["sprites"][0]["animation"]["frame_duration"] = 99

    edit_json(mini / "sprites/bohater.sprite.json", slow)
    window._load_disk_changes()
    assert picture.animation.frame_duration == 99
    window.open_element("rooms", "pokoj")
    assert not picture.clock.isActive()


@pytest.mark.parametrize("text, name", [("Zażółć gęślą.fnt", "zazolc_gesla"), ("a b--c", "a_b_c"), ("ĄĘ", "ae"), ("***", "plik")])
def test_plain_names(text, name):
    assert plain_name(text) == name


def test_colours_come_from_a_room_that_uses_the_charset(window):
    window.document.create("charsets", "b", bytes(1024))
    window.document.change("x", {"prefabs/tlo_sien.json":
                                 window.document.project.prefabs["tlo_sien"].model_copy(update={"charset": "b"})})
    window.refresh()
    window.open_element("charsets", "b")
    assert window.charset_view.colors.currentText() == "sien: tlo_sien"
    window.open_element("charsets", "a")
    assert window.charset_view.colors.currentText() == "pokoj: tlo_pokoj"


def test_an_unknown_room_does_not_matter(window):
    window.open_element("prefabs", "klucz")
    window.names = ["parter"]
    window.document.rename("rooms", "pokoj", "parter")
    window.refresh()
    assert window.prefab_view.colors.currentText() == "parter: tlo_pokoj"
