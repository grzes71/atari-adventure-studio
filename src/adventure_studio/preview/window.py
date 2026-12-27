"""The preview window: the picture, the toolbar and the state panel."""

from __future__ import annotations

import sys
import time
import traceback

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QAction, QImage, QPainter
from PySide6.QtWidgets import QComboBox, QDockWidget, QLabel, QMainWindow, QSizePolicy, QVBoxLayout, QWidget

from ..emulator import SCREEN_HEIGHT, SCREEN_WIDTH, EmulatorError
from ..errors import ProjectError
from ..game_state import GameState
from ..model import has_room
from .audio import Speaker
from .session import Session
from .settings import settings
from .state_panel import NOWHERE_NAME, StatePanel
from .watcher import Watcher
from .wheel import ignore_wheel

MARGIN = 24  # the emulator adds this many empty columns on each side
WIDTH, HEIGHT = SCREEN_WIDTH - 2 * MARGIN, SCREEN_HEIGHT
BORDER_LEFT, BORDER_TOP = 8, 24  # around the game in what is left
CURSOR_WIDTH, CURSOR_HEIGHT = 160, 192  # its pixels are twice as wide as the picture's
MAX_CATCH_UP = 3  # frames run at once after a delay; the rest are dropped
PANEL_PERIOD = 0.2
WATCH_PERIOD = 500  # ms
ERROR = "background: #8c1c13; color: white; padding: 8px;"
BUSY = "background: #22577a; color: white; padding: 8px;"

KEYS = {
    Qt.Key_Left: "left", Qt.Key_A: "left",
    Qt.Key_Right: "right", Qt.Key_D: "right",
    Qt.Key_Up: "up", Qt.Key_W: "up",
    Qt.Key_Down: "down", Qt.Key_S: "down",
    Qt.Key_Space: "fire", Qt.Key_Return: "fire", Qt.Key_Enter: "fire",
}


class Screen(QWidget):
    """Shows the picture and turns the keyboard and the mouse into the joystick."""

    def __init__(self, session: Session):
        super().__init__()
        self.session = session
        self._image: QImage | None = None
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(WIDTH, HEIGHT)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def show_picture(self, pixels: bytes, palette: list[int]) -> None:
        image = QImage(pixels, SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_WIDTH, QImage.Format_Indexed8)
        image.setColorTable([0xFF000000 | color for color in palette])
        self._image = image.copy(MARGIN, 0, WIDTH, HEIGHT)
        self.update()

    def picture_rect(self) -> QRect:
        """The largest whole multiple of the picture that fits, in the middle."""
        scale = max(1, min(self.width() // WIDTH, self.height() // HEIGHT))
        rect = QRect(0, 0, WIDTH * scale, HEIGHT * scale)
        rect.moveCenter(self.rect().center())
        return rect

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.black)
        if self._image:
            painter.drawImage(self.picture_rect(), self._image)

    def game_point(self, place: QPoint) -> tuple[int, int] | None:
        """The place of the game's cursor under this point; None outside of the game's picture."""
        rect = self.picture_rect()
        scale = rect.width() // WIDTH
        x = (place.x() - rect.x()) // scale - BORDER_LEFT
        y = (place.y() - rect.y()) // scale - BORDER_TOP
        return (x // 2, y) if 0 <= x < 2 * CURSOR_WIDTH and 0 <= y < CURSOR_HEIGHT else None

    def mouseMoveEvent(self, event) -> None:
        self._point(event)

    def mousePressEvent(self, event) -> None:
        self._point(event, event.button() == Qt.LeftButton)

    def mouseDoubleClickEvent(self, event) -> None:  # Qt sends it in place of the second press
        self._point(event, event.button() == Qt.LeftButton, again=True)

    def _point(self, event, click: bool = False, again: bool = False) -> None:
        place = self.game_point(event.position().toPoint())
        if place:
            try:
                self.session.point(*place)
                if click:
                    self.session.click(place[1], again)
            except EmulatorError:
                pass  # the next frame reports it

    def keyPressEvent(self, event) -> None:
        name = KEYS.get(event.key())
        if name is None:
            super().keyPressEvent(event)
        elif not event.isAutoRepeat():
            self.session.keys.press(name)

    def keyReleaseEvent(self, event) -> None:
        name = KEYS.get(event.key())
        if name is None:
            super().keyReleaseEvent(event)
        elif not event.isAutoRepeat():
            self.session.keys.release(name)

    def focusOutEvent(self, event) -> None:
        self.session.keys.release_all()
        super().focusOutEvent(event)


class PreviewWindow(QMainWindow):
    def __init__(self, session: Session, room: str | None = None, start: bool = True,
                 speaker: Speaker | None = None):
        super().__init__()
        self.session = session
        self.speaker = speaker or Speaker()
        self.start_room = room
        self.screen = Screen(session)
        self.panel = StatePanel()
        self.panel.edit_finished.connect(lambda: self.screen.setFocus())
        self.panel.flag_edited.connect(lambda name, value: self._edit(session.set_flag, name, value))
        self.panel.var_edited.connect(lambda name, value: self._edit(session.set_var, name, value))
        self.panel.item_edited.connect(
            lambda name, place: self._edit(session.move_item, name, None if place == NOWHERE_NAME else place)
        )
        self.error = QLabel(wordWrap=True, visible=False, textInteractionFlags=Qt.TextSelectableByMouse)

        layout = QVBoxLayout(self.screen)  # over the picture, so that it keeps its size
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.error)
        layout.addStretch()
        self.setCentralWidget(self.screen)
        dock = QDockWidget("Stan gry", features=QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        dock.setWidget(self.panel)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        self._add_toolbar()

        self.clock = QTimer(self, singleShot=True, timerType=Qt.PreciseTimer)
        self.clock.timeout.connect(self._tick)
        self._due = 0.0
        self._panel_due = 0.0
        self.resize(WIDTH * 2 + 300, HEIGHT * 2 + 60)
        self.screen.setFocus()
        self.watcher = Watcher(session.root)
        self.watch_clock = QTimer(self, interval=WATCH_PERIOD)
        self.watch_clock.timeout.connect(self.check_files)
        self.watch_clock.start()
        if start:
            self.restart(room)

    def _add_toolbar(self) -> None:
        bar = self.addToolBar("Podgląd")
        bar.setMovable(False)

        def action(text: str, slot, shortcut: str | None = None, checkable: bool = False) -> QAction:
            result = QAction(text, self, checkable=checkable)
            if shortcut:
                result.setShortcut(shortcut)
                result.setText(f"{text} ({shortcut})")
            result.setAutoRepeat(False)
            result.triggered.connect(slot)
            bar.addAction(result)
            return result

        self.start_action = action("Od początku", lambda: self.restart(None))
        bar.addWidget(QLabel(" Lokacja: "))
        self.rooms = QComboBox(focusPolicy=Qt.NoFocus, sizeAdjustPolicy=QComboBox.AdjustToContents)
        self.rooms.textActivated.connect(lambda room: self.restart(room))
        bar.addWidget(self.rooms)
        self.reload_action = action("Wczytaj ponownie", lambda: self.restart(self.start_room), "F5")
        self.keep_action = action("Wczytaj ze stanem", self.restart_here, "F6")
        self.keep_action.setToolTip("Wczytaj bieżącą lokację, zachowując flagi, zmienne i przedmioty")
        self.pause_action = action("Pauza", self._pause, "P", checkable=True)
        self.ntsc_action = action("NTSC", self._change_system, checkable=True)
        self.sound_action = action("Dźwięk", self._switch_sound, "M", checkable=True)
        self.sound_action.setChecked(settings().value("dzwiek", True, bool))
        self.zoom = QComboBox(focusPolicy=Qt.NoFocus)
        self.zoom.addItems(["1×", "2×", "3×", "4×"])
        self.zoom.setCurrentIndex(1)
        self.zoom.activated.connect(lambda index: self._zoom(index + 1))
        bar.addWidget(QLabel(" Powiększenie: "))
        bar.addWidget(self.zoom)
        ignore_wheel(self.rooms)
        ignore_wheel(self.zoom)

    # --- running the game ----------------------------------------------------

    def restart(self, room: str | None, keep: GameState | None = None) -> None:
        """Build and start again; on an error the old game goes on."""
        self.watcher.mark()  # before building, so that later changes count
        self.show_message("Buduję grę…", BUSY)
        self.error.repaint()
        if self.speaker.problem:
            self.statusBar().clearMessage()
        self.speaker.close()  # building takes a while; the sound card is looked for again
        try:
            self.session.restart(room, keep)
        except (ProjectError, EmulatorError, OSError) as error:
            self.show_error(str(error))
        except Exception as error:  # a bug must not close the window, least of all without a word
            traceback.print_exc()
            self.show_error(f"Błąd programu: {type(error).__name__}: {error}")
        else:
            self.start_room = room
            self.session.paused = False
            self.pause_action.setChecked(False)
            self.show_error("")
            self._show_project()
        if self.session.emulator:
            self.start_clock()

    def _show_project(self) -> None:
        project = self.session.project
        self.setWindowTitle(f"{project.config.title} — podgląd")
        self.rooms.clear()
        self.rooms.addItems(list(project.rooms))
        self.rooms.setCurrentText(self.start_room or project.config.start.room)
        self.panel.set_project(project)
        self._panel_due = 0.0
        self.screen.setFocus()  # the old panel may have had it

    def check_files(self) -> None:
        """Load the changed project; the game goes on in the same room."""
        if self.watcher.changed():
            self.restart_here()

    def restart_here(self) -> None:
        """Start in the current room with the current flags, variables and items."""
        state = self.session.state
        if state and state.mode == "TITLE":
            self.restart(None)
            return
        room = state.room if state else self.start_room
        if room and not has_room(self.session.root, room):
            room = None
        self.restart(room, state)

    def start_clock(self) -> None:
        self._due = time.perf_counter()
        self.clock.start(0)

    def _tick(self) -> None:
        for _ in range(MAX_CATCH_UP):
            if time.perf_counter() < self._due:
                break
            if not self.advance():
                return
            self._due += self.session.frame_time
        else:
            self._due = max(self._due, time.perf_counter())
        self.clock.start(max(0, int((self._due - time.perf_counter()) * 1000)))

    def advance(self) -> bool:
        """Run one frame and show it; False when the emulator is gone."""
        try:
            frame = self.session.step()
        except RuntimeError as error:
            self.show_error(f"{error}. Wybierz „Od początku”, żeby uruchomić grę jeszcze raz.")
            self.clock.stop()
            self.speaker.close()
            self.session.close()
            return False
        self.screen.show_picture(frame.pixels, self.session.emulator.palette)
        if self.sound_action.isChecked() and not self.session.paused:
            self._play(frame.sound)
        now = time.perf_counter()
        if now >= self._panel_due:
            self._panel_due = now + PANEL_PERIOD
            self.panel.show_state(self.session.state)
        return True

    def _play(self, samples: bytes) -> None:
        before = self.speaker.problem
        self.speaker.play(samples)
        if self.speaker.problem != before:
            self.statusBar().showMessage(self.speaker.problem)

    def _edit(self, change, *values) -> None:
        if self.session.emulator:
            try:
                change(*values)
            except EmulatorError:
                pass  # the next frame reports it

    def show_error(self, text: str) -> None:
        self.show_message(text, ERROR)

    def show_message(self, text: str, style: str) -> None:
        self.error.setStyleSheet(style)
        self.error.setText(text)
        self.error.setVisible(bool(text))

    # --- toolbar -------------------------------------------------------------

    def _pause(self, paused: bool) -> None:
        self.session.paused = paused
        self.speaker.stop()

    def _switch_sound(self, on: bool) -> None:
        settings().setValue("dzwiek", on)
        self.speaker.stop()

    def _change_system(self, ntsc: bool) -> None:
        self.session.pal = not ntsc
        self.restart(self.start_room)

    def _zoom(self, scale: int) -> None:
        self.showNormal()
        extra = self.size() - self.screen.size()
        self.resize(WIDTH * scale + extra.width(), HEIGHT * scale + extra.height())

    def closeEvent(self, event) -> None:
        self.clock.stop()
        self.watch_clock.stop()
        self.speaker.close()
        self.session.close()
        super().closeEvent(event)


def run(session: Session, room: str | None = None) -> int:
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(["aas"])
    window = PreviewWindow(session, room, start=False)
    window.show()
    app.processEvents()  # the first build may take a while, so the window comes first
    window.restart(room)

    def report(kind, error, trace) -> None:
        window.show_error(f"Błąd programu: {kind.__name__}: {error}")
        previous(kind, error, trace)

    previous, sys.excepthook = sys.excepthook, report
    try:
        return app.exec()
    finally:
        sys.excepthook = previous
