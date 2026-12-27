"""Pages about the whole game: settings, items, flags, variables and texts."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QSignalBlocker, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QScrollArea, QSpinBox, QStackedWidget,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..abi import GIVE_VERB, GO_VERB, LOOK_VERB, TALK_VERB, USE_VERB, VERB_COUNT
from ..analysis import Analysis, describe_move
from ..assets import encode_text
from ..errors import ProjectError
from ..logic import PANEL_FIELD, verb_columns
from ..model import PROJECT, TEXTS, Item, Project
from ..preview.wheel import ignore_wheel
from ..rules import Move
from .document import Document
from .font_view import FontPage
from .layers import unique
from .memory import MemoryPage
from .page import Page
from .title_view import TitlePage
from .widgets import BAD_FIELD, Choice, ColorButton, NameField, TextField

NOWHERE = "(nigdzie)"
TITLE_PAGE = "Ekran tytułowy"
ROLES = {GO_VERB: " (idź)", TALK_VERB: " (mów)", USE_VERB: " (użyj)", GIVE_VERB: " (daj)", LOOK_VERB: " (patrz)"}
Act = Callable[[Document], None]


SIDEWAYS = "(jak w bok)"


def label_problem(text: str) -> str:
    """Why the text cannot stand in a field of the game's panel; empty when it can."""
    try:
        size = len(encode_text(text)) - 1
    except ProjectError as error:
        return error.message
    return "" if text.strip() and size < PANEL_FIELD else f"nazwa musi mieć od 1 do {PANEL_FIELD - 1} znaków"


class Settings(Page):
    def __init__(self):
        super().__init__()
        self.title = QLineEdit()
        self.title.textEdited.connect(lambda text: self._set("zmiana tytułu", "title", title=text))
        self.sprite = Choice()
        self.sprite.chosen.connect(lambda name: self._set_hero(sprite=name))
        self.walks = {"walk": Choice(), "up": Choice(), "down": Choice()}
        for way, choice in self.walks.items():
            choice.chosen.connect(lambda name, way=way: self._set_hero(**{way: None if name == SIDEWAYS else name}))
        self.start = QLabel(wordWrap=True)
        form = QFormLayout(self)
        self.folder = QLabel(wordWrap=True, textInteractionFlags=Qt.TextSelectableByMouse)
        self.open_folder = QPushButton("Pokaż")
        self.open_folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.document.root))))
        folder = QHBoxLayout()
        folder.addWidget(self.folder, 1)
        folder.addWidget(self.open_folder)
        form.addRow("Tytuł", self.title)
        form.addRow("Folder gry", folder)
        form.addRow("Bohater", self.sprite)
        for way, text in (("walk", "Chód w bok"), ("up", "Chód w górę"), ("down", "Chód w dół")):
            form.addRow(text, self.walks[way])
        form.addRow("Start", self.start)
        self.back, self.letters = ColorButton(), Choice()
        self.back.chosen.connect(lambda color: self._set_panel(back=color))
        self.letters.chosen.connect(lambda text: self._set_panel(text=int(text)))
        form.addRow("Tło panelu", self.back)
        form.addRow("Jasność liter panelu", self.letters)
        self.verbs = []
        for number in range(VERB_COUNT):
            verb = NameField()
            verb.renamed.connect(lambda new, number=number: self._rename_verb(number, new))
            self.verbs.append(verb)
            form.addRow(f"Czasownik {number + 1}" + ROLES.get(number, ""), verb)
        form.addRow(QLabel(f"Czasownik {GO_VERB + 1} jest wybrany, gdy gracz nie wybrał innego. Sam z siebie tylko prowadzi bohatera. "
                           f"Tylko czasowniki {USE_VERB + 1} i {GIVE_VERB + 1} łączą się z przedmiotem z ekwipunku. "
                           "Ostatni czasownik działa bez podchodzenia i nie pasuje do reguł dla każdego czasownika.",
                           wordWrap=True))

    def show_document(self) -> None:
        project = self.document.project
        config = project.config
        if self.title.text() != config.title:
            self.title.setText(config.title)
        self.folder.setText(str(self.document.root))
        self.sprite.show_names(list(project.sprites), config.hero.sprite)
        animations = list(project.sprites.get(config.hero.sprite, {}))
        self.walks["walk"].show_names(animations, config.hero.walk)
        for way in ("up", "down"):
            self.walks[way].show_names([SIDEWAYS, *animations], getattr(config.hero, way) or SIDEWAYS)
        self.back.show_color(config.panel.back)
        self.letters.show_names([str(number) for number in range(0, 16, 2)], str(config.panel.text))
        column, row = config.start.at
        self.start.setText(f"{config.start.room}, {column}, {row}. Zmienia się go w lokacji, w warstwie „Postacie”.")
        for field, verb in zip(self.verbs, config.verbs):
            field.show_name(verb)

    def _set(self, label: str, merge: str, **fields) -> None:
        self.act.emit(lambda document: document.change(
            label, {PROJECT: document.project.config.model_copy(update=fields)}, merge))

    def _set_hero(self, **fields) -> None:
        self.act.emit(lambda document: document.set_hero(**fields))

    def _set_panel(self, **fields) -> None:
        self._set("zmiana kolorów panelu", "", panel=self.document.project.config.panel.model_copy(update=fields))

    def _rename_verb(self, number: int, new: str) -> None:
        def rename(document: Document) -> None:
            problem = label_problem(new)
            if problem:
                raise ProjectError(PROJECT, new, problem)
            verbs = document.project.config.verbs
            verb_columns([*verbs[:number], new, *verbs[number + 1:]])
            document.rename_verb(verbs[number], new)

        self.act.emit(rename)


class EntryPage(Page):
    """A list of names and a form for the selected one."""

    kind = ""
    title = ""
    new_name = ""

    def __init__(self):
        super().__init__()
        self.list = QListWidget()
        self.list.currentRowChanged.connect(lambda _: self._chosen())
        self.add, self.delete = QPushButton("Dodaj"), QPushButton("Usuń")
        self.add.clicked.connect(self._add)
        self.delete.clicked.connect(lambda: self._change(lambda document, name: document.delete(self.kind, name)))
        buttons = QHBoxLayout()
        buttons.addWidget(self.add)
        buttons.addWidget(self.delete)
        side = QVBoxLayout()
        side.addWidget(QLabel(self.title))
        side.addWidget(self.list)
        side.addLayout(buttons)
        self.form = QWidget()
        self.fields = QFormLayout(self.form)
        self.name = NameField()
        self.name.renamed.connect(self._rename)
        self.fields.addRow("Identyfikator", self.name)
        self.build_fields()
        self.uses = QLabel(wordWrap=True)
        self.fields.addRow("Używane w", self.uses)
        layout = QHBoxLayout(self)
        layout.addLayout(side, 1)
        layout.addWidget(self.form, 2)

    def build_fields(self) -> None:
        pass

    def show_entry(self, content) -> None:
        pass

    def new_content(self, name: str):
        return None

    @property
    def selected(self) -> str | None:
        return self.list.currentItem().text() if self.list.currentItem() else None

    def select(self, name: str | None) -> None:
        names = [self.list.item(n).text() for n in range(self.list.count())]
        self.list.setCurrentRow(names.index(name) if name in names else -1)

    def show_document(self) -> None:
        names, current = self.document.names(self.kind), self.selected
        if names != [self.list.item(n).text() for n in range(self.list.count())]:
            first = not self.list.count()
            with QSignalBlocker(self.list):
                self.list.clear()
                self.list.addItems(names)
                self.select(names[0] if first and names else current)
        self._show()

    def _chosen(self) -> None:
        self.document.finish_selection(self.kind, self.selected)
        self._show()

    def _show(self) -> None:
        name = self.selected
        self.form.setVisible(name is not None)
        self.delete.setEnabled(name is not None)
        if name is not None:
            self.name.show_name(name)
            self.uses.setText("\n".join(self.document.uses(self.kind, name)) or "nigdzie")
            self.show_entry(self.document.content(self.kind, name))

    def _change(self, change: Callable[[Document, str], None]) -> None:
        name, row = self.selected, self.list.currentRow()
        if name is None:
            return
        self.act.emit(lambda document: change(document, name))
        if self.selected is None and self.list.count():  # it was deleted
            self.list.setCurrentRow(min(row, self.list.count() - 1))

    def set_content(self, content, field: str = "") -> None:
        self._change(lambda document, name: document.set_entry(
            self.kind, name, content, f"{self.kind}-{name}-{field}"))

    def _add(self) -> None:
        name = unique(self.new_name, self.document.names(self.kind))
        self.act.emit(lambda document: document.create(self.kind, name, self.new_content(name)))
        if name in self.document.names(self.kind):
            self.select(name)
            self.name.setFocus()
            self.name.selectAll()

    def _rename(self, new: str) -> None:
        old = self.selected
        if old is None:
            return
        self.act.emit(lambda document: document.rename(self.kind, old, new))
        if new in self.document.names(self.kind):
            self.select(new)
        else:
            self.name.show_name(old)


class ItemPage(EntryPage):
    kind, title, new_name = "items", "Przedmioty", "przedmiot"

    def build_fields(self) -> None:
        self.label = QLineEdit()
        self.label.textEdited.connect(lambda text: self._set("name", name=text))
        self.look, self.start = TextField(), Choice()
        self.look.edited.connect(lambda: self._set("look", look=self.look.value or None))
        self.start.chosen.connect(lambda room: self._set("start", start=None if room == NOWHERE else room))
        self.fields.addRow("Nazwa", self.label)
        self.fields.addRow("Opis (patrz)", self.look)
        self.fields.addRow("Na początku w", self.start)

    def new_content(self, name: str) -> Item:
        return Item(name="Nowy", start=None)

    def show_entry(self, content: Item) -> None:
        if self.label.text() != content.name:
            self.label.setText(content.name)
        problem = label_problem(content.name)
        self.label.setStyleSheet(BAD_FIELD if problem else "")
        self.label.setToolTip(problem)
        self.look.show_value(content.look or "", self.document.project)
        self.start.show_names([*self.document.names("rooms"), NOWHERE], content.start or NOWHERE)

    def _set(self, field: str, **fields) -> None:
        content = self.document.content(self.kind, self.selected)
        data = {"name": content.name, "start": content.start, "look": content.look} | fields
        self.set_content(Item(**{key: value for key, value in data.items() if key != "look" or value}), field)


class FlagPage(EntryPage):
    kind, title, new_name = "flags", "Flagi (na początku nieustawione)", "flaga"


class VariablePage(EntryPage):
    kind, title, new_name = "vars", "Zmienne (liczby od 0 do 255)", "zmienna"

    def build_fields(self) -> None:
        self.value = QSpinBox(maximum=255)
        ignore_wheel(self.value)
        self.value.valueChanged.connect(lambda value: self.set_content(value, "value"))
        self.fields.addRow("Na początku", self.value)

    def new_content(self, name: str) -> int:
        return 0

    def show_entry(self, content: int) -> None:
        with QSignalBlocker(self.value):
            self.value.setValue(content)


class SharedTextPage(EntryPage):
    kind, title, new_name = "texts", "Teksty wspólne (w regułach: @identyfikator)", "tekst"

    def build_fields(self) -> None:
        self.text = TextField(can_share=False)
        self.text.edited.connect(lambda: self.set_content(self.text.value, "text"))
        self.fields.addRow("Tekst", self.text)

    def new_content(self, name: str) -> str:
        return "Nowy tekst."

    def show_entry(self, content: str) -> None:
        self.text.show_value(content, self.document.project)


class Pages(Page):
    """Several pages side by side."""

    def _join(self, *pages: Page) -> None:
        layout = QHBoxLayout(self)
        self.pages = pages
        for page in pages:
            page.act.connect(self.act)
            layout.addWidget(page)

    def show_document(self) -> None:
        for page in self.pages:
            page.load(self.document)


class NamePage(Pages):
    def __init__(self):
        super().__init__()
        self.flags, self.vars = FlagPage(), VariablePage()
        self._join(self.flags, self.vars)


class DefaultTexts(Page):
    """What the hero says when no rule fits."""

    def __init__(self):
        super().__init__()
        self.fields: dict[str, TextField] = {}
        self._layout = QVBoxLayout(self)
        self._layout.addWidget(QLabel("Odpowiedzi, gdy nie pasuje żadna reguła"))
        area = QScrollArea(widgetResizable=True)
        self._layout.addWidget(area)
        inside = QWidget()
        self._form = QFormLayout(inside)
        area.setWidget(inside)

    def show_document(self) -> None:
        project = self.document.project
        if list(self.fields) != project.config.verbs:
            while self._form.rowCount():
                self._form.removeRow(0)
            self.fields = {}
            for verb in project.config.verbs:
                field = self.fields[verb] = TextField(can_share=False)
                field.edited.connect(lambda verb=verb, field=field: self._set(verb, field.value))
                self._form.addRow(verb, field)
        for verb, field in self.fields.items():
            field.show_value(project.texts.defaults.get(verb, ""), project)

    def _set(self, verb: str, text: str) -> None:
        def change(document: Document) -> None:
            texts = document.project.texts
            changed = texts.model_copy(update={"defaults": texts.defaults | {verb: text}})
            document.change(f"zmiana odpowiedzi: {verb}", {TEXTS: changed}, f"default-{verb}")

        self.act.emit(change)


class TextPage(Pages):
    def __init__(self):
        super().__init__()
        default_texts, self.shared = DefaultTexts(), SharedTextPage()
        self._join(default_texts, self.shared)
        self._default_texts = default_texts

    @property
    def defaults(self) -> dict[str, TextField]:
        return self._default_texts.fields


class CheckPage(Page):
    """Can the game be finished: a way to do it and the moves after which it is too late."""

    longer = Signal()
    opened = Signal(str, str)  # a room and a hotspot

    def __init__(self):
        super().__init__()
        self.summary = QLabel(wordWrap=True)
        self.steps = QTreeWidget(headerHidden=True)
        self.steps.itemActivated.connect(self._open)
        self.steps.itemDoubleClicked.connect(self._open)
        self.more = QPushButton("Sprawdzaj dłużej")
        self.more.clicked.connect(self.longer)
        hint = QLabel("Sprawdzanie zna tylko reguły gry: nie sprawdza zręczności gracza ani wyglądu lokacji. "
                      "Dwuklik na kroku otwiera reguły.", wordWrap=True)
        layout = QVBoxLayout(self)
        layout.addWidget(self.summary)
        layout.addWidget(self.steps, 1)
        layout.addWidget(self.more)
        layout.addWidget(hint)

    def show_document(self) -> None:
        pass  # the window tells when there is something new

    def show_report(self, text: str, analysis: Analysis | None, project: Project) -> None:
        self.summary.setText(text)
        self.more.setVisible(analysis is not None and not analysis.complete)
        self.steps.clear()
        if analysis is None:
            return
        for ending, moves in analysis.endings.items():
            self._add(f"Zakończenie „{' '.join(ending.split())}”", moves, project)
        for moves in analysis.dead_ends:
            self._add("Ślepy zaułek: po ostatnim z tych kroków gry nie da się już ukończyć", moves, project)
        for moves in analysis.loops:
            self._add("Pętla: po ostatnim z tych kroków gra utknie", moves, project)

    def _add(self, title: str, moves: list[Move], project: Project) -> None:
        top = QTreeWidgetItem(self.steps, [title])
        for number, move in enumerate(moves, start=1):
            item = QTreeWidgetItem(top, [f"{number}. {describe_move(move, project)}"])
            item.setData(0, Qt.UserRole, (move.room, move.hotspot))
        top.setExpanded(True)

    def _open(self, item: QTreeWidgetItem) -> None:
        place = item.data(0, Qt.UserRole)
        if place:
            self.opened.emit(*place)


class GameView(QStackedWidget):
    act = Signal(object)

    def __init__(self):
        super().__init__()
        self.pages: dict[str, Page] = {
            "Ustawienia": Settings(), "Czcionka": FontPage(), "Przedmioty": ItemPage(), "Flagi i zmienne": NamePage(), "Teksty": TextPage(),
            TITLE_PAGE: TitlePage(),
            "Sprawdzenie gry": CheckPage(), "Pamięć": MemoryPage()}
        for page in self.pages.values():
            page.act.connect(self.act)
            self.addWidget(page)

    @property
    def font(self) -> FontPage:
        return self.pages["Czcionka"]

    @property
    def title(self) -> TitlePage:
        return self.pages[TITLE_PAGE]

    @property
    def check(self) -> CheckPage:
        return self.pages["Sprawdzenie gry"]

    @property
    def memory(self) -> MemoryPage:
        return self.pages["Pamięć"]

    def load(self, document: Document, title: str) -> None:
        self.setCurrentWidget(self.pages[title])
        self.pages[title].load(document)
