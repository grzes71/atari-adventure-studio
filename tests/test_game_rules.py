"""The game rules in Python, and the same moves made in the real engine."""

import random
import time
from pathlib import Path

import pytest

from adventure_studio import abi
from adventure_studio.builder import build
from adventure_studio.model import ProjectError, load_project
from adventure_studio.player import Player
from adventure_studio.rules import INVENTORY, Game, OutOfTime, State
from conftest import ROOM, edit_json, list_files

WIEZA = Path(__file__).parents[1] / "examples/wieza"
DIALOG = "dialogs/rozmowa.json"
HALL = "rooms/sien.json"


@pytest.fixture
def game(mini):
    """The smallest project with other rules of its door."""

    def make(rules=None, room=None, hall=None, nodes=None, do=None) -> Game:
        if do is not None:
            rules = [{"verb": "Otwórz", "do": do}]
        if rules is not None:
            edit_json(mini / ROOM, lambda r: r["hotspots"][0].update(rules=rules))
        for file, change in ((ROOM, room), (HALL, hall)):
            if change:
                edit_json(mini / file, change)
        if nodes:
            edit_json(mini / DIALOG, lambda d: d.update(start="a", nodes=nodes))
        return Game(load_project(mini), only_read=False)

    return make


def state(room="pokoj", flags=(), licznik=0, klucz: str | None = "pokoj") -> State:
    return State(room, frozenset(flags), (licznik,), (klucz,))


def questions(root, nodes: int, each: int) -> None:
    """A conversation with questions that can be asked once, in any order: 2 ** (nodes * each) states."""
    flags = [f"t{number}" for number in range(nodes * each)]
    edit_json(root / "project.yaml", lambda c: c["flags"].extend(flags))
    edit_json(root / DIALOG, lambda d: d.update(start="n0", nodes={f"n{node}": {"text": "Tak?", "options": [
        *({"text": flag, "if": [{"not_flag": flag}], "do": [{"set_flag": flag}], "next": f"n{node}"}
          for flag in flags[node * each : (node + 1) * each]),
        {"text": "Dalej.", **({"next": f"n{node + 1}"} if node + 1 < nodes else {})}]} for node in range(nodes)}))


def steps(game, at, hotspot="drzwi"):
    return [step for step in game.moves(at) if step.move.hotspot == hotspot]


def results(game, at=state(), hotspot="drzwi"):
    return {step.state for step in steps(game, at, hotspot)}


@pytest.mark.parametrize(
    "condition, good, bad",
    [
        ({"flag": "ok"}, state(flags=["ok"]), state()),
        ({"not_flag": "ok"}, state(), state(flags=["ok"])),
        ({"var_eq": ["licznik", 3]}, state(licznik=3), state(licznik=4)),
        ({"var_gt": ["licznik", 3]}, state(licznik=4), state(licznik=3)),
        ({"has_item": "klucz"}, state(klucz=INVENTORY), state(klucz="pokoj")),
        ({"item_here": "klucz"}, state(klucz="pokoj"), state(klucz="sien")),
    ],
)
def test_conditions(game, condition, good, bad):
    rules = game([{"verb": "Otwórz", "if": [condition], "do": [{"say": "Tak."}]}])
    assert len(steps(rules, good)) == 1
    assert steps(rules, bad) == []


@pytest.mark.parametrize(
    "do, result",
    [
        ([{"set_flag": "ok"}], state(flags=["ok"])),
        ([{"set_flag": "ok"}, {"clear_flag": "ok"}], state()),
        ([{"set_var": ["licznik", 250]}, {"add_var": ["licznik", 10]}], state(licznik=255)),
        ([{"set_var": ["licznik", 3]}, {"add_var": ["licznik", -5]}], state(licznik=0)),
        ([{"set_var": ["licznik", 200]}, {"add_var": ["licznik", -128]}], state(licznik=72)),
        ([{"take": "klucz"}], state(klucz=INVENTORY)),
        ([{"take": "klucz"}, {"drop": "klucz"}], state()),
        ([{"remove_item": "klucz"}], state(klucz=None)),
        ([{"say": "Nic."}, {"wait": 1}, {"walk": [10, 16]}, {"anim": {"actor": 0, "anim": "walk-right"}}], state()),
        ([{"if": [{"flag": "ok"}], "then": [{"set_flag": "otwarte"}], "else": [{"set_flag": "ok"}]}],
         state(flags=["ok"])),
    ],
)
def test_actions_change_the_state(game, do, result):
    assert results(game(do=do)) == {result}


def test_first_matching_rule_wins(game):
    rules = game([{"verb": "Otwórz", "if": [{"flag": "ok"}], "do": [{"take": "klucz"}]},
                  {"verb": "Otwórz", "do": [{"set_flag": "ok"}]},
                  {"verb": "Otwórz", "do": [{"set_flag": "otwarte"}]}])
    assert results(rules) == {state(flags=["ok"])}
    assert results(rules, state(flags=["ok"])) == {state(flags=["ok"], klucz=INVENTORY)}
    assert [step.rule for step in steps(rules, state())] == [1]


def test_look_is_not_any_verb(game):
    rules = game([{"verb": None, "do": [{"set_flag": "ok"}]}, {"verb": "Patrz", "do": [{"set_flag": "otwarte"}]}])
    assert {(step.move.verb == "Patrz", step.rule) for step in steps(rules, state())} == {(False, 0), (True, 1)}


def test_a_held_item_needs_a_rule_with_it(game):
    held = state(klucz=INVENTORY)
    exact = game([{"verb": "Użyj", "item": "klucz", "do": [{"set_flag": "ok"}]},
                  {"verb": "Użyj", "do": [{"set_flag": "otwarte"}]}])
    assert [(step.move.item, step.rule) for step in steps(exact, held)] == [(None, 1), ("klucz", 0)]
    assert [step.rule for step in steps(exact, state())] == [1]
    # all verbs answer without an item, so only a held item reaches the last rule
    verbs = [{"verb": verb, "do": [{"say": "Nie."}]} for verb in exact.project.config.verbs]
    shadowed = game([*verbs, {"verb": None, "do": [{"set_flag": "ok"}]}])
    assert state(flags=["ok"]) not in results(shadowed)
    assert state(flags=["ok"], klucz=INVENTORY) in results(shadowed, held)


def test_hotspot_with_false_condition_is_skipped(game):
    def shut(room):
        room["hotspots"][0]["if"] = [{"flag": "ok"}]

    rules = game(room=shut)
    assert steps(rules, state()) == [] and len(steps(rules, state(flags=["ok"]))) == 1


def test_covered_hotspot_cannot_be_clicked(game):
    def cover(room):
        spot = room["hotspots"][0]
        room["hotspots"].insert(0, {**spot, "id": "zaslona", "rect": [3, 9, 7, 14], "if": [{"not_flag": "ok"}]})

    rules = game(room=cover)
    assert steps(rules, state()) == [] and len(steps(rules, state(flags=["ok"]))) == 1


def test_goto_room_ends_the_script(game):
    def leaving(room):
        room["on_exit"] = [{"if": [{"item_here": "klucz"}], "then": [{"set_var": ["licznik", 1]}]}]

    def entering(room):
        room["on_enter"] = [{"if": [{"var_eq": ["licznik", 1]}], "then": [{"add_var": ["licznik", 5]}]}]

    rules = game(room=leaving, hall=entering,
                 do=[{"goto_room": {"room": "sien", "at": [5, 16]}}, {"set_flag": "ok"}])
    assert results(rules) == {state("sien", licznik=6)}


def test_start_runs_the_entry_script(game):
    rules = game(room=lambda r: r.update(on_enter=[{"set_flag": "ok"}]))
    assert [(step.move, step.state) for step in rules.start()] == [(None, state(flags=["ok"]))]


def test_end_game(game):
    step, = steps(game(do=[{"set_flag": "ok"}, {"end_game": "Koniec."}, {"clear_flag": "ok"}]), state())
    assert step.state is None and step.ending == "Koniec."


def test_dialog_paths():
    rules = Game(load_project(WIEZA))
    start = rules.start()[0].state
    talks = {step.state: step.move.options for step in steps(rules, start, "karczmarz") if step.move.verb == "Mów"}
    assert {("wie_o_studni" in after.flags): options for after, options in talks.items()} == {
        True: (0, 0), False: (2,)}
    knows = next(after for after in talks if "wie_o_studni" in after.flags)
    again = [step.move.options for step in steps(rules, knows, "karczmarz") if step.move.verb == "Mów"]
    assert again == [(2,)]  # one of the two questions about the key is hidden


def test_an_option_that_leaves_ends_the_dialog(game):
    nodes = {"a": {"text": "Idziesz?", "options": [
        {"text": "Tak.", "do": [{"goto_room": {"room": "sien", "at": [5, 16]}}], "next": "a"}]}}
    assert results(game(do=[{"dialog": "rozmowa"}, {"set_flag": "ok"}], nodes=nodes)) == {state("sien")}


def test_dialog_without_exit_is_stuck(game):
    nodes = {"a": {"text": "Tak?", "options": [{"text": "Koniec."}, {"text": "Dalej.", "next": "b"}]},
             "b": {"text": "I co?", "options": [{"text": "Nic.", "next": "b"}]}}
    started = time.monotonic()
    found = steps(game(do=[{"dialog": "rozmowa"}], nodes=nodes), state())
    assert {(step.state, step.ending, step.move.options) for step in found} == {(state(), None, (0,)), (None, None, (1,))}
    assert time.monotonic() - started < 1


def test_rooms_that_send_back_and_forth(game):
    def to(room):
        return lambda r: r.update(on_enter=[{"goto_room": {"room": room, "at": [5, 16]}}])

    started = time.monotonic()
    step, = game(room=to("sien"), hall=to("pokoj")).start()
    assert (step.state, step.ending) == (None, None)
    assert time.monotonic() - started < 1


def test_an_exit_script_must_not_leave_through_a_dialog(game):
    """The engine would mix up the two rooms."""
    nodes = {"a": {"text": "Idziesz?", "options": [
        {"text": "Tak.", "do": [{"goto_room": {"room": "sien", "at": [5, 16]}}]}]}}
    with pytest.raises(ProjectError, match="wyjścia"):
        game(room=lambda r: r.update(on_exit=[{"dialog": "rozmowa"}]), nodes=nodes)


# --- the engine ------------------------------------------------------------


def settle(player, options=()) -> str:
    """Click through texts and dialogs until the hero waits for orders."""
    options = list(options)
    while True:
        mode = player.wait_mode("IDLE", "TEXT", "DIALOG", "ENDED", limit=4000)
        if mode == "ENDED":
            return mode
        player.emu.frame(5)
        if player.state("MODE") != abi.MODE[mode]:
            continue
        if mode == "IDLE":
            return mode
        if mode == "DIALOG":
            for _ in range(options.pop(0) if options else 0):
                player.tap(0, 1)
        player.click()
        player.emu.frame(5)


def make_move(player, move) -> str:
    player.verb(move.verb)
    if move.item:
        player.item(move.item)
    player.hotspot(move.hotspot)
    return settle(player, move.options)


def engine_state(player) -> State:
    project, seen = player.project, player.game
    rooms = list(project.rooms)
    places = {abi.INVENTORY: INVENTORY, abi.NOWHERE: None}
    items = tuple(rooms[place] if place < len(rooms) else places[place]
                  for place in map(player.item_place, project.items))
    return State(seen.room, frozenset(flag for flag, on in seen.flags.items() if on),
                 tuple(seen.vars[name] for name in project.config.vars), items,
                 Game(project).part(seen.room, (seen.hero[0] // 4, seen.hero[1] // 8)))


def wander(root, seed, count):
    """Random moves, each checked against the engine."""
    project = load_project(root)
    rules, dice = Game(project, only_read=False), random.Random(seed)
    with Player(build(root), project) as player:
        settle(player)
        now = rules.start()[0].state
        assert engine_state(player) == now
        for number in range(count):
            step = dice.choice([step for step in rules.moves(now) if step.state or step.ending])
            mode = make_move(player, step.move)
            if step.ending:
                assert mode == "ENDED"
                return
            assert mode == "IDLE" and engine_state(player) == step.state, (number, step)
            now = step.state


@pytest.mark.parametrize("seed", range(5))
def test_random_moves_match_the_engine(tmp_path, seed):
    import shutil

    root = shutil.copytree(WIEZA, tmp_path / "wieza", ignore=shutil.ignore_patterns("build"))
    wander(root, seed, 25)


@pytest.mark.parametrize("seed", range(3))
def test_random_moves_match_the_engine_in_a_harder_game(mini, seed):
    """Variables, nested conditions, a dialog started from a dialog, scripts on entry and exit."""
    back = {"goto_room": {"room": "pokoj", "at": [20, 16]}}
    edit_json(mini / DIALOG, lambda d: d.update(start="a", nodes={
        "a": {"text": "Tak?", "options": [
            {"text": "Jeszcze.", "if": [{"not_flag": "ok"}], "do": [{"add_var": ["licznik", 3]}], "next": "b"},
            {"text": "Rozmowa.", "do": [{"dialog": "druga"}, {"add_var": ["licznik", 1]}], "next": "a"},
            {"text": "Wychodzę.", "do": [{"goto_room": {"room": "sien", "at": [5, 16]}}]},
            {"text": "Koniec."}]},
        "b": {"text": "Ile?", "options": [
            {"text": "Mało.", "if": [{"var_gt": ["licznik", 6]}], "do": [{"set_flag": "ok"}]}]}}))
    (mini / "dialogs/druga.json").write_text((mini / DIALOG).read_text(encoding="utf-8"), encoding="utf-8")
    list_files(mini)
    edit_json(mini / "dialogs/druga.json", lambda d: d.update(start="x", nodes={
        "x": {"text": "Druga.", "options": [
            {"text": "Oddaj.", "if": [{"has_item": "klucz"}], "do": [{"drop": "klucz"}]},
            {"text": "Nic.", "do": [{"clear_flag": "ok"}]}]}}))

    def room(r):
        r["hotspots"][0]["rules"] = [
            {"verb": "Użyj", "item": "klucz", "do": [
                {"if": [{"var_eq": ["licznik", 0]}],
                 "then": [{"set_var": ["licznik", 254]}],
                 "else": [{"if": [{"var_gt": ["licznik", 100]}], "then": [{"add_var": ["licznik", 9]}],
                           "else": [{"add_var": ["licznik", -100]}, {"set_flag": "otwarte"}]}]}]},
            {"verb": "Użyj", "do": [{"set_var": ["licznik", 5]}]},
            {"verb": None, "do": [{"dialog": "rozmowa"}, {"say": "Aha."}]}]
        r["on_exit"] = [{"if": [{"has_item": "klucz"}], "then": [{"add_var": ["licznik", 1]}]}]

    edit_json(mini / ROOM, room)
    edit_json(mini / HALL, lambda r: r.update(on_enter=[{"if": [{"flag": "ok"}], "then": [{"clear_flag": "ok"}, back]}]))
    wander(mini, seed, 40)


def test_only_use_and_give_take_an_item(game):
    """Clicking an item with another verb only shows a text; the next click goes without it."""
    held = state(klucz=INVENTORY)
    verbs = game().project.config.verbs
    rules = game([{"verb": verb, "item": "klucz", "do": [{"set_flag": "ok"}]} for verb in verbs])
    assert {step.move.verb for step in steps(rules, held)} == {"Użyj", "Daj"}


def test_an_item_held_with_each_verb_in_the_engine(game, mini):
    rules = game([{"verb": verb, "item": "klucz", "do": [{"add_var": ["licznik", number]}]}
                  for number, verb in enumerate(game().project.config.verbs, start=1)],
                 room=lambda r: r.update(on_enter=[{"take": "klucz"}]))
    held = rules.start()[0].state
    expected = {step.move.verb: step.state for step in steps(rules, held)}
    with Player(build(mini), rules.project) as player:
        settle(player)
        for verb in rules.project.config.verbs:
            before = engine_state(player).vars[0]
            player.verb(verb)
            player.item("klucz")
            settle(player)
            player.hotspot("drzwi")
            settle(player)
            added = engine_state(player).vars[0] - before
            verb = "Użyj" if verb == "Idź" else verb  # nobody walks to a carried item
            assert added == (expected[verb].vars[0] if verb in expected else 0), verb


def test_a_long_conversation_stops_at_the_time_limit(game, mini):
    questions(mini, 6, 3)
    rules = game(do=[{"dialog": "rozmowa"}])
    rules.deadline = time.monotonic() + 0.3
    with pytest.raises(OutOfTime):
        list(rules.moves(state()))
    assert time.monotonic() - rules.deadline < 0.3


def test_only_the_first_four_answers_can_be_chosen(game):
    options = [{"text": "Tak.", "do": [{"set_var": ["licznik", number]}]} for number in range(6)]
    found = results(game(do=[{"dialog": "rozmowa"}], nodes={"a": {"text": "No?", "options": options}}))
    assert {after.vars for after in found} == {(0,), (1,), (2,), (3,)}


RIVER = [[2, 14, 10, 17], [20, 14, 37, 17]]


def test_only_this_bank_of_a_river_is_in_reach(game):
    rules = game([{"verb": verb, "do": [{"set_flag": "ok"}]} for verb in ("Otwórz", "Patrz")],
                 room=lambda r: r.update(walk=RIVER))
    here, there = rules.part("pokoj", (5, 15)), rules.part("pokoj", (25, 15))
    assert here != there and rules.part("sien", (5, 16)) == 0
    assert {step.move.verb for step in steps(rules, state()._replace(part=here))} == {"Otwórz", "Patrz"}
    assert {step.move.verb for step in steps(rules, state()._replace(part=there))} == {"Patrz"}


def test_the_entrance_decides_about_the_bank(game):
    rules = game([{"verb": "Otwórz", "do": [{"goto_room": {"room": "sien", "at": [25, 16]}}]}],
                 hall=lambda r: r.update(walk=RIVER))
    assert {after.part for after in results(rules)} == {rules.part("sien", (25, 15))}


@pytest.mark.parametrize("seed", range(3))
def test_random_moves_match_the_engine_at_a_river(mini, seed):
    def bank(column):
        return {"goto_room": {"room": "sien", "at": [column, 16]}}

    edit_json(mini / HALL, lambda r: r.update(walk=RIVER))
    edit_json(mini / HALL, lambda r: r["hotspots"].extend([
        {"id": "lewy", "name": "Lewy", "rect": [6, 2, 8, 5], "stand": [7, 15], "facing": "left", "rules": [
            {"verb": "Otwórz", "do": [{"add_var": ["licznik", 1]}]}, {"verb": "Patrz", "do": [{"set_flag": "ok"}]}]},
        {"id": "prawy", "name": "Prawy", "rect": [26, 2, 28, 5], "stand": [27, 15], "facing": "left", "rules": [
            {"verb": "Otwórz", "do": [{"add_var": ["licznik", 5]}]}, {"verb": "Patrz", "do": [{"clear_flag": "ok"}]},
            {"verb": "Mów", "do": [{"goto_room": {"room": "pokoj", "at": [30, 15]}}]}]}]))
    edit_json(mini / ROOM, lambda r: r["hotspots"][0].update(rules=[{"verb": None, "do": [bank(25)]}]))
    wander(mini, seed, 40)
