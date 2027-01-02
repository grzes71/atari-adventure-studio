import pytest

from adventure_studio import abi
from adventure_studio.builder import build
from adventure_studio.model import ProjectError, load_project
from adventure_studio.player import Player
from adventure_studio.problems import find_problems
from conftest import edit_json

ROOM = "rooms/pokoj.json"


@pytest.fixture
def player(mini):
    with Player(build(mini), load_project(mini)) as player:
        player.wait_idle()
        yield player


def test_panel_shows_verbs_and_marks_the_selected_one(player):
    panel = player.read_panel()
    assert panel[1].split() == ["Idź", "Mów", "Użyj", "Popchnij", "Otwórz"]
    assert panel[2].split() == ["Daj", "Weź", "Patrz", "Pociągnij", "Zamknij"]
    row = player.emu.peek(abi.PANEL + 40, 40)
    assert all(code & 0x80 for code in row[1:4]) and not any(code & 0x80 for code in row[4:])


def test_hover_names_the_hotspot(player):
    player.move_to(*player.hotspot_center("drzwi"))
    assert player.state("HOVER") == 0
    assert "Drzwi" in player.read_panel()[0]
    player.move_to(80, 40)
    assert player.state("HOVER") == abi.NONE
    assert "Drzwi" not in player.read_panel()[0]


def test_hidden_hotspot_is_not_hovered(player):
    player.emu.poke(abi.STATE["ITEMS"], bytes([abi.NOWHERE]))
    player.move_to(*player.hotspot_center("klucz"))
    assert player.state("HOVER") == abi.NONE


def test_clicking_a_verb_selects_it(player):
    player.verb("Otwórz")
    assert player.state("VERB") == 4
    assert player.read_panel()[0].split() == ["Otwórz"]


def test_cursor_stops_at_the_edges(player):
    for dx, dy, corner in ((-1, -1, (0, 0)), (1, 1, (159, 191))):
        player.emu.joystick(dx, dy, False)
        player.emu.frame(150)
        assert (player.state("CUR_X"), player.state("CUR_Y")) == corner


def test_short_tap_jumps_to_the_nearest_target(player):
    player.move_to(80, 100)
    player.tap(-1, 0)
    x, y = player.hotspot_center("drzwi")
    assert (player.state("CUR_X"), player.state("CUR_Y")) == (x, y)
    player.move_to(80, 130)     # the key is closer here than the exit
    player.tap(1, 0)
    x, y = player.hotspot_center("klucz")
    assert (player.state("CUR_X"), player.state("CUR_Y")) == (x, y)


def test_tap_down_reaches_the_verbs(player):
    player.move_to(100, 140)
    player.tap(0, 1)
    assert (player.state("CUR_X"), player.state("CUR_Y")) == (90, 156)


def test_tap_without_a_target_leaves_the_cursor(player):
    player.move_to(10, 4)
    before = player.state("CUR_X"), player.state("CUR_Y")
    player.tap(0, -1)
    assert (player.state("CUR_X"), player.state("CUR_Y")) == before


def test_holding_moves_smoothly(player):
    player.move_to(80, 100)
    start = player.state("CUR_X")
    player.emu.joystick(1, 0, False)
    seen = []
    for _ in range(30):
        player.emu.frame()
        seen.append(player.state("CUR_X"))
    player.emu.joystick(0, 0, False)
    steps = {b - a for a, b in zip([start, *seen], seen)}
    assert steps == {0, 2} and seen[-1] >= start + 38


def test_inventory_shows_only_carried_items(mini):
    edit_json(mini / "project.yaml/items", lambda d: d.update(baton={"name": "Baton", "start": None}))
    with Player(build(mini), load_project(mini)) as player:
        player.wait_idle()
        assert player.read_panel()[3].split() == []
        player.emu.poke(abi.STATE["ITEMS"], bytes([abi.INVENTORY]))
        player.verb("Daj")
        assert player.read_panel()[3].split() == ["Baton"]
        player.item("baton")
        assert player.state("HELD") == 0
        assert player.read_panel()[0].split() == ["Daj", "Baton"]
        player.verb("Otwórz")
        assert player.state("HELD") == abi.NONE


def test_too_many_hotspots_are_rejected(mini):
    edit_json(mini / ROOM, lambda r: r.update(hotspots=r["hotspots"] * 7))
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.item == "hotspots"


def test_verb_of_two_words_is_shown_whole(mini):
    def rename(name):
        def change(data):
            target = data.get("defaults")
            if target is None:
                data["verbs"][0] = name
            else:
                target[name] = target.pop("Idź")
        return change

    for file in ("project.yaml", "project.yaml/texts"):
        edit_json(mini / file, rename("Idź do"))
    with Player(build(mini), load_project(mini)) as player:
        player.wait_idle()
        player.move_to(*player.hotspot_center("drzwi"))
        assert player.read_panel()[0].split() == ["Idź", "do", "Drzwi"]


@pytest.mark.parametrize("up_or_down", [-1, 1])
def test_diagonal_tap_goes_to_the_side_it_points_to(player, up_or_down):
    player.move_to(80, 100)
    player.tap(1, up_or_down)
    assert player.state("CUR_X") > 80
    player.move_to(80, 100)
    player.tap(-1, up_or_down)
    assert player.state("CUR_X") < 80


def test_push_interrupted_by_a_text_does_not_move_the_cursor(play):
    player = play(do=[{"say": "@cisza"}])
    player.verb("Otwórz")
    player.hotspot("drzwi")
    player.run_until(lambda: player.state("HERO_X") <= 24)
    player.emu.joystick(1, 0, False)
    player.wait_mode("TEXT")
    player.emu.frame(4)
    player.emu.joystick(0, 0, False)
    player.emu.frame(10)
    before = player.state("CUR_X")
    player.click()
    player.wait_idle()
    player.emu.frame(5)
    assert player.state("CUR_X") == before


# --- "go" is the verb chosen by itself ---------------------------------------


def test_the_game_starts_with_go(player):
    assert player.state("VERB") == abi.GO_VERB
    assert player.read_panel()[0].split() == ["Idź"]


def test_go_without_a_rule_only_walks(play):
    player = play()
    player.hotspot("drzwi")
    player.wait_mode("WALKING")
    assert player.wait_mode("IDLE", "TEXT") == "IDLE"
    assert player.state("HERO_X") == player.project.rooms["pokoj"].hotspots[0].stand[0] * 4 + 2


def test_go_runs_its_rule(play):
    player = play(lambda r: r["hotspots"][0]["rules"].insert(0, {"verb": "Idź", "do": [{"set_flag": "ok"}]}))
    player.hotspot("drzwi")
    player.wait_mode("WALKING")
    player.wait_idle()
    assert player.flag("ok")


@pytest.mark.parametrize("verb", ["Otwórz", "Mów", "Patrz"])
def test_go_returns_after_each_order(play, verb):
    player = play()
    player.verb(verb)
    player.hotspot("drzwi")
    if player.wait_mode("IDLE", "TEXT") == "TEXT":
        player.click()
        player.wait_idle()
    assert player.state("VERB") == abi.GO_VERB


def test_go_returns_after_looking_at_a_carried_item(play):
    player = play(lambda r: r.update(on_enter=[{"take": "klucz"}]))
    player.verb("Patrz")
    player.item("klucz")
    player.wait_mode("TEXT")
    player.click()
    player.wait_idle()
    assert player.state("VERB") == abi.GO_VERB


def test_a_carried_item_clicked_with_go_is_used(play):
    player = play(lambda r: r.update(on_enter=[{"take": "klucz"}]))
    player.item("klucz")
    player.emu.frame(2)
    assert player.state("VERB") == abi.USE_VERB and player.state("HELD") == 0
    assert player.read_panel()[0].split() == ["Użyj", "Klucz"]


def test_every_verb_can_be_clicked_and_is_marked_whole(player):
    for number, verb in enumerate(player.project.config.verbs):
        player.verb(verb)
        player.emu.frame(3)
        assert player.state("VERB") == number and player.read_panel()[0].split() == [verb]
        marked = [code & 0x7F for code in player.emu.peek(abi.PANEL + 40, 80) if code & 0x80]
        assert len([code for code in marked if code]) == len(verb), verb


def test_taps_walk_through_the_verbs(player):
    player.verb("Idź")
    seen = []
    for step in [(1, 0)] * 4 + [(0, 1)] + [(-1, 0)] * 4:
        player.tap(*step)
        player.click()
        player.emu.frame(3)
        seen += player.read_panel()[0].split()
    assert seen == ["Mów", "Użyj", "Popchnij", "Otwórz", "Zamknij", "Pociągnij", "Patrz", "Weź", "Daj"]


def test_wide_verbs_are_refused(mini):
    wide = dict(zip(load_project(mini).config.verbs, ("Wędrujemy", "Rozmawiaj", "Zastosuj")))
    edit_json(mini / "project.yaml", lambda d: d.update(verbs=[wide.get(verb, verb) for verb in d["verbs"]]))
    edit_json(mini / "project.yaml/texts", lambda d: d.update(
        defaults={wide.get(verb, verb): text for verb, text in d["defaults"].items()}))
    with pytest.raises(ProjectError, match="razem o 8"):
        build(mini)
    assert any("razem o 8" in str(one) for one in find_problems(load_project(mini)))


def test_twelve_items_fit_the_panel(mini):
    names = [f"rzecz{letter}" for letter in "abcdefghijkl"]
    edit_json(mini / "project.yaml/items", lambda d: d.update({name: {"name": name.title(), "start": None} for name in names[1:]}))
    project = load_project(mini)
    with Player(build(mini), project) as player:
        player.wait_idle()
        player.emu.poke(abi.STATE["ITEMS"], bytes([abi.INVENTORY] * 12))
        player.verb("Daj")
        rows = [row.split() for row in player.read_panel()[3:]]
        assert [name for row in rows for name in row] == [item.name for item in project.items.values()]
        player.item("rzeczl")
        assert player.state("HELD") == 11


# --- more items than the panel holds -------------------------------------------


@pytest.fixture
def carry(mini):
    """A game where the hero carries this many things: A0, A1, …"""
    players = []

    def run(count):
        names = {f"a{number:02}": {"name": f"A{number}", "start": None} for number in range(count)}
        edit_json(mini / "project.yaml/items", lambda d: d.update(names))
        player = Player(build(mini), load_project(mini))
        players.append(player)
        player.wait_idle()
        player.emu.poke(abi.STATE["ITEMS"], bytes([abi.INVENTORY] * count))
        player.verb("Daj")
        return player

    yield run
    for player in players:
        player.emu.close()


def bag(player):
    return " ".join(player.read_panel()[3:]).split()


def names(first, end):
    return [f"A{number}" for number in range(first, end)]


def more(player):
    player.move_to(3 * 40 + 20, 23 * 8 + 4)
    player.click()
    player.emu.frame(3)


@pytest.mark.parametrize("count, pages", [(12, [12]), (13, [11, 13]), (22, [11, 22]), (23, [11, 22, 23])])
def test_pages_of_items(carry, count, pages):
    player, first = carry(count), 0
    for end in pages:
        assert bag(player) == names(first, end) + (["Dalej", ">"] if len(pages) > 1 else [])
        first = end
        if len(pages) > 1:
            more(player)
            assert player.state("VERB") == abi.GIVE_VERB and player.state("HELD") == abi.NONE
    assert bag(player)[0] == "A0"


def test_an_item_from_another_page_stays_in_hand(carry):
    player = carry(13)
    player.item("a12")
    assert player.state("HELD") == 12
    more(player)
    assert bag(player)[0] == "A0" and player.state("HELD") == 12
    assert player.read_panel()[0].split() == ["Daj", "A12"]
    player.item("a03")
    assert player.state("HELD") == 3


def test_a_page_that_is_gone(carry):
    player = carry(23)
    more(player)
    more(player)
    player.emu.poke(abi.STATE["ITEMS"] + 22, bytes([abi.NOWHERE]))
    player.verb("Daj")
    assert bag(player) == [*names(11, 22), "Dalej", ">"]
    player.emu.poke(abi.STATE["ITEMS"] + 12, bytes([abi.NOWHERE] * 11))
    player.verb("Daj")
    assert bag(player) == names(0, 12)


def test_empty_fields_before_the_page_button(carry):
    player = carry(13)
    more(player)
    before = player.state("HELD")
    player.move_to(3 * 40 + 20, 22 * 8 + 4)  # an empty field
    player.click()
    assert player.state("HELD") == before and bag(player)[0] == "A11"
    player.move_to(140, 20 * 8 + 4)
    player.tap(0, 1)
    assert (player.state("CUR_X"), player.state("CUR_Y")) == (140, 23 * 8 + 4)


# --- its colours -----------------------------------------------------------------


@pytest.mark.parametrize("pal", [True, False])
def test_colours_of_the_panel(mini, pal):
    edit_json(mini / "project.yaml", lambda c: c.update(panel={"back": 0x34, "text": 14}))
    with Player(build(mini), load_project(mini), pal=pal) as player:
        player.wait_idle()
        pixels = player.emu.step(0, 0, False).pixels
        panel = [set(pixels[y * 384 + 32 : y * 384 + 352]) for y in range(24 + 144 + 1, 24 + 192)]
        assert set.union(*panel) - {0x3E} <= {0x34, *player.project.prefabs["tlo_pokoj"].colors, player.project.rooms["pokoj"].shared_color}
        assert 0x34 in panel[0] and 0x3E in set.union(*panel)


def test_without_colours_the_game_is_the_same(mini):
    before = build(mini).xex.read_bytes()
    edit_json(mini / "project.yaml", lambda c: c.update(panel={"back": 0x92, "text": 12}))
    assert build(mini).xex.read_bytes() == before
