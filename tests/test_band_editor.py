"""Bands in the editor: the list beside the room, the "Pas" switch of a prefab, new rooms and bands."""

import pytest

from adventure_studio.builder import build
from adventure_studio.editor.layers import LAYERS, add_band, empty_band, move_band, usable_prefabs
from adventure_studio.errors import ProjectError
from adventure_studio.model import ObjectState, PlacedPrefab, Prefab, RoomObject, load_project, read_project
from test_editor import app, make_window, room  # noqa: F401
from test_game_view import choose

ROWS = {"niebo": 5, "las": 4, "droga": 9}


@pytest.fixture
def window(make_window, mini):  # noqa: F811
    window = make_window(mini)
    document = window.document
    document.create("charsets", "b", bytes(1024))
    for name, rows in ROWS.items():
        document.create("prefabs", name, empty_band(rows, "b" if name == "las" else "a", [0, 2, 4, rows * 2]))
    document.create("prefabs", "krzak", Prefab(charset="b", width=2, height=2, tiles=[[1, 2]] * 2))
    document.create("prefabs", "slup", Prefab(charset="a", width=1, height=6, tiles=[[1]] * 6))
    document.change("trzy pasy", {"rooms/pokoj.json": room(window).model_copy(
        update={"bands": list(ROWS), "map": [], "objects": []})})
    window.refresh()
    window.open_element("rooms", "pokoj")
    assert document.problems() == []
    return window


def change(window, **fields):
    window.document.change("x", {"rooms/pokoj.json": room(window).model_copy(update=fields)})
    window.refresh()


def shown(window):
    bands = window.room_form.bands
    return [bands.item(n).text() for n in range(bands.count())]


def test_the_list_shows_the_bands(window):
    assert shown(window) == ["niebo — wiersze: 5, a", "las — wiersze: 4, b", "droga — wiersze: 9, a"]
    assert window.room_form.size_label.text() == "Razem 18 z 18 wierszy"


def test_moving_a_band_takes_what_lies_on_it(window):
    change(window, map=[PlacedPrefab(prefab="krzak", at=(3, 6)), PlacedPrefab(prefab="klucz", at=(3, 1)),
                        PlacedPrefab(prefab="klucz", at=(9, 12))],
           objects=[RoomObject(id="k", at=(20, 5), states=[ObjectState(prefab="krzak")])])
    window.room_form.bands.setCurrentRow(1)
    window.room_form.up.click()
    assert room(window).bands == ["las", "niebo", "droga"]
    assert [one.at for one in room(window).map] == [(3, 1), (3, 5), (9, 12)] and room(window).objects[0].at == (20, 0)
    assert window.room_form.current == "las" and not window.room_form.up.isEnabled()
    assert window.document.problems() == []
    window.undo_action.trigger()
    assert room(window).bands == list(ROWS) and room(window).map[0].at == (3, 6)


def test_what_lies_on_two_bands_stays(window):
    change(window, bands=["niebo", "las", "droga"], map=[])
    document = window.document
    document.change("x", {"prefabs/las.json": document.project.prefabs["las"].model_copy(update={"charset": "a"})})
    change(window, map=[PlacedPrefab(prefab="slup", at=(3, 4))])
    document.change("x", move_band(document.project, "pokoj", 0, 1))
    assert room(window).map[0].at == (3, 4) and move_band(document.project, "pokoj", 0, -1) == {}


def test_removing_and_adding_a_band(window):
    form = window.room_form
    form.bands.setCurrentRow(2)
    form.remove.click()
    assert room(window).bands == ["niebo", "las"] and form.size_label.text() == "Razem 9 z 18 wierszy"
    window.check_problems()
    assert "pasy mają razem 9 wierszy" in window.problem_list.item(0).text()
    form.bands.setCurrentRow(1)
    choose(form.add_name, "droga")
    form.add.click()
    assert room(window).bands == list(ROWS) and window.document.problems() == []
    assert "krzak" not in [form.add_name.itemText(n) for n in range(form.add_name.count())]


def test_limits_of_the_list(window):
    form = window.room_form
    form.add.click()
    assert len(room(window).bands) == 4 and not form.add.isEnabled()
    with pytest.raises(ProjectError, match="limit to 4"):
        add_band(window.document.project, "pokoj", "las", 0)
    for _ in range(3):
        form.remove.click()
    assert len(room(window).bands) == 1 and not form.remove.isEnabled()


def test_a_missing_band_does_not_stop_the_editor(window):
    change(window, bands=["niebo", "duch", "droga"])
    assert shown(window)[1] == "duch (brak)"
    window.room_form.bands.setCurrentRow(1)
    assert not window.room_form.colors[0].isEnabled() and window.room_form.colors[4].isEnabled()
    window.canvas.grab()
    window.check_problems()
    assert "duch" in window.problem_list.item(0).text()


def test_colours_belong_to_the_band(window):
    form = window.room_form
    form.bands.setCurrentRow(1)
    form.colors[2].chosen.emit(0x46)
    assert window.document.project.prefabs["las"].colors == [0, 2, 0x46, 8] and form.bands.currentRow() == 1
    form.colors[4].chosen.emit(0x1A)
    assert room(window).shared_color == 0x1A
    assert window.document.project.rooms["sien"].shared_color == 14


def test_a_band_of_two_rooms_says_so(window):
    sien = window.document.project.rooms["sien"]
    assert window.room_form.shared_label.text() == ""
    window.document.change("x", {"rooms/sien.json": sien.model_copy(update={"bands": ["niebo", "las", "droga"]})})
    window.refresh()
    assert "sien" in window.room_form.shared_label.text()


def test_prefabs_of_any_band(window):
    project, layer = window.document.project, LAYERS["map"]
    assert {"krzak", "klucz", "slup"} <= set(usable_prefabs(project, "pokoj"))
    assert not {"niebo", "las"} & set(usable_prefabs(project, "pokoj"))
    places = {(prefab, row): layer.add(project, "pokoj", prefab, (3, row))["rooms/pokoj.json"].map[0].at[1]
              for prefab, row in (("krzak", 0), ("krzak", 6), ("krzak", 17), ("slup", 0), ("slup", 17))}
    assert list(places.values()) == [5, 6, 7, 9, 12]


def test_a_prefab_becomes_a_band_and_back(window):
    window.open_element("prefabs", "krzak")
    view = window.prefab_view
    view.band.click()
    krzak = window.document.project.prefabs["krzak"]
    assert (krzak.width, krzak.height, len(krzak.colors)) == (40, 2, 4) and krzak.tiles[0][:3] == [1, 2, 0]
    assert not view.width_box.isEnabled() and view.height_box.minimum() == 2
    view.own_colors[3].chosen.emit(0x24)
    assert window.document.project.prefabs["krzak"].colors[3] == 0x24
    view.band.click()
    assert window.document.project.prefabs["krzak"].colors is None and view.width_box.isEnabled()


def test_the_switch_of_a_used_prefab(window):
    change(window, map=[PlacedPrefab(prefab="krzak", at=(3, 6))])
    window.open_element("prefabs", "krzak")
    window.prefab_view.band.click()
    assert "na mapie lub w obiekcie w: pokoj" in window.told[-1] and not window.prefab_view.band.isChecked()
    window.open_element("prefabs", "las")
    window.prefab_view.band.click()
    assert "jako pas w: pokoj" in window.told[-1] and window.prefab_view.band.isChecked()


def test_a_shorter_band_is_a_listed_problem(window):
    window.open_element("prefabs", "droga")
    window.prefab_view.height_box.setValue(7)
    window.check_problems()
    assert "pasy mają razem 16 wierszy, a potrzeba 18" in window.problem_list.item(0).text()


def test_a_new_band(window):
    window.room_form.bands.setCurrentRow(1)
    window.names = ["woda"]
    window.new_band_action.trigger()
    woda = window.document.project.prefabs["woda"]
    assert (woda.charset, woda.colors, woda.width, woda.height) == ("b", [0, 2, 4, 8], 40, 9)
    assert window.current == ("prefabs", "woda")


def test_a_new_room_has_its_own_bands(window, mini):
    window.names = ["ogrod"]
    window.new_room_action.trigger()
    project = window.document.project
    assert project.rooms["ogrod"].bands == ["ogrod_pas1", "ogrod_pas2", "ogrod_pas3"]
    assert [project.prefabs[name].height for name in project.rooms["ogrod"].bands] == [5, 4, 9]
    assert project.prefabs["ogrod_pas2"].colors == project.prefabs["las"].colors
    window.room_form.colors[0].chosen.emit(6)
    assert window.document.project.prefabs["niebo"].colors[0] == 0
    window.undo_action.trigger()
    window.undo_action.trigger()
    assert "ogrod" not in window.document.project.rooms and "ogrod_pas1" not in window.document.project.prefabs
    window.redo_action.trigger()
    assert window.save() and len(load_project(mini).rooms["ogrod"].bands) == 3
    build(mini)


def test_renaming_and_deleting_a_band(window):
    window.names = ["bor"]
    window.document.rename("prefabs", "las", "bor")
    window.refresh()
    assert room(window).bands == ["niebo", "bor", "droga"]
    window.ask_yes = lambda question: True
    window.open_element("prefabs", "bor")
    window.delete_action.trigger()
    assert "pokoj" in window.told[-1] and "bor" in window.document.project.prefabs


def test_a_band_does_not_push_things_off_the_screen(window, mini):
    change(window, bands=["droga", "niebo", "las", "droga"], map=[PlacedPrefab(prefab="klucz", at=(3, 8))])
    window.document.create("prefabs", "wysoki", empty_band(18, "a", [0, 2, 4, 6]))
    change(window, bands=["droga", "wysoki"])
    window.room_form.bands.setCurrentRow(1)
    window.room_form.up.click()
    assert "skróć" in window.told[-1] and room(window).bands == ["droga", "wysoki"] and room(window).map[0].at == (3, 8)
    assert window.room_form.current == "wysoki"
    window.canvas.grab()
    assert window.save() and read_project(mini).rooms["pokoj"] == room(window)


def test_bands_of_a_new_room_do_not_replace_other_files(window, mini):
    (mini / "prefabs/ogrod_pas2.json").write_text("czyjeś", encoding="utf-8")
    window.names = ["ogrod"]
    window.new_room_action.trigger()
    assert "ogrod_pas2.json" in window.told[-1] and "ogrod" not in window.document.project.rooms
