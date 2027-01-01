"""The branch "Gra": settings, items, flags, variables and texts."""

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from adventure_studio.editor.game_view import NOWHERE
from adventure_studio.editor.widgets import NameField, TextField
from adventure_studio.model import Item, load_project
from test_editor import app, make_window, undo, window  # noqa: F401


def type_in(field, text):
    """Replace the text of a field key by key; QTest.keyClicks stops the program at a Polish letter."""
    field.setFocus()
    field.selectAll()
    for char in text:
        key = Qt.Key_Return if char == "\n" else 0
        QApplication.sendEvent(field, QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier, char))


def rename(field, text):
    type_in(field, text)
    QTest.keyClick(field, Qt.Key_Return)


def choose(combo, text):
    assert text in [combo.itemText(n) for n in range(combo.count())]
    combo.setCurrentText(text)
    combo.chosen.emit(text)


def page(window, title):
    window.open_element("game", title)
    return window.game_view.currentWidget()


def test_the_tree_has_the_game_branch(window):
    top = window.tree.topLevelItem(0)
    assert top.text(0) == "Gra"
    assert [top.child(n).text(0) for n in range(5)] == ["Ustawienia", "Czcionka", "Przedmioty", "Flagi i zmienne", "Teksty"]
    window.tree.setCurrentItem(top.child(2))
    assert window.current == ("game", "Przedmioty")
    assert not window.delete_action.isEnabled() and not window.rename_action.isEnabled()


def test_settings(window):
    settings = page(window, "Ustawienia")
    type_in(settings.title, "Żółw")
    rename(settings.verbs[2], "Zrób")
    config = window.document.project.config
    assert config.title == "Żółw" and config.verbs[2] == "Zrób"
    assert "Zrób" in window.document.project.texts.defaults
    other = next(name for name in window.document.project.sprites["bohater"] if name != config.hero.walk)
    choose(settings.walks["walk"], other)
    choose(settings.walks["up"], other)
    assert window.document.project.config.hero.walks == [other, other]
    choose(settings.walks["up"], "(jak w bok)")
    assert window.document.project.config.hero.walks == [other]
    rename(settings.verbs[3], "Zrób")
    assert "już jest" in window.told[-1] and settings.verbs[3].text() == "Weź"
    for _ in range(5):
        undo(window)
    assert settings.title.text() == "Mini" and settings.verbs[2].text() == "Użyj"


def test_a_verb_must_fit_its_field(window):
    settings = page(window, "Ustawienia")
    rename(settings.verbs[2], "Wykorzystaj")
    assert "9" in window.told[-1] and window.document.project.config.verbs[2] == "Użyj"
    rename(settings.verbs[3], "Podnieś")
    rename(settings.verbs[0], "Wędrujemy")
    assert "razem o 3" in window.told[-1] and window.document.project.config.verbs[0] == "Idź"


def test_items(window):
    items = page(window, "Przedmioty")
    items.add.click()
    rename(items.name, "but")
    type_in(items.label, "But")
    type_in(items.look.edit, "Stary but.\nDziurawy.")
    choose(items.start, "sien")
    assert window.document.project.items["but"] == Item(name="But", start="sien", look="Stary but.\nDziurawy.")
    choose(items.start, NOWHERE)
    type_in(items.look.edit, "")
    items.look.edit.clear()
    assert window.document.project.items["but"] == Item(name="But", start=None)
    assert items.uses.text() == "nigdzie"
    items.delete.click()
    assert list(window.document.project.items) == ["klucz"] and items.selected == "klucz"
    items.delete.click()
    assert "rooms/pokoj.json: klucz" in window.told[-1] and "rooms/pokoj.json: klucz" in items.uses.text()


def test_flags_and_variables(window):
    names = page(window, "Flagi i zmienne")
    names.flags.add.click()
    rename(names.flags.name, "wie")
    names.vars.add.click()
    rename(names.vars.name, "punkty")
    names.vars.value.setValue(7)
    config = window.document.project.config
    assert config.flags == ["otwarte", "ok", "wie"] and config.vars == {"licznik": 0, "punkty": 7}
    names.flags.select("otwarte")
    names.flags.delete.click()
    assert "używają" in window.told[-1]
    rename(names.flags.name, "Zła nazwa")
    assert "małe litery" in window.told[-1] and names.flags.name.text() == "otwarte"


def test_undo_that_removes_the_selected_entry(window):
    items = page(window, "Przedmioty")
    items.add.click()
    assert items.selected == "przedmiot"
    undo(window)
    assert items.selected is None and not items.form.isVisible()


def test_texts(window):
    texts = page(window, "Teksty")
    type_in(texts.defaults["Daj"].edit, "Nie chce.")
    texts.shared.add.click()
    rename(texts.shared.name, "echo")
    type_in(texts.shared.text.edit, "Echo…")
    found = window.document.project.texts
    assert found.defaults["Daj"] == "Nie chce." and found.shared["echo"] == "Echo…"


def test_typing_is_one_undo_step(window):
    texts = page(window, "Teksty")
    type_in(texts.defaults["Daj"].edit, "Nie.")
    type_in(texts.defaults["Patrz"].edit, "Nic.")
    undo(window)
    found = window.document.project.texts.defaults
    assert found["Daj"] == "Nie." and found["Patrz"] == "To nie zadziała."


@pytest.fixture
def field(app, window):
    def make(text, **options):
        field = TextField(**options)
        field.show_value(text, window.document.project)
        return field

    return make


def test_text_field_counts_lines_and_pages(field):
    assert field("Jeden.\nDwa.").info.text() == "2 z 6 wierszy"
    assert field("\n".join("abcdefg")).info.text() == "7 wierszy, 2 strony po 6"
    assert field("a\nb\nc", lines=2).info.text() == "3 wiersze, 2 strony po 2"
    assert field("Dobrze.", single=True).info.text() == "7 z 38 znaków"


def test_text_field_shows_mistakes(field):
    assert "'€'" in field("Cena: 5 €").info.text()
    assert "słowo dłuższe" in field("a" * 39).info.text()
    assert "jednym wierszu" in field("słowo " * 8, single=True).info.text()


def test_text_field_knows_shared_texts(field):
    assert field("@cisza").info.text() == "wspólny tekst: Nikt nie odpowiada."
    assert "brak" in field("@nic").info.text()
    found = []
    one = field("Hej.")
    one.edited.connect(lambda: found.append(one.value))
    one.shared_menu.aboutToShow.emit()
    one.shared_menu.actions()[0].trigger()
    assert found == ["@cisza"]


def test_a_name_without_enter_is_saved(window):
    flags = page(window, "Flagi i zmienne")
    field = next(field for field in flags.findChildren(NameField) if field.isVisible())
    old = field.text()
    type_in(field, "nowa_nazwa")
    assert window.save()
    assert "nowa_nazwa" in load_project(window.document.root).config.flags and old != "nowa_nazwa"


def test_a_name_without_enter_counts_when_closing(window):
    settings = page(window, "Ustawienia")
    type_in(settings.verbs[3], "Bierz")
    asked = []
    window.ask_save = lambda: asked.append(1) or "cancel"
    window.close()
    assert asked and window.isVisible() and window.document.project.config.verbs[3] == "Bierz"
    window.ask_save = lambda: "discard"


def test_a_refused_name_stops_saving_and_closing(window):
    settings = page(window, "Ustawienia")
    type_in(settings.title, "Inny")
    type_in(settings.verbs[3], "Użyj")
    assert not window.save() and len(window.told) == 1
    assert window.document.changed_files() == {"project.yaml"}
    type_in(settings.verbs[3], "Użyj")
    window.close()
    assert window.isVisible() and len(window.told) == 2
    window.ask_save = lambda: "discard"


def test_shared_texts_are_not_offered_where_they_do_not_work(window):
    texts = page(window, "Teksty")
    for field in (texts.shared.text, *texts.defaults.values()):
        assert field.shared.isHidden()
    field = texts.defaults["Daj"]
    type_in(field.edit, "@cisza")
    assert field.edit.styleSheet() and "@" in field.info.text()


def test_a_long_shared_text_does_not_fit_in_one_line(field, window):
    window.document.project.texts.shared["dlugi"] = "Raz.\nDwa."
    assert "jednym wierszu" in field("@dlugi", single=True).info.text()
    assert field("@dlugi", single=True).edit.styleSheet()
    assert field("@dlugi").info.text() == "wspólny tekst: Raz.\nDwa."


def test_colours_of_the_panel(window):
    settings, before = page(window, "Ustawienia"), window.document.project.config
    assert (settings.back.color, settings.letters.currentText()) == (0x92, "12")
    settings.back.chosen.emit(0x34)
    choose(settings.letters, "8")
    panel = window.document.project.config.panel
    assert (panel.back, panel.text) == (0x34, 8)
    undo(window)
    undo(window)
    assert window.document.project.config == before and settings.back.color == 0x92
