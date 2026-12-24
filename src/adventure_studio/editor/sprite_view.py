"""Shows the animations of a sprite file."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget

from ..model import Project
from ..picture import SPRITE_WIDTH, sprite_pixels
from ..sprites import MAX_HEIGHT, Animation
from .images import color_of

SCALE = 8
FRAME_TIME = 20  # ms, one frame of a PAL Atari


class AnimationWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.animation: Animation | None = None
        self.frame = 0
        self.clock = QTimer(self)
        self.clock.timeout.connect(self._next)

    def play(self, animation: Animation | None) -> None:
        self.animation, self.frame = animation, 0
        self.clock.stop()
        if animation:
            self.clock.start(animation.frame_duration * FRAME_TIME)
        self.update()

    def _next(self) -> None:
        self.frame = (self.frame + 1) % len(self.animation.frames)
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(SPRITE_WIDTH * 2 * SCALE, MAX_HEIGHT * SCALE)

    minimumSizeHint = sizeHint

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#222"))
        if self.animation:
            for y, row in enumerate(sprite_pixels(self.animation, self.frame)):
                for x, color in enumerate(row):
                    if color is not None:
                        painter.fillRect(QRect(x * 2 * SCALE, y * SCALE, 2 * SCALE, SCALE), color_of(color))


class SpriteView(QWidget):
    edited = Signal(str, object, str)

    def __init__(self):
        super().__init__()
        self.project: Project | None = None
        self.name = ""
        self._animations: dict[str, Animation] = {}
        self.list = QListWidget(maximumWidth=260)
        self.list.currentTextChanged.connect(self._show)
        self.picture = AnimationWidget()
        self.text = QLabel()
        self.hero = QPushButton("Użyj jako chodu bohatera")
        self.hero.clicked.connect(self._use_for_hero)
        side = QVBoxLayout()
        side.addWidget(self.picture)
        side.addWidget(self.text)
        side.addWidget(self.hero)
        side.addWidget(QLabel("Animacje rysuje się w Sprite Editorze. Zapisany plik od razu pojawia się tutaj."))
        side.addStretch()
        layout = QHBoxLayout(self)
        layout.addWidget(self.list)
        layout.addLayout(side, 1)

    def load(self, project: Project, name: str) -> None:
        animations = project.sprites[name]
        self.project = project
        if (name, animations) != (self.name, self._animations):
            current = self.list.currentItem().text() if self.list.currentItem() else None
            self.name, self._animations = name, animations
            self.list.blockSignals(True)
            self.list.clear()
            self.list.addItems(list(animations))
            if animations:
                self.list.setCurrentRow(list(animations).index(current) if current in animations else 0)
            self.list.blockSignals(False)
            self._show()
        self._show_hero()

    @property
    def current(self) -> str | None:
        return self.list.currentItem().text() if self.list.currentItem() else None

    def _show(self) -> None:
        animation = self._animations.get(self.current)
        self.picture.play(animation)
        if animation:
            self.text.setText(f"Klatek: {len(animation.frames)}, czas klatki: {animation.frame_duration}, "
                              f"wysokość: {animation.height}, kolorów: {3 if animation.two_players else 1}")
        else:
            self.text.setText("Ten plik nie ma animacji.")
        self._show_hero()

    def _show_hero(self) -> None:
        hero = self.project.config.hero
        used = (hero.sprite, hero.walk) == (self.name, self.current)
        self.hero.setEnabled(self.current is not None and not used)
        self.hero.setText("To jest chód bohatera" if used else "Użyj jako chodu bohatera")

    def _use_for_hero(self) -> None:
        config = self.project.config
        hero = config.hero.model_copy(update={"sprite": self.name, "walk": self.current})
        self.edited.emit("zmiana animacji bohatera", {"project.json": config.model_copy(update={"hero": hero})}, "")

    def hideEvent(self, event) -> None:
        self.picture.clock.stop()
        super().hideEvent(event)

    def showEvent(self, event) -> None:
        if self.project:
            self._show()
        super().showEvent(event)
