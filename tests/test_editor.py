import json
import tomllib
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from adventure_studio import paths
from adventure_studio.builder import build
from adventure_studio.cli import main
from adventure_studio.editor import window as editor_window
from adventure_studio.editor.document import Document
from adventure_studio.editor.forms import HIDDEN
from adventure_studio.editor.games import EXAMPLES, create_game, games_folder, own_game, recent_games, remember_game
from adventure_studio.editor.geometry import HANDLES
from adventure_studio.editor.start import StartDialog
from adventure_studio.editor.widgets import CONDITIONS, ColorGrid
from adventure_studio.editor.window import EditorWindow
from adventure_studio.errors import ProjectError
from adventure_studio.model import Condition, load_project, read_project, walk_actions
from adventure_studio.picture import PALETTE
from adventure_studio.problems import find_problems
from conftest import ROOM, edit_json, list_files


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make_window(app, monkeypatch):
    """Windows whose questions are answered from lists; `told` collects messages."""
    windows = []

    def make(root):
        window = EditorWindow(Document(root))
        window.told, window.names, window.answers = [], [], []
        window.tell = window.told.append
        window.canvas.refused.disconnect()
        window.canvas.refused.connect(window.told.append)
        window.ask_name = lambda title, name="": window.names.pop(0)
        window.ask_conflict = lambda files: window.answers.pop(0)
        window.watch_clock.stop()
        window.show()
        windows.append(window)
        return window

    yield make
    for window in windows:
        if window.preview:
            window.preview.close()
        window.sound_view.close_sound()
        for clock in (window.checker, window.analysis_clock):  # they would slow down later tests
            clock.stop()
        window.analyst.stop()
        window.document.save = lambda: None
        window.deleteLater()
        window.hide()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)  # now, not during a later test that measures time


@pytest.fixture
def window(make_window, mini):
    return make_window(mini)


def room(window, name="pokoj"):
    return window.document.project.rooms[name]


def mouse(canvas, kind, point, modifiers=Qt.NoModifier, button=Qt.LeftButton):
    where = QPointF(point)
    QApplication.sendEvent(canvas, QMouseEvent(kind, where, canvas.mapToGlobal(where), button,
                                               button if kind != QEvent.MouseButtonRelease else Qt.NoButton, modifiers))


def center(canvas, cell):
    return canvas.cell_rect((*cell, *cell)).center()


def drag(canvas, start, *cells, modifiers=Qt.NoModifier):
    """Press at a cell (or an exact point), move over cells and release."""
    points = [start if isinstance(start, QPoint) else center(canvas, start), *(center(canvas, c) for c in cells)]
    mouse(canvas, QEvent.MouseButtonPress, points[0], modifiers)
    for point in points[1:]:
        mouse(canvas, QEvent.MouseMove, point, modifiers)
    mouse(canvas, QEvent.MouseButtonRelease, points[-1], modifiers)


def click(canvas, cell):
    drag(canvas, cell)


def undo(window):
    window.undo_action.trigger()


# --- the window --------------------------------------------------------------


def test_the_tree_lists_the_project(window):
    tree = window.tree
    found = {tree.topLevelItem(n).text(0): [tree.topLevelItem(n).child(m).text(0)
                                            for m in range(tree.topLevelItem(n).childCount())]
             for n in range(tree.topLevelItemCount())}
    assert found["Lokacje"] == ["pokoj", "sien"] and found["Zestawy znaków"] == ["a"]
    assert found["Sprite'y"] == ["bohater"] and "klucz" in found["Prefaby"]
    tree.setCurrentItem(tree.topLevelItem(1).child(1))
    assert window.current == ("rooms", "sien") and window.canvas.room == "sien"


def test_opening_a_room_shows_its_picture(window):
    window.set_layer("walk")  # nothing drawn over the top
    window._show_grid(False)
    image = window.canvas.grab().toImage()
    shown = {image.pixelColor(center(window.canvas, (x, 1))).rgb() & 0xFFFFFF for x in range(40)}
    assert shown <= {PALETTE[color & 254] for color in room(window).colors}


def test_problems_are_listed_and_open_their_place(window, mini):
    edit_json(mini / "rooms/sien.json", lambda r: r["hotspots"][0].update(stand=[3, 2]))
    window._load_disk_changes()
    window.check_problems()
    assert window.problem_list.count() == 1 and "powrot" in window.problem_list.item(0).text()
    window.problem_list.itemActivated.emit(window.problem_list.item(0))
    assert (window.canvas.room, window.canvas.layer, window.canvas.selection) == ("sien", "hotspots", 0)
    edit_json(mini / "rooms/sien.json", lambda r: r["hotspots"][0].update(stand=[3, 16]))
    window._load_disk_changes()
    window.check_problems()
    assert window.problem_list.item(0).text().startswith("Brak błędów.")


def test_undo_and_save_follow_the_document(window, mini):
    assert not window.undo_action.isEnabled() and not window.windowTitle().startswith("*")
    window.room_form.colors[0].chosen.emit(6)
    assert window.windowTitle().startswith("*") and window.undo_action.isEnabled()
    window.save_action.trigger()
    assert not window.windowTitle().startswith("*") and load_project(mini).rooms["pokoj"].colors[0] == 6
    undo(window)
    window.redo_action.trigger()
    assert room(window).colors[0] == 6


def test_new_duplicate_rename_delete_room(window, mini):
    window.names = ["piwnica", "kopia", "strych", "zła nazwa"]
    window.new_room_action.trigger()
    assert window.canvas.room == "piwnica" and room(window, "piwnica").walk == [(2, 14, 37, 17)]
    window.check_problems()
    assert window.problem_list.item(0).text().startswith("Brak błędów.")
    window.open_element("rooms", "pokoj")
    window.duplicate_action.trigger()
    assert room(window, "kopia") == room(window)
    window.rename_action.trigger()
    assert window.current == ("rooms", "strych") and "kopia" not in window.document.project.rooms
    window.delete_action.trigger()
    assert "strych" not in window.document.project.rooms and window.current is None
    window.new_room_action.trigger()
    assert "małe litery" in window.told[-1]
    window.open_element("rooms", "pokoj")
    window.delete_action.trigger()
    assert "nie można usunąć" in window.told[-1] and "pokoj" in window.document.project.rooms
    window.save_action.trigger()
    assert sorted(p.name for p in (mini / "rooms").iterdir()) == ["piwnica.json", "pokoj.json", "sien.json"]


def test_opening_a_broken_project_names_the_file(app, mini, capsys):
    (mini / ROOM).write_text("{", encoding="utf-8")
    assert main(["edit", str(mini)]) == 1
    assert ROOM in capsys.readouterr().err


# --- background and objects --------------------------------------------------


def test_place_move_and_delete_a_prefab(window):
    form = window.forms["map"]
    form.prefabs.setCurrentRow([form.prefabs.item(n).text() for n in range(form.prefabs.count())].index("klucz"))
    form.insert.click()
    click(window.canvas, (12, 5))
    assert room(window).map[-1].at == (12, 5) and window.canvas.selection == 2
    drag(window.canvas, (12, 5), (14, 6), (20, 7), (80, -30))
    assert room(window).map[-1].at == (39, 0)
    undo(window)
    assert room(window).map[-1].at == (12, 5)
    window.redo_action.trigger()
    QTest.keyClick(window.canvas, Qt.Key_Left)
    QTest.keyClick(window.canvas, Qt.Key_Down)
    assert room(window).map[-1].at == (38, 1)
    QTest.keyClick(window.canvas, Qt.Key_Delete)
    assert len(room(window).map) == 2 and window.canvas.selection is None


def test_escape_gives_up_adding(window):
    window.forms["map"].insert.click()
    QTest.keyClick(window.canvas, Qt.Key_Escape)
    click(window.canvas, (12, 5))
    assert len(room(window).map) == 2


def test_change_the_order_and_the_prefab(window):
    window.canvas.select(0)
    window.forms["map"].reorder(1)
    assert [placed.prefab for placed in room(window).map] == ["podloga", "sciana"]
    assert window.canvas.selection == 1
    window.forms["map"].prefab.chosen.emit("klucz")
    assert room(window).map[1].prefab == "klucz"


def test_object_with_two_states_and_a_condition(window):
    """Builds the door of the example again, from nothing."""
    window.set_layer("objects")
    original = room(window).objects[0]
    window.canvas.select(0)
    window.canvas.delete_selected()
    form = window.forms["objects"]
    names = [form.prefabs.item(n).text() for n in range(form.prefabs.count())]
    form.prefabs.setCurrentRow(names.index("drzwi_zamkniete"))
    form.insert.click()
    click(window.canvas, original.at)
    form.id.setText("")
    QTest.keyClicks(form.id, "drzwi")
    form.add_state.click()
    form.prefab.chosen.emit("drzwi_otwarte")
    form.conditions.add.click()
    row = form.conditions.rows[0]
    assert row.value == Condition(flag="otwarte")
    assert room(window).objects[-1] == original
    before = window.document.label_undo
    form.states.setCurrentRow(0)
    assert window.canvas.states["drzwi"] == 0
    form.states.setCurrentRow(1)
    assert window.canvas.states["drzwi"] == 1 and window.document.label_undo == before
    assert form.prefab.currentText() == "drzwi_zamkniete"
    form.prefab.chosen.emit(HIDDEN)
    assert room(window).objects[-1].states[1].prefab is None
    form.remove_state.click()
    assert len(room(window).objects[-1].states) == 1 and not form.remove_state.isEnabled()


def test_an_identifier_must_be_unique(window):
    window.set_layer("objects")
    window.canvas.select(1)
    form = window.forms["objects"]
    form.id.setFocus()
    form.id.selectAll()
    QTest.keyClicks(form.id, "drzwi")
    assert room(window).objects[1].id == "drzw" and form.id.styleSheet() and form.id.text() == "drzwi"
    QTest.keyClicks(form.id, "2")
    assert room(window).objects[1].id == "drzwi2" and not form.id.styleSheet()
    undo(window)  # the typing is one step
    assert room(window).objects[1].id == "klucz" and form.id.text() == "klucz"


@pytest.mark.parametrize("condition", [
    {"flag": "ok"}, {"not_flag": "ok"}, {"var_eq": ["licznik", 7]}, {"var_gt": ["licznik", 200]},
    {"has_item": "klucz"}, {"item_here": "klucz"},
])
def test_conditions_form(window, condition):
    window.set_layer("hotspots")
    window.canvas.select(0)
    form = window.forms["hotspots"].conditions
    form.add.click()
    row, (kind, value) = form.rows[0], next(iter(condition.items()))
    row.kind.setCurrentText(CONDITIONS[kind])
    row.kind.chosen.emit(CONDITIONS[kind])
    name, number = value if isinstance(value, list) else (value, None)
    row.name.setCurrentText(name)
    row.name.chosen.emit(name)
    if number is not None:
        row.number.setValue(number)
    assert room(window).hotspots[0].conditions == [Condition(**condition)]
    window.canvas.select(1)
    assert form.value == room(window).hotspots[1].conditions
    window.canvas.select(0)
    assert form.value == [Condition(**condition)]


def test_disk_conflict_asks(window, mini):
    edit_json(mini / ROOM, lambda r: r["colors"].__setitem__(0, 6))
    window._load_disk_changes()  # nothing to lose, no question
    assert room(window).colors[0] == 6
    window.room_form.colors[0].chosen.emit(2)
    edit_json(mini / ROOM, lambda r: r["colors"].__setitem__(0, 8))
    window.answers = ["mine"]
    assert window.save() and load_project(mini).rooms["pokoj"].colors[0] == 2
    window.room_form.colors[0].chosen.emit(4)
    edit_json(mini / ROOM, lambda r: r["colors"].__setitem__(0, 8))
    window.answers = ["disk"]
    assert window.save() and room(window).colors[0] == load_project(mini).rooms["pokoj"].colors[0] == 8


def test_failed_save_is_shown(window, monkeypatch):
    def broken(*_):
        raise OSError(28, "Brak miejsca")

    window.room_form.colors[0].chosen.emit(2)
    monkeypatch.setattr("os.replace", broken)
    assert not window.save()
    assert "Brak miejsca" in window.told[0] and window.windowTitle().startswith("*")


def test_new_prefab_from_the_background(window):
    window.names = ["fragment"]
    window.forms["map"].cut.click()
    drag(window.canvas, (8, 15), (5, 13))
    prefab = window.document.project.prefabs["fragment"]
    assert (prefab.width, prefab.height) == (4, 3)


# --- hotspots, walk areas, actors and colours --------------------------------


def test_draw_and_resize_a_hotspot(window):
    window.set_layer("hotspots")
    canvas = window.canvas
    drag(canvas, (20, 6), (15, 2))
    spot = room(window).hotspots[-1]
    assert spot.rect == (15, 2, 20, 6) and spot.stand == (17, 14) and canvas.selection == 3
    corner = canvas.handle_point(canvas.items()[3], HANDLES[-1])
    drag(canvas, corner, (25, 8))
    assert room(window).hotspots[-1].rect == (15, 2, 25, 8)
    QTest.keyClick(canvas, Qt.Key_Right, Qt.ShiftModifier)
    assert room(window).hotspots[-1].rect == (15, 2, 26, 8)
    drag(canvas, center(canvas, spot.stand), (19, 15))
    assert room(window).hotspots[-1].stand == (19, 15) and room(window).hotspots[-1].rect == (15, 2, 26, 8)
    drag(canvas, (18, 4), (19, 5), modifiers=Qt.ShiftModifier)
    assert room(window).hotspots[-1].rect == (18, 4, 19, 5)
    window.check_problems()
    assert window.problem_list.item(0).text().startswith("Brak błędów.")


def test_a_click_on_nothing_only_deselects(window):
    window.set_layer("hotspots")
    window.canvas.select(0)
    click(window.canvas, (20, 3))
    assert window.canvas.selection is None and len(room(window).hotspots) == 3


def test_editing_a_hotspot_keeps_its_rules(window, mini):
    before = json.loads((mini / ROOM).read_text(encoding="utf-8"))["hotspots"][0]
    window.set_layer("hotspots")
    click(window.canvas, (5, 11))
    form = window.forms["hotspots"]
    form.name.selectAll()
    QTest.keyClicks(form.name, "Brama")
    form.facing.chosen.emit("w prawo")
    window.save()
    after = json.loads((mini / ROOM).read_text(encoding="utf-8"))["hotspots"][0]
    assert after == before | {"name": "Brama", "facing": "right"}


def test_walk_areas_up_to_the_limit(window):
    window.set_layer("walk")
    canvas = window.canvas
    canvas.select(0)
    window.forms["walk"].delete_requested.emit()
    assert "co najmniej jedną" in window.told[-1]
    for column in range(7):
        drag(canvas, (column * 3, 5), (column * 3 + 1, 6))
    assert len(room(window).walk) == 8 and len(window.told) == 1
    drag(canvas, (30, 5), (31, 6))
    assert len(room(window).walk) == 8 and "limit to 8" in window.told[-1]


def test_npcs_and_the_hero(window):
    window.set_layer("actors")
    canvas, form = window.canvas, window.forms["actors"]
    form.insert.click()
    click(canvas, (20, 15))
    npc = room(window).npcs[0]
    assert (npc.actor, npc.sprite, npc.at) == (1, "bohater", (20, 15))
    form.anim.chosen.emit("walk-right")
    drag(canvas, (20, 15), (25, 16))
    assert room(window).npcs[0].at == (25, 16) and room(window).npcs[0].anim == "walk-right"
    form.insert.click()
    click(canvas, (30, 15))
    form.actor.chosen.emit("1")
    assert [npc.actor for npc in room(window).npcs] == [2, 1]
    window.check_problems()
    assert "jedynym NPC" in window.problem_list.item(0).text()
    form.insert.click()
    click(canvas, (33, 15))
    assert "limit to 2" in window.told[-1] and len(room(window).npcs) == 2
    drag(canvas, (10, 16), (12, 15))
    assert window.document.project.config.start.at == (12, 15)
    canvas.delete_selected()
    assert "bohater" in window.told[-1]
    window.open_element("rooms", "sien")
    form.start.click()
    assert window.document.project.config.start.room == "sien" and not form.start.isEnabled()


def test_room_charsets_and_the_colour_grid(window, app):
    window.document.create("charsets", "b", bytes(1024))
    window.refresh()
    window.room_form.charset_b.chosen.emit("b")
    window.check_problems()
    assert room(window).charset_b == "b" and "sciana" in window.problem_list.item(0).text()
    grid, chosen = ColorGrid(0), []
    grid.chosen.connect(chosen.append)
    QTest.mouseClick(grid, Qt.LeftButton, pos=QPoint(3 * grid.SIDE + 5, 9 * grid.SIDE + 5))
    assert chosen == [0x96]


# --- running and closing -----------------------------------------------------


def test_run_saves_and_follows_later_saves(window, mini):
    window.open_element("rooms", "sien")
    window.room_form.colors[0].chosen.emit(6)
    window.run_action.trigger()
    preview = window.preview
    preview.clock.stop()
    preview.watch_clock.stop()
    assert load_project(mini).rooms["sien"].colors[0] == 6
    assert preview.session.state.room == "sien" and not preview.error.isVisible()
    window.room_form.colors[0].chosen.emit(8)
    window.save()
    preview.check_files()
    preview.check_files()
    assert preview.session.project.rooms["sien"].colors[0] == 8
    process = preview.session.emulator._process
    window.close()
    assert not preview.isVisible() and not process.is_alive()


def test_running_a_game_with_a_mistake_shows_it(window):
    window.open_element("rooms", "pokoj")
    window.canvas.select(0)
    window.document.change("x", {ROOM: room(window).model_copy(update={"charset_a": "brak"})})
    window.run_action.trigger()
    assert "brak" in window.preview.error.text()


@pytest.mark.parametrize("answer, closed, color", [("save", True, 6), ("discard", True, 0), ("cancel", False, 0)])
def test_closing_with_changes_asks(window, mini, answer, closed, color):
    window.room_form.colors[0].chosen.emit(6)
    window.ask_save = lambda: answer
    assert window.close() == closed
    assert load_project(mini).rooms["pokoj"].colors[0] == color


def test_closing_after_a_failed_save_is_refused(window, monkeypatch):
    def broken(*_):
        raise OSError(28, "Brak miejsca")

    window.room_form.colors[0].chosen.emit(6)
    window.ask_save = lambda: "save"
    monkeypatch.setattr("os.replace", broken)
    assert not window.close()


@pytest.fixture
def settings(tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path / "dawne"))
    monkeypatch.setattr(paths, "USER", tmp_path / "ustawienia")


def test_new_game_builds(tmp_path):
    folder = tmp_path / "Moja gra ąę"
    create_game(folder)
    assert build(folder).xex.exists() and load_project(folder).config.title == "Moja gra ąę"
    assert find_problems(read_project(folder)) == []
    with pytest.raises(ProjectError, match="nie jest pusty"):
        create_game(folder)


def test_recent_games(settings, app, mini, tmp_path):
    assert recent_games() == EXAMPLES
    remember_game(mini)
    create_game(tmp_path / "nowa")
    remember_game(tmp_path / "nowa")
    remember_game(tmp_path / "skasowana")
    assert recent_games() == [tmp_path / "nowa", mini, *EXAMPLES]
    dialog = StartDialog()
    dialog.list.setCurrentRow(1)
    dialog.open_button.click()
    assert dialog.game == mini


def test_open_another_game(window, settings, tmp_path):
    create_game(tmp_path / "nowa")
    window.open_other(tmp_path / "nowa")
    other = editor_window._open[0]
    assert not window.isVisible() and other.isVisible() and other.document.project.config.title == "nowa"
    other.close()


# --- found in the review -----------------------------------------------------


def test_opening_the_same_game_again_shows_what_was_saved(window, settings, mini):
    window.room_form.colors[0].chosen.emit(6)
    window.ask_save = lambda: "save"
    window.open_other(mini)
    other = editor_window._open[0]
    assert other is not window and room(other).colors[0] == 6
    other.close()


def test_a_broken_file_is_not_forgotten(window, mini):
    (mini / ROOM).write_text("{", encoding="utf-8")
    window._load_disk_changes()
    window.check_problems()
    assert window.windowTitle().startswith("*") and ROOM in window.problem_list.item(0).text()
    window.ask_overwrite = lambda files: False
    assert not window.save() and (mini / ROOM).read_text(encoding="utf-8") == "{"
    window.ask_overwrite = lambda files: files == [ROOM]
    assert window.save() and load_project(mini)
    assert not window.windowTitle().startswith("*")


def test_a_file_that_was_locked_is_read_again(window, mini, monkeypatch):
    edit_json(mini / ROOM, lambda r: r["colors"].__setitem__(0, 6))
    real = type(mini).read_bytes

    def locked(path):
        if path.name == "pokoj.json":
            raise PermissionError(13, "Plik zajęty")
        return real(path)

    monkeypatch.setattr(type(mini), "read_bytes", locked)
    window.check_files()
    window.check_files()
    assert room(window).colors[0] == 0
    monkeypatch.undo()
    window.check_files()
    assert room(window).colors[0] == 6 and not window.windowTitle().startswith("*")


def test_a_game_without_rooms(make_window, mini):
    for file in (mini / "rooms").iterdir():
        file.unlink()
    list_files(mini)
    window = make_window(mini)
    window.set_scale(2)
    for kind, name in (("prefabs", "klucz"), ("charsets", "a"), ("sprites", "bohater")):
        window.open_element(kind, name)
    window.names = ["pierwsza"]
    window.new_room_action.trigger()
    assert window.canvas.room == "pierwsza"


def test_delete_during_a_drag_ends_the_drag(window):
    window.set_layer("hotspots")
    canvas = window.canvas
    mouse(canvas, QEvent.MouseButtonPress, center(canvas, (5, 11)))
    QTest.keyClick(canvas, Qt.Key_Delete)
    left = room(window).hotspots
    mouse(canvas, QEvent.MouseMove, center(canvas, (12, 5)))
    mouse(canvas, QEvent.MouseButtonRelease, center(canvas, (12, 5)))
    assert len(left) == 2 and room(window).hotspots == left


def test_a_heading_in_the_tree_cannot_be_deleted(window):
    window.open_element("prefabs", "klucz")
    window.tree.setCurrentItem(window.tree.topLevelItem(1))
    assert not window.delete_action.isEnabled()
    window.refresh()
    assert not window.delete_action.isEnabled() and not window.rename_action.isEnabled()


def test_a_size_typed_without_enter_is_saved(window, mini):
    window.open_element("prefabs", "klucz")
    box = window.prefab_view.width_box
    box.setFocus()
    box.selectAll()
    QTest.keyClicks(box, "7")
    window.save_action.trigger()
    assert load_project(mini).prefabs["klucz"].width == 7


# --- the installed program -----------------------------------------------------


@pytest.fixture
def installed(monkeypatch, tmp_path):
    from adventure_studio.editor import games

    monkeypatch.setattr("adventure_studio.paths.INSTALLED", True)
    monkeypatch.setattr(games, "example_copy", lambda example: tmp_path / "Dokumenty" / example.name)
    return tmp_path / "Dokumenty"


def test_an_example_is_copied_before_it_is_opened(settings, app, installed, mini):
    dialog = StartDialog()
    assert "przykład" in dialog.list.item(0).text()
    dialog.open_button.click()
    assert dialog.game == installed / "wieza" and load_project(dialog.game).config.title == "Wieża"
    assert recent_games() == [installed / "wieza", EXAMPLES[1]]
    (installed / "wieza/moje.txt").write_text("zostaw", encoding="utf-8")
    assert own_game(EXAMPLES[0]) == installed / "wieza" and (installed / "wieza/moje.txt").exists()
    assert own_game(mini) == mini


def test_an_example_that_cannot_be_copied(installed):
    (installed / "wieza").mkdir(parents=True)
    with pytest.raises(ProjectError, match="skopiować"):
        own_game(EXAMPLES[0])


@pytest.mark.parametrize("arguments, folder", [([], None), (["gra"], Path("gra"))])
def test_the_program_opens_a_game_or_the_list(monkeypatch, arguments, folder):
    from adventure_studio import app as program, cli

    opened = []
    monkeypatch.setattr(editor_window, "run", lambda root: opened.append(root) or 0)
    assert program.main(arguments) == 0 and opened == [folder]
    if not arguments:
        assert cli.main([]) == 0 and opened == [None, None]


def test_changing_the_number_of_an_npc_changes_its_animations(window, mini):
    def anims(content):
        return [action.anim.actor for action in walk_actions(content) if action.anim]

    npc = {"sprite": "bohater", "anim": "walk-right", "at": [20, 15]}
    anim = lambda actor: {"anim": {"actor": actor, "anim": "walk-right"}}
    edit_json(mini / ROOM, lambda r: r.update(
        npcs=[{"actor": 1, **npc}], on_enter=[anim(0), {"if": [{"flag": "otwarte"}], "then": [anim(1)]}]))
    edit_json(mini / "dialogs/rozmowa.json", lambda d: next(iter(d["nodes"].values())).update(
        options=[{"text": "Tak.", "do": [anim(1)], "next": None}]))
    window._load_disk_changes()
    window.set_layer("actors")
    window.canvas.select(0)
    form, project = window.forms["actors"], lambda: window.document.project
    answer = lambda: next(iter(project().dialogs["rozmowa"].nodes.values())).options[0].actions
    form.actor.chosen.emit("2")
    assert room(window).npcs[0].actor == 2
    assert anims(room(window).on_enter) == [0, 2] and anims(answer()) == [2]
    undo(window)
    assert room(window).npcs[0].actor == 1 and anims(room(window).on_enter) == [0, 1] and anims(answer()) == [1]


@pytest.mark.parametrize("layer", ["objects", "hotspots"])
def test_a_condition_with_a_new_flag(window, mini, layer):
    edit_json(mini / "project.yaml", lambda c: c.update(flags=[]))
    edit_json(mini / ROOM, lambda r: r.update(objects=r["objects"][1:], hotspots=r["hotspots"][1:]))
    edit_json(mini / "dialogs/rozmowa.json", lambda d: d.update(nodes={"a": {"text": "Nic.", "options": []}}))
    window._load_disk_changes()
    window.set_layer(layer)
    window.canvas.select(0)
    form, before = window.forms[layer], window.document.project
    form.conditions.add.click()
    row = form.conditions.rows[-1]
    window.names = ["lampa", "Zła nazwa"]
    row.kind.setCurrentText(CONDITIONS["flag"])
    row.kind.chosen.emit(CONDITIONS["flag"])
    item = getattr(room(window), layer)[0]
    conditions = item.states[0].conditions if layer == "objects" else item.conditions
    assert conditions[-1] == Condition(flag="lampa") and window.document.project.config.flags == ["lampa"]
    undo(window)
    undo(window)
    assert window.document.project == before
    form.conditions.add.click()
    form.conditions.rows[-1].kind.setCurrentText(CONDITIONS["flag"])
    form.conditions.rows[-1].kind.chosen.emit(CONDITIONS["flag"])
    assert "nazwa może mieć" in window.told[-1] and window.document.project.config.flags == []


@pytest.mark.parametrize("name", ["☃", "Bardzo długa nazwa, która nie ma szans na jeden wiersz", "@nie_ma", " "])
def test_a_wrong_name_of_a_hotspot_is_marked(window, name):
    window.set_layer("hotspots")
    window.canvas.select(0)
    field, before = window.forms["hotspots"].name, room(window).hotspots[0].name
    field.setText(name)
    field.textEdited.emit(name)
    assert field.styleSheet() and field.toolTip() and room(window).hotspots[0].name == before
    field.setText("@cisza")
    field.textEdited.emit("@cisza")
    assert not field.styleSheet() and room(window).hotspots[0].name == "@cisza"


def test_a_wrong_start_opens_its_room(window, mini):
    edit_json(mini / "project.yaml", lambda c: c["start"].update(room="sien", at=[0, 0]))
    window._load_disk_changes()
    window.check_problems()
    window.problem_list.itemActivated.emit(window.problem_list.item(0))
    assert (window.canvas.room, window.canvas.layer, window.canvas.selection) == ("sien", "actors", 0)


def test_the_program_remembers_in_its_own_folder(settings, app, mini, tmp_path):
    from PySide6.QtCore import QSettings

    old = QSettings(QSettings.IniFormat, QSettings.UserScope, "AtariAdventureStudio", "edytor")
    old.setValue("ostatnie", [str(mini)])
    old.setValue("dzwiek", False)
    old.sync()
    assert recent_games() == [mini, *EXAMPLES]  # as in version 1.3
    file = tmp_path / "ustawienia/ustawienia.ini"
    assert file.is_file()
    create_game(tmp_path / "żółw")
    remember_game(tmp_path / "żółw")
    old.setValue("ostatnie", [])
    old.sync()
    assert recent_games() == [tmp_path / "żółw", mini, *EXAMPLES] and games_folder() == tmp_path


def test_the_about_box_tells_the_version_and_links_to_the_project(window, monkeypatch):
    shown = []
    monkeypatch.setattr(editor_window.QMessageBox, "exec", lambda box: shown.append((box.text(), box.textFormat())))
    help_menu = window.menuBar().actions()[-1].menu()
    next(action for action in help_menu.actions() if action.text() == "About…").trigger()
    [(text, text_format)] = shown
    version = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert f"Wersja {version}" in text
    assert '<a href="https://github.com/grzes71/atari-adventure-studio">' in text
    assert text_format == Qt.RichText
