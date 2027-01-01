"""Drawing sprites: the animations of a file, their frames and pixels."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel,
    QListView, QListWidget, QListWidgetItem, QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from .. import sprite_edit as edit
from ..errors import ProjectError
from ..picture import SPRITE_WIDTH, sprite_pixels
from ..preview.wheel import ignore_wheel
from ..sprites import MAX_HEIGHT, Animation, parse_sprites
from .document import Document
from .images import color_of
from .layers import unique
from .widgets import Ask, ColorButton

SCALE = 16  # of the grid
SMALL = 4  # of the moving picture
ICON = 2
FRAME_TIME = 20  # ms, one frame of a PAL Atari
BACKGROUND = QColor("#5b6168"), QColor("#535960")  # a chessboard, so that dark colours can be seen too
PENS = {1: "Kolor 1", 2: "Kolor 2", 3: "Oba naraz", 0: "Gumka"}
MOVES = {"left": "←", "right": "→", "up": "↑", "down": "↓", "flip": "Odbij"}


def paint_frame(painter: QPainter, animation: Animation, frame: int, scale: int) -> None:
    """Pixels twice as wide as high, as on the screen."""
    for y, row in enumerate(sprite_pixels(animation, frame)):
        for x, color in enumerate(row):
            painter.fillRect(QRect(x * 2 * scale, y * scale, 2 * scale, scale),
                             BACKGROUND[(x + y) % 2] if color is None else color_of(color))


class AnimationWidget(QWidget):
    """The animation in motion."""

    def __init__(self):
        super().__init__()
        self.animation: Animation | None = None
        self.frame = 0
        self.clock = QTimer(self)
        self.clock.timeout.connect(self._next)

    def play(self, animation: Animation | None) -> None:
        """Another version of an animation goes on from the same frame."""
        same = animation and self.animation and animation.name == self.animation.name
        self.frame = self.frame % len(animation.frames) if same else 0
        self.animation = animation
        time = animation.frame_duration * FRAME_TIME if animation else 0
        if not animation:
            self.clock.stop()
        elif not self.clock.isActive() or self.clock.interval() != time:
            self.clock.start(time)
        self.update()

    def _next(self) -> None:
        self.frame = (self.frame + 1) % len(self.animation.frames)
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(SPRITE_WIDTH * 2 * SMALL, MAX_HEIGHT * SMALL)

    minimumSizeHint = sizeHint

    def paintEvent(self, event) -> None:
        if self.animation:
            painter = QPainter(self)
            painter.translate(0, (MAX_HEIGHT - self.animation.height) * SMALL)
            paint_frame(painter, self.animation, self.frame, SMALL)


class PixelGrid(QWidget):
    """One frame: the left button draws, the right one wipes."""

    painted = Signal(object, bool, bool)  # places, whether to wipe, whether this starts a stroke

    def __init__(self):
        super().__init__()
        self.animation: Animation | None = None
        self.frame = 0
        self._last: tuple[int, int] | None = None  # of the stroke

    def show_frame(self, animation: Animation | None, frame: int) -> None:
        self.animation, self.frame = animation, frame
        self.updateGeometry()
        self.resize(self.sizeHint())
        self.update()

    def sizeHint(self) -> QSize:
        height = self.animation.height if self.animation else 0
        return QSize(SPRITE_WIDTH * 2 * SCALE + 1, height * SCALE + 1)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def pixel_rect(self, x: int, y: int) -> QRect:
        return QRect(x * 2 * SCALE, y * SCALE, 2 * SCALE, SCALE)

    def paintEvent(self, event) -> None:
        if not self.animation:
            return
        painter = QPainter(self)
        paint_frame(painter, self.animation, self.frame, SCALE)
        painter.setPen(QColor(255, 255, 255, 50))
        for x in range(SPRITE_WIDTH + 1):
            painter.drawLine(x * 2 * SCALE, 0, x * 2 * SCALE, self.height())
        for y in range(self.animation.height + 1):
            painter.drawLine(0, y * SCALE, self.width(), y * SCALE)

    def _draw(self, event, starts: bool) -> None:
        point: QPoint = event.position().toPoint()
        here = point.x() // (2 * SCALE), point.y() // SCALE
        wipes = bool(event.buttons() & Qt.RightButton)
        start = here if starts or self._last is None else self._last
        if not starts and here == self._last:
            return
        self._last = here
        steps = max(abs(here[0] - start[0]), abs(here[1] - start[1]), 1)  # a quick mouse skips pixels
        self.painted.emit([(start[0] + round((here[0] - start[0]) * n / steps),
                            start[1] + round((here[1] - start[1]) * n / steps)) for n in range(steps + 1)], wipes, starts)

    def mousePressEvent(self, event) -> None:
        if self.animation and event.button() in (Qt.LeftButton, Qt.RightButton):
            self._draw(event, True)

    def mouseDoubleClickEvent(self, event) -> None:  # Qt sends it in place of the second press
        self.mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._last is not None and event.buttons() & (Qt.LeftButton | Qt.RightButton):
            self._draw(event, False)

    def mouseReleaseEvent(self, event) -> None:
        if not event.buttons() & (Qt.LeftButton | Qt.RightButton):
            self._last = None


class ImportAnimationsDialog(QDialog):
    """Choose which animations from a Sprite Editor file to import, with live preview."""

    def __init__(self, animations: dict[str, Animation], existing: set[str], source_name: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Importuj animacje — {source_name}")
        self._animations = animations
        self._existing = existing

        self.list = QListWidget()
        self.list.setIconSize(QSize(SPRITE_WIDTH * 2 * ICON, MAX_HEIGHT * ICON))
        for name, anim in animations.items():
            mark = "  [istnieje]" if name in existing else ""
            item = QListWidgetItem(
                SpriteView._icon(anim, 0),
                f"{name}  ({len(anim.frames)} kl., 8×{anim.height}){mark}",
            )
            item.setData(Qt.UserRole, name)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            self.list.addItem(item)
        self.list.currentItemChanged.connect(lambda *_: self._show_preview())
        self.list.itemChanged.connect(lambda *_: self._update_ok())

        self.select_all = QPushButton("Zaznacz wszystkie")
        self.select_none = QPushButton("Odznacz wszystkie")
        self.select_all.clicked.connect(lambda: self._check_all(Qt.Checked))
        self.select_none.clicked.connect(lambda: self._check_all(Qt.Unchecked))
        select_row = QHBoxLayout()
        select_row.addWidget(self.select_all)
        select_row.addWidget(self.select_none)
        select_row.addStretch()

        self.replace = QCheckBox("Zastąp istniejące animacje o tej samej nazwie")
        self.replace.setToolTip("Bez zaznaczenia powtarzające się nazwy dostaną nowy numer.")
        self.replace.setVisible(bool(existing & animations.keys()))

        left = QVBoxLayout()
        left.addWidget(QLabel("Wybierz animacje do zaimportowania:"))
        left.addWidget(self.list, 1)
        left.addLayout(select_row)
        left.addWidget(self.replace)

        self.picture = AnimationWidget()
        self.info = QLabel(wordWrap=True)
        right = QVBoxLayout()
        right.addWidget(QLabel("Podgląd"))
        right.addWidget(self.picture)
        right.addWidget(self.info)
        right.addStretch()

        body = QHBoxLayout()
        body.addLayout(left, 1)
        body.addLayout(right)

        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.ok_button = buttons.addButton("Importuj", QDialogButtonBox.AcceptRole)
        buttons.button(QDialogButtonBox.Cancel).setText("Anuluj")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(body, 1)
        layout.addWidget(buttons)
        self.resize(560, 400)
        if self.list.count():
            self.list.setCurrentRow(0)
        self._show_preview()
        self._update_ok()

    def _check_all(self, state: Qt.CheckState) -> None:
        with QSignalBlocker(self.list):
            for row in range(self.list.count()):
                self.list.item(row).setCheckState(state)
        self._update_ok()

    def _show_preview(self) -> None:
        item = self.list.currentItem()
        anim = self._animations.get(item.data(Qt.UserRole)) if item else None
        self.picture.play(anim)
        if anim:
            colors = "3 kolory" if anim.two_players else "1 kolor"
            loop = "tak" if anim.loop else "nie"
            self.info.setText(f"Klatek: {len(anim.frames)}\nCzas klatki: {anim.frame_duration}/50 s\n"
                              f"Rozmiar: 8×{anim.height}\nKolory: {colors}\nPowtarzanie: {loop}")
        else:
            self.info.clear()

    def _update_ok(self) -> None:
        self.ok_button.setEnabled(bool(self.selected_names()))

    def selected_names(self) -> list[str]:
        return [
            self.list.item(row).data(Qt.UserRole)
            for row in range(self.list.count())
            if self.list.item(row).checkState() == Qt.Checked
        ]

    def replace_existing(self) -> bool:
        return self.replace.isChecked()

    def done(self, result: int) -> None:
        self.picture.clock.stop()
        super().done(result)


class SpriteView(QWidget):
    act = Signal(object)  # a change: a function of the document
    refused = Signal(str)

    def __init__(self, ask: Ask, ask_file: Callable[[str, str], Path | None] | None = None):
        super().__init__()
        self.ask = ask
        self._ask_file = ask_file or self._pick_file
        self.document: Document | None = None
        self.name = ""
        self._animations: dict[str, Animation] = {}
        self._wanted: str | None = None  # the animation to show after a change
        self._strokes = 0
        self._drawn: Animation | None = None  # in the thumbnails
        layout = QHBoxLayout(self)
        layout.addLayout(self._build_list())
        layout.addLayout(self._build_frame(), 1)
        layout.addLayout(self._build_side())

    @staticmethod
    def _button(text: str, slot, tip: str = "") -> QPushButton:
        button = QPushButton(text, toolTip=tip)
        button.clicked.connect(lambda: slot())
        return button

    def _build_list(self) -> QVBoxLayout:
        self.list = QListWidget(maximumWidth=220)
        self.list.currentTextChanged.connect(lambda _: self._show())
        self.add = self._button("Nowa…", self._add)
        self.copy = self._button("Powiel…", lambda: self._add(self.current))
        self.rename = self._button("Zmień nazwę…", self._rename)
        self.delete = self._button("Usuń", lambda: self.act.emit(
            lambda document, name=self.current: document.delete_animation(self.name, name)))
        self.import_button = self._button(
            "Importuj z pliku…", self._import_from_file, "Importuj animacje z pliku Sprite Editora (*.json)")
        buttons = QGridLayout()
        for number, button in enumerate((self.add, self.copy, self.rename, self.delete)):
            buttons.addWidget(button, number // 2, number % 2)
        buttons.addWidget(self.import_button, 2, 0, 1, 2)
        column = QVBoxLayout()
        column.addWidget(QLabel("Animacje"))
        column.addWidget(self.list, 1)
        column.addLayout(buttons)
        return column

    def _build_frame(self) -> QVBoxLayout:
        self.grid = PixelGrid()
        self.grid.painted.connect(self._paint)
        area = QScrollArea(alignment=Qt.AlignCenter)
        area.setStyleSheet("QScrollArea { background: #222; }")
        area.setWidget(self.grid)
        self.frames = QListWidget(viewMode=QListView.IconMode, flow=QListView.LeftToRight, wrapping=False,
                                  movement=QListView.Static, horizontalScrollBarPolicy=Qt.ScrollBarAsNeeded)
        self.frames.setIconSize(QSize(SPRITE_WIDTH * 2 * ICON, MAX_HEIGHT * ICON))
        self.frames.setFixedHeight(MAX_HEIGHT * ICON + 50)
        self.frames.currentRowChanged.connect(lambda _: self._show_frame())
        self.add_frame = self._button("Dodaj pustą", lambda: self._add_frame(False))
        self.copy_frame = self._button("Powiel", lambda: self._add_frame(True))
        self.delete_frame = self._button("Usuń", self._delete_frame)
        self.earlier = self._button("◀", lambda: self._move_frame(-1), "Przesuń klatkę wcześniej")
        self.later = self._button("▶", lambda: self._move_frame(1), "Przesuń klatkę dalej")
        buttons = QHBoxLayout()
        buttons.addWidget(QLabel("Klatka:"))
        for button in (self.add_frame, self.copy_frame, self.delete_frame, self.earlier, self.later):
            buttons.addWidget(button)
        buttons.addStretch()
        self.moves = {}
        shifts = QHBoxLayout()
        shifts.addWidget(QLabel("Obrazek:"))
        for move, text in MOVES.items():
            self.moves[move] = self._button(text, lambda move=move: self._edit(
                "przesunięcie obrazka", lambda data, name: edit.transform(data, name, self.frame, move)))
            shifts.addWidget(self.moves[move])
        shifts.addStretch()
        column = QVBoxLayout()
        column.addWidget(area, 1)
        column.addLayout(shifts)
        column.addWidget(self.frames)
        column.addLayout(buttons)
        return column

    def _build_side(self) -> QVBoxLayout:
        self.pens = QButtonGroup(self)
        pens = QGridLayout()
        for number, (value, text) in enumerate(PENS.items()):
            button = QPushButton(text, checkable=True)
            self.pens.addButton(button, value)
            pens.addWidget(button, number // 2, number % 2)
        self.pens.button(1).setChecked(True)
        self.color, self.color2 = ColorButton(), ColorButton()
        self.color.chosen.connect(lambda color: self._edit(
            "zmiana koloru", lambda data, name: edit.set_colors(data, name, color=color)))
        self.color2.chosen.connect(lambda color: self._edit(
            "zmiana koloru", lambda data, name: edit.set_colors(data, name, color2=color)))
        self.height_box = QSpinBox(minimum=1, maximum=MAX_HEIGHT, keyboardTracking=False)
        self.height_box.valueChanged.connect(lambda height: self._edit(
            "zmiana wysokości", lambda data, name: edit.resize(data, name, height)))
        self.duration = QSpinBox(minimum=1, maximum=255, keyboardTracking=False)
        self.duration.valueChanged.connect(lambda value: self._edit(
            "zmiana czasu klatki", lambda data, name: edit.set_timing(data, name, duration=value), "duration"))
        for box in (self.height_box, self.duration):
            ignore_wheel(box)
        self.loop = QCheckBox("Powtarzaj w kółko")
        self.loop.toggled.connect(lambda on: self._edit(
            "zmiana powtarzania", lambda data, name: edit.set_timing(data, name, loop=on)))
        fields = QFormLayout()
        fields.addRow("Kolor 1", self.color)
        fields.addRow("Kolor 2", self.color2)
        fields.addRow("Wysokość", self.height_box)
        fields.addRow("Czas klatki (1/50 s)", self.duration)
        fields.addRow(self.loop)
        self.picture = AnimationWidget()
        self.text = QLabel(wordWrap=True)
        self.hero = self._button("", lambda: self._use_for_hero("walk"))
        self.hero_up = self._button("", lambda: self._use_for_hero("up"))
        self.hero_down = self._button("", lambda: self._use_for_hero("down"))
        column = QVBoxLayout()
        column.addLayout(pens)
        column.addWidget(QLabel("Lewy przycisk myszy rysuje, prawy ściera."))
        column.addLayout(fields)
        column.addWidget(self.picture)
        column.addWidget(self.text)
        for button in (self.hero, self.hero_up, self.hero_down):
            column.addWidget(button)
        column.addStretch()
        return column

    # --- showing -------------------------------------------------------------

    @property
    def current(self) -> str | None:
        return self.list.currentItem().text() if self.list.currentItem() else None

    @property
    def frame(self) -> int:
        return max(0, self.frames.currentRow())

    def load(self, document: Document, name: str) -> None:
        animations = document.project.sprites[name]
        other = (document, name) != (self.document, self.name)
        self.document, self.name = document, name
        current = self._wanted if self._wanted in animations else None if other else self.current
        self._wanted = None
        if other or animations != self._animations:
            row = max(0, self.list.currentRow())
            names = list(animations)
            self._animations = animations
            with QSignalBlocker(self.list):
                self.list.clear()
                self.list.addItems(names)
                if names:
                    self.list.setCurrentRow(names.index(current) if current in names else 0 if other
                                            else min(row, len(names) - 1))
            self._show(0 if other else self.frame)
        elif current != self.current:
            self.list.setCurrentRow(list(animations).index(current))
        self._show_hero()

    def _show(self, frame: int = 0) -> None:
        animation = self._animations.get(self.current)
        self.picture.play(animation)
        for widget in (self.copy, self.rename, self.delete, self.frames, self.add_frame, self.copy_frame,
                       self.height_box, self.duration, self.loop, self.color, self.color2, *self.moves.values()):
            widget.setEnabled(animation is not None)
        with QSignalBlocker(self.frames):
            self._show_thumbnails(animation)
            self.frames.setCurrentRow(min(frame, self.frames.count() - 1))
        if animation:
            for box, value in ((self.height_box, animation.height), (self.duration, animation.frame_duration)):
                with QSignalBlocker(box):
                    box.setValue(value)
            with QSignalBlocker(self.loop):
                self.loop.setChecked(animation.loop)
            self.color.show_color(animation.color)
            self.color2.show_color(animation.color2)
            both = (animation.color | animation.color2) & 254
            for value, color in ((1, animation.color), (2, animation.color2), (3, both)):
                pixmap = QPixmap(16, 16)
                pixmap.fill(color_of(color))
                self.pens.button(value).setIcon(QIcon(pixmap))
            self.text.setText("Używa koloru 2, więc jako postać musi być w lokacji sama z bohaterem."
                              if animation.two_players else "Jeden kolor: w lokacji mogą być dwie takie postacie.")
        else:
            self.text.setText("Ten plik nie ma animacji.")
        self._show_frame()
        self._show_hero()

    def _show_thumbnails(self, animation: Animation | None) -> None:
        """Only the changed ones are drawn again: there may be many."""
        old, self._drawn = self._drawn, animation
        frames = animation.frames if animation else []
        same = bool(old and animation) and (old.color, old.color2) == (animation.color, animation.color2)
        while self.frames.count() > len(frames):
            self.frames.takeItem(self.frames.count() - 1)
        for number, frame in enumerate(frames):
            if number == self.frames.count():
                self.frames.addItem(QListWidgetItem(self._icon(animation, number), str(number + 1)))
            elif not same or old.frames[number] != frame:
                self.frames.item(number).setIcon(self._icon(animation, number))

    @staticmethod
    def _icon(animation: Animation, frame: int) -> QIcon:
        pixmap = QPixmap(SPRITE_WIDTH * 2 * ICON, MAX_HEIGHT * ICON)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.translate(0, (MAX_HEIGHT - animation.height) * ICON)
        paint_frame(painter, animation, frame, ICON)
        painter.end()
        return QIcon(pixmap)

    def _show_frame(self) -> None:
        self.grid.show_frame(self._animations.get(self.current), self.frame)
        count = self.frames.count()
        self.delete_frame.setEnabled(count > 1)
        self.earlier.setEnabled(self.frame > 0)
        self.later.setEnabled(self.frame < count - 1)

    def _show_hero(self) -> None:
        hero = self.document.project.config.hero
        own = hero.sprite == self.name
        for button, way, text in ((self.hero, "walk", "chód bohatera w bok"), (self.hero_up, "up", "chód bohatera w górę"),
                                  (self.hero_down, "down", "chód bohatera w dół")):
            used = own and self.current is not None and getattr(hero, way) == self.current
            button.setEnabled(self.current is not None and not used and (own or way == "walk"))
            button.setText(f"To jest {text}" if used else f"Ustaw jako {text}")

    # --- changes -------------------------------------------------------------

    def _edit(self, label: str, change, merge: str = "") -> None:
        """`change` makes new contents of the file from the old ones and the name of the animation."""
        name, file = self.current, f"sprites/{self.name}.sprite.json"
        if name is not None:
            self.act.emit(lambda document: document.change(
                label, {file: change(document.content("sprites", self.name), name)},
                merge and f"{merge}-{self.name}-{name}"))

    def _paint(self, places: list[tuple[int, int]], wipes: bool, starts: bool) -> None:
        self._strokes += starts
        value = 0 if wipes else self.pens.checkedId()
        self._edit("rysowanie", lambda data, name: edit.set_pixels(
            data, name, self.frame, dict.fromkeys(places, value)), f"stroke-{self._strokes}")

    def _add(self, like: str | None = None) -> None:
        new = self.ask("Nowa animacja", unique(like or "animacja", self._animations))
        if new is None:
            return
        self._wanted = new if new not in self._animations else None
        self.act.emit(lambda document: document.change(
            f"dodanie animacji {new}", {f"sprites/{self.name}.sprite.json":
                                        edit.add_animation(document.content("sprites", self.name), new, like)}))

    def _pick_file(self, title: str, pattern: str) -> Path | None:
        name, _ = QFileDialog.getOpenFileName(self, title, "", pattern)
        return Path(name) if name else None

    def choose_import(self, animations: dict[str, Animation], path: Path) -> tuple[list[str], bool] | None:
        dialog = ImportAnimationsDialog(animations, set(self._animations), path.name, self)
        if dialog.exec() != QDialog.Accepted:
            return None
        return dialog.selected_names(), dialog.replace_existing()

    def _import_from_file(self) -> None:
        path = self._ask_file("Importuj animacje", "Pliki Sprite Editora (*.json)")
        if path is None:
            return
        name = self.name
        try:
            source = path.read_bytes()
            animations = parse_sprites(source, path.name)
        except (ProjectError, OSError) as error:
            self.refused.emit(f"{path.name}: {error.message if isinstance(error, ProjectError) else error}")
            return
        if not animations:
            self.refused.emit(f"{path.name}: plik nie zawiera żadnych animacji.")
            return
        chosen = self.choose_import(animations, path)
        if not chosen:
            return
        names, replace = chosen
        if not names:
            return
        file = f"sprites/{name}.sprite.json"

        def apply(document: Document) -> None:
            if name not in document.project.sprites:  # another program may remove it while the window is open
                raise ProjectError(file, "", f"Sprite'a {name} nie ma już w grze.")
            new_bytes, imported = edit.import_animations(
                document.content("sprites", name), source, names, replace=replace)
            self._wanted = imported[0] if imported else None
            document.change(f"import animacji z {path.name}", {file: new_bytes})

        self.act.emit(apply)

    def _rename(self) -> None:
        old = self.current
        new = self.ask("Nowa nazwa animacji", old)
        if new is not None:
            self._wanted = new if new not in self._animations else None
            self.act.emit(lambda document: document.rename_animation(self.name, old, new))

    def _change_frames(self, label: str, change, frame: int) -> None:
        """`frame` is the one to show afterwards."""
        before = self._animations
        self._edit(label, change)
        if self._animations != before:  # else it was refused
            self.frames.setCurrentRow(min(frame, self.frames.count() - 1))

    def _add_frame(self, duplicate: bool) -> None:
        at = self.frame
        self._change_frames("dodanie klatki", lambda data, name: edit.add_frame(data, name, at, duplicate), at + 1)

    def _delete_frame(self) -> None:
        at = self.frame
        self._change_frames("usunięcie klatki", lambda data, name: edit.delete_frame(data, name, at), max(0, at - 1))

    def _move_frame(self, by: int) -> None:
        at = self.frame
        self._change_frames("przesunięcie klatki", lambda data, name: edit.move_frame(data, name, at, at + by), at + by)

    def _use_for_hero(self, way: str) -> None:
        self.act.emit(lambda document, animation=self.current: document.set_hero(sprite=self.name, **{way: animation}))

    def hideEvent(self, event) -> None:
        self.picture.clock.stop()
        super().hideEvent(event)

    def showEvent(self, event) -> None:
        if self.document and self.name in self.document.project.sprites:
            self._show(self.frame)
        super().showEvent(event)
