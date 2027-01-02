"""The goals of stages 3 and 4: the example game can be made in the editor alone."""

import dataclasses
import json
import shutil

import pytest
from pydantic import BaseModel
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest

from adventure_studio.analysis import analyse
from adventure_studio.builder import build
from adventure_studio.editor.actions import ACTIONS
from adventure_studio.editor.dialog_view import END
from adventure_studio.editor.forms import HIDDEN
from adventure_studio.editor.game_view import NOWHERE
from adventure_studio.editor.games import EXAMPLE, create_game
from adventure_studio.editor.rules_view import ANY_VERB
from adventure_studio.editor.widgets import CONDITIONS
from adventure_studio.model import load_project, read_project
from adventure_studio.player import Player
from test_editor import app, center, click, drag, make_window, mouse, room  # noqa: F401
from test_game_rules import make_move, settle
from test_game_view import choose, rename, type_in

NOTHING = {"map": [], "objects": [], "npcs": [], "hotspots": [], "walk": [[20, 2, 21, 3]], "shared_color": 0,
           "bands": ["wieza_tlo_gora", "wieza_tlo_gora"]}


def without_logic(content):
    spots = [spot.model_copy(update={"rules": []}) for spot in content.hotspots]
    return content.model_copy(update={"hotspots": spots, "on_enter": [], "on_exit": []})


def pick(form, prefab):
    names = [form.prefabs.item(n).text() for n in range(form.prefabs.count())]
    form.prefabs.setCurrentRow(names.index(prefab))
    form.insert.click()


def add_conditions(form, conditions):
    for number, condition in enumerate(conditions):
        form.add.click()
        choose(form.rows[number].kind, CONDITIONS[condition.kind])
        choose(form.rows[number].name, condition.value)


def draw_room(window, name, goal):
    """The picture, hotspots and actors of the room, as a person makes them."""
    canvas, forms = window.canvas, window.forms
    window.open_element("rooms", name)
    window.room_tabs.setCurrentWidget(window.room_view)

    form = window.room_form
    form.colors[4].chosen.emit(goal.shared_color)
    first = len(room(window, name).bands)
    for band in goal.bands:
        form.bands.setCurrentRow(form.bands.count() - 1)
        choose(form.add_name, band)
        form.add.click()
    for _ in range(first):
        form.bands.setCurrentRow(0)
        form.remove.click()

    window.set_layer("map")
    for placed in goal.map:
        pick(forms["map"], placed.prefab)
        click(canvas, placed.at)

    window.set_layer("objects")
    form = forms["objects"]
    for obj in goal.objects:
        pick(form, obj.states[-1].prefab)
        click(canvas, obj.at)
        type_in(form.id, obj.id)
        for state in reversed(obj.states[:-1]):
            form.add_state.click()
            choose(form.prefab, state.prefab or HIDDEN)
            add_conditions(form.conditions, state.conditions)
        form.states.setCurrentRow(len(obj.states) - 1)
        add_conditions(form.conditions, obj.states[-1].conditions)

    window.set_layer("walk")
    if room(window, name).walk != goal.walk:
        for area in goal.walk:
            drag(canvas, area[:2], area[2:])
        canvas.select(0)
        QTest.keyClick(canvas, Qt.Key_Delete)

    window.set_layer("hotspots")
    form = forms["hotspots"]
    for spot in goal.hotspots:
        drag(canvas, spot.rect[:2], spot.rect[2:], modifiers=Qt.ShiftModifier)
        type_in(form.id, spot.id)
        type_in(form.name, spot.name)
        drag(canvas, center(canvas, room(window, name).hotspots[-1].stand), spot.stand)
        choose(form.facing, {"left": "w lewo", "right": "w prawo"}[spot.facing])
        add_conditions(form.conditions, spot.conditions)

    window.set_layer("actors")
    form = forms["actors"]
    for npc in goal.npcs:
        choose(form.sprites, npc.sprite)
        form.insert.click()
        click(canvas, npc.at)
        choose(form.anim, npc.anim)


def perform(actions, goal, inside=()):
    """Add the actions one by one; `inside` is a branch of "Jeśli"."""
    for number, action in enumerate(goal):
        kind, path = action.kind.rstrip("_"), (*inside, number)
        actions.select((*inside, number - 1) if number else inside)
        actions.add_menu.aboutToShow.emit()
        next(one for one in actions.add_menu.actions() if one.text() == ACTIONS[kind]).trigger()
        assert actions.path == path
        form = actions.form
        if kind == "if":
            add_conditions(form.conditions, action.value)
            perform(actions, action.then, (*path, "then"))
            perform(actions, action.else_, (*path, "else"))
        elif kind in ("say", "end_game"):
            type_in(form.text.edit, action.value)
        elif kind == "wait":
            form.frames.setValue(action.value)
        elif kind == "goto_room":
            choose(form.target, action.value.room)
            form.column.setValue(action.value.at[0])
            form.row.setValue(action.value.at[1])
        else:
            choose(form.name, action.value)


def write_rules(window, name, goal):
    window.open_element("rooms", name)
    window.open_rules()
    view = window.rules_view
    for spot in goal.hotspots:
        view.select(spot.id)
        for rule in spot.rules:
            view.add.click()
            choose(view.verb, rule.verb or ANY_VERB)
            if rule.item:
                choose(view.item, rule.item)
            add_conditions(view.conditions, rule.conditions)
            perform(view.actions, rule.actions)
    for script in ("on_enter", "on_exit"):
        view.select(script)
        perform(view.actions, getattr(goal, script))


def write_dialog(window, name, goal):
    window.open_element("rooms", goal.room)
    window.names = [name]
    window.new_dialog_action.trigger()
    view = window.dialog_view
    for node in goal.nodes:
        if node != goal.start:
            view.add_node.click()
        else:
            view.select("start")
        rename(view.id, node)
    for node, content in goal.nodes.items():
        view.select(node)
        type_in(view.text.edit, content.text)
        for option in content.options:
            view.add.click()
            type_in(view.option_text.edit, option.text)
            add_conditions(view.conditions, option.conditions)
            perform(view.actions, option.actions)
            choose(view.next, option.next or END)


def paint_prefab(window, name, goal):
    window.names = [name]
    window.new_prefab_action.trigger()
    view = window.prefab_view
    choose(view.charset, goal.charset)
    if goal.colors is None:
        view.width_box.setValue(goal.width)
    else:
        view.band.setChecked(True)
        for button, color in zip(view.own_colors, goal.colors):
            button.chosen.emit(color)
    view.height_box.setValue(goal.height)
    for y, row in enumerate(goal.tiles):
        for x, tile in enumerate(row):
            if tile == 0:
                continue
            QTest.mouseClick(view.table, Qt.LeftButton, pos=view.table.cell_rect(tile % 16, tile % 128 // 16).center())
            view.fifth.setChecked(tile >= 128)
            for kind in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
                mouse(view.grid, kind, view.grid.cell_rect(x, y).center())


def write_game_data(window, goal):
    window.open_element("game", "Ustawienia")
    page = window.game_view.currentWidget()
    type_in(page.title, goal.config.title)
    for field, verb in zip(page.verbs, goal.config.verbs):
        rename(field, verb)
    window.open_element("game", "Flagi i zmienne")
    page = window.game_view.currentWidget()
    for flag in goal.config.flags:
        page.flags.add.click()
        rename(page.flags.name, flag)
    window.open_element("game", "Przedmioty")
    page = window.game_view.currentWidget()
    for name, item in goal.items.items():
        page.add.click()
        rename(page.name, name)
        type_in(page.label, item.name)
        type_in(page.look.edit, item.look)
        choose(page.start, item.start or NOWHERE)
    window.open_element("game", "Teksty")
    page = window.game_view.currentWidget()
    for verb, text in goal.texts.defaults.items():
        type_in(page.defaults[verb].edit, text)


def remove(window, kind, name):
    window.open_element(kind, name)
    window.delete_action.trigger()


def content(project):
    """Everything in the project's files, also what is left at its default value."""
    def plain(value):
        if isinstance(value, dict):
            return {name: plain(one) for name, one in value.items()}
        return value.model_dump(mode="json") if isinstance(value, BaseModel) else value

    return {field.name: plain(getattr(project, field.name)) for field in dataclasses.fields(project) if field.name != "root"}


@pytest.mark.parametrize("name", ["karczma", "podworze", "wieza"])
def test_rebuild_the_example_rooms(make_window, tmp_path, name):
    root = tmp_path / "gra"
    shutil.copytree(EXAMPLE, root, ignore=shutil.ignore_patterns("build"))
    goal = without_logic(load_project(root).rooms[name])
    file = root / f"rooms/{name}.json"
    file.write_text(json.dumps(NOTHING), encoding="utf-8")
    window = make_window(root)
    draw_room(window, name, goal)
    write_rules(window, name, load_project(EXAMPLE).rooms[name])

    assert window.told == []
    assert window.save()
    made = read_project(root)
    assert without_logic(made.rooms[name]) == goal
    assert content(made) == content(load_project(EXAMPLE))
    window.check_problems()
    assert window.problem_list.item(0).text().startswith("Brak błędów.")
    build(root)


def test_make_the_whole_example_game(make_window, tmp_path):
    """From "Nowa gra" to the end of the game; only characters and sprites come from other programs."""
    root, goal = tmp_path / "Wieża 2", load_project(EXAMPLE)
    create_game(root)
    window = make_window(root)
    window.ask_yes = lambda question: True
    window.ask_files = lambda *_: sorted((EXAMPLE / "charsets").glob("*.fnt"))
    window.add_charset_action.trigger()
    window.ask_files = lambda *_: sorted((EXAMPLE / "sprites").glob("*.json"))
    window.add_sprites_action.trigger()
    for name, prefab in goal.prefabs.items():
        paint_prefab(window, name, prefab)
    for name in goal.rooms:
        window.names = [name]
        window.new_room_action.trigger()
    write_game_data(window, goal)
    for name, one in goal.rooms.items():
        draw_room(window, name, one)

    window.open_element("rooms", goal.config.start.room)
    window.set_layer("actors")
    window.forms["actors"].start.click()
    drag(window.canvas, window.document.project.config.start.at, goal.config.start.at)
    remove(window, "rooms", "pokoj")
    for name in set(window.document.project.prefabs) - set(goal.prefabs):  # the empty bands of the new rooms
        remove(window, "prefabs", name)
    remove(window, "charsets", "podstawowy")
    for name, dialog in goal.dialogs.items():
        write_dialog(window, name, dialog)
    for name, one in goal.rooms.items():
        write_rules(window, name, one)

    assert window.told == [] and window.save()
    made = load_project(root)
    assert content(made) == content(goal)
    with Player(build(root), made) as player:
        settle(player)
        moves, = analyse(made).endings.values()
        assert [make_move(player, move) for move in moves][-1] == "ENDED"
