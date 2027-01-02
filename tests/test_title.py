"""The title screen: its file, the game that shows it and the page where it is made."""

import json

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest

from adventure_studio import abi
from adventure_studio.assets import zx0_pack
from adventure_studio.builder import build
from adventure_studio.editor.document import Document
from adventure_studio.editor.title_view import new_title, turned
from adventure_studio.errors import ProjectError
from adventure_studio.model import FONT, PROJECT, TITLE_SCREEN, default_font, load_project
from adventure_studio.picture import PALETTE
from adventure_studio.player import Player
from adventure_studio.preview.session import Session
from adventure_studio.preview.window import PreviewWindow
from conftest import ROOM, edit_json, list_files, read_yaml
from test_editor import app, make_window, mouse, undo, window  # noqa: F401 (fixtures)

TILES = [[(row * 40 + column) % 256 for column in range(40)] for row in range(24)]
WIDTH, LEFT, TOP = 384, 32, 24  # of the emulator's picture and the place of the screen in it


def add_title(root, **fields):
    (root / TITLE_SCREEN).write_text(json.dumps({"tiles": TILES} | fields), encoding="utf-8")
    list_files(root)


def picture(player):
    """Rows of colour numbers, one for each pixel, of the 320 x 192 screen; and the border's."""
    pixels, _ = player.emu._call("screen")
    return [pixels[(TOP + y) * WIDTH + LEFT :][:320] for y in range(192)], pixels[(TOP - 4) * WIDTH + LEFT]


def drawn(tiles, back, front, font=default_font()):
    return [bytes(front if (font[(code & 127) * 8 + line] ^ (255 if code & 128 else 0)) & 128 >> x else back
                  for code in row for x in range(8)) for row in tiles for line in range(8)]


# --- the game ----------------------------------------------------------------------


@pytest.mark.parametrize("pal, hidden_first", [(True, False), (False, True)])
def test_the_game_begins_with_the_title(mini, pal, hidden_first):
    add_title(mini, back=0x90, text=10, border=0x24)
    project = load_project(mini)
    result = build(mini, hidden_first=hidden_first)
    with Player(result, project, pal=pal) as player:
        player.wait_mode("TITLE")
        player.emu.frame(3)
        assert player.emu.peek(abi.TITLE_SCREEN, 960) == b"".join(map(bytes, TILES))
        rows, border = picture(player)
        assert rows == drawn(TILES, 0x90, 0x9A) and border == 0x24
        player.emu.frame(200)
        assert player.game.mode == "TITLE"  # it waits
        player.start()
        player.wait_idle()
        assert player.room == "pokoj" and player.state("HERO_X") == 10 * 4 + 2
        shown = player.emu._call("screen")[0]
    with Player(build(mini, title=False, hidden_first=hidden_first), project, pal=pal) as plain:
        plain.wait_idle()
        assert plain.emu._call("screen")[0] == shown  # nothing of the title is left


def test_white_on_black_unless_told_otherwise(mini):
    add_title(mini)
    title = load_project(mini).title_screen
    assert (title.back, title.text, title.border) == (0, 14, 0)


def test_the_title_comes_back_after_the_end(mini):
    add_title(mini)
    edit_json(mini / ROOM, lambda room: room.update(on_enter=[{"end_game": "Koniec."}]))
    with Player(build(mini), load_project(mini)) as player:
        player.start()
        player.wait_mode("ENDED")
        player.emu.frame(5)
        player.click()
        player.wait_mode("TITLE")
        player.emu.frame(3)
        rows, _ = picture(player)
        assert rows == drawn(TILES, 0, 14)  # without the hero and the cursor


def test_the_title_is_packed_and_counted(mini):
    before = build(mini)
    (mini / TITLE_SCREEN).write_text(json.dumps({"tiles": new_title("Mini").model_dump()["tiles"]}))
    list_files(mini)
    result = build(mini)
    report = result.report
    assert report.title == len(zx0_pack(b"".join(map(bytes, result.project.title_screen.tiles)))) < 100
    assert report.data_used == before.report.data_used + report.title and "Ekran tytułowy" in str(report)
    assert "Ekran tytułowy" not in str(before.report) and before.report.engine <= report.engine  # a table is aligned
    assert build(mini, start_room="sien").report.title == 0


@pytest.mark.parametrize("fields", [{"tiles": TILES[1:]}, {"tiles": [row[1:] for row in TILES]}, {"text": 15},
                                    {"back": 256}, {"font": "a"}])
def test_mistakes_in_the_file(mini, fields):
    add_title(mini, **fields)
    with pytest.raises(ProjectError) as caught:
        load_project(mini)
    assert caught.value.file == TITLE_SCREEN


def test_the_title_uses_the_font_of_the_game(mini):
    font = bytes(range(256)) * 4
    (mini / FONT).write_bytes(font)
    add_title(mini)
    with Player(build(mini), load_project(mini)) as player:
        player.wait_mode("TITLE")
        player.emu.frame(3)
        assert picture(player)[0] == drawn(TILES, 0, 14, font)


def test_the_copy_of_the_game_has_the_title(mini, tmp_path):
    add_title(mini)
    Document(mini).save_as(tmp_path / "kopia")
    assert load_project(tmp_path / "kopia").title_screen == load_project(mini).title_screen


# --- the preview -------------------------------------------------------------------


def test_the_preview_shows_the_title_only_at_the_beginning(app, mini):  # noqa: F811
    add_title(mini)
    session = Session(mini)
    preview = PreviewWindow(session)
    try:
        preview.clock.stop()

        def mode():
            for _ in range(100):
                assert preview.advance()
            preview.panel.show_state(session.state)
            return session.state.mode

        assert mode() == "TITLE" and preview.panel.mode.text() == "ekran tytułowy"
        preview.restart_here()  # a saved change while the title is shown
        assert mode() == "TITLE"
        preview.restart("sien")
        assert mode() == "IDLE"
        session.set_flag(next(iter(session.project.config.flags)), True)
        preview.restart_here()
        assert mode() == "IDLE" and session.state.room == "sien" and next(iter(session.state.flags.values()))
    finally:
        preview.close()


# --- the page ----------------------------------------------------------------------


@pytest.fixture
def page(window):  # noqa: F811
    window.open_element("game", "Ekran tytułowy")
    return window.game_view.title


def drag(grid, *cells):
    points = [grid.cell_rect(*cell).center() for cell in cells]
    mouse(grid, QEvent.MouseButtonPress, points[0])
    for point in points[1:]:
        mouse(grid, QEvent.MouseMove, point)
    mouse(grid, QEvent.MouseButtonRelease, points[-1])


def title(window):  # noqa: F811
    return window.document.project.title_screen


def text(window, row):  # noqa: F811
    return "".join(chr(32 + code) if code < 64 else chr(code) for code in title(window).tiles[row])


def test_adding_and_removing(window, page, mini):  # noqa: F811
    assert page.add.isVisible() and not page.editor.isVisible()
    page.add.click()
    assert page.editor.isVisible() and not page.add.isVisible()
    assert (title(window).back, title(window).text) == (0, 14)
    assert text(window, 10).strip() == window.document.project.config.title
    window.save()
    assert read_yaml(mini / "project.yaml")["resources"]["title_screen"] == TITLE_SCREEN
    assert load_project(mini).title_screen == title(window)
    page.remove.click()
    window.save()
    assert not (mini / TITLE_SCREEN).exists() and "title_screen" not in read_yaml(mini / "project.yaml")["resources"]
    undo(window)
    window.save()
    assert load_project(mini).title_screen is not None


def test_writing(window, page):  # noqa: F811
    page.add.click()
    drag(page.grid, (3, 2))
    QTest.keyClicks(page.grid, "Gra g")
    QTest.keyClick(page.grid, Qt.Key_Return)
    page.inverse.setChecked(True)
    QTest.keyClicks(page.grid, "AB")
    QTest.keyClick(page.grid, Qt.Key_Backspace)
    assert text(window, 2) == "   Gra g".ljust(40) and title(window).tiles[3][3:5] == [33 + 128, 0]
    assert page.grid.place == (4, 3)
    undo(window)
    assert title(window).tiles[3] == [0] * 40 and text(window, 2).strip() == "Gra g"
    undo(window)
    assert title(window).tiles[2] == [0] * 40


def test_polish_letters(window, page):  # noqa: F811
    config = window.document.project.config
    window.document.change("gra", {PROJECT: config.model_copy(update={"title": "Żółw", "letters": {"ł": 91}})})
    window.refresh()
    page.add.click()
    assert title(window).tiles[10][18:22] == [81, 69, 91, 119]
    for letter in "łź`…":
        page.grid.key.emit(0, letter)
    assert title(window).tiles[0][:6] == [91, 71, 14, 14, 14, 0]


def test_the_page_follows_the_font(window, page):  # noqa: F811
    page.add.click()
    grid, table = page.grid._image.copy(), page.table._image.copy()
    window.apply("czcionka", {FONT: bytes(range(256)) * 4})
    assert page.grid._image != grid and page.table._image != table


def test_a_letter_is_not_the_shortcut_of_the_menu(window, page):  # noqa: F811
    page.add.click()
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)
    page.grid.setFocus()
    QTest.keyClick(page.grid, Qt.Key_G)
    assert window.canvas.show_grid and title(window).tiles[0][0] == 103
    QTest.keyClick(page.grid, Qt.Key_Z, Qt.ControlModifier)
    assert title(window).tiles[0][0] == 0


def test_the_cursor_stays_on_the_screen(window, page):  # noqa: F811
    page.add.click()
    drag(page.grid, (39, 23))
    QTest.keyClicks(page.grid, "xy")
    QTest.keyClick(page.grid, Qt.Key_Return)
    assert page.grid.place == (39, 23) and title(window).tiles[23][38:] == [0, 121]
    QTest.keyClick(page.grid, Qt.Key_Home)
    QTest.keyClick(page.grid, Qt.Key_Left)
    assert page.grid.place == (0, 23)


def test_drawing(window, page):  # noqa: F811
    page.add.click()
    page.draw.setChecked(True)
    page.table.chosen.emit(84)
    page.inverse.setChecked(True)
    drag(page.grid, (1, 1), (2, 1), (3, 1))
    assert title(window).tiles[1][:5] == [0, 212, 212, 212, 0]
    QTest.keyClicks(page.grid, "a")
    assert title(window).tiles[1][:5] == [0, 212, 212, 212, 0]
    page.inverse.setChecked(False)
    page.table.chosen.emit(1)
    QTest.mouseClick(page.grid, Qt.RightButton, Qt.NoModifier, page.grid.cell_rect(2, 1).center())
    assert page.table.tile == 84 and page.inverse.isChecked() and page.draw.isChecked()
    undo(window)
    assert title(window).tiles[1] == [0] * 40


@pytest.mark.parametrize("size", [5, 9, 14])
def test_the_whole_table_of_characters_is_visible(app, make_window, mini, size):  # noqa: F811
    """With any font of the system: labels narrower than the table must not cut its last column."""
    before, font = app.font(), app.font()
    font.setPointSize(size)
    app.setFont(font)
    try:
        add_title(mini)
        window = make_window(mini)
        window.open_element("game", "Ekran tytułowy")
        page = window.game_view.title
        for height in (820, 500):  # without and with the scroll bar
            window.resize(1480, height)
            app.processEvents()
            left = page.table.mapTo(page.side.viewport(), page.table.rect().topLeft()).x()
            assert page.table.width() >= page.table.sizeHint().width()
            assert 0 <= left and left + page.table.sizeHint().width() <= page.side.viewport().width()
    finally:
        app.setFont(before)


def test_turning_wraps_around():
    assert turned(TILES, 1, 0)[0][:2] == [TILES[0][39], TILES[0][0]]
    assert turned(TILES, -1, 0)[5] == TILES[5][1:] + TILES[5][:1]
    assert turned(TILES, 0, 1) == TILES[-1:] + TILES[:-1] and turned(TILES, 0, -1) == TILES[1:] + TILES[:1]
    assert turned(TILES, 40, 24) == TILES


def test_turning_the_screen(window, page):  # noqa: F811
    page.add.click()
    drag(page.grid, (0, 0))
    QTest.keyClicks(page.grid, "a")
    before = title(window).tiles
    for move, place in (((-1, 0), (39, 0)), ((0, -1), (39, 23)), ((1, 0), (0, 23)), ((0, 1), (0, 0))):
        page.turns[move].click()
        assert title(window).tiles[place[1]][place[0]] == 97
    assert title(window).tiles == before
    page.turns[1, 0].click()
    QTest.keyClick(page.grid, Qt.Key_Down, Qt.ControlModifier)
    assert title(window).tiles[1][1] == 97 and page.grid.place == (1, 0)
    page.draw.setChecked(True)
    QTest.keyClick(page.grid, Qt.Key_Right, Qt.ControlModifier)
    assert title(window).tiles[1][2] == 97
    undo(window)  # the whole move
    assert title(window).tiles == before
    undo(window)
    assert title(window).tiles[0][0] == 0


def test_colors(window, page):  # noqa: F811
    page.add.click()
    page.back.chosen.emit(0x94)
    page.border.chosen.emit(0x32)
    page.letters.chosen.emit("8")
    screen = title(window)
    assert (screen.back, screen.text, screen.border) == (0x94, 8, 0x32)
    window._show_grid(False)
    page.grid.writing = False
    image = page.grid.grab().toImage()
    shown = {image.pixelColor(x, y).rgb() & 0xFFFFFF for x in range(0, 960, 3) for y in range(240, 264, 3)}
    assert shown == {PALETTE[0x94], PALETTE[0x98]}


def test_f5_starts_with_the_title_only_from_its_page(window, page, monkeypatch):  # noqa: F811
    page.add.click()
    rooms = []
    monkeypatch.setattr(PreviewWindow, "restart", lambda self, room, keep=None: rooms.append(room))
    window.run_game()
    window.open_element("rooms", "sien")
    window.run_game()
    assert rooms == [None, "sien"]
