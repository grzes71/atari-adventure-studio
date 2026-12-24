"""A sound as a table of steps, with ready ones to begin with and a button to listen."""

from __future__ import annotations

import math
import threading

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QMenu, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..errors import ProjectError
from ..listen import Listener
from ..model import MAX_SOUND_STEPS, Sound, SoundStep
from ..preview.audio import Speaker
from ..preview.wheel import ignore_wheel
from .document import Document
from .widgets import Choice, follow

TONES = {"pure": "czysty", "noise": "szum", "buzz": "brzęczenie"}
NOTES = "C Cis D Dis E F Fis G Gis A Ais B".split()
PAL_CLOCK = 1773447


def _sound(tone: str, *steps: tuple[int, int, int]) -> Sound:
    return Sound(steps=[SoundStep(tone=tone, pitch=pitch, volume=volume, frames=frames)
                        for pitch, volume, frames in steps])


PRESETS = {
    "drzwi": _sound("buzz", (180, 6, 4), (150, 8, 4), (165, 7, 4), (120, 9, 3), (0, 0, 3), (250, 12, 3), (250, 6, 3)),
    "klucz": _sound("pure", (20, 8, 2), (14, 9, 2), (0, 0, 3), (18, 9, 2), (12, 10, 3), (12, 4, 3)),
    "podniesienie": _sound("pure", (80, 8, 3), (60, 9, 3), (40, 10, 4), (40, 5, 3)),
    "sukces": _sound("pure", (121, 10, 6), (96, 10, 6), (80, 10, 6), (60, 11, 12), (60, 6, 6), (60, 3, 6)),
    "błąd": _sound("buzz", (120, 10, 8), (0, 0, 2), (200, 10, 16)),
    "plusk": _sound("noise", (4, 12, 2), (10, 10, 3), (20, 8, 4), (35, 6, 5), (50, 4, 6), (70, 2, 6)),
    "wybuch": _sound("noise", (60, 15, 4), (90, 14, 6), (120, 12, 8), (160, 9, 10), (200, 6, 12), (240, 3, 14)),
    "dzwon": _sound("pure", (47, 14, 3), (47, 11, 6), (47, 8, 10), (47, 5, 14), (47, 3, 18), (47, 1, 20)),
}


def note_name(pitch: int) -> str:
    """The nearest note of a pure tone; C4 is the middle one."""
    number = round(69 + 12 * math.log2(PAL_CLOCK / 28 / (2 * (pitch + 1)) / 440))
    return f"{NOTES[number % 12]}{number // 12 - 1}"


def describe_pitch(step: SoundStep) -> str:
    """A note, or a warning: at every 15th pitch this tone of POKEY gives no sound."""
    if step.tone == "pure":
        return note_name(step.pitch)
    return "cisza" if step.tone == "buzz" and step.pitch % 15 == 14 else ""


class SoundView(QWidget):
    act = Signal(object)  # a function of the document
    refused = Signal(str)
    _recorded = Signal(object)  # samples, or a text about what went wrong; from the other thread

    def __init__(self, speaker: Speaker | None = None):
        super().__init__()
        self.document: Document | None = None
        self.name = ""
        self._steps: list[SoundStep] = []
        self._steps_of = ""
        self.speaker = speaker or Speaker()
        self.listener = Listener()
        self._thread: threading.Thread | None = None
        self._recorded.connect(self._play)

        self.play = QPushButton("Posłuchaj")
        self.play.clicked.connect(self.listen)
        self.ready = QPushButton("Wstaw gotowy")
        menu = QMenu(self)
        for name in PRESETS:
            menu.addAction(name).triggered.connect(lambda _=False, name=name: self.use_preset(name))
        self.ready.setMenu(menu)
        self.length = QLabel()
        top = QHBoxLayout()
        for widget in (self.play, self.ready, self.length):
            top.addWidget(widget)
        top.addStretch()

        self.table = QTableWidget(0, 4, selectionBehavior=QAbstractItemView.SelectRows,
                                  selectionMode=QAbstractItemView.SingleSelection, alternatingRowColors=True,
                                  editTriggers=QAbstractItemView.NoEditTriggers, showGrid=False)
        self.table.setHorizontalHeaderLabels(["Barwa", "Wysokość", "Głośność", "Czas"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.currentCellChanged.connect(lambda row, _c, old, _o: row != old and self._chosen())
        self.add, self.copy = QPushButton("Dodaj krok"), QPushButton("Duplikuj")
        self.up, self.down, self.delete = QPushButton("Wyżej"), QPushButton("Niżej"), QPushButton("Usuń")
        self.add.clicked.connect(self._add)
        self.copy.clicked.connect(lambda: self._insert("kopia kroku", self._steps[self.step]))
        self.up.clicked.connect(lambda: self._move(-1))
        self.down.clicked.connect(lambda: self._move(1))
        self.delete.clicked.connect(self._delete)
        buttons = QHBoxLayout()
        for button in (self.add, self.copy, self.up, self.down, self.delete):
            buttons.addWidget(button)
        buttons.addStretch()

        self.form = QWidget()
        fields = QFormLayout(self.form)
        self.tone = Choice()
        self.tone.chosen.connect(
            lambda text: self._set("tone", next(tone for tone, name in TONES.items() if name == text)))
        self.pitch, self.volume = QSpinBox(maximum=255), QSpinBox(maximum=15)
        self.frames = QSpinBox(minimum=1, maximum=255)
        self.note = QLabel()
        self._closed = False
        pitch = QHBoxLayout()
        pitch.addWidget(self.pitch)
        pitch.addWidget(self.note)
        for name, box in (("pitch", self.pitch), ("volume", self.volume), ("frames", self.frames)):
            ignore_wheel(box)
            box.valueChanged.connect(lambda value, name=name: self._set(name, value))
        fields.addRow("Barwa", self.tone)
        fields.addRow("Wysokość", pitch)
        fields.addRow("Głośność", self.volume)
        fields.addRow("Czas w ramkach", self.frames)
        fields.addRow(QLabel("Większa wysokość to niższy ton. Głośność 0 to cisza. Sekunda ma 50 ramek (NTSC: 60).\n"
                             "Gra odtwarza jeden dźwięk naraz.", wordWrap=True))

        left = QVBoxLayout()
        left.addLayout(top)
        left.addWidget(self.table, 1)
        left.addLayout(buttons)
        layout = QHBoxLayout(self)
        layout.addLayout(left, 3)
        layout.addWidget(self.form, 2)

    # --- what is shown -------------------------------------------------------

    @property
    def content(self) -> Sound:
        return self.document.project.sounds[self.name]

    @property
    def step(self) -> int | None:
        row = self.table.currentRow()
        return row if 0 <= row < len(self._steps) else None

    def load(self, document: Document, name: str) -> None:
        self.document, self.name = document, name
        steps = self.content.steps
        row = follow(self._steps, steps, self.table.currentRow()) if name == self._steps_of else 0
        self._steps, self._steps_of = steps, name
        with QSignalBlocker(self.table):
            self.table.setRowCount(len(steps))
            for number, step in enumerate(steps):
                note = describe_pitch(step)
                pitch = f"{step.pitch}  ({note})" if note else str(step.pitch)
                texts = TONES[step.tone], pitch if step.volume else "—", str(step.volume or "cisza"), str(step.frames)
                for column, text in enumerate(texts):
                    self.table.setItem(number, column, QTableWidgetItem(text))
            self.table.setCurrentCell(-1 if row is None else row, 0)
        seconds = sum(step.frames for step in steps) / 50
        self.length.setText(f"Długość: {seconds:.2f} s".replace(".", ","))
        self._show_step()

    def _show_step(self) -> None:
        number = self.step
        self.form.setVisible(number is not None)
        for button in (self.copy, self.up, self.down, self.delete):
            button.setEnabled(number is not None)
        self.delete.setEnabled(number is not None and len(self._steps) > 1)
        for button in (self.add, self.copy):
            button.setEnabled(button.isEnabled() and len(self._steps) < MAX_SOUND_STEPS)
        self.add.setEnabled(len(self._steps) < MAX_SOUND_STEPS)
        if number is None:
            return
        step = self._steps[number]
        self.tone.show_names(list(TONES.values()), TONES[step.tone])
        for box, value in ((self.pitch, step.pitch), (self.volume, step.volume), (self.frames, step.frames)):
            with QSignalBlocker(box):
                box.setValue(value)
        self.note.setText(describe_pitch(step))

    def _chosen(self) -> None:
        self._show_step()
        self.document.finish_selection("sounds", self.name, self.step)

    # --- changes -------------------------------------------------------------

    def _put(self, label: str, steps: list[SoundStep], select: int | None, merge: str | None = None) -> None:
        self._steps = steps  # what is selected next is known here, not found by comparing
        with QSignalBlocker(self.table):
            self.table.setRowCount(len(steps))
            self.table.setCurrentCell(-1 if select is None else select, 0)
        file, content = f"sounds/{self.name}.json", Sound(steps=steps)
        self.act.emit(lambda document: document.change(label, {file: content}, merge))

    def _set(self, field: str, value) -> None:
        number, steps = self.step, list(self._steps)
        if number is not None:
            steps[number] = steps[number].model_copy(update={field: value})
            self._put("zmiana kroku dźwięku", steps, number, f"{self.name}-{number}-{field}")

    def _add(self) -> None:
        self._insert("dodanie kroku", self._steps[-1 if self.step is None else self.step])

    def _insert(self, label: str, step: SoundStep) -> None:
        row = len(self._steps) if self.step is None else self.step + 1
        self._put(label, [*self._steps[:row], step, *self._steps[row:]], row)

    def _delete(self) -> None:
        row = self.step
        steps = self._steps[:row] + self._steps[row + 1 :]
        self._put("usunięcie kroku", steps, min(row, len(steps) - 1))

    def _move(self, step: int) -> None:
        row, steps = self.step, list(self._steps)
        if 0 <= row + step < len(steps):
            steps.insert(row + step, steps.pop(row))
            self._put("zmiana kolejności kroków", steps, row + step)

    def use_preset(self, name: str) -> None:
        self._put(f"gotowy dźwięk: {name}", PRESETS[name].steps, 0)

    # --- listening -----------------------------------------------------------

    def listen(self) -> None:
        """Record in another thread: the emulator needs a moment to start."""
        if self._thread:
            return
        self.play.setEnabled(False)
        self._thread = threading.Thread(target=self._record, args=(self.content,), daemon=True)
        self._thread.start()

    def _record(self, sound: Sound) -> None:
        try:
            result = self.listener.record(sound)
        except (RuntimeError, OSError, ProjectError) as error:
            result = f"Nie można odtworzyć dźwięku: {error}"
        self._recorded.emit(result)

    def _play(self, result: bytes | str) -> None:
        if self._closed:
            return
        self._thread = None
        self.play.setEnabled(True)
        if isinstance(result, str):
            self.refused.emit(result)
            return
        self.speaker.play_whole(result)
        if self.speaker.problem:
            self.refused.emit(self.speaker.problem)
            self.speaker.close()  # the next click looks for a card again

    def close_sound(self) -> None:
        """The window is closing: no thread and no emulator stay."""
        self._closed = True  # what was just recorded is not played any more
        if self._thread:
            self._thread.join()
            self._thread = None
        self.speaker.close()
        self.listener.close()
