"""Memory report and export to .xex in the editor."""

import json
import random

import pytest

from adventure_studio.builder import build
from adventure_studio.editor.games import EXAMPLE
from conftest import ROOM, edit_json, list_files
from test_analyst import wait_until
from test_editor import app, make_window, undo, window  # noqa: F401
from test_sound import add_sound, step


def memory(window):  # noqa: F811
    window.open_element("game", "Pamięć")
    page = window.game_view.memory
    page.count.click()
    wait_until(lambda: page.count.isEnabled())
    return page


def rows(page) -> dict[str, dict[str, int]]:
    """Bytes by group and element; the group's own number is under an empty name."""
    found = {}
    for number in range(page.table.topLevelItemCount()):
        top = page.table.topLevelItem(number)
        found[top.text(0)] = {"": int(top.text(1))} | {
            top.child(n).text(0): int(top.child(n).text(1)) for n in range(top.childCount())}
    return found


def test_memory_page(window, mini):  # noqa: F811
    add_sound(mini, "gong", step())
    edit_json(mini / ROOM, lambda r: r.update(on_enter=[{"sound": "gong"}]))
    window._load_disk_changes()
    page, report = memory(window), build(mini).report
    found = rows(page)
    assert found["Lokacje"] == {"": sum(report.rooms.values()), **report.rooms}
    assert found["Zestawy znaków"] == {"": report.charsets["a"], "a": report.charsets["a"]}
    assert found["Dźwięki"] == {"": 6, "gong": 6}
    assert found["Dane wspólne"] == {"": report.shared} and found["Silnik"] == {"": report.engine}
    assert f"Wolne: {report.data_free} B" in page.summary.text()
    assert sum(group[""] for name, group in found.items() if name != "Silnik") == report.data_used


def test_memory_page_counts_what_is_in_the_editor(window, mini):  # noqa: F811
    before = rows(memory(window))["Lokacje"]["pokoj"]
    room = window.document.project.rooms["pokoj"]
    spots = [room.hotspots[0].model_copy(update={"name": "Bardzo długa nazwa zupełnie innych drzwi"[:38]}), *room.hotspots[1:]]
    window.apply("nazwa", {ROOM: room.model_copy(update={"hotspots": spots})})
    page = window.game_view.memory
    assert "nieaktualny" in page.summary.text()
    assert rows(memory(window))["Lokacje"]["pokoj"] > before
    assert window.document.changed_files() == {ROOM}


def test_memory_page_when_the_game_does_not_fit(window, mini):  # noqa: F811
    noise = random.Random(1)
    like = json.loads((mini / ROOM).read_text(encoding="utf-8")) | {"map": [], "objects": []}
    for number in range(40):
        (mini / f"charsets/z{number:02}.fnt").write_bytes(noise.randbytes(1024))
        (mini / f"rooms/r{number:02}.json").write_text(json.dumps(
            like | {"bands": [f"t{number:02}"]}), encoding="utf-8")
        (mini / f"prefabs/t{number:02}.json").write_text(json.dumps(
            {"charset": f"z{number:02}", "colors": [0, 2, 4, 6], "width": 40, "height": 18, "tiles": [[0] * 40] * 18}),
            encoding="utf-8")
    list_files(mini)
    window._load_disk_changes()
    window.open_element("game", "Pamięć")
    page = window.game_view.memory
    page.count.click()
    wait_until(lambda: page.count.isEnabled(), 100000)
    assert "Brakuje" in page.summary.text() and len(rows(page)["Zestawy znaków"]) == 42


def test_memory_page_with_errors(window, mini):  # noqa: F811
    edit_json(mini / ROOM, lambda r: r.update(bands=["brak"]))
    window._load_disk_changes()
    assert "Nie da się policzyć" in memory(window).summary.text() and "brak" in window.game_view.memory.summary.text()


def test_export(window, mini, tmp_path):  # noqa: F811
    window.document.create("flags", "nowa", None)
    target = tmp_path / "Moja gra.xex"
    window.ask_export = lambda name: target
    window.export_action.trigger()
    wait_until(lambda: window.export_action.isEnabled())
    assert window.document.changed_files() == set()  # exporting saves, like F5
    assert target.read_bytes() == build(mini).xex.read_bytes()
    assert "Moja gra.xex" in window.statusBar().currentMessage() and window.told == []


def test_export_can_be_given_up(window):  # noqa: F811
    window.ask_export = lambda name: None
    window.document.create("flags", "nowa", None)
    window.export_action.trigger()
    assert window.document.changed_files() == {"project.yaml"} and window.export_action.isEnabled()


def test_export_with_errors(window, mini, tmp_path):  # noqa: F811
    window.ask_export = lambda name: tmp_path / "gra.xex"
    edit_json(mini / ROOM, lambda r: r.update(bands=["brak"]))
    window._load_disk_changes()
    window.export_action.trigger()
    assert "brak" in window.told[-1] and not (tmp_path / "gra.xex").exists()


def test_export_to_a_place_that_cannot_be_written(window, tmp_path):  # noqa: F811
    (tmp_path / "plik").touch()
    window.ask_export = lambda name: tmp_path / "plik/gra.xex"
    window.export_action.trigger()
    wait_until(lambda: window.export_action.isEnabled())
    assert "Nie udało się" in window.told[-1]


def test_closing_ends_the_counting(make_window, tmp_path):  # noqa: F811
    window = make_window(EXAMPLE)
    window.open_element("game", "Pamięć")
    window.game_view.memory.count.click()
    process = window.builder._process
    window.close()
    assert not window.builder.busy
    with pytest.raises(ValueError):
        process.is_alive()  # it was closed


def test_export_over_the_built_file(window, mini):  # noqa: F811
    window.ask_export = lambda name: mini / "build/mini.xex"
    window.export_action.trigger()
    wait_until(lambda: window.export_action.isEnabled())
    assert window.told == [] and (mini / "build/mini.xex").read_bytes()[:2] == b"\xff\xff"


def test_closing_does_not_drop_an_export_without_a_word(make_window, tmp_path):  # noqa: F811
    window, target, answers = make_window(EXAMPLE), tmp_path / "gra.xex", ["wait"]
    window.ask_export, window.ask_export_end = lambda name: target, lambda: answers.pop()
    window.export_action.trigger()
    assert not window.close() and answers == [] and window.builder.busy
    wait_until(lambda: window.export_action.isEnabled(), limit=100000)
    assert target.exists() and window.close()


def test_an_export_can_be_dropped(make_window, tmp_path):  # noqa: F811
    window, target = make_window(EXAMPLE), tmp_path / "gra.xex"
    target.write_bytes(b"stara")
    window.ask_export, window.ask_export_end = lambda name: target, lambda: "drop"
    window.export_action.trigger()
    assert window.close() and not window.builder.busy and target.read_bytes() == b"stara"


def test_counting_leaves_nothing_outside_the_game(window, mini, tmp_path, monkeypatch):  # noqa: F811
    (tmp_path / "tmp").mkdir()
    monkeypatch.setenv("TMPDIR", str(tmp_path / "tmp"))
    window.open_element("game", "Pamięć")
    window.game_view.memory.count.click()
    wait_until(lambda: (mini / "build/pamiec/engine").exists())
    window.builder.stop()
    assert list((tmp_path / "tmp").iterdir()) == []
