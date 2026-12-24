"""Looks through the game in another process, so that the window keeps working."""

from __future__ import annotations

import multiprocessing

from PySide6.QtCore import QObject, QTimer, Signal

from ..analysis import MAX_STATES, SECONDS, Analysis, analyse
from ..model import Project

PERIOD = 100  # ms between looks at the other process


def _work(pipe, project: Project, seconds: float, max_states: int) -> None:
    pipe.send(analyse(project, seconds, max_states))


class Analyst(QObject):
    finished = Signal(object)  # an Analysis, or None when the other process failed

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._process = self._pipe = None
        self._clock = QTimer(self, interval=PERIOD)
        self._clock.timeout.connect(self._look)

    @property
    def busy(self) -> bool:
        return self._process is not None

    def start(self, project: Project, seconds: float = SECONDS, max_states: int = MAX_STATES) -> None:
        """Begin again with this project; an unfinished check of another one is dropped."""
        self.stop()
        context = multiprocessing.get_context("spawn")
        self._pipe, child = context.Pipe(duplex=False)
        self._process = context.Process(target=_work, args=(child, project, seconds, max_states), daemon=True)
        self._process.start()
        child.close()
        self._clock.start()

    def stop(self) -> None:
        self._clock.stop()
        if self._process:
            self._process.terminate()
            self._process.join()
            self._process.close()
            self._pipe.close()
        self._process = self._pipe = None

    def _look(self) -> None:
        result: Analysis | None = None
        try:
            alive = self._process.is_alive()  # asked first: the answer may come just before the end
            if self._pipe.poll():
                result = self._pipe.recv()
            elif alive:
                return
        except (EOFError, OSError):
            pass  # it ended without an answer, for example when there was not enough memory
        self.stop()
        self.finished.emit(result)
