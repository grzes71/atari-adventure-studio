"""Rules and scripts of a room, edited in the window."""

import json

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from adventure_studio.editor.actions import ACTIONS, CellPicker, _moved, describe_action
from adventure_studio.editor.games import EXAMPLE
from adventure_studio.editor.rules_view import ANY_VERB, NO_ITEM
from adventure_studio.editor.widgets import CONDITIONS
from adventure_studio.model import Action, Condition, Rule
from adventure_studio.writer import to_json
from conftest import ROOM, edit_json
from test_editor import app, make_window, room, undo, window  # noqa: F401
from test_game_view import choose, type_in

NESTED = {"if": [{"flag": "ok"}], "then": [{"set_flag": "ok"}], "else": [{"if": [], "then": [{"say": "a"}]}]}


def view(window, place="drzwi", rule=None, room="pokoj"):
    window.open_element("rooms", room)
    window.open_rules(place, rule)
    return window.rules_view


def rules(window, spot=0):
    return room(window).hotspots[spot].rules


def do(window, spot=0, rule=0):
    return [json.loads(to_json(action)) for action in rules(window, spot)[rule].actions]


def set_door(root, *actions):
    edit_json(root / ROOM, lambda r: r["hotspots"][0]["rules"][0].update(do=list(actions)))


def cells(table, row):
    return [table.item(row, column).text() for column in range(4)]


def test_rules_of_a_hotspot_are_listed(make_window):
    window = make_window(EXAMPLE)
    rules_view = view(window, "studnia", room="podworze")
    assert rules_view.table.rowCount() == 5
    verb, item, when, what = cells(rules_view.table, 2)
    assert (verb, item, when) == ("Użyj", "lina", "flaga ustawiona wie_o_studni")
    assert what.startswith("Powiedz: „Zaczepiam linę i schodzę w dół...”, Czekaj: 1 s, Usuń przedmiot: lina")
    assert not window.item_dock.isVisible() and not window.layer_actions["map"].isEnabled()
    assert window.document.changed_files() == set()


def test_add_duplicate_move_and_delete_a_rule(window):
    rules_view = view(window)
    rules_view.add.click()
    assert [rule.verb for rule in rules(window)] == ["Otwórz", "Użyj"] and rules_view.rule == 1
    rules_view.actions.add("set_flag")
    rules_view.copy.click()
    assert rules_view.rule == 2 and rules(window)[1] == rules(window)[2]
    rules_view.up.click()
    rules_view.up.click()
    rules_view.up.click()
    assert [rule.verb for rule in rules(window)] == ["Użyj", "Otwórz", "Użyj"] and rules_view.rule == 0
    rules_view.delete.click()
    rules_view.delete.click()
    assert [rule.verb for rule in rules(window)] == ["Użyj"] and rules_view.rule == 0
    rules_view.delete.click()
    assert rules(window) == [] and not rules_view.form.isVisible()


def test_the_verb_any_and_the_item(window):
    rules_view = view(window, rule=0)
    choose(rules_view.verb, ANY_VERB)
    choose(rules_view.item, "klucz")
    assert rules(window)[0].verb is None and rules(window)[0].item == "klucz"
    choose(rules_view.item, NO_ITEM)
    choose(rules_view.verb, "Daj")
    assert rules(window)[0] == Rule.model_validate({"verb": "Daj", "do": [{"set_flag": "otwarte"}]})
    assert "item" not in to_json(rules(window)[0])


def test_conditions_of_a_rule(window):
    rules_view = view(window, rule=0)
    rules_view.conditions.add.click()
    choose(rules_view.conditions.rows[0].kind, CONDITIONS["var_gt"])
    rules_view.conditions.rows[0].number.setValue(3)
    assert rules(window)[0].conditions == [Condition(var_gt=("licznik", 3))]
    rules_view.conditions._remove(rules_view.conditions.rows[0])
    assert '"if"' not in to_json(rules(window)[0])


def fill_say(form):
    type_in(form.text.edit, "Cześć.\nTo ja.")


def fill_name(name):
    return lambda form: choose(form.name, name)


def fill_number(form):
    form.value.setValue(-5 if form.kind == "add_var" else 5)


def fill_place(form):
    if form.kind == "goto_room":
        choose(form.target, "pokoj")
    form.column.setValue(3)
    form.row.setValue(15)


def fill_if(form):
    form.conditions.add.click()


@pytest.mark.parametrize("kind, fill, result", [
    ("say", fill_say, "Cześć.\nTo ja."), ("end_game", fill_say, "Cześć.\nTo ja."),
    ("set_flag", fill_name("ok"), "ok"), ("clear_flag", fill_name("ok"), "ok"),
    ("set_var", fill_number, ["licznik", 5]), ("add_var", fill_number, ["licznik", -5]),
    ("take", fill_name("klucz"), "klucz"), ("drop", fill_name("klucz"), "klucz"),
    ("remove_item", fill_name("klucz"), "klucz"), ("dialog", fill_name("rozmowa"), "rozmowa"),
    ("goto_room", fill_place, {"room": "pokoj", "at": [3, 15]}), ("walk", fill_place, [3, 15]),
    ("anim", lambda form: choose(form.anim, form.anim.itemText(0)), {"actor": 0}),
    ("sound", lambda form: None, "gong"),
    ("wait", lambda form: form.frames.setValue(99), 99), ("if", fill_if, [{"flag": "otwarte"}]),
])
def test_every_kind_of_action(window, kind, fill, result):
    window.names = ["gong"]  # there are no sounds yet
    rules_view = view(window, rule=0)
    rules_view.actions.add(kind)
    assert rules_view.actions.path == (1,) and rules_view.actions.form.kind == kind
    fill(rules_view.actions.form)
    found = do(window)[1]
    if kind == "anim":
        assert found[kind].pop("anim") != window.document.project.config.hero.walk
    assert found[kind] == result
    assert window.document.problems() == []
    window.document.save()
    assert window.document.check_disk().conflicts == {} and window.document.changed_files() == set()


def test_all_actions_are_tested_and_offered(window):
    rules_view = view(window, rule=0)
    rules_view.actions.add_menu.aboutToShow.emit()
    assert [action.text() for action in rules_view.actions.add_menu.actions()] == list(ACTIONS.values())
    assert len(ACTIONS) == len(Action.model_fields) - 2


def test_nested_if(window, mini):
    set_door(mini, {"say": "x"}, NESTED)
    window._load_disk_changes()
    actions = view(window, rule=0).actions
    actions.select((1, "else", 0, "then", 0))
    type_in(actions.form.text.edit, "b")
    assert do(window)[1]["else"][0]["then"] == [{"say": "b"}]
    actions.select((1, "then"))
    actions.add("wait")
    assert actions.path == (1, "then", 1) and do(window)[1]["then"] == [{"set_flag": "ok"}, {"wait": 50}]
    actions.down.click()
    assert actions.path == (1, "else", 0) and do(window)[1]["else"][0] == {"wait": 50}
    actions.up.click()
    assert actions.path == (1, "then", 1)
    actions.select((1, "else", 0))
    actions.delete.click()
    assert "else" not in do(window)[1] and actions.path == (1, "else")


def test_moving_walks_through_every_place_and_back():
    def leaves(data):
        return [key for action in data for key in
                (["if", *leaves(action.get("then", [])), *leaves(action.get("else", []))] if "if" in action
                 else [next(iter(action.values()))])]

    data = [{"say": "me"}, json.loads(json.dumps(NESTED)), {"say": "end"}]
    path, seen = (0,), [(0,)]
    while (after := _moved(data, path, 1)) is not None:
        path = after
        seen.append(path)
        assert leaves(data).count("me") == 1
    assert path == (2,) and data[2] == {"say": "me"}
    assert [(0, "then", 0), (0, "then", 1), (0, "else", 0), (0, "else", 0, "then", 0)] == seen[1:5]
    back = [path]
    while (after := _moved(data, path, -1)) is not None:
        path = after
        back.append(path)
        assert leaves(data).count("me") == 1
    assert back[-1] == (0,) and data == [{"say": "me"}, NESTED, {"say": "end"}]
    assert len(back) == len(seen)


@pytest.mark.parametrize("kind, action, title", [
    ("flags", "set_flag", "Nowa flaga…"), ("vars", "set_var", "Nowa zmienna…"),
    ("items", "take", "Nowy przedmiot…"), ("dialogs", "dialog", "Nowy dialog…")])
def test_new_names_from_the_list(window, kind, action, title):
    actions = view(window, rule=0).actions
    actions.add(action)
    window.names = ["nowe"]
    choose(actions.form.name, title)
    value = do(window)[1][action]
    assert (value[0] if kind == "vars" else value) == "nowe" and "nowe" in window.document.names(kind)
    assert window.document.problems() == []
    undo(window)
    assert "nowe" not in window.document.names(kind) and "nowe" not in str(do(window)[1])
    window.names = [None]
    choose(actions.form.name, title)
    assert "nowe" not in str(do(window)[1]) and actions.form.name.currentText() != title
    window.names = ["Zła nazwa"]
    choose(actions.form.name, title)
    assert window.told and "Zła" not in str(do(window)[1]) and actions.form.name.currentText() != "Zła nazwa"


def test_new_flag_in_a_condition(window, mini):
    edit_json(mini / "project.yaml", lambda c: c.update(flags=[], vars={}))
    edit_json(mini / "project.yaml/items", lambda items: items.clear())
    edit_json(mini / ROOM, lambda r: r.update(objects=[], hotspots=[{**r["hotspots"][0], "rules": [
        {"verb": "Użyj", "do": []}]}]))
    edit_json(mini / "dialogs/rozmowa.json", lambda d: d.update(nodes={"a": {"text": "x"}}))
    window._load_disk_changes()
    rules_view = view(window, rule=0)
    window.names = ["wie"]
    rules_view.conditions.add.click()
    assert rules(window)[0].conditions == [Condition(flag="wie")] and window.document.names("flags") == ["wie"]
    window.names = ["punkty"]
    choose(rules_view.conditions.rows[0].kind, CONDITIONS["var_eq"])
    assert rules(window)[0].conditions == [Condition(var_eq=("punkty", 0))]
    assert window.document.names("vars") == ["punkty"]


def press(widget, x, y):
    where = QPointF(x, y)
    QApplication.sendEvent(widget, QMouseEvent(QEvent.MouseButtonPress, where, widget.mapToGlobal(where),
                                               Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))


def test_pick_a_cell_on_the_room_picture(window, monkeypatch):
    picker = CellPicker(window.document.project, "sien", (5, 16))
    side = picker.SIDE
    press(picker, 7.5 * side, 2.5 * side)
    assert picker.cell == (5, 16) and picker.result() == 0
    press(picker, 7.5 * side, 15.5 * side)
    assert picker.cell == (7, 15) and picker.result() == 1
    actions = view(window, rule=0).actions
    actions.add("goto_room")
    monkeypatch.setattr(CellPicker, "exec", lambda self: press(self, 9.5 * side, 14.5 * side) or self.result())
    actions.form.pick.click()
    assert do(window)[1] == {"goto_room": {"room": "sien", "at": [9, 14]}}


def test_scripts(window):
    rules_view = view(window, "on_enter")
    rules_view.actions.add("set_flag")
    assert room(window).on_enter == [Action(set_flag="otwarte")] and not rules_view.table.isVisible()
    rules_view.select("on_exit")
    assert rules_view.actions.value == []
    rules_view.actions.add_menu.aboutToShow.emit()
    assert "Zmień lokację" not in [action.text() for action in rules_view.actions.add_menu.actions()]


def test_undo_that_removes_the_selected_rule_closes_the_form(window):
    rules_view = view(window)
    rules_view.add.click()
    undo(window)
    assert rules_view.rule is None and not rules_view.form.isVisible()
    assert not rules_view.delete.isEnabled() and len(rules(window)) == 1


def test_a_copied_rule_starts_without_a_selected_action(window):
    rules_view = view(window, rule=0)
    rules_view.actions.select((0,))
    rules_view.copy.click()
    assert rules_view.rule == 1 and rules_view.actions.path == ()


def test_undo_that_removes_the_selected_action(window):
    actions = view(window, rule=0).actions
    actions.add("wait")
    undo(window)
    assert actions.path == () and actions.form is None and not actions.delete.isEnabled()


def test_a_rule_keeps_its_form_when_another_goes(window, mini):
    edit_json(mini / ROOM, lambda r: r["hotspots"][0].update(rules=[
        {"verb": verb, "do": []} for verb in ("Użyj", "Daj", "Patrz")]))
    window._load_disk_changes()
    rules_view = view(window, rule=2)
    edit_json(mini / ROOM, lambda r: r["hotspots"][0]["rules"].pop(0))
    window._load_disk_changes()
    assert rules_view.rule == 1 and rules_view.verb.currentText() == "Patrz"


def test_two_hotspots_keep_their_own_rules(window):
    rules_view = view(window, rule=0)
    before = rules(window, 1)
    rules_view.actions.add("say")
    type_in(rules_view.actions.form.text.edit, "A")
    rules_view.select("klucz", 0)
    rules_view.actions.select((1,))
    type_in(rules_view.actions.form.text.edit, "B")
    rules_view.select("drzwi", 0)
    assert do(window, 0)[1] == {"say": "A"} and do(window, 1)[1] == {"say": "B"}
    undo(window)
    assert rules(window, 1) == before and do(window, 0)[1] == {"say": "A"}


def test_typing_keeps_the_field(window):
    actions = view(window, rule=0).actions
    actions.add("say")
    edit = actions.form.text.edit
    type_in(edit, "Dzień dobry")
    assert actions.form.text.edit is edit and do(window)[1] == {"say": "Dzień dobry"}
    undo(window)
    assert do(window)[1] == {"say": ""}


def test_the_hotspot_form_opens_its_rules(window):
    window.open_element("rooms", "pokoj")
    window.set_layer("hotspots")
    window.canvas.select(1)
    window.forms["hotspots"].rules.click()
    assert window.room_tabs.currentWidget() is window.rules_view and window.rules_view.place == "klucz"


def test_a_problem_opens_the_rule(window, mini):
    edit_json(mini / ROOM, lambda r: r["hotspots"][0]["rules"].append({"verb": "Daj", "do": [{"set_flag": "nic"}]}))
    window._load_disk_changes()
    window.open_element("rooms", "sien")
    window.check_problems()
    window._open_problem(window.problem_list.item(0))
    assert (window.canvas.room, window.rules_view.place, window.rules_view.rule) == ("pokoj", "drzwi", 1)


def test_describe_action():
    texts = {"set_var": (("x", 3), "Ustaw zmienną: x = 3"), "add_var": (("x", -3), "Dodaj do zmiennej: x − 3"),
             "wait": (25, "Czekaj: 0,5 s"), "walk": ((3, 4), "Idź do punktu: 3, 4")}
    for kind, (value, text) in texts.items():
        assert describe_action(Action(**{kind: value})) == text


def test_undo_of_a_move_follows_the_rule(window):
    rules_view = view(window, rule=0)
    rules_view.add.click()
    rules_view.up.click()
    assert rules_view.rule == 0
    undo(window)
    assert rules_view.rule == 1 and rules(window)[1].verb == "Użyj"
    rules_view.delete.click()
    assert [rule.verb for rule in rules(window)] == ["Otwórz"]


def test_undo_of_a_move_follows_the_action(window, mini):
    set_door(mini, {"say": "a"}, {"if": [], "then": [{"say": "b"}, {"say": "c"}]})
    window._load_disk_changes()
    actions = view(window, rule=0).actions
    actions.select((1, "then", 1))
    actions.up.click()
    assert actions.path == (1, "then", 0)
    undo(window)
    assert actions.path == (1, "then", 1)
    actions.delete.click()
    assert do(window)[1]["then"] == [{"say": "b"}]


def test_another_program_that_reorders_actions(window, mini):
    set_door(mini, {"say": "a"}, {"say": "b"})
    window._load_disk_changes()
    actions = view(window, rule=0).actions
    actions.select((1,))
    set_door(mini, {"say": "b"}, {"say": "a"})
    window._load_disk_changes()
    assert actions.path == (0,)
    set_door(mini, {"say": "x"}, {"say": "y"})  # nothing known is left
    window._load_disk_changes()
    assert actions.path == () and actions.form is None


def test_undo_in_the_selected_action_keeps_it(window, mini):
    set_door(mini, {"say": "a"}, {"say": "b"})
    window._load_disk_changes()
    actions = view(window, rule=0).actions
    actions.select((1,))
    type_in(actions.form.text.edit, "nowy")
    undo(window)
    assert actions.path == (1,) and actions.form.text.value == "b"


def test_a_problem_opens_the_rule_with_this_very_name(window, mini):
    set_door(mini, {"goto_room": {"room": "pokoj", "at": [20, 15]}}, {"say": "Ten pokoj jest ok."})
    edit_json(mini / ROOM, lambda r: r["hotspots"][0]["rules"].append({"verb": "Użyj", "do": [{"set_flag": "ok"}]}))
    edit_json(mini / "project.yaml", lambda c: c["flags"].remove("ok"))
    window._load_disk_changes()
    window.check_problems()
    rows = [window.problem_list.item(n) for n in range(window.problem_list.count())]
    window._open_problem(next(row for row in rows if ROOM in row.text() and "flaga" in row.text()))
    assert (window.rules_view.place, window.rules_view.rule) == ("drzwi", 1)


def test_a_problem_opens_the_rule_with_a_long_word(window, mini):
    set_door(mini, {"say": "Oto " + "x" * 50})
    window._load_disk_changes()
    window._open_place("x" * 50, None)
    assert (window.rules_view.place, window.rules_view.rule) == ("drzwi", 0)


def test_undo_right_after_adding_a_text(window):
    actions = view(window, rule=0).actions
    before = do(window)
    window.activateWindow()
    QApplication.processEvents()
    actions.add("say")
    QTest.keyClick(actions.form.text.edit, Qt.Key_Z, Qt.ControlModifier)
    assert do(window) == before
    actions.add("say")
    QTest.keyClicks(actions.form.text.edit, "Hej")
    QTest.keyClick(actions.form.text.edit, Qt.Key_Z, Qt.ControlModifier)
    assert do(window) == [{"say": ""}, *before] or do(window) == [*before, {"say": ""}]
    QTest.keyClick(actions.form.text.edit, Qt.Key_Z, Qt.ControlModifier | Qt.ShiftModifier)
    assert actions.form.text.value == "Hej"
