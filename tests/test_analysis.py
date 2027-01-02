"""Can the game be finished, and what looks like a mistake in it."""

import json
import shutil
import time
from pathlib import Path

import pytest

from adventure_studio.analysis import analyse, describe_move, warnings
from adventure_studio.builder import build
from adventure_studio.cli import main
from adventure_studio.model import load_project
from adventure_studio.player import Player
from conftest import ROOM, edit_json, list_files
from test_game_rules import HALL, make_move, questions, settle

WIEZA = Path(__file__).parents[1] / "examples/wieza"
YARD = "rooms/podworze.json"
CURSOR_COLOR = [(f"rooms/{name}.json", "shared_color") for name in ("karczma", "podworze", "wieza")]  # it is on purpose
END = {"end_game": "Koniec."}


@pytest.fixture
def wieza(tmp_path):
    return shutil.copytree(WIEZA, tmp_path / "wieza", ignore=shutil.ignore_patterns("build"))


def door(root, *rules):
    edit_json(root / ROOM, lambda r: r["hotspots"][0].update(rules=list(rules)))


def test_the_example_can_be_finished(wieza):
    project = load_project(wieza)
    result = analyse(project)
    (text, moves), = result.endings.items()
    assert text.endswith("KONIEC") and len(moves) == 7
    assert result.complete and not result.dead_ends and not result.loops
    assert result.rooms == {"karczma", "podworze", "wieza"}
    assert [(p.file, p.item) for p in warnings(project, result)] == CURSOR_COLOR


def test_the_walkthrough_works_in_the_engine(wieza):
    project = load_project(wieza)
    moves, = analyse(project).endings.values()
    with Player(build(wieza), project) as player:
        settle(player)
        assert [make_move(player, move) for move in moves] == ["IDLE"] * 6 + ["ENDED"]


def test_describe_move(wieza):
    project = load_project(wieza)
    moves, = analyse(project).endings.values()
    assert describe_move(moves[0], project) == "karczma: Weź – Lina"
    assert describe_move(moves[1], project) == "karczma: Mów – Karczmarz (odpowiedzi: 1, 1)"
    assert describe_move(moves[3], project) == "podworze: Użyj Lina – Studnia"


def test_lost_rope_is_a_dead_end(wieza):
    def lose(room):
        well = next(spot for spot in room["hotspots"] if spot["id"] == "studnia")
        next(rule for rule in well["rules"] if rule.get("item") and "if" not in rule)["do"].append({"remove_item": "lina"})

    edit_json(wieza / YARD, lose)
    project = load_project(wieza)
    result = analyse(project)
    moves, = result.dead_ends
    assert len(moves) == 3 and moves[-1][:4] == ("podworze", "studnia", "Użyj", "lina")
    assert len(result.endings) == 1
    problem, *others = warnings(project, result)
    assert [(p.file, p.item) for p in others] == CURSOR_COLOR
    assert (problem.file, problem.item) == (YARD, "studnia") and "nie da się już ukończyć" in problem.message


def test_unfinished_game(mini):
    project = load_project(mini)
    result = analyse(project)
    assert result.complete and not result.endings and not result.dead_ends
    assert [p.message for p in warnings(project, result) if "ukończyć" in p.message] == ["gry nie da się ukończyć"]


def test_a_loop_is_reported(mini):
    door(mini, {"verb": "Otwórz", "do": [{"dialog": "rozmowa"}]}, {"verb": "Użyj", "do": [END]})
    edit_json(mini / "dialogs/rozmowa.json", lambda d: d.update(nodes={
        "a": {"text": "Tak?", "options": [{"text": "Tak.", "next": "a"}]}}))
    project = load_project(mini)
    result = analyse(project)
    assert [moves[-1].verb for moves in result.loops] == ["Otwórz"]
    assert [p.item for p in warnings(project, result) if "utknie" in p.message] == ["drzwi"]


def test_state_limit(wieza):
    project = load_project(wieza)
    result = analyse(project, max_states=5)
    assert not result.complete and result.states <= 5
    assert [(p.file, p.item) for p in warnings(project, result)] == CURSOR_COLOR


def test_many_parallel_puzzles(mini):
    """More states than can be looked through, but any order of moves ends the game."""
    flags = [f"f{chain}_{step}" for chain in range(8) for step in range(3)]
    edit_json(mini / "project.yaml", lambda c: c.update(flags=[*c["flags"], *flags]))
    ends = [f"f{chain}_2" for chain in range(8)]
    door(mini,
         {"verb": "Zamknij", "if": [{"flag": flag} for flag in ends], "do": [END]})

    def spots(room):
        for chain in range(8):
            rules = [{"verb": "Użyj", "if": [{"not_flag": f"f{chain}_{step}"}], "do": [{"set_flag": f"f{chain}_{step}"}]}
                     for step in range(3)]
            room["hotspots"].append({"id": f"z{chain}", "name": "Z", "rect": [10 + chain, 2, 10 + chain, 3],
                                     "stand": [10, 16], "facing": "left", "rules": rules})

    edit_json(mini / ROOM, spots)
    project, started = load_project(mini), time.monotonic()
    result = analyse(project, seconds=2)
    assert time.monotonic() - started < 6
    assert result.endings and not result.complete


def test_flags_nobody_reads_do_not_multiply_states(mini):
    before = analyse(load_project(mini)).states
    extra = [f"f{n}" for n in range(20)]
    edit_json(mini / "project.yaml", lambda c: c["flags"].extend(extra))
    edit_json(mini / ROOM, lambda r: r["hotspots"].extend(
        {"id": flag, "name": "F", "rect": [n + 8, 2, n + 8, 3], "stand": [10, 16], "facing": "left",
         "rules": [{"verb": "Użyj", "do": [{"set_flag": flag}]}]} for n, flag in enumerate(extra[:12])))
    result = analyse(load_project(mini))
    assert result.states == before and result.complete


# --- warnings --------------------------------------------------------------


def found(root) -> set[tuple[str, str]]:
    project = load_project(root)
    return {(problem.file, problem.item) for problem in warnings(project, analyse(project))}


@pytest.fixture
def good(mini):
    """A game without warnings."""
    door(mini, {"verb": "Użyj", "item": "klucz", "do": [END]})
    assert found(mini) == set()
    return mini


def test_cursor_colour_in_the_background(good):
    edit_json(good / "prefabs/sciana.json", lambda p: p["tiles"][0].__setitem__(0, 1 | 128))
    glyphs = bytearray((good / "charsets/a.fnt").read_bytes())
    glyphs[8:16] = b"\x03" * 8
    (good / "charsets/a.fnt").write_bytes(glyphs)
    assert found(good) == {(ROOM, "shared_color"), (HALL, "shared_color")}


def test_unused_item(good):
    edit_json(good / "project.yaml/items", lambda items: items.update(but={"name": "But", "start": None}))
    assert found(good) == {("project.yaml/items", "but")}


def test_unreachable_room(good):
    (good / "rooms/loch.json").write_text((good / HALL).read_text(encoding="utf-8"), encoding="utf-8")
    list_files(good)
    assert found(good) == {("rooms/loch.json", "")}


def test_rule_that_never_runs(good):
    edit_json(good / ROOM, lambda r: r["hotspots"][0]["rules"].append(
        {"verb": "Użyj", "item": "klucz", "do": [{"say": "Nigdy."}]}))
    project = load_project(good)
    problem, = warnings(project, analyse(project))
    assert (problem.file, problem.item) == (ROOM, "drzwi") and "reguła 2" in problem.message


def test_hotspot_without_rules_outside_the_walk_areas(good):
    edit_json(good / HALL, lambda r: r["hotspots"].append(
        {"id": "obraz", "name": "Obraz", "rect": [20, 2, 21, 3], "stand": [20, 2], "facing": "left"}))
    assert found(good) == {(HALL, "obraz")}


def test_separate_walk_areas(good):
    edit_json(good / HALL, lambda r: r.update(walk=[[2, 14, 10, 17], [20, 14, 30, 17]]))
    assert found(good) == set()  # everything was looked at, and nothing is on the other side
    assert [(p.file, p.item) for p in warnings(load_project(good), None)] == [(HALL, "walk")]
    edit_json(good / HALL, lambda r: r.update(walk=[[2, 14, 10, 17], [11, 14, 30, 17]]))
    assert warnings(load_project(good), None) == []


def test_warnings_without_an_analysis(good):
    (good / "rooms/loch.json").write_text((good / HALL).read_text(encoding="utf-8"), encoding="utf-8")
    list_files(good)
    assert warnings(load_project(good), None) == []


# --- the command -----------------------------------------------------------


def test_check_command(wieza, good, mini, capsys):
    assert main(["check", str(wieza)]) == 0
    out = capsys.readouterr().out
    assert "Grę da się ukończyć" in out and "7. wieza: Użyj – Latarnia" in out
    door(mini)
    assert main(["check", str(mini)]) == 1
    assert "gry nie da się ukończyć" in capsys.readouterr().out
    edit_json(mini / "project.yaml", lambda c: c["start"].update(room="nigdzie"))
    assert main(["check", str(mini)]) == 1
    assert "nigdzie" in capsys.readouterr().err
    edit_json(mini / "project.yaml", lambda c: c.update(items=[1]))
    assert main(["check", str(mini)]) == 1


def test_an_item_with_a_verb_that_takes_none(mini, capsys):
    door(mini, {"verb": "Otwórz", "item": "klucz", "do": [END]})
    project = load_project(mini)
    result = analyse(project)
    assert result.complete and not result.endings
    for known in (None, result):  # also before the search ends
        texts = [warning.message for warning in warnings(project, known) if warning.item == "drzwi"]
        assert texts == ["reguła 1 nigdy nie działa: przedmiotu można użyć tylko z czasownikami „Użyj” i „Daj”"]
    assert main(["check", str(mini)]) == 1
    capsys.readouterr()


def test_a_long_conversation_keeps_to_the_time_limit(mini):
    questions(mini, 6, 3)
    door(mini, {"verb": "Otwórz", "do": [{"dialog": "rozmowa"}, END]})
    started = time.monotonic()
    result = analyse(load_project(mini), seconds=1)
    assert time.monotonic() - started < 1.5
    assert not result.complete and not result.dead_ends


def test_a_long_conversation_at_the_very_start(mini):
    questions(mini, 6, 3)
    edit_json(mini / ROOM, lambda r: r.update(on_enter=[{"dialog": "rozmowa"}]))
    started = time.monotonic()
    result = analyse(load_project(mini), seconds=0.5)
    assert time.monotonic() - started < 1 and not result.complete


def test_an_ending_called_like_a_room(good):
    ending = {"end_game": "sien"}
    door(good, {"verb": "Otwórz", "do": [{"dialog": "rozmowa"}]})
    edit_json(good / "dialogs/rozmowa.json", lambda d: d.update(nodes={"a": {"text": "Co teraz?", "options": [
        {"text": "Wyjdź.", "do": [{"goto_room": {"room": "sien", "at": [10, 15]}}]}, {"text": "Koniec.", "do": [ending]}]}}))
    assert list(analyse(load_project(good)).endings) == ["sien"]


def test_cursor_colour_in_an_object(good):
    glyphs = bytearray((good / "charsets/a.fnt").read_bytes())
    glyphs[8:16] = b"\x03" * 8
    (good / "charsets/a.fnt").write_bytes(glyphs)
    (good / "prefabs/lampa.json").write_text(
        '{"charset": "a", "width": 1, "height": 1, "tiles": [[129]]}', encoding="utf-8")
    list_files(good)
    edit_json(good / HALL, lambda r: r.update(objects=[
        {"id": "lampa", "at": [20, 2], "states": [{"prefab": "lampa", "if": [{"flag": "otwarte"}]}]}]))
    assert found(good) == {(HALL, "shared_color")}


def test_cursor_in_the_colour_of_the_background(good):
    edit_json(good / HALL, lambda r: r.update(shared_color=1))  # the lowest bit does not count
    problem, = warnings(load_project(good), None)
    assert (problem.file, problem.item) == (HALL, "shared_color") and "nie widać" in problem.message


def test_a_node_with_too_many_answers_at_once(good):
    options = [{"text": "Tak."}] * 4 + [{"text": "Nie.", "if": [{"flag": "otwarte"}]}]
    edit_json(good / "dialogs/rozmowa.json", lambda d: d.update(room="sien", start="a", nodes={"a": {"text": "No?", "options": options}}))
    edit_json(good / HALL, lambda r: r.update(on_enter=[{"dialog": "rozmowa"}]))
    crowded = lambda: [(p.file, p.item) for p in warnings(load_project(good), analyse(load_project(good)))
                       if "4 odpowiedzi" in p.message]
    assert crowded() == []
    options[4].pop("if")
    edit_json(good / "dialogs/rozmowa.json", lambda d: d["nodes"]["a"].update(options=options))
    assert crowded() == [("dialogs/rozmowa.json", "a")]


def test_colours_of_the_panel(good):
    edit_json(good / "project.yaml", lambda c: c.update(panel={"back": 0x3A, "text": 12}))
    problem, = warnings(load_project(good), None)
    assert (problem.file, problem.item) == ("project.yaml", "panel") and "liter" in problem.message
    edit_json(good / "project.yaml", lambda c: c.update(panel={"back": 0x0F, "text": 2}))  # as the cursor, 14
    assert [(p.file, p.item) for p in warnings(load_project(good), None)] == [(ROOM, "shared_color"), (HALL, "shared_color")]


def test_a_place_behind_a_river(good):
    """The way to the end leads through the other bank, which has its own entrance."""
    edit_json(good / HALL, lambda r: r.update(walk=[[2, 14, 10, 17], [20, 14, 30, 17]]))
    edit_json(good / HALL, lambda r: r["hotspots"].append(
        {"id": "wieza", "name": "Wieża", "rect": [25, 5, 26, 13], "stand": [25, 15], "facing": "left",
         "rules": [{"verb": "Otwórz", "do": [{"end_game": "Koniec."}]}]}))
    project = load_project(good)
    assert found(good) == {(HALL, "wieza")}
    assert (HALL, "walk") in {(p.file, p.item) for p in warnings(project, None)}
    edit_json(good / ROOM, lambda r: r["hotspots"][2]["rules"].append(
        {"verb": "Mów", "do": [{"goto_room": {"room": "sien", "at": [22, 16]}}]}))
    edit_json(good / ROOM, lambda r: r["hotspots"][2]["rules"].reverse())
    assert (HALL, "wieza") not in found(good)


def test_a_script_that_walks_across_a_river(good):
    edit_json(good / HALL, lambda r: r.update(walk=[[2, 14, 10, 17], [20, 14, 30, 17]]))
    assert (HALL, "walk") not in found(good)
    edit_json(good / HALL, lambda r: r.update(on_enter=[{"walk": [25, 15]}]))
    assert (HALL, "walk") in found(good)
