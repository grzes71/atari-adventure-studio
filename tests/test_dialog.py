import pytest

from adventure_studio import abi
from conftest import edit_json

DIALOG = "dialogs/rozmowa.json"
TWO_PAGES = "Pierwszy wiersz.\nDrugi wiersz.\nTrzeci wiersz."


@pytest.fixture
def talk(play, mini):
    """Open the door, whose rule starts the dialog made of these nodes."""

    def run(nodes, do=(), start="a", prepare=()):
        edit_json(mini / DIALOG, lambda d: d.update(start=start, nodes=nodes))
        player = play(do=[*prepare, {"dialog": "rozmowa"}, *do])
        player.verb("Otwórz")
        player.hotspot("drzwi")
        player.wait_mode("DIALOG")
        player.emu.frame(3)
        return player

    return run


def panel(player):
    return [line.strip() for line in player.read_panel()]


def inverse_rows(player):
    codes = player.emu.peek(abi.PANEL, 240)
    return [row for row in range(6) if any(code & 0x80 for code in codes[row * 40 : row * 40 + 40])]


def option(text, do=(), next=None, **extra):
    return {"text": text, "do": list(do), "next": next, **extra}


def test_node_shows_its_text_and_options(talk):
    player = talk({"a": {"text": "Słucham?", "options": [option("Nic."), option("Cześć!")]}})
    assert panel(player) == ["Słucham?", "", "Nic.", "Cześć!", "", ""]
    assert inverse_rows(player) == [2]


def test_starts_at_the_start_node(talk):
    nodes = {"a": {"text": "Pierwszy", "options": []}, "b": {"text": "Drugi", "options": []}}
    assert panel(talk(nodes, start="b"))[0] == "Drugi"


def test_hidden_option_is_not_shown(talk):
    options = [option("Tajne.", **{"if": [{"flag": "ok"}]}), option("Jawne.", do=[{"set_flag": "otwarte"}])]
    player = talk({"a": {"text": "Tak?", "options": options}})
    assert panel(player)[2:] == ["Jawne.", "", "", ""]
    player.click()
    player.wait_idle()
    assert player.flag("otwarte")


def test_option_appears_when_its_condition_holds(talk):
    options = [option("Tajne.", **{"if": [{"flag": "ok"}]}), option("Jawne.")]
    player = talk({"a": {"text": "Tak?", "options": options}}, prepare=[{"set_flag": "ok"}])
    assert panel(player)[2:4] == ["Tajne.", "Jawne."]


def test_stick_moves_the_selection_and_stops_at_the_ends(talk):
    player = talk({"a": {"text": "Tak?", "options": [option("1"), option("2"), option("3")]}})
    seen = []
    for step in (-1, 1, 1, 1, -1):
        player.tap(0, step)
        seen.append(inverse_rows(player))
    assert seen == [[2], [3], [4], [4], [3]]


def test_chosen_option_runs_its_script_and_goes_to_the_next_node(talk):
    nodes = {
        "a": {"text": "Tak?", "options": [option("1"), option("2", do=[{"add_var": ["licznik", 7]}], next="b")]},
        "b": {"text": "Dalej.", "options": [option("Pa.", do=[{"add_var": ["licznik", 1]}])]},
    }
    player = talk(nodes, do=[{"set_flag": "ok"}])
    player.tap(0, 1)
    player.click()
    player.emu.frame(5)
    assert panel(player)[0] == "Dalej." and player.var("licznik") == 7 and not player.flag("ok")
    player.click()
    player.wait_idle()
    assert player.var("licznik") == 8 and player.flag("ok")


def test_verbs_return_after_the_dialog(talk):
    player = talk({"a": {"text": "Tak?", "options": [option("Pa.")]}})
    player.click()
    player.wait_idle()
    player.emu.frame(2)
    assert "Otwórz" in player.read_panel()[1]


def test_node_without_visible_options_ends_after_a_click(talk):
    options = [option("Tajne.", **{"if": [{"flag": "ok"}]})]
    player = talk({"a": {"text": "Zamknięte.", "options": options}}, do=[{"set_flag": "otwarte"}])
    player.emu.frame(60)
    assert player.state("MODE") == abi.MODE["DIALOG"] and panel(player)[2] == ""
    player.click()
    player.wait_idle()
    assert player.flag("otwarte")


def test_long_node_text_has_pages(talk):
    player = talk({"a": {"text": TWO_PAGES, "options": [option("Pa.")]}})
    assert panel(player)[:3] == ["Pierwszy wiersz.", "Drugi wiersz.", ""]
    player.click()
    player.emu.frame(3)
    assert panel(player)[:3] == ["Trzeci wiersz.", "", "Pa."]


def test_say_in_an_option_returns_to_the_dialog(talk):
    nodes = {"a": {"text": "Tak?", "options": [option("1", do=[{"say": "@cisza"}], next="b")]},
             "b": {"text": "Dalej.", "options": [option("Pa.")]}}
    player = talk(nodes)
    player.click()
    player.wait_mode("TEXT")
    player.click()
    player.wait_mode("DIALOG")
    player.emu.frame(3)
    assert panel(player)[:3] == ["Dalej.", "", "Pa."]


def test_changing_the_room_ends_the_dialog(talk):
    go = [{"goto_room": {"room": "sien", "at": [5, 16]}}]
    player = talk({"a": {"text": "Tak?", "options": [option("1", do=go, next="a")]}}, do=[{"set_flag": "ok"}])
    player.click()
    player.wait_idle()
    assert player.room == "sien" and not player.flag("ok")


def test_say_with_two_pages_needs_two_clicks(play):
    lines = "\n".join(f"Wiersz {n}" for n in range(1, 9))
    player = play(do=[{"say": lines}])
    player.verb("Otwórz")
    player.hotspot("drzwi")
    player.wait_mode("TEXT")
    player.emu.frame(3)
    assert panel(player)[0] == "Wiersz 1" and panel(player)[5] == "Wiersz 6"
    player.click()
    player.emu.frame(3)
    assert player.state("MODE") == abi.MODE["TEXT"] and panel(player)[:3] == ["Wiersz 7", "Wiersz 8", ""]
    player.click()
    player.wait_idle()


def test_holding_the_button_does_not_skip_pages(talk):
    player = talk({"a": {"text": TWO_PAGES, "options": [option("Pa.")]}})
    player.emu.joystick(0, 0, True)
    player.emu.frame(100)
    assert player.state("MODE") == abi.MODE["DIALOG"] and panel(player)[0] == "Trzeci wiersz."
    player.emu.joystick(0, 0, False)


def test_shared_text_in_a_node_leaves_room_for_options(talk, mini):
    edit_json(mini / "project.yaml/texts", lambda t: t["shared"].update(dluga=TWO_PAGES))
    player = talk({"a": {"text": "@dluga", "options": [option("Pa.")]}})
    assert panel(player)[:3] == ["Pierwszy wiersz.", "Drugi wiersz.", ""]
    player.click()
    player.emu.frame(3)
    assert panel(player)[:3] == ["Trzeci wiersz.", "", "Pa."]


def test_the_last_node_that_fits_is_shown(talk):
    nodes = {f"n{number}": {"text": "Nic.", "options": []} for number in range(127)}
    nodes["n0"]["options"] = [option("Dalej.", next="n126")]
    nodes["n126"]["text"] = "Ostatni."
    player = talk(nodes, start="n0")
    player.click()
    player.emu.frame(5)
    assert panel(player)[0] == "Ostatni."


def six(*hidden, **extra):
    """Six answers; those in `hidden` have a condition that does not hold."""
    return {"a": {"text": "Pytaj.", "options": [
        option(f"Nr {number}.", next=None, **({"if": [{"flag": "ok"}]} if number in hidden else {}), **extra)
        for number in range(1, 7)]}}


def test_more_than_four_answers_with_conditions(talk):
    nodes = six(1, 3, 4)
    nodes["a"]["options"][5]["do"] = [{"set_flag": "otwarte"}]
    player = talk(nodes)
    assert panel(player)[2:] == ["Nr 2.", "Nr 5.", "Nr 6.", ""]
    player.tap(0, 1)
    player.tap(0, 1)
    player.click()
    player.wait_idle()
    assert player.flag("otwarte")


def test_only_the_first_four_answers_are_shown(talk):
    player = talk(six())
    assert panel(player)[2:] == ["Nr 1.", "Nr 2.", "Nr 3.", "Nr 4."]
    for _ in range(6):
        player.tap(0, 1)
    assert inverse_rows(player) == [5]
