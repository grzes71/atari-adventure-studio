"""Work done in another process, so that the window keeps working."""

from __future__ import annotations

import multiprocessing
from typing import Callable

from PySide6.QtCore import QObject, QTimer, Signal

PERIOD = 100  # ms between looks at the other process


def _work(pipe, function: Callable, args: tuple) -> None:
    pipe.send(function(*args))


class Background(QObject):
    finished = Signal(object)  # what the function returned, or None when the other process failed

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._process = self._pipe = None
        self._clock = QTimer(self, interval=PERIOD)
        self._clock.timeout.connect(self._look)

    @property
    def busy(self) -> bool:
        return self._process is not None

    def run(self, function: Callable, *args) -> None:
        """Begin; unfinished earlier work is dropped."""
        self.stop()
        context = multiprocessing.get_context("spawn")
        self._pipe, child = context.Pipe(duplex=False)
        self._process = context.Process(target=_work, args=(child, function, args), daemon=True)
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
        result = None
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
