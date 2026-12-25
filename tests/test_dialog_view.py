"""Dialogs edited in the window."""

import json

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from adventure_studio.editor.dialog_view import END, NEW_NODE, layout, nodes_with
from adventure_studio.editor.games import EXAMPLE
from adventure_studio.model import Dialog, load_project
from conftest import edit_json
from test_editor import app, make_window, undo, window  # noqa: F401
from test_game_view import choose, rename, type_in

FILE = "dialogs/rozmowa.json"


@pytest.fixture
def view(window):
    window.open_element("dialogs", "rozmowa")
    return window.dialog_view


def content(view) -> dict:
    dialog = view.document.project.dialogs[view.name]
    return json.loads(dialog.model_dump_json(by_alias=True, exclude_unset=True))


def drag(graph, start, *stops):
    def send(kind, point, held):
        QApplication.sendEvent(graph, QMouseEvent(kind, point, graph.mapToGlobal(point), Qt.LeftButton,
                                                  Qt.LeftButton if held else Qt.NoButton, Qt.NoModifier))

    send(QEvent.MouseButtonPress, start, True)
    for stop in stops:
        send(QEvent.MouseMove, stop, True)
    send(QEvent.MouseButtonRelease, [start, *stops][-1], False)


def header(graph, node):
    return graph.boxes[node].topLeft() + QPointF(20, 8)


def test_layout():
    places = layout(load_project(EXAMPLE).dialogs["karczmarz"])
    assert places == {"powitanie": (0, 0), "klucz": (1, 0), "latarnia": (1, 1)}
    lonely = Dialog.model_validate({"room": "x", "start": "a", "nodes": {
        "z": {"text": ""}, "y": {"text": "", "options": [{"text": "", "next": "z"}]},
        "a": {"text": "", "options": [{"text": "", "next": "b"}, {"text": "", "next": "brak"}]},
        "b": {"text": "", "options": [{"text": "", "next": "a"}]}}})
    assert layout(lonely) == {"a": (0, 0), "b": (1, 0), "z": (2, 0), "y": (2, 1)}
    assert layout(lonely.model_copy(update={"start": "brak"}))["a"][0] == 0


def test_opening_a_dialog_changes_nothing(make_window):
    window = make_window(EXAMPLE)
    window.open_element("dialogs", "karczmarz")
    view = window.dialog_view
    for node in ("klucz", "latarnia", "powitanie"):
        view.select(node, 0)
    view.graph.grab()
    assert window.document.changed_files() == set()


def test_clicking_a_node_opens_its_form(view):
    assert view.node == "a" and view.id.text() == "a"
    drag(view.graph, header(view.graph, "b"))
    assert view.node == "b" and view.text.value == "Tak." and view.option == 0
    drag(view.graph, view.graph.options["a", 1].center())
    assert view.node == "a" and view.option == 1 and view.option_text.value == "Otwarte?"
    assert view.next.currentText() == "b"


def test_new_dialog(window):
    window.open_element("rooms", "sien")
    window.names = ["pogawedka"]
    window.new_dialog_action.trigger()
    assert window.current == ("dialogs", "pogawedka")
    assert content(window.dialog_view) == {"room": "sien", "start": "start", "nodes": {"start": {"text": "Witaj."}}}
    choose(window.dialog_view.room, "pokoj")
    assert content(window.dialog_view)["room"] == "pokoj"
    window.rename_action.isEnabled() and window.delete_action.trigger()
    assert window.document.names("dialogs") == ["rozmowa"]


def test_connect_nodes_with_the_mouse(view):
    graph = view.graph
    drag(graph, graph.options["b", 0].center(), QPointF(300, 300), header(graph, "a"))
    assert content(view)["nodes"]["b"]["options"][0]["next"] == "a"
    empty = QPointF(graph.boxes["a"].left() + 5, graph.boxes["a"].bottom() + 200)
    drag(graph, graph.options["a", 0].center(), empty)
    nodes = content(view)["nodes"]
    assert nodes["a"]["options"][0]["next"] == "wezel" and view.node == "wezel"
    undo_steps = view.document.label_undo
    assert undo_steps == "dodanie węzła wezel"


def test_a_click_that_does_not_move_connects_nothing(view):
    before = content(view)
    point = view.graph.options["a", 0].center()
    drag(view.graph, point)
    drag(view.graph, point, point + QPointF(3, 0))
    edge = view.graph.options["a", 0].bottomLeft() + QPointF(20, -1)
    drag(view.graph, edge, edge + QPointF(1, 8))  # a shaking hand reaches the next answer
    assert content(view) == before


def test_choosing_a_node_does_not_scroll_under_the_mouse(window, view):
    for _ in range(12):
        view.select("a")
        view.add_node.click()
    view.area.verticalScrollBar().setValue(0)
    drag(view.graph, header(view.graph, "wezel12"))
    assert view.node == "wezel12" and view.area.verticalScrollBar().value() == 0
    view.select("a")
    view.select("wezel12")
    assert view.area.verticalScrollBar().value() > 0


def test_delete_a_node(view):
    assert not view.delete_node.isEnabled()  # the start
    view.select("b")
    view.delete_node.click()
    found = content(view)
    assert list(found["nodes"]) == ["a"] and "next" not in found["nodes"]["a"]["options"][1]
    assert view.node == "a"


def test_change_the_start(view):
    view.select("b")
    view.make_start.click()
    assert content(view)["start"] == "b" and not view.make_start.isEnabled()


def test_options(view):
    view.select("b")
    for _ in range(3):
        view.add.click()
    assert view.option == 3
    type_in(view.option_text.edit, "Kończę.")
    view.up.click()
    texts = [option["text"] for option in content(view)["nodes"]["b"]["options"]]
    assert texts == ["Dzięki.", "Dalej.", "Kończę.", "Dalej."] and view.option == 2
    view.conditions.add.click()
    view.actions.add("set_flag")
    choose(view.next, "a")
    assert content(view)["nodes"]["b"]["options"][2] == {
        "text": "Kończę.", "if": [{"flag": "otwarte"}], "do": [{"set_flag": "otwarte"}], "next": "a"}
    choose(view.next, END)
    view.actions.delete.click()
    view.conditions._remove(view.conditions.rows[0])
    assert content(view)["nodes"]["b"]["options"][2] == {"text": "Kończę."}
    for _ in range(4):
        view.delete.click()
    assert content(view)["nodes"]["b"]["options"] == [] and not view.option_form.isVisible()
    assert view.document.problems() == []


def test_a_new_node_from_the_list(view):
    view.select("b", 0)
    choose(view.next, NEW_NODE)
    assert view.node == "wezel" and content(view)["nodes"]["b"]["options"][0]["next"] == "wezel"


def test_a_new_name_from_an_answer(window, view):
    view.select("b", 0)
    view.actions.add("set_flag")
    window.names = ["wie"]
    choose(view.actions.form.name, "Nowa flaga…")
    assert content(view)["nodes"]["b"]["options"][0]["do"] == [{"set_flag": "wie"}]
    assert "wie" in window.document.names("flags")


def test_node_text_and_name(window, view):
    view.select("b")
    type_in(view.text.edit, "Właśnie tak.")
    rename(view.id, "tak")
    found = content(view)
    assert found["nodes"]["tak"]["text"] == "Właśnie tak." and view.node == "tak"
    assert found["nodes"]["a"]["options"][1]["next"] == "tak"
    rename(view.id, "a")
    assert "istnieje" in window.told[-1] and view.node == "tak" and view.id.text() == "tak"
    undo(window)
    undo(window)
    assert content(view)["nodes"]["b"]["text"] == "Tak."


def test_undo_that_removes_the_selected_node_closes_the_form(window, view):
    view.add_node.click()
    assert view.node == "wezel"
    undo(window)
    assert view.node == "" and not view.form.isVisible() and not view.option_form.isVisible()
    assert not view.delete_node.isEnabled()


def test_a_problem_opens_the_node(window, mini):
    edit_json(mini / FILE, lambda d: d["nodes"]["b"]["options"][0].update(do=[{"set_flag": "nic"}]))
    window._load_disk_changes()
    window.check_problems()
    window._open_problem(window.problem_list.item(0))
    assert window.current == ("dialogs", "rozmowa") and window.dialog_view.node == "b"


def test_undo_that_removes_the_selected_answer_closes_its_form(window, view):
    before = content(view)
    view.add.click()
    type_in(view.option_text.edit, "Nowa.")
    undo(window)
    assert view.option == len(before["nodes"]["a"]["options"])
    undo(window)
    assert content(view) == before
    assert view.option is None and not view.option_form.isVisible() and not view.delete.isEnabled()


def test_undo_of_a_move_follows_the_answer(window, view):
    view.select("a", 1)
    text = view.option_text.value
    view.up.click()
    assert view.option == 0
    undo(window)
    assert view.option == 1 and view.option_text.value == text


def test_a_node_name_without_enter_is_saved(window, view):
    type_in(view.id, "poczatek")
    assert window.save()
    assert "poczatek" in load_project(window.document.root).dialogs["rozmowa"].nodes


def test_a_problem_opens_the_node_with_this_very_name(window, mini):
    edit_json(mini / FILE, lambda d: (
        d["nodes"]["a"]["options"][0].update(do=[{"say": "Ten pokoj."}]),
        d["nodes"]["b"]["options"][0].update(do=[{"set_flag": "oj"}])))
    window._load_disk_changes()
    window.open_element("dialogs", "rozmowa")
    assert nodes_with(window.document.project.dialogs["rozmowa"], "oj") == ["b"]


def test_the_most_answers(view):
    view.select("b")
    while view.add.isEnabled():
        view.add.click()
    assert len(content(view)["nodes"]["b"]["options"]) == 12 and view.option == 11
