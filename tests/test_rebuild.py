"""The goal of stage 3: the rooms of the example can be made in the editor alone."""

import json
import shutil

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from adventure_studio.builder import build
from adventure_studio.editor.forms import HIDDEN
from adventure_studio.editor.games import EXAMPLE
from adventure_studio.editor.widgets import CONDITIONS
from adventure_studio.model import load_project, read_project
from test_editor import app, center, click, drag, make_window, room  # noqa: F401

NOTHING = {"map": [], "objects": [], "npcs": [], "hotspots": [], "walk": [[20, 2, 21, 3]], "colors": [0] * 5,
           "charset_a": "wieza_gora", "charset_b": "wieza_dol"}


def without_logic(content):
    spots = [spot.model_copy(update={"rules": []}) for spot in content.hotspots]
    return content.model_copy(update={"hotspots": spots, "on_enter": [], "on_exit": []})


def choose(combo, text):
    assert text in [combo.itemText(n) for n in range(combo.count())]
    combo.setCurrentText(text)
    combo.chosen.emit(text)


def pick(form, prefab):
    names = [form.prefabs.item(n).text() for n in range(form.prefabs.count())]
    form.prefabs.setCurrentRow(names.index(prefab))
    form.insert.click()


def type_in(line, text):
    line.setFocus()
    line.selectAll()
    for char in text:  # QTest.keyClicks stops the program at a Polish letter
        QApplication.sendEvent(line, QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, char))


def add_conditions(form, conditions):
    for number, condition in enumerate(conditions):
        form.add.click()
        choose(form.rows[number].kind, CONDITIONS[condition.kind])
        choose(form.rows[number].name, condition.value)


@pytest.mark.parametrize("name", ["karczma", "podworze", "wieza"])
def test_rebuild_the_example_rooms(make_window, tmp_path, name):
    root = tmp_path / "gra"
    shutil.copytree(EXAMPLE, root, ignore=shutil.ignore_patterns("build"))
    goal = without_logic(load_project(root).rooms[name])
    file = root / f"rooms/{name}.json"
    file.write_text(json.dumps(NOTHING), encoding="utf-8")
    window = make_window(root)
    canvas, forms = window.canvas, window.forms
    window.open_element("rooms", name)

    for button, color in zip(window.room_form.colors, goal.colors):
        button.chosen.emit(color)
    choose(window.room_form.charset_a, goal.charset_a)
    choose(window.room_form.charset_b, goal.charset_b)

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

    assert window.told == []
    assert window.save()
    made = read_project(root)
    assert without_logic(made.rooms[name]) == goal
    window.check_problems()
    assert window.problem_list.item(0).text().startswith("Brak błędów.")
    build(root)
