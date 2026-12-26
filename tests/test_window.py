import json
import subprocess
import sys

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QFocusEvent, QKeyEvent, QMouseEvent, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from adventure_studio import abi
from adventure_studio.cli import main
from adventure_studio.preview.session import Session
from adventure_studio.preview.window import HEIGHT, WIDTH, PreviewWindow
from conftest import ROOM, edit_json, list_files


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, mini):
    """The window with its clock stopped; tests call advance()."""
    window = PreviewWindow(Session(mini))
    window.show()
    window.clock.stop()
    advance_until(window, lambda state: state.mode == "IDLE")
    yield window
    window.close()


def advance_until(window, condition, limit=600):
    for _ in range(limit):
        window.advance()
        if condition(window.session.state):
            return
    raise AssertionError(f"warunek niespełniony, stan: {window.session.state}")


def cursor(window):
    return window.session.step().state[abi.STATE["CUR_X"] - abi.STATE["FLAGS"]]


def advance(window, frames):
    for _ in range(frames):
        window.advance()


def test_keys_move_the_cursor(window):
    before = cursor(window)
    QTest.keyPress(window.screen, Qt.Key_Right)
    advance(window, 20)
    QTest.keyRelease(window.screen, Qt.Key_Right)
    assert cursor(window) > before
    before = cursor(window)
    QTest.keyPress(window.screen, Qt.Key_A)
    advance(window, 20)
    QTest.keyRelease(window.screen, Qt.Key_A)
    assert cursor(window) < before


def test_losing_the_focus_releases_the_keys(window):
    QTest.keyPress(window.screen, Qt.Key_Right)
    advance(window, 15)
    QApplication.sendEvent(window.screen, QFocusEvent(QEvent.FocusOut))
    column = cursor(window)
    advance(window, 15)
    assert cursor(window) == column


def test_key_repeat_is_ignored(window):
    for kind in (QEvent.KeyPress, QEvent.KeyRelease):
        QApplication.sendEvent(window.screen, QKeyEvent(kind, Qt.Key_Right, Qt.NoModifier, "", True))
        assert window.session.keys.next_frame() == (0, 0, False)


def test_choosing_a_room_starts_the_game_in_it(window):
    window.rooms.setCurrentText("sien")
    window.rooms.textActivated.emit("sien")
    advance_until(window, lambda state: state.mode == "IDLE")
    assert window.session.state.room == "sien"
    window.reload_action.trigger()
    advance_until(window, lambda state: state.mode == "IDLE")
    assert window.session.state.room == "sien"
    window.start_action.trigger()
    advance_until(window, lambda state: state.mode == "IDLE")
    assert window.session.state.room == "pokoj"


def test_pause_and_television_system(window):
    window.pause_action.trigger()
    frame = window.session.step()
    advance(window, 3)
    assert window.session.step() == frame
    window.pause_action.trigger()
    window.ntsc_action.trigger()
    assert window.session.frame_time == 1 / 60


def test_dead_emulator_is_reported_and_can_be_restarted(window):
    window.session.emulator._process.kill()
    window.session.emulator._process.join()
    window.advance()
    assert "emulator" in window.error.text() and window.error.isVisible()
    window.start_action.trigger()
    assert not window.error.isVisible()
    advance_until(window, lambda state: state.mode == "IDLE")


def test_project_error_is_shown_and_the_game_goes_on(window, mini):
    edit_json(mini / ROOM, lambda r: r.update(charset_a="brak"))
    window.reload_action.trigger()
    assert window.error.isVisible() and "rooms/pokoj.json" in window.error.text()
    window.advance()
    assert window.session.state.mode == "IDLE"


def test_window_opens_even_when_the_project_is_broken(app, mini):
    (mini / "project.yaml").write_text("{", encoding="utf-8")
    window = PreviewWindow(Session(mini))
    window.show()
    assert window.error.isVisible() and "project.yaml" in window.error.text()
    window.close()


def test_panel_shows_the_state(window):
    state = window.session.state
    window.panel.show_state(state)
    assert window.panel.room.text() == "pokoj"
    assert not window.panel.flags["otwarte"].isChecked()
    window.session.emulator.poke(abi.STATE["FLAGS"], b"\x01")
    window.advance()
    window.panel.show_state(window.session.state)
    assert window.panel.flags["otwarte"].isChecked()
    assert window.panel.vars["licznik"].value() == 0
    assert window.panel.items["klucz"].currentText() == "pokoj"


def test_picture_is_drawn_in_whole_pixels(window):
    advance(window, 3)
    window.resize(1100, 800)
    QApplication.processEvents()
    image = window.screen.grab().toImage()
    picture = window.screen.picture_rect()
    assert picture.width() % 336 == 0 and picture.height() / picture.width() == 240 / 336
    colors = {image.pixel(x, y) for x in range(picture.left(), picture.right(), 9)
              for y in range(picture.top(), picture.bottom(), 9)}
    assert len(colors) > 3


def test_clock_runs_the_game_at_full_speed(window):
    frames = []
    step = window.session.step
    window.session.step = lambda: frames.append(1) or step()
    window.start_clock()
    QTest.qWait(1000)
    window.clock.stop()
    assert 40 <= len(frames) <= 52


def test_closing_the_window_ends_the_emulator(window):
    process = window.session.emulator._process
    window.close()
    assert not process.is_alive() and not window.clock.isActive()


def test_preview_command(app, mini, monkeypatch):
    opened = []
    monkeypatch.setattr(QApplication, "exec", lambda *_: opened.extend(QApplication.topLevelWidgets()) or 0)
    assert main(["preview", str(mini), "--room", "sien"]) == 0
    [window] = [w for w in opened if isinstance(w, PreviewWindow) and w.isVisible()]
    assert window.rooms.currentText() == "sien" and "Mini" in window.windowTitle()
    window.close()


# --- reloading ---------------------------------------------------------------


def settle(window):
    """The files are checked twice: once to see a change, once to see that it has ended."""
    window.check_files()
    window.check_files()


def test_saved_file_restarts_the_game_in_the_same_room(window, mini):
    window.restart("sien")
    window.clock.stop()
    advance_until(window, lambda state: state.mode == "IDLE")
    old = window.session.emulator
    settle(window)
    assert window.session.emulator is old
    edit_json(mini / "rooms/sien.json", lambda r: r.update(on_enter=[{"set_flag": "ok"}]))
    window.check_files()
    assert window.session.emulator is old  # the editor may still be writing
    window.check_files()
    assert window.session.emulator is not old
    advance_until(window, lambda state: state.mode == "IDLE")
    assert window.session.state.room == "sien" and window.session.state.flags["ok"]


def test_broken_file_shows_an_error_until_it_is_fixed(window, mini):
    good = (mini / ROOM).read_text(encoding="utf-8")
    (mini / ROOM).write_text("{", encoding="utf-8")
    settle(window)
    assert window.error.isVisible() and "rooms/pokoj.json" in window.error.text()
    window.advance()
    assert window.session.state.mode == "IDLE"
    (mini / ROOM).write_text(good, encoding="utf-8")
    settle(window)
    assert not window.error.isVisible()


def test_new_and_deleted_files_count_and_build_does_not(window, mini):
    old = window.session.emulator
    (mini / "build").mkdir(exist_ok=True)
    (mini / "build/cokolwiek.txt").write_text("x", encoding="utf-8")
    settle(window)
    assert window.session.emulator is old
    (mini / "prefabs/nowy.json").write_text((mini / "prefabs/klucz.json").read_text(encoding="utf-8"), encoding="utf-8")
    list_files(mini)
    settle(window)
    second = window.session.emulator
    assert second is not old
    (mini / "prefabs/nowy.json").unlink()
    list_files(mini)
    settle(window)
    assert window.session.emulator is not second


def test_deleted_room_starts_the_game_from_the_beginning(window, mini):
    window.restart("sien")
    window.clock.stop()
    advance_until(window, lambda state: state.mode == "IDLE")
    (mini / "rooms/sien.json").unlink()
    list_files(mini)
    edit_json(mini / ROOM, lambda r: r["hotspots"].pop())
    settle(window)
    advance_until(window, lambda state: state.mode == "IDLE")
    assert window.session.state.room == "pokoj" and not window.error.isVisible()


def test_files_are_checked_by_a_timer(window, mini):
    old = window.session.emulator
    edit_json(mini / ROOM, lambda r: r.update(on_enter=[{"set_flag": "ok"}]))
    QTest.qWait(1600)
    window.clock.stop()
    assert window.session.emulator is not old


def test_project_fixed_after_a_broken_start_opens(app, mini):
    good = (mini / "project.yaml").read_text(encoding="utf-8")
    (mini / "project.yaml").write_text("{", encoding="utf-8")
    window = PreviewWindow(Session(mini))
    window.show()
    (mini / "project.yaml").write_text(good, encoding="utf-8")
    settle(window)
    window.clock.stop()
    advance_until(window, lambda state: state.mode == "IDLE")
    window.close()


# --- editing the state -------------------------------------------------------


def edit_state(window):
    window.panel.flags["otwarte"].click()
    window.panel.vars["licznik"].setValue(77)
    window.panel.items["klucz"].setCurrentText("ekwipunek")
    window.panel.items["klucz"].textActivated.emit("ekwipunek")
    window.advance()


def test_panel_changes_the_game(window):
    window.panel.show_state(window.session.state)
    edit_state(window)
    state = window.session.state
    assert state.flags == {"otwarte": True, "ok": False}
    assert state.vars == {"licznik": 77} and state.items == {"klucz": "ekwipunek"}
    window.panel.flags["otwarte"].click()
    window.advance()
    assert not window.session.state.flags["otwarte"]


def test_showing_the_state_does_not_change_the_game(window):
    pokes = []
    window.session.emulator.poke = lambda *args: pokes.append(args)
    window.panel.show_state(window.session.state)
    assert pokes == []


def test_room_reloaded_with_the_state_shows_the_right_objects(window):
    door = abi.SCREEN + 10 * 40 + 4
    edit_state(window)
    assert window.session.emulator.peek(door) == b"\x05"
    window.keep_action.trigger()
    advance_until(window, lambda state: state.mode == "IDLE")
    assert window.session.emulator.peek(door) == b"\x11"
    state = window.session.state
    assert state.flags["otwarte"] and state.vars["licznik"] == 77 and state.items["klucz"] == "ekwipunek"


def test_state_is_there_before_the_room_script(window, mini):
    script = [{"if": [{"flag": "otwarte"}], "then": [{"set_flag": "ok"}]}]
    edit_json(mini / ROOM, lambda r: r.update(on_enter=script))
    edit_state(window)
    window.keep_action.trigger()
    advance_until(window, lambda state: state.mode == "IDLE")
    assert window.session.state.flags["ok"]


def test_changed_files_keep_the_state(window, mini):
    edit_state(window)
    edit_json(mini / "project.yaml", lambda c: c["flags"].insert(0, "nowa"))
    settle(window)
    advance_until(window, lambda state: state.mode == "IDLE")
    state = window.session.state
    assert state.flags == {"nowa": False, "otwarte": True, "ok": False} and state.vars["licznik"] == 77


def test_item_from_a_deleted_room_starts_where_the_project_says(window, mini):
    window.session.emulator.poke(abi.STATE["ITEMS"], b"\x01")  # the second room
    window.advance()
    (mini / "rooms/sien.json").unlink()
    list_files(mini)
    edit_json(mini / ROOM, lambda r: r["hotspots"].pop())
    settle(window)
    advance_until(window, lambda state: state.mode == "IDLE")
    assert window.session.state.items["klucz"] == "pokoj" and not window.error.isVisible()


def test_starting_over_forgets_the_state(window):
    edit_state(window)
    window.start_action.trigger()
    advance_until(window, lambda state: state.mode == "IDLE")
    assert not window.session.state.flags["otwarte"] and window.session.state.items["klucz"] == "pokoj"


def test_unexpected_error_is_shown_in_the_window(app, mini, monkeypatch, capsys):
    """Started without a console, a program error would otherwise go unnoticed."""
    seen = []

    def fake_exec(*_):
        [window] = [w for w in QApplication.topLevelWidgets() if isinstance(w, PreviewWindow) and w.isVisible()]
        sys.excepthook(ValueError, ValueError("coś pękło"), None)
        seen.append(window.error.text())
        window.close()
        return 0

    monkeypatch.setattr(QApplication, "exec", fake_exec)
    before = sys.excepthook
    assert main(["preview", str(mini)]) == 0
    assert "coś pękło" in seen[0] and sys.excepthook is before


def test_package_runs_as_a_module(mini):
    run = subprocess.run([sys.executable, "-m", "adventure_studio", "build", str(mini)], capture_output=True)
    assert run.returncode == 0 and (mini / "build/mini.xex").is_file()


def wheel(widget):
    event = QWheelEvent(QPointF(5, 5), widget.mapToGlobal(QPointF(5, 5)), QPoint(), QPoint(0, -120),
                        Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(widget, event)


def test_wheel_does_not_change_anything(window):
    window.panel.show_state(window.session.state)
    emulator, before = window.session.emulator, window.session.state
    for control in (window.panel.items["klucz"], window.panel.vars["licznik"], window.rooms, window.zoom):
        wheel(control)
    window.advance()
    assert window.session.emulator is emulator and window.session.state == before
    assert window.zoom.currentIndex() == 1


def test_state_edited_during_a_pause_is_kept(window):
    window.pause_action.trigger()
    window.advance()
    window.panel.flags["ok"].click()
    window.keep_action.trigger()
    advance_until(window, lambda state: state.mode == "IDLE")
    assert window.session.state.flags["ok"]


def test_state_survives_two_reloads_in_a_row(window):
    window.restart("sien")
    window.panel.flags["ok"].click()
    window.keep_action.trigger()
    window.keep_action.trigger()
    window.clock.stop()
    advance_until(window, lambda state: state.mode == "IDLE")
    assert window.session.state.flags["ok"] and window.session.state.room == "sien"
    assert not window.keep_action.autoRepeat()


@pytest.mark.parametrize("file", [".git/index", "rooms/.pokoj.json.swp", "rooms/pokoj.json~", "notatki.txt"])
def test_other_files_do_not_restart_the_game(window, mini, file):
    old = window.session.emulator
    (mini / file).parent.mkdir(exist_ok=True)
    (mini / file).write_text("x", encoding="utf-8")
    settle(window)
    assert window.session.emulator is old


def test_keyboard_returns_to_the_game(window):
    window.activateWindow()
    box = window.panel.vars["licznik"]
    box.setFocus()
    box.selectAll()
    QTest.keyClicks(box, "12")
    QTest.keyClick(box, Qt.Key_Return)
    assert window.focusWidget() is window.screen
    window.advance()
    assert window.session.state.vars["licznik"] == 12
    box.setFocus()
    window.keep_action.trigger()
    assert window.focusWidget() is window.screen


def test_unexpected_build_error_does_not_close_the_window(app, mini, monkeypatch):
    def broken(*args, **kwargs):
        raise AttributeError("niespodzianka")

    monkeypatch.setattr("adventure_studio.preview.session.build", broken)
    window = PreviewWindow(Session(mini))
    assert "niespodzianka" in window.error.text()
    window.close()


# --- the mouse -----------------------------------------------------------------


def on_screen(window, x, y):
    """The middle of the widget's pixels that show this place of the game's cursor."""
    rect = window.screen.picture_rect()
    scale = rect.width() // WIDTH
    return rect.topLeft() + QPoint((8 + 2 * x) * scale + scale, (24 + y) * scale + scale // 2)


def move(window, where):
    QApplication.sendEvent(window.screen, QMouseEvent(QEvent.MouseMove, QPointF(where), QPointF(where), Qt.NoButton,
                                                      Qt.NoButton, Qt.NoModifier))


def point(window, x, y, click=True):
    where = on_screen(window, x, y)
    move(window, where)
    if click:
        QTest.mouseClick(window.screen, Qt.LeftButton, Qt.NoModifier, where)
    advance(window, 3)


def cursor_place(window):
    return tuple(window.session.emulator.peek(abi.STATE["CUR_X"], 2))


@pytest.mark.parametrize("scale", [1, 3])
def test_the_mouse_moves_the_cursor(window, scale):
    window.screen.resize(WIDTH * scale + 10, HEIGHT * scale + 6)
    for place in ((0, 0), (20, 90), (159, 191)):
        point(window, *place, click=False)
        assert cursor_place(window) == place
    move(window, on_screen(window, -3, 50))  # the border of the picture
    advance(window, 2)
    assert cursor_place(window) == (159, 191)
    QTest.keyClick(window.screen, Qt.Key_A)
    advance(window, 6)
    assert cursor_place(window)[0] < 159


def test_a_click_gives_an_order(window):
    point(window, *hotspot_center(window, "drzwi"))
    advance_until(window, lambda state: state.mode == "WALKING")
    advance_until(window, lambda state: state.mode == "IDLE")
    assert window.session.state.hero[0] == 5 * 4 + 2


def hotspot_center(window, name):
    spot = next(s for s in window.session.project.rooms["pokoj"].hotspots if s.id == name)
    x1, y1, x2, y2 = spot.rect
    return (x1 + x2 + 1) * 2, (y1 + y2 + 1) * 4


def test_the_mouse_does_nothing_in_a_paused_game(window):
    before = cursor_place(window)
    window.pause_action.trigger()
    point(window, 20, 90)
    window.pause_action.trigger()
    advance(window, 5)
    assert cursor_place(window) == before and window.session.state.mode == "IDLE"


def test_the_mouse_chooses_an_answer(window, mini):
    answers = [{"text": f"Nr {number}.", "do": [{"set_var": ["licznik", number]}]} for number in (1, 2, 3)]
    edit_json(mini / "dialogs/rozmowa.json", lambda d: d.update(
        start="a", nodes={"a": {"text": "Raz.\nDwa.\nTrzy.", "options": answers}}))
    edit_json(mini / ROOM, lambda r: r.update(on_enter=[{"say": "Witaj."}, {"dialog": "rozmowa"}]))
    window.restart(None)
    window.clock.stop()
    advance_until(window, lambda state: state.mode == "TEXT")
    advance(window, 5)
    point(window, 80, 60)
    advance_until(window, lambda state: state.mode == "DIALOG")
    advance(window, 5)
    point(window, 80, 60)  # the second page of the question
    advance(window, 10)
    point(window, 80, 144 + 5 * 8 + 4)  # an empty row
    point(window, 80, 60)
    advance(window, 30)
    assert window.session.state.mode == "DIALOG" and window.session.state.vars["licznik"] == 0
    point(window, 80, 144 + 4 * 8 + 4)
    advance_until(window, lambda state: state.mode == "IDLE", limit=60)
    assert window.session.state.vars["licznik"] == 3


@pytest.fixture
def two_questions(window, mini):
    """The game waits for an answer to the first of two questions, each with three answers."""
    first = [{"text": f"Nr {number}.", "do": [{"set_var": ["licznik", number]}, {"wait": 100}], "next": "b"}
             for number in (1, 2, 3)]
    second = [{"text": f"B {number}.", "do": [{"set_var": ["licznik", 10 + number]}]} for number in (1, 2, 3)]
    edit_json(mini / "dialogs/rozmowa.json", lambda d: d.update(
        start="a", nodes={"a": {"text": "Raz.", "options": first}, "b": {"text": "Dwa.", "options": second}}))
    edit_json(mini / ROOM, lambda r: r.update(on_enter=[{"dialog": "rozmowa"}]))
    window.restart(None)
    window.clock.stop()
    advance_until(window, lambda state: state.mode == "DIALOG")
    advance(window, 10)
    return window


@pytest.mark.parametrize("later", [10, 11, 12, 13])  # the pushes of the joystick meet the new answers differently
def test_a_click_while_an_answer_is_carried_out(two_questions, later):
    point(two_questions, 80, 144 + 2 * 8 + 4)
    advance(two_questions, later)
    assert two_questions.session.state.vars["licznik"] == 1
    point(two_questions, 80, 144 + 4 * 8 + 4)
    advance(two_questions, 250)
    assert two_questions.session.state.mode == "DIALOG" and two_questions.session.state.vars["licznik"] == 1
    point(two_questions, 80, 144 + 4 * 8 + 4)
    advance_until(two_questions, lambda state: state.mode == "IDLE", limit=60)
    assert two_questions.session.state.vars["licznik"] == 13


def test_the_second_click_of_a_double_one_is_no_answer(two_questions):
    where = on_screen(two_questions, 80, 144 + 2 * 8 + 4)
    QApplication.sendEvent(two_questions.screen, QMouseEvent(
        QEvent.MouseButtonDblClick, QPointF(where), QPointF(where), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
    advance(two_questions, 20)
    assert two_questions.session.state.vars["licznik"] == 0
    point(two_questions, 80, 144 + 2 * 8 + 4)
    advance(two_questions, 10)
    assert two_questions.session.state.vars["licznik"] == 1


def test_a_click_with_the_button_held_on_the_keyboard(window):
    QTest.keyPress(window.screen, Qt.Key_Space)
    advance(window, 10)
    point(window, *hotspot_center(window, "drzwi"))
    advance(window, 5)
    assert window.session.state.mode == "WALKING"
