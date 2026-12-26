"""The check of the whole game in the background of the editor."""

import multiprocessing
import time

import pytest
from PySide6.QtCore import QElapsedTimer
from PySide6.QtWidgets import QApplication

from adventure_studio.analysis import Analysis
from adventure_studio.editor.games import EXAMPLE
from adventure_studio.editor.window import LONG_CHECK
from conftest import ROOM, edit_json
from test_editor import app, make_window, undo, window  # noqa: F401


def wait_until(condition, limit=20000):
    clock = QElapsedTimer()
    clock.start()
    while not condition():
        assert clock.elapsed() < limit, "za długo"
        QApplication.processEvents()
        time.sleep(0.005)


def problems(window):
    return [window.problem_list.item(n).text() for n in range(window.problem_list.count())]


def checked(window):
    """Skip the delay and wait for the result."""
    window.check_problems()
    window.analysis_clock.setInterval(0)
    if window.analysis is None:
        window.analysis_clock.start()
    wait_until(lambda: window.analysis is not None)


def test_result_arrives_without_blocking_the_window(make_window):
    window = make_window(EXAMPLE)
    assert problems(window)[0] == "Brak błędów. Sprawdzam, czy grę da się ukończyć…"
    started = time.monotonic()
    wait_until(lambda: window.analyst.busy)  # by itself, after the delay
    before = time.monotonic()
    QApplication.processEvents()
    assert time.monotonic() - before < 0.5 and before - started > 0.5
    wait_until(lambda: window.analysis is not None)
    assert problems(window)[0] == "Brak błędów. Grę da się ukończyć (liczba kroków: 7)"
    assert not window.analyst.busy


def test_a_change_restarts_the_check(window, monkeypatch):
    started = []
    monkeypatch.setattr(window.analyst, "start", lambda project, *limits: started.append(project))
    window.check_problems()
    window.analysis_clock.timeout.emit()
    old = window.checked
    window.document.create("flags", "nowa", None)
    window._analysed(Analysis(endings={"stary wynik": []}))
    assert window.analysis is None  # it was about the game before the change
    window.check_problems()
    window.analysis_clock.timeout.emit()
    assert started == [old, window.document.project]


def test_the_same_game_is_not_checked_twice(window):
    checked(window)
    result = window.analysis
    window.check_problems()
    assert window.analysis is result and not window.analysis_clock.isActive()


def test_closing_the_window_ends_the_process(window):
    window.analysis_clock.stop()
    window.check_problems()
    window.analyst.start(window.document.project)
    process = window.analyst._process
    pid = process.pid
    assert pid in [child.pid for child in multiprocessing.active_children()]
    window.close()
    assert pid not in [child.pid for child in multiprocessing.active_children()] and not window.analyst.busy
    assert not window.analysis_clock.isActive()


def test_a_process_that_fails_is_noticed(window):
    window.check_problems()
    window.analysis_clock.stop()
    window.analyst.start(window.document.project)
    window.analyst._process.terminate()
    wait_until(lambda: window.analysis is not None)
    assert "Nie znaleziono" in problems(window)[0] and "niepełny" in problems(window)[0]


def test_warnings_follow_the_summary(window, mini):
    checked(window)
    found = problems(window)
    assert found[0] == "Brak błędów. Gry nie da się ukończyć"
    assert found[1:] and all(text.startswith("Ostrzeżenie: ") for text in found[1:])
    edit_json(mini / ROOM, lambda r: r["hotspots"][0].update(stand=[3, 2]))
    window._load_disk_changes()
    window.check_problems()
    assert window.analysis is None and not window.analysis_clock.isActive()
    assert len(problems(window)) == 1 and "drzwi" in problems(window)[0]
    window.open_element("game", "Sprawdzenie gry")
    assert "poprawić błędy" in window.game_view.check.summary.text()


def test_check_page(make_window):
    window = make_window(EXAMPLE)
    checked(window)
    window.open_element("game", "Sprawdzenie gry")
    page = window.game_view.check
    assert page.summary.text() == "Grę da się ukończyć (liczba kroków: 7)" and not page.more.isVisible()
    ending = page.steps.topLevelItem(0)
    assert page.steps.topLevelItemCount() == 1 and ending.childCount() == 7
    assert ending.child(3).text(0) == "4. podworze: Użyj Lina – Studnia"
    page.steps.itemDoubleClicked.emit(ending.child(3), 0)
    assert window.current == ("rooms", "podworze") and window.rules_view.place == "studnia"


def test_dead_ends_are_shown(window, mini):
    edit_json(mini / ROOM, lambda r: r["hotspots"][0].update(rules=[
        {"verb": "Użyj", "item": "klucz", "do": [{"end_game": "Koniec."}]},
        {"verb": "Popchnij", "do": [{"remove_item": "klucz"}]}]))
    window._load_disk_changes()
    checked(window)
    assert "Ślepy zaułek" in window.game_view.check.steps.topLevelItem(1).text(0)
    warning = next(n for n, text in enumerate(problems(window)) if "nie da się już ukończyć" in text)
    window._open_problem(window.problem_list.item(warning))
    assert window.rules_view.isVisible() and window.rules_view.place == "drzwi"


def test_incomplete_result_offers_a_longer_check(window, monkeypatch):
    checked(window)
    window._analysed(Analysis(states=300000))
    window.open_element("game", "Sprawdzenie gry")
    page = window.game_view.check
    assert "niepełny" in page.summary.text() and page.more.isVisible()
    limits = []
    monkeypatch.setattr(window.analyst, "start", lambda project, *more: limits.append(more))
    page.more.click()
    assert limits == [LONG_CHECK] == [(60.0, 1_500_000)] and "Sprawdzam" in page.summary.text()


@pytest.mark.parametrize("file, change, page", [
    ("project.yaml/items", lambda items: items["klucz"].update(start="nic"), "Przedmioty"),
    ("project.yaml/texts", lambda texts: texts["defaults"].pop("Daj"), "Teksty"),
    ("project.yaml", lambda config: config["hero"].update(walk="nic"), "Ustawienia")])
def test_a_problem_of_the_whole_game_opens_its_page(window, mini, file, change, page):
    edit_json(mini / file, change)
    window._load_disk_changes()
    window.check_problems()
    window._open_problem(window.problem_list.item(0))
    assert window.current == ("game", page)


def test_a_change_taken_back_at_once_is_checked_again(window):
    """The result came in between and was dropped."""
    window.check_problems()
    window.analysis_clock.stop()
    window.document.create("flags", "nowa", None)
    window._analysed(Analysis(states=1))
    window.document.undo()
    window.check_problems()
    assert window.analysis is None and window.analysis_clock.isActive()
