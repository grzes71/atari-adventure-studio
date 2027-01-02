"""The editor's window: the project tree, the open element, its panels and the list of problems."""

from __future__ import annotations

import re
import sys
import traceback
import unicodedata
from itertools import count
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDockWidget, QFileDialog, QInputDialog, QLabel, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QScrollArea, QSpinBox, QStackedWidget, QStyle, QTabWidget, QTreeWidget,
    QTreeWidgetItem,
)

from ..analysis import Analysis, summary, warnings
from ..bands import band_at, room_bands
from ..errors import ProjectError
from ..model import (
    BAND_COLORS, FOLDERS, FONT, ITEMS, MIN_BAND_ROWS, PROJECT, SCREEN_ROWS, TEXTS, TITLE_MUSIC, TITLE_SCREEN, Prefab,
    Project, Room, file_name, parse_file,
)
from ..paths import PAGE, version
from ..preview.session import Session
from ..preview.watcher import Watcher
from ..preview.wheel import ignore_wheel
from ..preview.window import PreviewWindow
from ..sprite_edit import new_file
from .analyst import Analyst
from .background import Background
from .canvas import RoomCanvas
from .dialog_view import DialogView, nodes_with
from .document import Document, is_free
from .game_view import TITLE_PAGE, GameView
from .games import remember_game
from .forms import FORMS, MapForm, ObjectForm, RoomForm
from .layers import LAYERS, NEW_COLORS, cut_prefab, empty_band, new_bands, unique
from .memory import Built, count_memory, export_game
from .prefab_editor import CharsetView, PrefabView
from .rules_view import RulesView, places_of
from .sound_view import SoundView
from .sprite_view import SpriteView
from .start import StartDialog, ask_new_game, ask_open_game
from .widgets import NameField, NewName, new_content

KINDS = {"game": "Gra", "rooms": "Lokacje", "dialogs": "Dialogi", "sounds": "Dźwięki",
         "prefabs": "Prefaby", "charsets": "Zestawy znaków", "sprites": "Sprite'y"}
LAYER_NAMES = {"map": "Tło", "objects": "Obiekty", "hotspots": "Hotspoty", "walk": "Strefy ruchu",
               "actors": "Postacie"}
NEW_WALK = (2, 14, 37, 17)
CHECK_DELAY = 300  # ms after the last change
ANALYSIS_DELAY = 1200  # ms after that
LONG_CHECK = 60.0, 1_500_000  # seconds and states
WATCH_PERIOD = 500


class EditorWindow(QMainWindow):
    def __init__(self, document: Document):
        super().__init__()
        self.document = document
        self.current: tuple[str, str] | None = None  # kind and name of the open element
        self._names = None
        self._refused = False  # whether the last change was
        self.preview: PreviewWindow | None = None

        self.canvas = RoomCanvas()
        self.canvas.changed.connect(self.apply)
        self.canvas.refused.connect(self.tell)
        self.canvas.selected.connect(self._show_item)
        self.canvas.hovered.connect(self._show_place)
        self.room_view = QScrollArea(alignment=Qt.AlignCenter)
        self.room_view.setStyleSheet("QScrollArea { background: #222; }")
        self.room_view.setWidget(self.canvas)
        self.empty = QLabel("Wybierz lokację z listy po lewej.", alignment=Qt.AlignCenter)
        self.views = QStackedWidget()
        self.views.addWidget(self.empty)
        self.rules_view = RulesView(lambda title, name: self.ask_name(title, name))
        self.rules_view.act.connect(lambda change: self.attempt(change, self.document))
        self.room_tabs = QTabWidget(documentMode=True)
        self.room_tabs.addTab(self.room_view, "Ekran")
        self.room_tabs.addTab(self.rules_view, "Reguły")
        self.views.addWidget(self.room_tabs)
        self.prefab_view, self.charset_view, self.sprite_view = PrefabView(), CharsetView(), SpriteView(
            lambda title, name: self.ask_name(title, name),
            lambda title, pattern: self.ask_file(title, pattern))
        self.prefab_view.edited.connect(self.apply)
        self.prefab_view.refused.connect(self.tell)
        self.prefab_view.hovered.connect(lambda x, y: self.place_label.setText(f"kolumna {x}, wiersz {y}"))
        self.sprite_view.act.connect(lambda change: self.attempt(change, self.document))
        self.sprite_view.refused.connect(self.tell)
        self.game_view = GameView()
        self.game_view.font.load_requested.connect(self.load_font)
        self.game_view.title.music_requested.connect(self.load_music)
        self.game_view.title.hovered.connect(lambda x, y: self.place_label.setText(f"kolumna {x}, wiersz {y}"))
        self.game_view.check.longer.connect(self.check_longer)
        self.game_view.check.opened.connect(self._open_step)
        self.game_view.act.connect(lambda change: self.attempt(change, self.document))
        self.dialog_view = DialogView(lambda title, name: self.ask_name(title, name))
        self.dialog_view.act.connect(lambda change: self.attempt(change, self.document))
        self.sound_view = SoundView()
        self.sound_view.act.connect(lambda change: self.attempt(change, self.document))
        self.sound_view.refused.connect(lambda text: self.tell(text))
        for view in (self.prefab_view, self.charset_view, self.sprite_view, self.game_view, self.dialog_view,
                     self.sound_view):
            self.views.addWidget(view)
        self.setCentralWidget(self.views)

        self._add_docks()
        self._add_actions()
        self.room_tabs.currentChanged.connect(lambda _: self._show_current())
        self.place_label = QLabel()
        self.statusBar().addPermanentWidget(self.place_label)

        self.checker = QTimer(self, singleShot=True, interval=CHECK_DELAY)
        self.checker.timeout.connect(self.check_problems)
        self.analysis: Analysis | None = None
        self.checked: Project | None = None  # the version of the game that the analysis is about
        self.analyst = Analyst(self)
        self.analyst.finished.connect(self._analysed)
        self.analysis_clock = QTimer(self, singleShot=True, interval=ANALYSIS_DELAY)
        self.analysis_clock.timeout.connect(lambda: self.analyst.start(self.checked))
        self.builder = Background(self)
        self.builder.finished.connect(self._built)
        self.game_view.memory.counted.connect(self.count_memory)
        self._building: Project | None = None  # the version of the game that is being built
        self._exporting = False
        self.watcher = Watcher(document.root)
        self.watch_clock = QTimer(self, interval=WATCH_PERIOD)
        self.watch_clock.timeout.connect(self.check_files)
        self.watch_clock.start()
        self.resize(1480, 820)
        self.refresh()
        self.check_problems()
        self.open_element("rooms", document.project.config.start.room)

    # --- building the window -------------------------------------------------

    def _dock(self, title: str, widget, area) -> QDockWidget:
        dock = QDockWidget(title, features=QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        dock.setWidget(widget)
        self.addDockWidget(area, dock)
        return dock

    def _add_docks(self) -> None:
        self.tree = QTreeWidget(headerHidden=True, contextMenuPolicy=Qt.ActionsContextMenu)
        self.tree.currentItemChanged.connect(self._tree_chosen)
        self._dock("Projekt", self.tree, Qt.LeftDockWidgetArea)

        self.forms = {form.layer: form for form in (cls(lambda title, name: self.ask_name(title, name)) for cls in FORMS)}
        self.form_stack = QStackedWidget()
        for form in self.forms.values():
            area = QScrollArea(widgetResizable=True)
            area.setWidget(form)
            self.form_stack.addWidget(area)
            form.edited.connect(self.apply)
            form.refused.connect(self.tell)
            form.place.connect(self.canvas.place_next)
            form.delete_requested.connect(self.canvas.delete_selected)
            form.moved.connect(self.canvas.select)
        map_form: MapForm = self.forms["map"]
        map_form.cut_requested.connect(self._cut_prefab)
        self.forms["hotspots"].rules_requested.connect(self.open_rules)
        object_form: ObjectForm = self.forms["objects"]
        object_form.state_shown.connect(self.canvas.show_state)
        self.item_dock = self._dock("Element", self.form_stack, Qt.RightDockWidgetArea)
        self.room_form = RoomForm()
        self.room_form.edited.connect(self.apply)
        self.room_form.refused.connect(self.tell)
        self.room_form.opened.connect(lambda name: self.open_element("prefabs", name))
        self.room_dock = self._dock("Pasy i kolory", self.room_form, Qt.RightDockWidgetArea)
        self.tabifyDockWidget(self.item_dock, self.room_dock)
        self.item_dock.raise_()

        self.problem_list = QListWidget()
        self.problem_list.itemActivated.connect(self._open_problem)
        self._dock("Problemy", self.problem_list, Qt.BottomDockWidgetArea)
        self.resizeDocks([self.problem_list.parent()], [110], Qt.Vertical)
        self.resizeDocks([self.tree.parent(), self.item_dock], [170, 300], Qt.Horizontal)

    def _action(self, text: str, slot, shortcut=None) -> QAction:
        action = QAction(text, self)
        if isinstance(shortcut, QKeySequence.StandardKey):
            action.setShortcuts(shortcut)  # all of them: redo has two
        elif shortcut:
            action.setShortcut(shortcut)
        action.triggered.connect(lambda: slot())
        return action

    def _add_actions(self) -> None:
        self.save_action = self._action("Zapisz", self.save, QKeySequence.Save)
        self.save_as_action = self._action("Zapisz jako…", self.save_as, "Ctrl+Shift+S")
        self.run_action = self._action("Uruchom tu (F5)", self.run_game, "F5")
        self.run_action.setToolTip("Zapisz i uruchom grę od tej lokacji")
        self.export_action = self._action("Eksportuj .xex…", self.export)
        self.undo_action = self._action("Cofnij", lambda: self._step(self.document.undo), QKeySequence.Undo)
        self.redo_action = self._action("Ponów", lambda: self._step(self.document.redo), QKeySequence.Redo)
        self.new_room_action = self._action("Nowa lokacja…", self.new_room)
        self.new_dialog_action = self._action("Nowy dialog…", self.new_dialog)
        self.new_sound_action = self._action("Nowy dźwięk…", self.new_sound)
        self.new_prefab_action = self._action("Nowy prefab…", self.new_prefab)
        self.new_band_action = self._action("Nowy pas…", self.new_band)
        self.new_sprite_action = self._action("Nowy sprite…", self.new_sprite)
        self.add_charset_action = self._action("Dodaj zestaw znaków…", lambda: self.add_files("charsets"))
        self.add_sprites_action = self._action("Dodaj sprite'y z pliku…", lambda: self.add_files("sprites"))
        new = [self.new_room_action, self.new_dialog_action, self.new_sound_action, self.new_prefab_action,
               self.new_band_action, self.new_sprite_action, self.add_charset_action, self.add_sprites_action]
        self.duplicate_action = self._action("Duplikuj…", self.duplicate)
        self.rename_action = self._action("Zmień nazwę…", self.rename, "F2")
        self.delete_action = self._action("Usuń…", self.delete)
        element = [self.duplicate_action, self.rename_action, self.delete_action]
        separator = QAction(self)
        separator.setSeparator(True)
        self.tree.addActions([*new, separator, *element])

        self.game_menu = self.menuBar().addMenu("&Gra")
        self.game_menu.addAction(self._action("Nowa gra…", lambda: self.open_other(ask_new_game(self))))
        self.game_menu.addAction(self._action("Otwórz…", lambda: self.open_other(ask_open_game(self)), QKeySequence.Open))
        self.game_menu.addSeparator()
        self.game_menu.addActions([self.save_action, self.save_as_action, self.run_action, self.export_action])
        self.game_menu.addSeparator()
        self.game_menu.addAction(self._action("Zamknij", self.close))
        edit_menu = self.menuBar().addMenu("&Edycja")
        edit_menu.addActions([self.undo_action, self.redo_action])
        self.project_menu = self.menuBar().addMenu("&Projekt")
        self.project_menu.addActions(new)
        self.project_menu.addSeparator()
        self.project_menu.addActions(element)
        view_menu = self.menuBar().addMenu("&Widok")
        grid = QAction("Siatka", self, checkable=True, checked=True, shortcut="G")
        grid.toggled.connect(self._show_grid)
        view_menu.addAction(grid)

        bar = self.toolbar = self.addToolBar("Narzędzia")
        bar.setMovable(False)
        bar.addActions([self.save_action, self.undo_action, self.redo_action])
        bar.addSeparator()
        group = QActionGroup(self)
        self.layer_actions = {}
        for number, (layer, text) in enumerate(LAYER_NAMES.items(), start=1):
            action = QAction(text, group, checkable=True, shortcut=f"Ctrl+{number}")
            action.setToolTip(f"{text} (Ctrl+{number})")
            action.triggered.connect(lambda _, layer=layer: self.set_layer(layer))
            self.layer_actions[layer] = action
            view_menu.addAction(action)
            bar.addAction(action)
        self.menuBar().addMenu("Pomo&c").addAction(self._action("About…", self.show_about))
        self.layer_actions["map"].setChecked(True)
        bar.addSeparator()
        self.zoom = QComboBox(focusPolicy=Qt.NoFocus)
        self.zoom.addItems(["1×", "2×", "3×", "4×", "5×"])
        self.zoom.setCurrentIndex(self.canvas.scale - 1)
        self.zoom.activated.connect(lambda index: self.set_scale(index + 1))
        ignore_wheel(self.zoom)
        bar.addWidget(QLabel(" Powiększenie: "))
        bar.addWidget(self.zoom)
        bar.addSeparator()
        bar.addAction(self.run_action)

    # --- questions; tests replace these --------------------------------------

    def tell(self, text: str) -> None:
        QMessageBox.warning(self, "Atari Adventure Studio", text)

    def show_about(self) -> None:
        box = QMessageBox(QMessageBox.Information, "Atari Adventure Studio", "", QMessageBox.Close, self)
        box.setTextFormat(Qt.RichText)
        box.setTextInteractionFlags(Qt.TextBrowserInteraction)
        box.setText(f'<div style="white-space: nowrap"><h3>Atari Adventure Studio</h3><p>Wersja {version()}</p>'
                    f'<p>Projekt na GitHubie:<br><a href="{PAGE}">{PAGE}</a></p></div>')
        box.button(QMessageBox.Close).setText("Zamknij")
        box.exec()

    def ask_name(self, title: str, name: str = "") -> str | None:
        text, ok = QInputDialog.getText(self, title, "Nazwa (małe litery a–z, cyfry i _):", text=name)
        return text.strip() if ok else None

    def ask_yes(self, question: str) -> bool:
        return QMessageBox.question(self, "Atari Adventure Studio", question) == QMessageBox.Yes

    def ask_files(self, title: str, pattern: str) -> list[Path]:
        names, _ = QFileDialog.getOpenFileNames(self, title, "", pattern)
        return [Path(name) for name in names]

    def ask_file(self, title: str, pattern: str) -> Path | None:
        name, _ = QFileDialog.getOpenFileName(self, title, "", pattern)
        return Path(name) if name else None

    def ask_folder(self, title: str) -> Path | None:
        name = QFileDialog.getExistingDirectory(self, title, str(self.document.root.parent))
        return Path(name) if name else None

    def ask_export(self, name: str) -> Path | None:
        path, _ = QFileDialog.getSaveFileName(self, "Eksportuj grę", name, "Program Atari (*.xex)")
        return Path(path) if path else None

    def ask_export_end(self) -> str:
        return self._ask("Eksport gry jeszcze trwa. Po zamknięciu okna plik .xex nie powstanie.",
                         {"wait": "Poczekaj", "drop": "Zamknij mimo to"}, "wait")

    def _ask(self, text: str, buttons: dict[str, str], default: str) -> str:
        """One of the keys of `buttons`; closing the box means the default."""
        box = QMessageBox(QMessageBox.Question, "Atari Adventure Studio", text, parent=self)
        found = {box.addButton(label, QMessageBox.ActionRole): key for key, label in buttons.items()}
        for button, key in found.items():
            if key == default:
                box.setDefaultButton(button)
                box.setEscapeButton(button)
        box.exec()
        return found.get(box.clickedButton(), default)

    def ask_conflict(self, files: list[str]) -> str:
        return self._ask(
            "Te pliki zmienił inny program, a w edytorze mają niezapisane zmiany:\n\n" + "\n".join(files),
            {"mine": "Zachowaj moje", "disk": "Wczytaj z dysku"}, "mine")

    def ask_overwrite(self, files: list[str]) -> bool:
        return self.ask_yes(
            "Tych plików nie da się wczytać z dysku:\n\n" + "\n".join(files)
            + "\n\nEdytor ma ich poprzednie, dobre wersje. Zapisać je w miejsce zepsutych?")

    def ask_save(self) -> str:
        return self._ask("Zapisać zmiany przed zamknięciem?",
                         {"save": "Zapisz", "discard": "Odrzuć", "cancel": "Anuluj"}, "cancel")

    # --- changes -------------------------------------------------------------

    def apply(self, label: str, files, merge: str = "", new: NewName | None = None) -> None:
        """`new` is added to the project in the same step."""
        self.attempt(lambda: self.document.change(
            label, files | (self.document.with_new(*new) if new else {}), merge or None))

    def attempt(self, change, *values) -> bool:
        """Do something that may be refused."""
        try:
            change(*values)
        except ProjectError as error:
            self._refused = True
            self.tell(error.message)
            self.refresh()
            return False
        self.refresh()
        return True

    def _step(self, step) -> None:
        self.canvas.cancel()
        step()
        self.refresh()

    def refresh(self) -> None:
        """Show the document as it is now."""
        document = self.document
        changed = bool(document.changed_files())
        self.setWindowTitle(f"{'* ' if changed else ''}{document.project.config.title} — edytor")
        for action, text, label in ((self.undo_action, "Cofnij", document.label_undo),
                                    (self.redo_action, "Ponów", document.label_redo)):
            action.setEnabled(label is not None)
            action.setText(text)
            action.setToolTip(f"{text}: {label}" if label else text)
        self._fill_tree()
        if self.current and self.current[1] not in self.names_of(self.current[0]):
            self.current = None
        self._show_current()
        self.checker.start()

    def _show_current(self) -> None:
        kind, name = self.current or (None, "")
        self._enable_actions()
        is_room = kind == "rooms"
        on_screen = is_room and self.room_tabs.currentWidget() is self.room_view
        self.item_dock.setVisible(on_screen)
        self.room_dock.setVisible(on_screen)
        for action in self.layer_actions.values():
            action.setEnabled(on_screen)
        if is_room:
            self.views.setCurrentWidget(self.room_tabs)
            self.room_dock.setWindowTitle("Pasy i kolory")
            self.room_form.load(self.document.project, name)
            self.canvas.show_room(self.document.project, name)
            if on_screen:
                self._show_item()
            else:
                self.place_label.clear()
                self.rules_view.load(self.document, name)
        else:
            self.show_other(kind, name)

    def _enable_actions(self) -> None:
        """Naming and removing need an element chosen in the tree, not a heading."""
        item = self.tree.currentItem()
        chosen = self.current is not None and item is not None and item.data(0, Qt.UserRole) == self.current
        for action in (self.duplicate_action, self.rename_action, self.delete_action):
            action.setEnabled(chosen and self.current[0] != "game")

    def show_other(self, kind: str | None, name: str) -> None:
        project, like = self.document.project, self.canvas.room
        self.place_label.clear()
        if kind == "prefabs":
            self.prefab_view.load(project, name, like)
            self.views.setCurrentWidget(self.prefab_view)
        elif kind == "charsets":
            self.charset_view.load(project, name, like)
            self.views.setCurrentWidget(self.charset_view)
        elif kind == "dialogs":
            self.dialog_view.load(self.document, name)
            self.views.setCurrentWidget(self.dialog_view)
        elif kind == "sounds":
            self.sound_view.load(self.document, name)
            self.views.setCurrentWidget(self.sound_view)
        elif kind == "game":
            self.game_view.load(self.document, name)
            self.views.setCurrentWidget(self.game_view)
        elif kind == "sprites":
            self.sprite_view.load(self.document, name)
            self.views.setCurrentWidget(self.sprite_view)
        else:
            self.views.setCurrentWidget(self.empty)

    def set_scale(self, scale: int) -> None:
        self.canvas.set_scale(scale)
        self.prefab_view.set_scale(scale)
        self.game_view.title.set_scale(scale)

    def open_rules(self, place: str | None = None, rule: int | None = None) -> None:
        """Show the rules of the open room, of the selected hotspot if no place is given."""
        spots, selection = self.document.project.rooms[self.current[1]].hotspots, self.canvas.selection
        if place is None and self.canvas.layer == "hotspots" and selection is not None:
            place = spots[selection].id
        self.room_tabs.setCurrentWidget(self.rules_view)
        if place is not None:
            self.rules_view.select(place, rule)

    def _show_item(self) -> None:
        self.document.finish_selection(self.canvas.layer, self.canvas.selection)
        self.forms[self.canvas.layer].load(self.document.project, self.canvas.room, self.canvas.selection)

    def _show_place(self, column: int, row: int) -> None:
        band = band_at(room_bands(self.document.project, self.canvas.room), row)
        self.place_label.setText(f"kolumna {column}, wiersz {row}    " + (f"zestaw {band.charset}" if band else "nie ma pasa"))

    def _show_grid(self, shown: bool) -> None:
        self.canvas.show_grid = shown
        self.canvas.update()
        self.game_view.title.show_grid(shown)

    def set_layer(self, layer: str) -> None:
        self.layer_actions[layer].setChecked(True)
        self.form_stack.setCurrentIndex(list(self.forms).index(layer))
        self.canvas.set_layer(layer)

    # --- the project tree ----------------------------------------------------

    def names_of(self, kind: str) -> list[str]:
        return list(self.game_view.pages) if kind == "game" else self.document.names(kind)

    def _fill_tree(self) -> None:
        names = {kind: self.names_of(kind) for kind in KINDS}
        if names == self._names:
            return
        self._names = names
        self.tree.blockSignals(True)
        open_kinds = {self.tree.topLevelItem(n).data(0, Qt.UserRole)[0]
                      for n in range(self.tree.topLevelItemCount()) if self.tree.topLevelItem(n).isExpanded()}
        self.tree.clear()
        for kind, title in KINDS.items():
            top = QTreeWidgetItem(self.tree, [title])
            top.setData(0, Qt.UserRole, (kind, None))
            for name in names[kind]:
                item = QTreeWidgetItem(top, [name])
                item.setData(0, Qt.UserRole, (kind, name))
                if (kind, name) == self.current:
                    self.tree.setCurrentItem(item)
            top.setExpanded(kind in (open_kinds or {"game", "rooms"}))
        self.tree.blockSignals(False)

    def _tree_chosen(self, item, _previous) -> None:
        if item:
            kind, name = item.data(0, Qt.UserRole)
            if name:
                self.open_element(kind, name)
        self._enable_actions()

    def open_element(self, kind: str, name: str) -> None:
        if name not in self.names_of(kind):
            return
        self.current = kind, name
        self.tree.blockSignals(True)
        top = self.tree.topLevelItem(list(KINDS).index(kind))
        self.tree.setCurrentItem(top.child(self.names_of(kind).index(name)))
        self.tree.blockSignals(False)
        self._show_current()

    # --- creating, naming and removing ---------------------------------------

    def new_room(self) -> None:
        project = self.document.project
        if not project.charsets:
            self.tell("Najpierw dodaj zestaw znaków.")
            return
        name = self.ask_name("Nowa lokacja", unique("lokacja", project.rooms))
        if name is None:
            return
        like = self.canvas.room if self.canvas.room in project.rooms else None
        names, bands = new_bands(project, name, like, next(iter(project.charsets)))
        shared = project.rooms[like].shared_color if like else NEW_COLORS[BAND_COLORS]
        room = Room(bands=names, shared_color=shared, map=[], walk=[NEW_WALK])
        files = {file_name("prefabs", band): content for band, content in bands.items()}
        self.create("rooms", name, room, files)

    def new_dialog(self) -> None:
        project = self.document.project
        name = self.ask_name("Nowy dialog", unique("dialog", project.dialogs))
        if name is not None:
            room = self.canvas.room if self.canvas.room in project.rooms else project.config.start.room
            self.create("dialogs", name, new_content("dialogs", room))

    def new_sound(self) -> None:
        name = self.ask_name("Nowy dźwięk", unique("dzwiek", self.document.project.sounds))
        if name is not None:
            self.create("sounds", name, new_content("sounds"))

    def new_sprite(self) -> None:
        name = self.ask_name("Nowy sprite", unique("postac", self.document.project.sprites))
        if name is not None:
            self.create("sprites", name, new_file())

    def new_prefab(self) -> None:
        project = self.document.project
        if not project.charsets:
            self.tell("Najpierw dodaj zestaw znaków.")
            return
        name = self.ask_name("Nowy prefab", unique("prefab", project.prefabs))
        if name is not None:
            room = project.rooms.get(self.canvas.room)
            charset = self.current[1] if self.current and self.current[0] == "charsets" else None
            bands = room_bands(project, self.canvas.room) if charset is None and room else []
            charset = charset or bands and bands[0].charset
            if charset not in project.charsets:
                charset = next(iter(project.charsets))
            self.create("prefabs", name, Prefab(charset=charset, width=4, height=4, tiles=[[0] * 4] * 4))

    def new_band(self) -> None:
        """With the charset and colours of the band chosen in the room, and the rows that it has left."""
        project = self.document.project
        if not project.charsets:
            self.tell("Najpierw dodaj zestaw znaków.")
            return
        name = self.ask_name("Nowy pas", unique("pas", project.prefabs))
        if name is None:
            return
        bands = room_bands(project, self.canvas.room) if self.canvas.room in project.rooms else []
        free = SCREEN_ROWS - sum(band.rows for band in bands)
        chosen = project.prefabs.get(self.room_form.current) if bands else None
        charset = chosen.charset if chosen else next(iter(project.charsets))
        colors = chosen.colors if chosen and chosen.colors else NEW_COLORS[:BAND_COLORS]
        self.create("prefabs", name, empty_band(free if free >= MIN_BAND_ROWS else SCREEN_ROWS // 2, charset, colors))

    def add_files(self, kind: str) -> None:
        """Copy files made in other programs into the project, byte for byte."""
        titles = {"charsets": ("Dodaj zestaw znaków", "Zestawy znaków (*.fnt)"),
                  "sprites": ("Dodaj sprite'y", "Pliki Sprite Editora (*.json)")}
        for path in self.ask_files(*titles[kind]):
            name = plain_name(path.name.removesuffix(FOLDERS[kind]))
            file = file_name(kind, name)
            known = name in self.document.names(kind)
            if known and not self.ask_yes(f"{name}: taki plik już jest w projekcie. Zastąpić go?"):
                continue
            try:
                content = parse_file(file, path.read_bytes())
                if not known:
                    self.document.check_name(kind, name, path)
            except (ProjectError, OSError) as error:
                self.tell(f"{path.name}: {error.message if isinstance(error, ProjectError) else error}")
                continue
            self.apply(f"dodanie pliku {path.name}", {file: content})
            self.open_element(kind, name)

    def load_font(self) -> None:
        """The game's folder gets a copy of the font."""
        self._load_single(FONT, "czcionka", "Wczytaj czcionkę", "Czcionki (*.fnt)")

    def load_music(self) -> None:
        """The game's folder gets a copy of the song."""
        self._load_single(TITLE_MUSIC, "muzyka", "Wybierz muzykę", "Music DSL (*.dsl)")

    def _load_single(self, file: str, label: str, title: str, pattern: str) -> None:
        path = self.ask_file(title, pattern)
        if path is None:
            return
        try:
            content = parse_file(file, path.read_bytes())
        except (ProjectError, OSError) as error:
            self.tell(f"{path.name}: {error.message if isinstance(error, ProjectError) else error}")
            return
        self.apply(f"{label} {path.name}", {file: content})

    def create(self, kind: str, name: str, content, files=None) -> bool:
        if not self.attempt(self.document.create, kind, name, content, files):
            return False
        self.open_element(kind, name)
        return True

    def duplicate(self) -> None:
        kind, old = self.current
        name = self.ask_name(f"Kopia: {old}", unique(old, self.document.names(kind)))
        if name is not None:
            self.create(kind, name, self.document.content(kind, old))

    def rename(self) -> None:
        kind, old = self.current
        name = self.ask_name(f"Nowa nazwa: {old}", old)
        if name is not None and self.attempt(self.document.rename, kind, old, name):
            self.open_element(kind, name)

    def delete(self) -> None:
        self.attempt(self.document.delete, *self.current)

    def _cut_prefab(self) -> None:
        def cut(rect) -> None:
            try:
                prefab = cut_prefab(self.document.project, self.canvas.room, rect)
            except ProjectError as error:
                self.tell(error.message)
                return
            name = self.ask_name("Nowy prefab", unique("prefab", self.document.project.prefabs))
            if name is not None:
                self.attempt(self.document.create, "prefabs", name, prefab)

        self.canvas.draw_next(cut)
        self.statusBar().showMessage("Zaznacz fragment tła, przeciągając myszą. Esc rezygnuje.", 8000)

    # --- problems ------------------------------------------------------------

    def check_problems(self) -> None:
        """List what is wrong now; the search for a way to finish the game follows in the background."""
        self.checker.stop()
        problems, project = self.document.problems(), self.document.project
        if problems or project != self.checked:
            self.analysis_clock.stop()
            self.analyst.stop()
            self.analysis = self.checked = None
        idle = self.analysis is None and not self.analysis_clock.isActive() and not self.analyst.busy
        if not problems and idle:  # also when a result was dropped because of a change taken back since
            self.checked = project
            self.analysis_clock.start()
        self._list_problems(problems)

    def check_longer(self) -> None:
        if self.checked is not None and not self.analyst.busy:
            self.analysis_clock.stop()
            self.analyst.start(self.checked, *LONG_CHECK)
            self.analysis = None
            self._list_problems([])

    def _analysed(self, analysis: Analysis | None) -> None:
        if self.checked != self.document.project:
            return  # changed a moment ago; check_problems will start again
        self.analysis = analysis or Analysis()
        self._list_problems([])

    def _list_problems(self, problems: list[ProjectError]) -> None:
        if problems:
            text = "Najpierw trzeba poprawić błędy z listy na dole."
        else:
            text = summary(self.analysis) if self.analysis else "Sprawdzam, czy grę da się ukończyć…"
        project = self.document.project
        self.game_view.check.show_report(text, self.analysis, project)
        self.problem_list.clear()
        if not problems:
            self.problem_list.addItem(f"Brak błędów. {text}")
        for problem in problems:
            self._list_problem(problem, str(problem))
        if not problems:
            sign = self.style().standardIcon(QStyle.SP_MessageBoxWarning)
            for warning in warnings(project, self.analysis):
                self._list_problem(warning, f"Ostrzeżenie: {warning}").setIcon(sign)

    def _list_problem(self, problem: ProjectError, text: str) -> QListWidgetItem:
        item = QListWidgetItem(text, self.problem_list)
        item.setData(Qt.UserRole, (problem.file, problem.item, problem.rule))
        return item

    def _open_step(self, room: str, hotspot: str) -> None:
        if room in self.document.project.rooms:
            self.open_element("rooms", room)
            self.open_rules(hotspot)

    def _open_problem(self, item) -> None:
        file, element, rule = item.data(Qt.UserRole) or ("", "", None)
        start = self.document.project.config.start.room
        if (file, element) == (PROJECT, "start") and start in self.document.project.rooms:
            self.open_element("rooms", start)  # the hero is moved there
            self.room_tabs.setCurrentWidget(self.room_view)
            self.set_layer("actors")
            self.canvas.select(len(self.document.project.rooms[start].npcs))
            return
        page = {ITEMS: "Przedmioty", TEXTS: "Teksty", PROJECT: "Ustawienia",
                FONT: "Czcionka", TITLE_SCREEN: TITLE_PAGE, TITLE_MUSIC: TITLE_PAGE}.get(file)
        if (file, element) == (PROJECT, "letters"):
            page = "Czcionka"
        if page:
            self.open_element("game", page)
            if page == "Przedmioty":
                self.game_view.currentWidget().select(element)
            return
        kind, _, name = file.partition("/")
        if kind not in KINDS:
            return
        self.open_element(kind, name.partition(".")[0])
        if kind == "rooms":
            self._open_place(element, rule)
        elif kind == "dialogs" and self.current == (kind, name.partition(".")[0]):
            nodes = nodes_with(self.document.project.dialogs[self.current[1]], element)
            if nodes:
                self.dialog_view.select(nodes[0])

    def _open_place(self, element: str, rule: int | None) -> None:
        """Show the element of the open room that a problem is about."""
        room = self.document.project.rooms[self.canvas.room]
        for layer in ("hotspots", "objects"):
            ids = [one.id for one in LAYERS[layer].content(self.document.project, self.canvas.room)]
            if element in ids and rule is None:
                self.room_tabs.setCurrentWidget(self.room_view)
                self.set_layer(layer)
                self.canvas.select(ids.index(element))
                return
        if rule is not None:
            self.open_rules(element, rule - 1 if rule else None)
        elif element in ("on_enter", "on_exit"):
            self.open_rules(element)
        elif element:
            place = next(iter(places_of(room, element)), None)
            if place:
                self.open_rules(*place)

    # --- the disk ------------------------------------------------------------

    def _finish_typing(self) -> bool:
        """A number or a name typed without Enter counts too; false when the name is refused."""
        for box in self.findChildren(QSpinBox):
            box.interpretText()
        self._refused = False
        for field in self.findChildren(NameField):
            field.finish()
        return not self._refused

    def save(self) -> bool:
        if not self._finish_typing() or not self._load_disk_changes():
            return False
        if self.document.broken and not self.ask_overwrite(sorted(self.document.broken)):
            return False
        try:
            self.document.save()
        except ProjectError as error:
            self.tell(f"{error}\n\nZmiany w tym pliku nie są zapisane.")
            return False
        finally:
            self.watcher.mark()
            self.refresh()
        self.statusBar().showMessage("Zapisano", 3000)
        return True

    def save_as(self) -> None:
        """Put the game with all its files in another folder and go on with that copy."""
        if not self._finish_typing() or not self._load_disk_changes():
            return
        folder = self.ask_folder("Zapisz jako: wybierz lub utwórz folder")
        if folder is None:
            return
        if folder.resolve() == self.document.root:
            self.tell("To jest folder tej gry. Wybierz inny albo użyj polecenia „Zapisz”.")
            return
        if folder.exists() and not is_free(folder):
            name = self.document.root.name
            inside = next(place for number in count(1)
                          if is_free(place := folder / (name if number == 1 else f"{name} {number}")))
            if not self.ask_yes(f"Folder {folder.name} nie jest pusty. Zapisać grę w nowym folderze {inside}?"):
                return
            folder = inside
        if not self.attempt(self.document.save_as, folder):
            return
        if self.preview:  # it shows the game in the old folder
            self.preview.close()
            self.preview = None
        self.watcher = Watcher(self.document.root)
        remember_game(self.document.root)
        self.refresh()
        self.statusBar().showMessage(f"Zapisano w {self.document.root}", 5000)

    def check_files(self) -> None:
        if self.watcher.changed() or self.document.broken:
            self._load_disk_changes()

    def _load_disk_changes(self) -> bool:
        """False when the files in the editor could not be reconciled with the disk."""
        before = self.document.project, dict(self.document.broken)
        change = self.document.check_disk()
        if (self.document.project, self.document.broken) != before or change.conflicts:
            self.refresh()
        if not change.conflicts:
            return True
        self.watch_clock.stop()  # the box runs its own event loop
        try:
            if self.ask_conflict(sorted(change.conflicts)) == "disk":
                return self.attempt(self.document.take_disk_version, change.conflicts)
            self.document.keep_mine(change.conflicts)
        finally:
            self.watch_clock.start()
        return True

    # --- running and closing -------------------------------------------------

    def run_game(self) -> None:
        """Save and start the game in the open room, or from the title screen when that is open; the preview then follows every save."""
        if not self.save():
            return
        room = self.canvas.room if self.canvas.room in self.document.project.rooms else None
        if self.current == ("game", TITLE_PAGE) and self.document.project.title_screen:
            room = None
        if self.preview is None or not self.preview.isVisible():
            self.preview = PreviewWindow(Session(self.document.root), room, start=False)
            self.preview.show()
            QApplication.processEvents()  # the first build may take a while
        self.preview.restart(room)
        self.preview.raise_()
        self.preview.activateWindow()

    def count_memory(self) -> None:
        self._begin_building(count_memory, self.document.project)

    def export(self) -> None:
        """Save, then build the game and put it in the chosen place."""
        problems = self.document.problems()
        if problems:
            self.tell(f"Najpierw popraw błędy w grze. Pierwszy z nich:\n\n{problems[0]}")
            return
        target = self.ask_export(str(self.document.root / f"{self.document.root.name}.xex"))
        if target and self.save():
            self.statusBar().showMessage("Buduję grę…")
            self._begin_building(export_game, self.document.root, target)

    def _begin_building(self, function, *args) -> None:
        self._building = self.document.project
        self._exporting = function is export_game
        self.export_action.setEnabled(False)
        self.game_view.memory.show_busy()
        self.builder.run(function, *args)

    def _built(self, built: Built | None) -> None:
        built = built or Built(None, "Budowanie zostało przerwane, być może zabrakło pamięci.")
        self.export_action.setEnabled(True)
        self.game_view.memory.show_built(built, self._building)
        if built.exported:
            size = built.exported.stat().st_size / 1024
            self.statusBar().showMessage(f"Zapisano {built.exported.name} ({size:.0f} KB)", 10000)
        elif self._exporting:
            self.statusBar().clearMessage()
            self.tell(f"Nie udało się wyeksportować gry.\n\n{built.problem}")

    def open_other(self, root: Path | None) -> None:
        """Another game in place of this one."""
        if root is None:
            return
        try:
            Document(root)  # better to learn now that it cannot be opened
        except ProjectError as error:
            self.tell(str(error))
            return
        QApplication.setQuitOnLastWindowClosed(False)  # there is no window for a moment
        if self.close():
            open_window(Document(root))  # read after closing, because this may be the game just saved
        QApplication.setQuitOnLastWindowClosed(True)

    def closeEvent(self, event) -> None:
        if not self._finish_typing():
            event.ignore()
            return
        if self.document.changed_files():
            answer = self.ask_save()
            if answer == "cancel" or (answer == "save" and not self.save()):
                event.ignore()
                return
        if self.builder.busy and self._exporting and self.ask_export_end() == "wait":
            event.ignore()
            return
        self.watch_clock.stop()
        self.checker.stop()
        self.analysis_clock.stop()
        self.analyst.stop()
        self.sound_view.close_sound()
        self.builder.stop()
        if self.preview:
            self.preview.close()
        super().closeEvent(event)


def plain_name(text: str) -> str:
    """A name allowed in the project, made of any file name."""
    text = unicodedata.normalize("NFKD", text.lower().replace("ł", "l"))
    text = text.encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", text.removesuffix(".json").removesuffix(".fnt")).strip("_")[:40] or "plik"


def report(text: str) -> None:
    """An error before there is a window; pythonw.exe has no console to print it on."""
    if sys.stderr:
        print(f"Błąd: {text}", file=sys.stderr)
    else:
        QMessageBox.critical(None, "Atari Adventure Studio", text)


_open: list[EditorWindow] = []  # keeps the window alive


def open_window(document: Document) -> EditorWindow:
    window = EditorWindow(document)
    _open[:] = [window]
    window.show()
    remember_game(document.root)
    return window


def run(root: Path | None) -> int:
    app = QApplication.instance() or QApplication(["aas"])
    app.setQuitOnLastWindowClosed(False)  # the start dialog is not the last window
    if root is None:
        dialog = StartDialog()
        if not dialog.exec():
            return 0
        root = dialog.game
    try:
        open_window(Document(root))
    except ProjectError as error:
        report(str(error))
        return 1
    app.setQuitOnLastWindowClosed(True)

    def show_bug(kind, error, trace) -> None:
        traceback.print_exception(kind, error, trace)
        _open[0].tell(f"Błąd programu: {kind.__name__}: {error}")

    previous, sys.excepthook = sys.excepthook, show_bug
    try:
        return app.exec()
    finally:
        sys.excepthook = previous
