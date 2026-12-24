"""Sounds made in the editor."""

import json

import pytest
from PySide6.QtWidgets import QApplication, QPushButton

from adventure_studio.editor.sound_view import PRESETS, note_name
from adventure_studio.model import MAX_SOUND_STEPS, load_project
from adventure_studio.preview.audio import Speaker
from conftest import ROOM, edit_json
from test_analyst import wait_until
from test_audio import Card
from test_editor import app, make_window, undo, window  # noqa: F401
from test_game_view import choose
from test_rules_view import do, view as open_rules
from test_sound import expected, frequency


@pytest.fixture
def view(window):  # noqa: F811
    window.names = ["gong"]
    window.new_sound()
    return window.sound_view


def steps(view):
    return [(step.tone, step.pitch, step.volume, step.frames) for step in view.content.steps]


def test_new_sound_from_a_preset(window, view, mini):  # noqa: F811
    assert window.current == ("sounds", "gong") and steps(view) == [("pure", 60, 10, 10)]
    assert [action.text() for action in view.ready.menu().actions()] == list(PRESETS)
    view.ready.menu().actions()[0].trigger()
    assert view.content == PRESETS["drzwi"] and view.table.rowCount() == len(PRESETS["drzwi"].steps)
    assert window.document.problems() == [] and window.save()
    assert load_project(mini).sounds["gong"] == PRESETS["drzwi"]
    undo(window)
    assert steps(view) == [("pure", 60, 10, 10)]


def test_presets_are_short(window):  # noqa: F811
    for sound in PRESETS.values():
        assert sum(step.frames for step in sound.steps) <= 100


def test_edit_steps(window, view):  # noqa: F811
    view.add.click()
    assert view.step == 1
    choose(view.tone, "szum")
    view.pitch.setValue(100)
    view.volume.setValue(3)
    view.frames.setValue(7)
    assert steps(view) == [("pure", 60, 10, 10), ("noise", 100, 3, 7)]
    view.up.click()
    assert view.step == 0 and steps(view)[0][0] == "noise"
    view.copy.click()
    assert view.step == 1 and [step[0] for step in steps(view)] == ["noise", "noise", "pure"]
    view.delete.click()
    view.delete.click()
    assert [step[0] for step in steps(view)] == ["noise"] and not view.delete.isEnabled()
    for _ in range(3):
        undo(window)
    assert [step[0] for step in steps(view)] == ["noise", "pure"]


def test_turning_a_number_is_one_undo_step(window, view):  # noqa: F811
    for value in (61, 62, 63):
        view.pitch.setValue(value)
    undo(window)
    assert steps(view) == [("pure", 60, 10, 10)]


def test_undo_closes_a_removed_step(window, view):  # noqa: F811
    view.add.click()
    view.frames.setValue(20)
    undo(window)
    undo(window)
    assert view.step is None and not view.form.isVisible() and not view.up.isEnabled()
    view.add.click()
    assert len(steps(view)) == 2


def test_undo_of_a_move_follows_the_step(window, view):  # noqa: F811
    view.add.click()
    view.pitch.setValue(1)
    view.up.click()
    undo(window)
    assert view.step == 1 and view.pitch.value() == 1


def test_number_of_steps_is_limited(window, view):  # noqa: F811
    for _ in range(MAX_SOUND_STEPS - 1):
        view.add.click()
    assert len(steps(view)) == MAX_SOUND_STEPS
    assert not view.add.isEnabled() and not view.copy.isEnabled()


def test_notes():
    assert [note_name(pitch) for pitch in (121, 60, 71)] == ["C4", "C5", "A4"]


def test_play_sound_action(window, view):  # noqa: F811
    rules_view = open_rules(window, rule=0)
    rules_view.actions.add("sound")
    assert do(window)[1] == {"sound": "gong"}
    assert rules_view.actions.tree.topLevelItem(1).text(0) == "Zagraj dźwięk: gong"
    window.names = ["drugi"]
    choose(rules_view.actions.form.name, "Nowy dźwięk…")
    assert do(window)[1] == {"sound": "drugi"} and "drugi" in window.document.project.sounds
    assert window.document.problems() == []


def test_rename_and_delete_follow_the_uses(window, view, mini):  # noqa: F811
    window.save()
    edit_json(mini / ROOM, lambda r: (r.update(on_enter=[{"sound": "gong"}, {"say": "gong"}]),
                                      r["hotspots"][0]["rules"][0]["do"].append(
                                          {"if": [], "then": [{"sound": "gong"}]})))
    edit_json(mini / "dialogs/rozmowa.json", lambda d: d["nodes"]["b"]["options"][0].update(do=[{"sound": "gong"}]))
    window._load_disk_changes()
    window.open_element("sounds", "gong")
    window.delete()
    assert "używają" in window.told[-1] and "rozmowa" in window.told[-1] and "drzwi" in window.told[-1]
    window.names = ["dzwon"]
    window.rename()
    assert window.current == ("sounds", "dzwon") and window.document.problems() == []
    window.save()
    room = json.loads((mini / ROOM).read_text(encoding="utf-8"))
    assert room["on_enter"] == [{"sound": "dzwon"}, {"say": "gong"}]
    assert not (mini / "sounds/gong.json").exists()


def test_listen(window, view):  # noqa: F811
    cards = []

    def open_card(callback):
        cards.append(Card(callback))
        return cards[-1]

    view.speaker = Speaker(open_card)
    view.pitch.setValue(121)
    view.frames.setValue(50)
    view.play.click()
    assert not view.play.isEnabled()
    view.play.click()
    wait_until(lambda: view.play.isEnabled())
    heard = cards[0].pull(view.speaker.waiting)
    assert len(heard) > 50 * 880  # the whole sound, not only the last moment
    assert frequency(heard[8820:35280].tobytes())[0] == pytest.approx(expected(121), rel=0.03)
    process = view.listener._emulator._process
    window.ask_save = lambda: "discard"
    window.close()
    assert not process.is_alive()


def test_listen_without_a_card(window, view):  # noqa: F811
    def broken(callback):
        raise OSError("brak karty")

    view.speaker = Speaker(broken)
    view.play.click()
    wait_until(lambda: view.play.isEnabled())
    assert "brak karty" in window.told[-1]


def test_buttons_have_polish_names(view):
    assert {"Posłuchaj", "Dodaj krok", "Usuń"} <= {button.text() for button in view.findChildren(QPushButton)}


def test_nothing_is_heard_after_closing(window, view):  # noqa: F811
    cards = []
    view.speaker = Speaker(lambda callback: cards.append(Card(callback)) or cards[-1])
    view.play.click()
    window.ask_save = lambda: "discard"
    window.close()
    QApplication.processEvents()
    assert cards == [] and window.told == []


def test_a_silent_pitch_is_marked(view):
    choose(view.tone, "brzęczenie")
    view.pitch.setValue(119)
    assert view.note.text() == "cisza" and "cisza" in view.table.item(0, 1).text()
    view.pitch.setValue(118)
    assert view.note.text() == ""
