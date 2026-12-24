import pytest

from adventure_studio import abi
from adventure_studio.emulator import EmulatorError
from adventure_studio.model import ProjectError, contains
from adventure_studio.preview.keys import Keys
from adventure_studio.preview.session import Session
from conftest import ROOM, edit_json


@pytest.fixture
def session(mini):
    session = Session(mini)
    session.restart()
    yield session
    session.close()


def run_until(session, condition, limit=600):
    for _ in range(limit):
        session.step()
        if condition(session.state):
            return
    raise AssertionError(f"warunek niespełniony, stan: {session.state}")


def idle(state):
    return state.mode == "IDLE"


# --- keys ------------------------------------------------------------------


def test_keys_make_a_joystick():
    keys = Keys()
    keys.press("left")
    keys.press("down")
    keys.press("fire")
    assert keys.next_frame() == (-1, 1, True)
    keys.press("right")
    assert keys.next_frame() == (0, 1, True)


def test_short_press_lasts_two_frames():
    keys = Keys()
    keys.press("up")
    keys.release("up")
    assert [keys.next_frame() for _ in range(3)] == [(0, -1, False), (0, -1, False), (0, 0, False)]


def test_release_all_ends_every_press():
    keys = Keys()
    keys.press("right")
    keys.press("fire")
    keys.release_all()
    assert keys.next_frame() == (0, 0, False)


# --- session ---------------------------------------------------------------


def test_plays_the_game_from_the_start(session):
    run_until(session, idle)
    assert (session.state.room, session.state.hero) == ("pokoj", (42, 135))
    assert session.frame_time == 1 / 50


def test_starts_in_the_chosen_room(session):
    session.restart("sien")
    run_until(session, idle)
    assert session.state.room == "sien"
    x, y = session.state.hero
    assert contains(session.project.rooms["sien"].walk, (x // 4, y // 8))


def test_short_press_reaches_the_game(session):
    run_until(session, idle)
    session.keys.press("down")  # to the floor
    for _ in range(40):
        session.step()
    session.keys.release("down")
    session.step()
    x = session.state.hero[0]
    session.keys.press("fire")
    session.keys.release("fire")
    run_until(session, lambda state: state.hero[0] != x)


def test_release_all_stops_the_cursor(session):
    run_until(session, idle)
    session.keys.press("right")
    for _ in range(20):
        session.step()
    session.keys.release_all()
    column = session.step().state[abi.STATE["CUR_X"] - abi.STATE["FLAGS"]]
    for _ in range(10):
        frame = session.step()
    assert frame.state[abi.STATE["CUR_X"] - abi.STATE["FLAGS"]] == column > 80


def test_paused_game_stands_still(session):
    run_until(session, idle)
    session.keys.press("right")
    session.paused = True
    before = session.step()
    assert all(session.step() == before for _ in range(20))


def test_ntsc_runs_at_60_frames(session):
    session.pal = False
    session.restart()
    run_until(session, idle)
    assert session.frame_time == 1 / 60


def test_failed_restart_keeps_the_old_game(session, mini):
    run_until(session, idle)
    good = (mini / ROOM).read_text(encoding="utf-8")
    (mini / ROOM).write_text("{", encoding="utf-8")
    with pytest.raises(ProjectError):
        session.restart("sien")
    session.step()
    assert idle(session.state) and session.state.room == "pokoj"
    (mini / ROOM).write_text(good, encoding="utf-8")
    session.restart("sien")
    run_until(session, idle)
    assert session.state.room == "sien"


def test_unknown_start_room_is_a_project_error(session):
    with pytest.raises(ProjectError, match="piwnica"):
        session.restart("piwnica")


def test_preview_leaves_the_released_game_alone(session, mini):
    assert not (mini / "build/mini.xex").exists()


def test_restart_and_close_end_the_emulator(session):
    first = session.emulator._process
    session.restart()
    assert not first.is_alive()
    second = session.emulator._process
    session.close()
    assert not second.is_alive()
    with pytest.raises(EmulatorError):
        session.step()


def test_restart_after_the_emulator_died(session):
    session.emulator._process.kill()
    session.emulator._process.join()
    with pytest.raises(EmulatorError):
        session.step()
    session.restart()
    run_until(session, idle)


def test_restart_skips_the_boot_but_not_the_first_script(session, mini):
    edit_json(mini / ROOM, lambda r: r.update(on_enter=[{"wait": 60}, {"set_flag": "ok"}]))
    session.restart()
    session.step()
    assert not session.state.flags["ok"]
    run_until(session, lambda state: state.flags["ok"], limit=100)
