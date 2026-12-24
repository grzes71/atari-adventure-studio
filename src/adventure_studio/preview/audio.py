"""Plays the emulator's sound on the computer's sound card, or stays silent and says why."""

from __future__ import annotations

import threading
from typing import Callable

from ..emulator import SOUND_RATE

LATENCY = 0.1  # seconds of sound that may wait; more is dropped, oldest first
RESERVE = 0.03  # seconds to collect before playing, so that a late frame makes no gap
TARGET = 0.06
TRIM = 8  # samples left out of a frame while more than TARGET waits
SAMPLE = 2  # bytes


def _size(seconds: float) -> int:
    return int(seconds * SOUND_RATE) * SAMPLE


_streams: list = []  # opened here and perhaps not closed


def open_card(callback: Callable):
    import sounddevice  # here, because without the PortAudio library even this fails

    def start():
        stream = sounddevice.RawOutputStream(
            samplerate=SOUND_RATE, channels=1, dtype="int16", latency="low", callback=callback)
        stream.start()
        _streams.append(stream)
        return stream

    _streams[:] = [stream for stream in _streams if not stream.closed]
    try:
        return start()
    except Exception:
        if any(stream.active for stream in _streams):
            raise  # looking for new devices would silence another window
    for stream in _streams:
        stream.close()
    _streams.clear()
    sounddevice._terminate()  # PortAudio lists the devices only when it starts
    sounddevice._initialize()
    return start()


class Speaker:
    def __init__(self, open_card: Callable = open_card):
        self.problem: str | None = None
        self._open = open_card
        self._card = None
        self._lock = threading.Lock()  # the card asks for samples in its own thread
        self._buffer = bytearray()
        self._playing = False

    @property
    def waiting(self) -> int:
        """Samples not played yet."""
        return len(self._buffer) // SAMPLE

    def play(self, samples: bytes) -> None:
        if self.problem:
            return
        try:
            if self._card is None:
                self._card = self._open(self._fill)
            if not self._card.active:
                raise OSError("karta dźwiękowa przestała działać")
        except Exception as error:  # the library has errors of its own, and no sound is no reason to stop
            self._drop_card()
            self.problem = f"Nie ma dźwięku: {error}"
            return
        with self._lock:
            if len(self._buffer) > _size(TARGET):
                samples = samples[: -TRIM * SAMPLE]
            self._buffer += samples
            if len(self._buffer) > _size(LATENCY):
                del self._buffer[: len(self._buffer) - _size(LATENCY)]

    def play_whole(self, samples: bytes) -> None:
        """A finished recording instead of what was playing."""
        self.stop()
        self.play(b"")  # opens the card
        if not self.problem:
            with self._lock:
                self._buffer[:] = samples.ljust(_size(RESERVE), b"\0")

    def _fill(self, out, frames, _time, _status) -> None:
        with self._lock:
            if len(self._buffer) >= _size(RESERVE):
                self._playing = True
            ready = self._buffer[: len(out)] if self._playing else b""
            del self._buffer[: len(ready)]
            if len(ready) < len(out):
                self._playing = False
        out[:] = bytes(ready).ljust(len(out), b"\0")

    def stop(self) -> None:
        """Silence now; the card stays open for the next sound."""
        with self._lock:
            self._buffer.clear()
            self._playing = False

    def close(self) -> None:
        """Let the card go; the next sound tries to open it again."""
        self.stop()
        self._drop_card()
        self.problem = None

    def _drop_card(self) -> None:
        self.stop()
        card, self._card = self._card, None
        if card:
            try:
                card.abort()
                card.close()
            except Exception:  # it was unplugged
                pass
